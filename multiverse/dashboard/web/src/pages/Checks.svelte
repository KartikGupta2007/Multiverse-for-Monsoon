<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import { onMount } from 'svelte'
  import { api, f32, fmt } from '../lib/api'
  import { RAMPS } from '../lib/ramps'
  import { body, run } from '../lib/run.svelte'
  import Missing from '../ui/Missing.svelte'
  import Chart from '../ui/Chart.svelte'
  import GridMap from '../ui/GridMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import RunBar from '../ui/RunBar.svelte'

  const REGIONS = ['bay_of_bengal', 'arabian_sea', 'west_coast', 'indo_gangetic_plain', 'central_india', 'north_west', 'south_peninsula']
  const NAMES: Record<string, string> = { bay_of_bengal: 'Bay of Bengal', arabian_sea: 'Arabian Sea', india_land: 'Indian land',
    west_coast: 'West coast', indo_gangetic_plain: 'Indo-Gangetic Plain', central_india: 'Central India', north_west: 'North-west',
    south_peninsula: 'South peninsula' }
  const nice = (r: string) => NAMES[r] ?? r.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
  let kind = $state<'warm_bay' | 'weak_arabian_wind'>('warm_bay'), dch = $state<0 | 1>(0)
  let dose = $state<any>(null), doseErr = $state<unknown>(null)
  let target = $state('central_india'), sday = $state(4), sch = $state<0 | 1>(0)
  let sens = $state<any>(null), sensErr = $state<unknown>(null), busy = $state(false)

  async function loadDose() {
    doseErr = null
    try { dose = await api('science/dose', { ...body(), kind, channel: dch }) } catch (e) { doseErr = e }
  }
  async function loadSens() {
    sensErr = null; busy = true
    try { sens = await api('science/sensitivity', { ...body(), target, day: sday, channel: sch }) } catch (e) { sensErr = e }
    busy = false
  }
  onMount(() => {
    if (!run.date) { doseErr = sensErr = new Error('Pick a start day on the Twin page first.'); return }
    loadDose(); loadSens()
  })
  const unit = (c: number) => (c === 0 ? '°C' : 'mm/day')
  const leads = $derived(dose ? [...new Set([1, 4, 8, run.steps])].filter((d) => d <= run.steps) : [])
  const order = $derived(sens ? [...REGIONS].sort((a, b) => Math.abs(sens.effects[b]) - Math.abs(sens.effects[a])) : [])
  const top = $derived(sens ? Math.max(1e-3, ...Object.values(sens.effects as Record<string, number>).map(Math.abs)) : 1)
</script>

<main class="page">
  <header>
    <h1>Science checks</h1>
    <p class="lead">Two tests that the twin behaves like weather, each built from extra live runs: a bigger shock should give a bigger answer, and a region should move its neighbours more than far-away places. Physics health for the current run is on the Twin page.</p>
    <RunBar />
  </header>

  <section>
    <div class="txt">
      <h2>Dose and response</h2>
      <p>One preset shock at four sizes, plus a zero shock. The answer is the mean change over Indian land. A well-behaved twin answers in proportion and gives exactly 0 at size 0.</p>
      <div class="seg"><button aria-pressed={kind === 'warm_bay'} onclick={() => { kind = 'warm_bay'; loadDose() }}>Warm Bay of Bengal</button><button aria-pressed={kind === 'weak_arabian_wind'} onclick={() => { kind = 'weak_arabian_wind'; loadDose() }}>Weaker Arabian Sea wind</button></div>
      <div class="seg"><button aria-pressed={dch === 0} onclick={() => { dch = 0; loadDose() }}>Temperature</button><button aria-pressed={dch === 1} onclick={() => { dch = 1; loadDose() }}>Rain</button></div>
    </div>
    <div>
      {#if doseErr}<Missing error={doseErr} what="The dose runs" />{/if}
      {#if dose}
        <h3>Mean change over Indian land, {unit(dch)}, against {kind === 'warm_bay' ? 'warming of the Bay (K)' : 'share of the wind kept'}</h3>
        <Chart x={dose.sizes} xfmt={(v) => (kind === 'warm_bay' ? `${v} K` : `${Math.round(v * 100)} %`)} unit={unit(dch)} height={240}
          series={leads.map((d, i) => ({ name: `Day ${d}`, values: dose.response.map((r: number[]) => +r[d - 1].toFixed(3)), color: ['#9fd0d4', '#2b9fb5', '#0f7f8a', '#0a2f5e'][i] }))} />
      {/if}
    </div>
  </section>

  <section>
    <div class="txt">
      <h2>Sensitivity</h2>
      <p>Each region is warmed by 2 K on the start day, one live run per region. The map colours every region by how much it changes the target region on the chosen day.</p>
      <label for="tg">Target region</label>
      <select id="tg" bind:value={target} onchange={loadSens}>{#each REGIONS as r}<option value={r}>{nice(r)}</option>{/each}</select>
      <Slider label="Day" bind:value={sday} min={1} max={run.steps} ticks={[1, run.steps]} format={(d) => `+${d}`} onchange={loadSens} />
      <div class="seg"><button aria-pressed={sch === 0} onclick={() => { sch = 0; loadSens() }}>Temperature</button><button aria-pressed={sch === 1} onclick={() => { sch = 1; loadSens() }}>Rain</button></div>
      {#if busy}<p class="hint"><Spinner label="Running 7 regions…" /></p>{/if}
    </div>
    <div class="pair">
      {#if sensErr}<Missing error={sensErr} what="The sensitivity runs" />{/if}
      {#if sens}
        <GridMap title="Change in {nice(target).toLowerCase()} on day {sens.day}, by source region" values={f32(sens.map)}
          ramp={{ ...RAMPS.delta, lo: -top, hi: top, unit: unit(sch), ticks: [+(-top).toPrecision(2), 0, +top.toPrecision(2)] }} area={f32(sens.target)} />
        <ol class="bars">
          {#each order as r}
            <li><span>{nice(r)}</span><i style="width:{(Math.abs(sens.effects[r]) / top) * 100}%;background:{sens.effects[r] >= 0 ? 'var(--vermilion)' : 'var(--sea)'}"></i><b>{fmt(sens.effects[r], 3)}</b></li>
          {/each}
        </ol>
      {/if}
    </div>
  </section>
</main>

<style>
  .page { padding: calc(var(--nav) + 36px) var(--gut) 80px; background: var(--paper); min-height: 100dvh; display: grid; gap: 28px; align-content: start; }
  header { display: grid; gap: 14px; max-width: 80ch; }
  h1 { font-size: 2.4rem; }
  .lead { color: var(--ink-2); }
  section { display: grid; grid-template-columns: minmax(260px, 1fr) 2fr; gap: 24px 48px; padding-top: 28px; border-top: 1px solid var(--line); }
  .txt { display: grid; gap: 12px; align-content: start; }
  .txt p { color: var(--ink-2); }
  h3 { margin-bottom: 8px; }
  .pair { display: grid; grid-template-columns: 1.2fr 1fr; gap: 28px; align-items: start; }
  .bars { display: grid; gap: 10px; }
  .bars li { display: grid; grid-template-columns: 150px 1fr 64px; gap: 10px; align-items: center; }
  .bars i { height: 14px; display: block; }
  .bars b { text-align: right; font-weight: 620; }
  @media (max-width: 900px) { section, .pair { grid-template-columns: 1fr; } }
</style>
