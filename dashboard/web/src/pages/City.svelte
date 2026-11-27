<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import { onMount } from 'svelte'
  import type { Map as MLMap } from 'maplibre-gl'
  import { api, f32, fmt } from '../lib/api'
  import { CHANNELS } from '../lib/channels'
  import { RAMPS, gradient } from '../lib/ramps'
  import { setImage, addCityLines } from '../lib/maplayers'
  import { body, run } from '../lib/run.svelte'
  import CityMap from '../ui/CityMap.svelte'
  import Missing from '../ui/Missing.svelte'
  import Chart from '../ui/Chart.svelte'
  import GridMap from '../ui/GridMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import RunBar from '../ui/RunBar.svelte'
  import LakeGauge from '../ui/LakeGauge.svelte'

  const N = 32 * 36
  let rain = $state<any>(null), rainErr = $state<unknown>(null)
  let day = $state(1), factor = $state(1), layer = $state<'depth' | 'prob' | 'heat'>('depth')
  let city = $state<any>(null), cityErr = $state<unknown>(null), busy = $state(false)
  let maps: (MLMap | null)[] = [null, null]
  let vectors: any = null
  // self-correction
  let och = $state<0 | 1 | 5>(0), olat = $state(12.5), olon = $state(77.5), oval = $state(30), assim = $state<any>(null), assimErr = $state<unknown>(null)
  let aday = $state(0)
  // chance maps
  let chance = $state<any>(null), chanceErr = $state<unknown>(null), cday = $state(1), cbusy = $state(false)

  async function loadCity() {
    busy = true; cityErr = null
    try { city = await api('city/twin', { ...body(), day, factor }); paint() } catch (e) { cityErr = e }
    busy = false
  }
  function paint() {
    if (!city) return
    maps.forEach((m, i) => { if (m) setImage(m, 'eng', city[i ? 'multi' : 'prime'][layer], layer === 'heat' ? 0.75 : 0.9) })
  }
  $effect(() => { layer; paint() })
  function ready(i: number) {
    return (m: MLMap) => {
      maps[i] = m
      if (vectors) addCityLines(m, vectors)
      m.on('move', () => {  // the two maps move together
        const o = maps[1 - i]
        if (!o || (m as any)._syncing) return
        ;(o as any)._syncing = true
        o.jumpTo({ center: m.getCenter(), zoom: m.getZoom(), bearing: m.getBearing(), pitch: m.getPitch() })
        ;(o as any)._syncing = false
      })
      paint()
    }
  }
  async function correct() {
    assimErr = null
    const c = CHANNELS[och]
    try { assim = await api('assimilate', { ...body(), obs: { channel: c.key, lat: olat, lon: olon, value: (oval - c.offset) / c.scale } }) } catch (e) { assimErr = e }
  }
  async function loadChance() {
    cbusy = true; chanceErr = null
    try { chance = await api('chance', body()) } catch (e) { chanceErr = e }
    cbusy = false
  }
  onMount(async () => {
    if (!run.date) { rainErr = new Error('Pick a start day and a shock on the Twin page first.'); return }
    api('city/vectors').then((v) => { vectors = v; maps.forEach((m) => m && addCityLines(m, v)) }).catch(() => {})
    try {
      rain = await api('city/rain', body())
      // start on the wettest forecast day: a dry day floods nothing, and the engines would look broken
      const wet = (d: number) => Math.max(rain.prime[2 + d], rain.multi[2 + d])
      day = Array.from({ length: rain.steps }, (_, i) => i + 1).reduce((a, d) => (wet(d) > wet(a) ? d : a), 1)
      const o = await api(`observed?date=${run.date}`)
      oval = Math.round(f32(o.fields)[och * N + 6 * 36 + 12] + CHANNELS[och].offset + 3)
    } catch (e) { rainErr = e }
  })
  const x = $derived(rain ? Array.from({ length: rain.prime.length }, (_, i) => i - 2) : [])
  const at = (s: string, d: number) => f32(s).subarray(d * N, (d + 1) * N)
  const legend = $derived(city ? city.prime[layer] : null)
  const ch = $derived(CHANNELS[och])
  const series = (s: string, d: number) => { const a = f32(s); return a.subarray(d * N, (d + 1) * N).map((v) => v * ch.scale + ch.offset) }
</script>

