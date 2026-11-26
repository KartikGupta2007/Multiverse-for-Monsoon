<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import { onMount } from 'svelte'
  import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
  import { IndiaScene } from '../lib/IndiaScene'
  import { api, f32, fmt, longDate } from '../lib/api'
  import { CHANNELS, N, diffRamp, slice } from '../lib/channels'
  import { run, save, body } from '../lib/run.svelte'
  import Slider from '../ui/Slider.svelte'
  import Legend from '../ui/Legend.svelte'
  import Missing from '../ui/Missing.svelte'
  import Chart from '../ui/Chart.svelte'
  import GridMap from '../ui/GridMap.svelte'

  type Kind = 'warm_bay' | 'weak_arabian_wind' | 'zero' | 'custom' | 'words'
  const KINDS: [Kind, string][] = [['warm_bay', 'Warm Bay'], ['weak_arabian_wind', 'Weaker wind'], ['zero', 'Zero'], ['custom', 'Custom'], ['words', 'In words']]
  const TYPES: Record<string, string> = { monsoon_onset: 'Monsoon onset', heavy_rain: 'Heavy rain', heatwave: 'Heatwave', cyclone: 'Cyclone', winter_disturbance: 'Winter disturbance' }
  // custom amplitude per channel, display units (hPa for pressure), and display -> physical factor
  const AMP: Record<string, [number, number, number, number]> = { t2m: [-10, 10, 3, 1], tp: [-50, 50, 20, 1], u10: [-10, 10, -4, 1], v10: [-10, 10, -4, 1], msl: [-20, 20, -6, 100], tcwv: [-20, 20, 10, 1] }

  let canvas: HTMLCanvasElement
  let scene: IndiaScene | undefined
  let days = $state<any>(null), daysErr = $state<unknown>(null)
  let kind = $state<Kind>(run.text ? 'words' : (run.shock?.name ?? 'warm_bay'))
  let dK = $state(run.shock?.name === 'warm_bay' ? run.shock.dK : 3)
  let factor = $state(run.shock?.name === 'weak_arabian_wind' ? run.shock.factor : 0.6)
  let cch = $state(run.shock?.name === 'custom' ? run.shock.channel : 't2m')
  let clat = $state(run.shock?.name === 'custom' ? run.shock.lat : 20.5), clon = $state(run.shock?.name === 'custom' ? run.shock.lon : 88.5)
  let crad = $state(run.shock?.name === 'custom' ? run.shock.radius_deg : 3)
  let camp = $state(run.shock?.name === 'custom' ? run.shock.amplitude / AMP[run.shock.channel][3] : 3)
  let text = $state(run.text ?? ''), parsed = $state<any>(null)
  let res = $state<any>(null), err = $state<unknown>(null), busy = $state(false)
  let k = $state(0), view = $state<'prime' | 'multi' | 'diff'>('multi'), day = $state(0), playing = $state(false)
  let prime = $state.raw<Float32Array>(), multi = $state.raw<Float32Array>(), obs = $state.raw<Float32Array>()
  let area = $state<Float32Array | null>(null)
  let base = $state<Float32Array | null>(null)

  function shock() {
    if (kind === 'warm_bay') return { name: 'warm_bay', dK }
    if (kind === 'weak_arabian_wind') return { name: 'weak_arabian_wind', factor }
    if (kind === 'zero') return { name: 'zero' }
    if (kind === 'custom') return { name: 'custom', channel: cch, lat: clat, lon: clon, radius_deg: crad, amplitude: camp * AMP[cch][3] }
    return null
  }
  async function go() {
    if (!run.date) return
    busy = true; err = null; playing = false
    run.shock = shock(); run.text = kind === 'words' ? text : ''
    try {
      const r = await api('twin', body())
      prime = f32(r.prime); multi = f32(r.multi); obs = r.truth ? f32(r.truth.obs) : undefined
      area = r.area ? f32(r.area) : null
      run.steps = r.steps; save()
      res = r; day = Math.min(day, r.steps)
      const head = r.spec?.name === 'custom' ? CHANNELS.findIndex((c) => c.key === r.spec.channel) : r.spec?.name === 'weak_arabian_wind' ? 2 : r.spec?.name === 'zero' ? k : 0
      k = Math.max(0, head)
    } catch (e) { err = e }
    busy = false
  }
  // what-if box: parse as you type (offline rules on the server, no model call)
  let tmr: ReturnType<typeof setTimeout>
  function words(v: string) {
    text = v; clearTimeout(tmr)
    tmr = setTimeout(async () => { parsed = v.trim() ? await api('whatif', { text: v }).catch(() => null) : null; if (parsed?.steps) run.steps = parsed.steps }, 250)
  }

  const field = $derived.by(() => {
    if (!res || !prime || !multi) return null
    if (view === 'diff') return { v: slice(multi, day, k, prime), ramp: diffRamp(multi, prime, k) }
    return { v: slice(view === 'prime' ? prime : multi, day, k), ramp: CHANNELS[k].ramp }
  })
  function paint() {
    if (!scene) return
    const f = field
    if (!f) { scene.s.drape = 0; scene.s.columns = 0; scene.touch(); return }
    scene.setRamp(f.ramp); scene.setFields(IndiaScene.field(f.v, f.ramp))
    const cols = k === 1 && view !== 'diff'
    scene.s.drape = cols ? 0.55 : 1; scene.s.columns = cols ? 1 : 0
    if (cols) scene.ensureColumns()
    // rain falls where the run rains, slanted by the same day's wind; heavy rain in strong wind draws as a storm
    const all = view === 'prime' ? prime : multi
    if (cols && all) scene.setRain(f.v, slice(all, day, 2), slice(all, day, 3))
    scene.s.rain = cols ? 1 : 0
    scene.touch()
  }
  $effect(() => { field; paint() })

  // play: one day every 0.7 s, looping once through the run
  $effect(() => {
    if (!playing || !res) return
    const t = setInterval(() => { if (day >= res.steps) { playing = false; return } day++ }, 700)
    return () => clearInterval(t)
  })

  const label = (d: number) => res ? (d === 0 ? `${longDate(res.date)}, start` : `Day +${d}, ${longDate(new Date(new Date(res.date + 'T00:00').getTime() + d * 864e5).toISOString().slice(0, 10))}`) : ''
  const wind = (all: Float32Array | undefined, d: number) => all && (k === 2 || k === 3) ? { u: all.subarray((d * 6 + 2) * N, (d * 6 + 3) * N), v: all.subarray((d * 6 + 3) * N, (d * 6 + 4) * N) } : { u: null, v: null }
  const skill = $derived(res?.truth ? res.truth.rmse_model.map((m: number[], n: number) => 1 - m[k] / Math.max(res.truth.rmse_persist[n][k], 1e-9)) : null)
  const leads = $derived(res ? [...new Set([1, 4, 8, res.steps])].filter((d) => d <= res.steps) : [])
  const checks = $derived(res ? [
    ['No NaN or Inf in any value', res.health.finite],
    ['Rain never negative', res.health.min[1] >= 0],
    ['Water vapour never negative', res.health.min[5] >= 0],
    ['Every channel inside broad physical bounds', res.health.in_bounds],
    [`Detail kept on day ${res.steps} (spread vs start day above 0.5)`, res.health.blur.every((b: number) => b > 0.5)],
  ] as [string, boolean][] : [])

  onMount(() => {
    scene = new IndiaScene(canvas)
    scene.fit = false
    const s = scene.s
    s.pos.set(0.05, 4.6, 2.5); s.look.set(0.05, 0, -0.05); s.cloud = 0; s.bank = 0; s.lines = 1; s.states = 1; s.sea = 1
    const ctl = new OrbitControls(scene.camera, canvas)
    ctl.target.copy(s.look); scene.camera.position.copy(s.pos)
    ctl.enableDamping = true; ctl.minDistance = 0.6; ctl.maxDistance = 7; ctl.maxPolarAngle = 1.35; ctl.screenSpacePanning = false
    ctl.addEventListener('change', () => { s.pos.copy(scene!.camera.position); s.look.copy(ctl.target); scene!.touch() })
    scene.onframe = () => { if (ctl.update()) scene!.touch() }
    api('days').then(async (d) => {
      days = d
      if (!run.date) run.date = d.interesting.val[0]?.date ?? d.last
      const o = await api(`observed?date=${run.date}`).catch(() => null)
      if (o) base = f32(o.fields)
      await scene!.ready
      go()
    }).catch((e) => (daysErr = e))
    return () => { ctl.dispose(); scene?.destroy() }
  })
  async function pickDay(d: string) {
    run.date = d
    const o = await api(`observed?date=${d}`).catch(() => null)
    if (o) base = f32(o.fields)
    go()
  }
  // the custom-shock picker shows the start day's observed field of the chosen channel
  const pickBase = $derived(base ? slice(base, 0, CHANNELS.findIndex((c) => c.key === cch)) : null)
