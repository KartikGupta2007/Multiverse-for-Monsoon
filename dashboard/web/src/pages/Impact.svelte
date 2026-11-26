<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import { onMount } from 'svelte'
  import { api, f32 } from '../lib/api'
  import { RAMPS, type Ramp } from '../lib/ramps'
  import { body, run } from '../lib/run.svelte'
  import Missing from '../ui/Missing.svelte'
  import Chart from '../ui/Chart.svelte'
  import GridMap from '../ui/GridMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import RunBar from '../ui/RunBar.svelte'

  let res = $state<any>(null), err = $state<unknown>(null), day = $state(1)
  const N = 32 * 36
  const at = (s: string, d: number) => f32(s).subarray((d - 1) * N, d * N)
  const minus = (a: Float32Array, b: Float32Array) => a.map((v, i) => v - b[i])
  const centred = (m: number, unit: string): Ramp => ({ ...RAMPS.delta, lo: -m, hi: m, unit, ticks: [-m, 0, m] })

  onMount(async () => {
    if (!run.date) { err = new Error('Pick a start day and a shock on the Twin page first.'); return }
    try { res = await api('impact', body()) } catch (e) { err = e }
  })
  const x = $derived(res ? Array.from({ length: res.steps }, (_, i) => i + 1) : [])
  const panels = $derived(res ? [
    { title: 'Heat stress', what: 'Land cells in a heatwave (hotter than 95 % of the same dates in 2005–2017), and cells where the apparent temperature reaches dangerous humid heat.',
      series: [{ name: 'Heatwave, Prime', values: res.prime.heatwave, color: '#e0a07a' }, { name: 'Heatwave, Multiverse', values: res.multi.heatwave, color: '#c73a1d' },
               { name: 'Humid heat, Prime', values: res.prime.humid, color: '#9fb7bb', dash: true }, { name: 'Humid heat, Multiverse', values: res.multi.humid, color: '#0a4c5c', dash: true }],
      unit: 'cells', map: 'feels', mapTitle: 'Feels like', ramp: { ...RAMPS.tmax, lo: 0, hi: 50, ticks: [0, 25, 50] }, du: '°C' },
    { title: 'Heavy rain', what: 'Cells with more than 10 mm of rain in a day, the heavy-rain level the benchmark scores, and rain added up over three days.',
      series: [{ name: 'Prime', values: res.prime.rain10, color: '#7fb7cf' }, { name: 'Multiverse', values: res.multi.rain10, color: '#1b62a5' }],
      unit: 'cells', map: 'acc3', mapTitle: '3-day rain', ramp: { ...RAMPS.rain, hi: 250, ticks: [0, 20, 100, 250] }, du: 'mm' },
    { title: 'Crop water stress', what: 'A soil-water bucket on Indian land, filled by the twin\'s rain and emptied by evaporation from its temperature. 0 means enough water, 1 means crops wilt.',
      series: [{ name: 'Prime', values: res.prime.stress, color: '#c9b37a' }, { name: 'Multiverse', values: res.multi.stress, color: '#8a5a24' }],
      unit: '0–1', map: 'crop', mapTitle: 'Stress', ramp: { lo: 0, hi: 1, gamma: 1, unit: '', ticks: [0, 0.5, 1], stops: [[0, '#eef4ef'], [0.4, '#e8d9a8'], [0.7, '#d39a4f'], [1, '#8a3f1d']] } as Ramp, du: '' },
  ] : [])
</script>

<main class="page">
  <header>
    <h1>Impact</h1>
    <p class="lead">What the two timelines mean on the ground: heat, heavy rain and crops, computed on both live runs. Screening model: simple rules with thresholds from the training years, not full physics.</p>
    <RunBar describe={res?.describe} />
  </header>
  {#if err}<Missing error={err} what="The impact run" />{/if}
  {#if !res && !err}<p class="hint"><Spinner label="Running the impact modules on both timelines…" /></p>{/if}
  {#if res}
    <div class="dayrow"><Slider label="Day for the maps" bind:value={day} min={1} max={res.steps} ticks={[1, res.steps]} format={(d) => `+${d}`} /></div>
    {#each panels as p}
      {@const a = at(res.prime[p.map], day)}
      {@const b = at(res.multi[p.map], day)}
      {@const m = Math.max(1e-3, ...minus(b, a).map((v) => (isFinite(v) ? Math.abs(v) : 0)))}
      <section>
        <div class="txt"><h2>{p.title}</h2><p>{p.what}</p></div>
        <Chart {x} series={p.series} unit={p.unit} xfmt={(d) => `+${d}`} height={210} />
        <div class="three">
          <GridMap title="{p.mapTitle}, Prime" values={a} ramp={p.ramp} />
          <GridMap title="{p.mapTitle}, Multiverse" values={b} ramp={p.ramp} />
          <GridMap title="Multiverse minus Prime" values={minus(b, a)} ramp={centred(+m.toPrecision(2), p.du)} />
        </div>
      </section>
    {/each}
  {/if}
</main>

<style>
  .page { padding: calc(var(--nav) + 36px) var(--gut) 80px; background: var(--paper); min-height: 100dvh; display: grid; gap: 28px; align-content: start; }
  header { display: grid; gap: 14px; max-width: 80ch; }
  h1 { font-size: 2.4rem; }
  .lead { color: var(--ink-2); }
  .dayrow { max-width: 480px; }
  section { display: grid; grid-template-columns: minmax(240px, 1fr) 2fr; gap: 20px 40px; padding-top: 28px; border-top: 1px solid var(--line); }
  .txt { display: grid; gap: 8px; align-content: start; }
  .txt p { color: var(--ink-2); }
  .three { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
  @media (max-width: 900px) { section, .three { grid-template-columns: 1fr; } }
</style>