<main class="page">
  <header>
    <h1>City zoom</h1>
    <p class="lead">From India to a street: the same two live runs drive our India Climate Twin's Bengaluru engines for flood and heat. The city layers (30 m terrain, drains, lakes, land cover) come from that earlier twin, built in this same hackathon. Screening models.</p>
    <RunBar describe={rain?.describe} />
  </header>
  {#if rainErr}<Missing error={rainErr} what="The Bengaluru run" />{/if}

  {#if rain}
    <section class="split">
      <div class="txt">
        <h2>Rain in Bengaluru's cell</h2>
        <p>The twin's rain in the one-degree cell around Bengaluru: three observed days, then each forecast day. A shock anywhere in India reaches the city only if the twin carries it there.</p>
      </div>
      <Chart {x} xfmt={(d) => (d > 0 ? `+${d}` : d === 0 ? 'start' : `${d}`)} unit="mm/day" height={210}
        series={[{ name: 'Prime', values: rain.prime.map((v: number) => +v.toFixed(1)), color: '#7fb7cf', kind: 'bar' }, { name: 'Multiverse', values: rain.multi.map((v: number) => +v.toFixed(1)), color: '#1b62a5' }]} />
    </section>

    <section class="engine">
      <div class="controls">
        <Slider label="Forecast day" bind:value={day} min={1} max={rain.steps} ticks={[1, rain.steps]} format={(d) => `+${d}`} />
        <Slider label="Storm factor" bind:value={factor} min={1} max={8} step={0.5} format={(v) => `× ${v}`}
          hint="A rough downscaling knob, not a fitted model: a city storm is heavier than the 1° cell's average rain." />
        <button class="btn" onclick={loadCity} disabled={busy}>{#if busy}<Spinner label="Running the flood engine… (a minute the first time)" />{:else}{city ? 'Run again' : 'Run the Bengaluru engines'}{/if}</button>
        {#if cityErr}<Missing error={cityErr} what="The city engines" />{/if}
      </div>
      {#if city}
        <div class="kpis">
          {#each [['Storm rain', 'rain_mm', ' mm'], ['Flooded deeper than 0.3 m', 'deep_ha', ' ha'], ['Flood hotspots', 'n_hotspots', ''], ['City air temperature', 't_cell_c', ' °C']] as [l, key, u]}
            <div><dt>{l}</dt><dd><span class="p">{fmt(city.prime[key], key === 't_cell_c' ? 1 : 0)}{u}</span><span class="arrow">→</span>{fmt(city.multi[key], key === 't_cell_c' ? 1 : 0)}{u}</dd></div>
          {/each}
        </div>
        {#if !city.prime.deep_ha && !city.multi.deep_ha}
          <p class="empty" role="status">
            No flooding: {fmt(city.prime.rain_mm, 0)} → {fmt(city.multi.rain_mm, 0)} mm of rain in 5 hours drains away.
            The twin's rain is the average over a 1° cell (about 110 km); a storm over the city is several times heavier,
            which the storm factor stands in for.
            {#if factor < 8}<button class="btn small" onclick={() => { factor = 8; loadCity() }} disabled={busy}>Try storm factor × 8</button>{/if}
            The Past page replays the city's wettest observed week.
          </p>
        {/if}
        <div class="lakes">
          <LakeGauge label="Lakes already full, Prime" value={city.prime.lake_fill} />
          <LakeGauge label="Lakes already full, Multiverse" value={city.multi.lake_fill} />
        </div>
        <p class="hint">Full lakes cannot take more storm water, so it runs on to the streets. Prime → Multiverse. People and buildings in water: {city.multi.people == null ? 'no population data for this run' : `${fmt(city.multi.people)} people, ${fmt(city.multi.buildings)} buildings`}.</p>
      {/if}
    </section>
    <div class="seg layers">{#each [['depth', 'Water depth'], ['prob', 'Flood chance'], ['heat', 'Air temperature']] as [k, t]}<button aria-pressed={layer === k} onclick={() => (layer = k as any)}>{t}</button>{/each}</div>
    <div class="maps">
      <figure><figcaption>Timeline Prime</figcaption><div class="box"><CityMap onready={ready(0)} pitch={30} zoom={10.4} /></div></figure>
      <figure><figcaption>Multiverse</figcaption><div class="box"><CityMap onready={ready(1)} pitch={30} zoom={10.4} /></div></figure>
    </div>
    {#if legend}
      <div class="leg"><span>{legend.lo.toFixed(layer === 'heat' ? 1 : layer === 'prob' ? 0 : 1)}{layer === 'depth' ? ' m' : layer === 'heat' ? ' °C' : ''}</span><i style="background:{gradient(legend.colors.map((c: string, n: number) => [n / (legend.colors.length - 1), c]))}"></i><span>{legend.hi.toFixed(layer === 'heat' ? 1 : layer === 'prob' ? 0 : 1)}{layer === 'depth' ? ' m' : layer === 'heat' ? ' °C' : ''}</span></div>
    {/if}

    <section class="split">
      <div class="txt">
        <h2>Self-correcting twin</h2>
        <p>Add one observation for the last observed day. It is blended into the start state by optimal interpolation (bridge.sim.assimilate) and the twin runs again, live. The maps show what that single reading changes.</p>
        <div class="seg">{#each [0, 1, 5] as c}<button aria-pressed={och === c} onclick={() => (och = c as any)}>{CHANNELS[c].short}</button>{/each}</div>
        <div class="two"><label>Lat °N<input type="number" bind:value={olat} step="0.5" /></label><label>Lon °E<input type="number" bind:value={olon} step="0.5" /></label></div>
        <label>Observed {ch.name.toLowerCase()} ({ch.unit})<input type="number" bind:value={oval} step="0.5" /></label>
        <button class="btn line" onclick={correct}>Blend it in and run again</button>
        {#if assim}<p class="hint">Corrected run took {fmt(assim.ms)} ms, live.</p>{/if}
        {#if assimErr}<Missing error={assimErr} what="The corrected run" />{/if}
      </div>
      {#if assim}
        <div>
          <Slider label="Day" bind:value={aday} min={0} max={run.steps} ticks={[0, run.steps]} format={(d) => (d ? `+${d}` : 'start')} />
          <div class="three">
            <GridMap title="Before" values={series(assim.before, aday)} ramp={ch.ramp} mark={[olat, olon]} />
            <GridMap title="After the observation" values={series(assim.after, aday)} ramp={ch.ramp} mark={[olat, olon]} />
            <GridMap title="Change" values={series(assim.after, aday).map((v, n) => v - series(assim.before, aday)[n])}
              ramp={{ ...RAMPS.delta, lo: -3, hi: 3, unit: ch.unit, ticks: [-3, 0, 3] }} mark={[olat, olon]} />
          </div>
        </div>
      {/if}
    </section>

    <section class="split">
      <div class="txt">
        <h2>Chance maps and people affected</h2>
        <p>Ten live runs per timeline, each from a slightly nudged start state. The map is the share of runs with more than 10 mm of rain; the chart is the expected number of people under heavy rain: each cell's people (WorldPop) times its chance.</p>
        <button class="btn line" onclick={loadChance} disabled={cbusy}>{#if cbusy}<Spinner label="Running 20 members…" />{:else}Run the chance maps{/if}</button>
        {#if chanceErr}<Missing error={chanceErr} what="The chance maps" />{/if}
      </div>
      {#if chance}
        <div>
          <Slider label="Day" bind:value={cday} min={1} max={run.steps} ticks={[1, run.steps]} format={(d) => `+${d}`} />
          <div class="three">
            <GridMap title="Chance of more than 10 mm, Prime" values={at(chance.prime, cday - 1)} ramp={{ ...RAMPS.spread, hi: 1, unit: '', ticks: [0, 0.5, 1] }} />
            <GridMap title="Multiverse" values={at(chance.multi, cday - 1)} ramp={{ ...RAMPS.spread, hi: 1, unit: '', ticks: [0, 0.5, 1] }} />
            <Chart x={chance.people_prime.map((_: any, i: number) => i + 1)} xfmt={(d) => `+${d}`} unit="million" height={220}
              series={[{ name: 'Prime', values: chance.people_prime.map((v: number) => +(v / 1e6).toFixed(1)), color: '#7fb7cf' }, { name: 'Multiverse', values: chance.people_multi.map((v: number) => +(v / 1e6).toFixed(1)), color: '#1b62a5' }]} />
          </div>
        </div>
      {/if}
    </section>
  {/if}
</main>

<style>
  .page { padding: calc(var(--nav) + 36px) var(--gut) 80px; background: var(--paper); min-height: 100dvh; display: grid; gap: 26px; align-content: start; }
  header { display: grid; gap: 14px; max-width: 80ch; }
  h1 { font-size: 2.4rem; }
  .lead { color: var(--ink-2); }
  section { padding-top: 26px; border-top: 1px solid var(--line); }
  .split { display: grid; grid-template-columns: minmax(260px, 1fr) 2fr; gap: 24px 48px; }
  .txt { display: grid; gap: 12px; align-content: start; }
  .txt p { color: var(--ink-2); }
  .empty { background: #fff6e5; border-left: 4px solid #e8890c; padding: 8px 12px; line-height: 1.45; }
  .empty .btn { margin-left: 6px; }
  .engine { display: grid; grid-template-columns: minmax(260px, 1fr) 2fr; gap: 24px 48px; align-items: start; }
  .controls { display: grid; gap: 16px; }
  .kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 1px; background: var(--line); border: 1px solid var(--line); }
  .kpis div { background: #fff; padding: 12px 16px; }
  .kpis dt { color: var(--ink-2); font-size: .95rem; }
  .kpis dd { font-size: 1.7rem; font-weight: 640; letter-spacing: -0.015em; }
  .kpis .p { color: var(--ink-2); font-weight: 500; font-size: 1.2rem; }
  .lakes { display: flex; flex-wrap: wrap; gap: 16px 36px; margin-top: 4px; }
  .engine > .lakes { grid-column: 2; }
  .arrow { margin: 0 8px; color: var(--ink-2); font-weight: 400; font-size: 1.1rem; }
  .engine > .hint { grid-column: 2; }
  .layers { width: fit-content; }
  .maps { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  figcaption { font-weight: 560; margin-bottom: 6px; }
  .box { position: relative; height: 480px; border: 1px solid var(--line); }
  .leg { display: flex; align-items: center; gap: 10px; font-size: .92rem; }
  .leg i { width: 240px; height: 12px; display: block; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  label { display: grid; gap: 4px; }
  .three { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 10px; align-items: start; }
  @media (max-width: 900px) { .split, .engine, .maps, .three { grid-template-columns: 1fr; } .engine > .hint, .engine > .lakes { grid-column: 1; } .box { height: 50dvh; } }
</style>