</script>

<div class="tool">
  <aside class="side">
    <div>
      <h1>Twin</h1>
      <p class="lead">Our model rolls India's weather forward from three observed days. Add a shock and the Multiverse runs beside the Prime timeline, live. Screening model on a 1° grid.</p>
    </div>
    {#if daysErr}<Missing error={daysErr} what="The start days" />{/if}
    {#if days}
      <div class="stack">
        <label for="start">Start day</label>
        <select id="start" value={run.date} onchange={(e) => pickDay(e.currentTarget.value)}>
          {#each ['val', 'test', 'train'] as sp}
            <optgroup label={sp === 'val' ? 'Validation years' : sp === 'test' ? 'Test years' : 'Training years'}>
              {#each days.interesting[sp] as p}<option value={p.date}>{TYPES[p.type]}, {longDate(p.date)}</option>{/each}
            </optgroup>
          {/each}
          {#if !Object.values(days.interesting).flat().some((p: any) => p.date === run.date)}<option value={run.date}>{longDate(run.date)}</option>{/if}
        </select>
        <input type="date" aria-label="Any start day" value={run.date} min={days.first} max={days.last} onchange={(e) => pickDay(e.currentTarget.value)} />
        <p class="hint">Days are picked by rule from the kit data (2005–2021), or choose any date.</p>
      </div>
      <Slider label="Days to run" bind:value={run.steps} min={1} max={30} ticks={[1, 10, 20, 30]} />
      <div class="stack">
        <span class="label">Shock</span>
        <div class="seg kinds">{#each KINDS as [key, t]}<button aria-pressed={kind === key} onclick={() => (kind = key)}>{t}</button>{/each}</div>
        {#if kind === 'warm_bay'}
          <Slider label="Bay of Bengal warmer by" bind:value={dK} min={0.5} max={6} step={0.5} unit="K" hint="The benchmark's own shock is +3 K, with water vapour up 5 % per K." />
        {:else if kind === 'weak_arabian_wind'}
          <Slider label="Arabian Sea wind kept" bind:value={factor} min={0.1} max={1} step={0.05} format={(v) => `${Math.round(v * 100)} %`} hint="The benchmark's own shock keeps 60 % of the surface wind." />
        {:else if kind === 'zero'}
          <p class="hint">Adds nothing. The Multiverse must match Timeline Prime to the last bit.</p>
        {:else if kind === 'custom'}
          <select bind:value={cch} aria-label="Channel">{#each CHANNELS as c}<option value={c.key}>{c.name}</option>{/each}</select>
          <GridMap values={pickBase} ramp={CHANNELS[CHANNELS.findIndex((c) => c.key === cch)].ramp} mark={[clat, clon]} radius={crad}
            onpick={(la, lo) => { clat = la; clon = lo }} />
          <p class="hint">Select a cell to centre the shock, or type it.</p>
          <div class="two">
            <label>Lat °N<input type="number" bind:value={clat} min="6.5" max="37.5" step="0.5" /></label>
            <label>Lon °E<input type="number" bind:value={clon} min="65.5" max="100.5" step="0.5" /></label>
          </div>
          <Slider label="Radius" bind:value={crad} min={1} max={8} step={0.5} unit="°" />
          <Slider label="Size" bind:value={camp} min={AMP[cch][0]} max={AMP[cch][1]} step={0.5} unit={cch === 'msl' ? 'hPa' : CHANNELS.find((c) => c.key === cch)!.unit} />
        {:else}
          <input type="text" class="words" value={text} oninput={(e) => words(e.currentTarget.value)} placeholder="Warm the Bay of Bengal by 2 degrees" aria-label="Describe a shock in words" />
          {#if parsed?.spec}<p class="ok">Understood: {parsed.describe}{parsed.steps ? `, ${parsed.steps} days` : ''}.</p>
          {:else if text.trim()}<p class="hint">{parsed?.hint ?? 'Reading…'}</p>
          {:else}<p class="hint">Plain English, read by fixed rules. No AI service.</p>{/if}
        {/if}
      </div>
      <button class="btn" onclick={go} disabled={busy || (kind === 'words' && !parsed?.spec)}>{#if busy}<Spinner label="Running both timelines…" />{:else}Run Prime and Multiverse{/if}</button>
    {/if}
    {#if err}<Missing error={err} what="This run" />{/if}
    {#if res}
      <dl class="facts">
        <dt>Shock</dt><dd>{res.describe}</dd>
        <dt>Model</dt><dd>{res.model}</dd>
        <dt>Prime, live</dt><dd>{fmt(res.ms_prime)} ms</dd>
        <dt>Multiverse, live</dt><dd>{fmt(res.ms_multi)} ms</dd>
      </dl>
      <div class="zero" class:bad={res.zero_max !== 0}>
        <span>Zero shock → max |difference|</span><b>{res.zero_max === 0 ? '0.0' : res.zero_max.toPrecision(3)}</b>
        <p>A separate live run with an all-zero shock, compared with Prime over every value.</p>
      </div>
    {/if}
  </aside>

  <div class="main">
    <canvas bind:this={canvas} class="globe" aria-label="3D map of India, {CHANNELS[k].name}"></canvas>
    <div class="over top">
      <div class="seg">{#each [['prime', 'Prime'], ['multi', 'Multiverse'], ['diff', 'Difference']] as [v, t]}<button aria-pressed={view === v} onclick={() => (view = v as any)}>{t}</button>{/each}</div>
      <div class="seg ch">{#each CHANNELS as c, i}<button aria-pressed={k === i} onclick={() => (k = i)}>{c.short}</button>{/each}</div>
    </div>
    {#if res}
      <div class="over when"><b>{label(day)}</b></div>
      <div class="over bottom">
        <button class="btn small alt" onclick={() => { if (day >= res.steps) day = 0; playing = !playing }}>{playing ? 'Pause' : 'Play'}</button>
        <div class="day"><Slider label="Day" bind:value={day} min={0} max={res.steps} ticks={[0, res.steps]} format={(d) => (d ? `+${d}` : 'start')} /></div>
        {#if field}<Legend ramp={field.ramp} title={view === 'diff' ? `${CHANNELS[k].name}, Multiverse − Prime` : CHANNELS[k].name} />{/if}
      </div>
    {/if}
    {#if busy}<div class="over busy"><Spinner label="Calling the model server…" size={18} /></div>{/if}
  </div>
</div>

{#if res && prime && multi}
  <section class="report">
    <div class="head">
      <h2>Side by side</h2>
      <p class="hint">{CHANNELS[k].name}, {label(day).toLowerCase()}. The outline marks where the shock was added. Use the day slider above, or Play.</p>
    </div>
    <div class="three">
      <GridMap title="Timeline Prime" values={slice(prime, day, k)} ramp={CHANNELS[k].ramp} area={area} {...wind(prime, day)} />
      <GridMap title="Multiverse" values={slice(multi, day, k)} ramp={CHANNELS[k].ramp} area={area} {...wind(multi, day)} />
      <GridMap title="Multiverse minus Prime" values={slice(multi, day, k, prime)} ramp={diffRamp(multi, prime, k)} area={area} />
    </div>

    {#if res.spread}
      <div class="head"><h2>How the shock spreads</h2>
        <p class="hint">A causal shock starts inside its area, then moves outward: the share inside falls and the distance grows.</p></div>
      <div class="two-col">
        <div><h3>Share of the change inside the shocked area</h3>
          <Chart x={res.spread.share.map((_: any, i: number) => i + 1)} xfmt={(d) => `+${d}`} unit="%" height={200}
            series={[{ name: 'Inside', values: res.spread.share.map((v: number) => +(100 * v).toFixed(1)), color: '#0f7f8a' }]} /></div>
        <div><h3>Mean distance from it</h3>
          <Chart x={res.spread.dist.map((_: any, i: number) => i + 1)} xfmt={(d) => `+${d}`} unit="cells" height={200}
            series={[{ name: 'Distance', values: res.spread.dist.map((v: number) => +v.toFixed(2)), color: '#c73a1d' }]} /></div>
      </div>
    {/if}

    {#if res.truth && skill && obs}
      <div class="head"><h2>Check against what happened</h2>
        <p class="hint">This start day is in the kit data, so the forecast can be scored against the observed days and against "repeat yesterday", the benchmark's baseline. Skill above 0 beats it.</p></div>
      <dl class="skill">{#each leads as d}<div><dt>Skill, day {d}</dt><dd class:good={skill[d - 1] > 0}>{skill[d - 1] >= 0 ? '+' : ''}{skill[d - 1].toFixed(2)}</dd></div>{/each}</dl>
      <div class="two-col">
        <div><h3>{CHANNELS[k].name}: error per day, latitude-weighted</h3>
          <Chart x={res.truth.rmse_model.map((_: any, i: number) => i + 1)} xfmt={(d) => `+${d}`} unit={CHANNELS[k].unit} height={220}
            series={[{ name: 'Our model', values: res.truth.rmse_model.map((r: number[]) => +(r[k] * CHANNELS[k].scale).toFixed(2)), color: '#0f7f8a' },
                     { name: 'Repeat yesterday', values: res.truth.rmse_persist.map((r: number[]) => +(r[k] * CHANNELS[k].scale).toFixed(2)), color: '#8a9da1', dash: true }]} /></div>
        {#if day > 0}
          <div class="pair">
            <GridMap title="Forecast, day +{day}" values={slice(prime, day, k)} ramp={CHANNELS[k].ramp} />
            <GridMap title="Observed" values={slice(obs, day - 1, k)} ramp={CHANNELS[k].ramp} />
          </div>
        {:else}<p class="hint">Move the day slider past the start to compare maps.</p>{/if}
      </div>
    {:else}
      <p class="hint note">The observed days after this start are not all in the kit data, so there is nothing to score against.</p>
    {/if}

    <div class="head"><h2>Physics health</h2>
      <p class="hint">Live checks on the Prime run: values stay physical, the all-India mean does not run away, and maps keep their detail instead of blurring.</p></div>
    <div class="two-col">
      <table class="checks"><tbody>
        {#each checks as [name, ok]}<tr><td>{name}</td><td class:good={ok} class:bad={!ok}>{ok ? 'Pass' : 'Fail'}</td></tr>{/each}
        <tr><td>Rain vs water-vapour change, per cell (model{res.health.rain_vs_moisture_obs != null ? ' / observed' : ''})</td>
          <td>{res.health.rain_vs_moisture}{res.health.rain_vs_moisture_obs != null ? ` / ${res.health.rain_vs_moisture_obs}` : ''}</td></tr>
      </tbody></table>
      <div><h3>All-India mean change from the start day, in units of its spread</h3>
        <Chart x={res.health.drift.map((_: any, i: number) => i + 1)} xfmt={(d) => `+${d}`} height={220}
          series={CHANNELS.map((c, i) => ({ name: c.short, values: res.health.drift.map((r: number[]) => +r[i].toFixed(2)), color: ['#dd5a24', '#1b62a5', '#2b8049', '#7a5195', '#0a4c5c', '#d08c00'][i] }))} /></div>
    </div>
  </section>
{/if}

<style>
  .main { background: linear-gradient(180deg, #cfe6ea, #a5d3d5); }
  .globe { position: absolute; inset: 0; width: 100%; height: 100%; display: block; cursor: grab; touch-action: none; }
  .globe:active { cursor: grabbing; }
  .top { top: 16px; left: 16px; right: 16px; display: flex; flex-wrap: wrap; gap: 8px; padding: 0; background: none; }
  .top .seg { background: #fff; }
  .top .ch { flex: 1; min-width: 300px; }
  .when { top: 76px; left: 16px; padding: 8px 12px; }
  .bottom { left: 16px; right: 16px; bottom: 16px; display: flex; align-items: flex-end; gap: 20px; flex-wrap: wrap; }
  .day { flex: 1; min-width: 200px; }
  .busy { top: 50%; left: 50%; transform: translate(-50%, -50%); font-weight: 600; }
  .kinds button { font-size: .92rem; padding: 4px 6px; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .two label { display: grid; gap: 4px; }
  .words { width: 100%; min-height: 44px; padding: 6px 12px; border: 1px solid #8fb0b6; background: #fff; }
  .ok { color: var(--leaf); font-weight: 560; }
  .zero { border-left: 4px solid var(--leaf); padding: 6px 0 6px 14px; display: grid; gap: 2px; }
  .zero.bad { border-color: var(--vermilion); }
  .zero span { color: var(--ink-2); }
  .zero b { font-size: 2.4rem; font-weight: 640; line-height: 1.05; letter-spacing: -0.02em; }
  .zero p { font-size: .9rem; color: var(--ink-2); }
  .report { background: var(--paper); padding: 48px var(--gut) 80px; display: grid; gap: 22px; border-top: 1px solid var(--line); }
  .head { display: grid; gap: 6px; max-width: 70ch; margin-top: 18px; }
  .three { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
  .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 32px; align-items: start; }
  .two-col h3 { margin-bottom: 8px; }
  .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .skill { display: flex; flex-wrap: wrap; gap: 1px; background: var(--line); border: 1px solid var(--line); width: fit-content; }
  .skill div { background: #fff; padding: 10px 18px; }
  .skill dt { color: var(--ink-2); font-size: .95rem; }
  .skill dd { font-size: 1.9rem; font-weight: 640; letter-spacing: -0.02em; }
  .good { color: var(--leaf); }
  .bad { color: var(--vermilion); }
  .checks { border-collapse: collapse; width: 100%; }
  .checks td { border-bottom: 1px solid var(--line); padding: 9px 4px; }
  .checks td:last-child { text-align: right; font-weight: 620; white-space: nowrap; }
  .note { padding: 12px 0; }
  @media (max-width: 900px) {
    .three, .two-col, .pair { grid-template-columns: 1fr; }
    .top .ch { min-width: 0; }
    .when { top: auto; bottom: 150px; }
  }
</style>
