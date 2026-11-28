<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import { onMount } from 'svelte'
  import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
  import { IndiaScene } from '../lib/IndiaScene'
  import { GRID } from '../lib/geo'
  import { api, f32, fmt, longDate } from '../lib/api'
  import { CHANNELS, slice } from '../lib/channels'
  import { run } from '../lib/run.svelte'
  import Legend from '../ui/Legend.svelte'
  import Missing from '../ui/Missing.svelte'
  import Chart from '../ui/Chart.svelte'

  // Observed fields from the weather data (2005–2021), on the same 1° grid and in the same colours as the twin's maps.
  let canvas: HTMLCanvasElement
  let scene: IndiaScene | undefined
  let k = $state(1)
  let date = $state(run.date || '')
  let first = $state(''), last = $state('')
  let obs = $state<any>(null), all: Float32Array | undefined
  let err = $state<unknown>(null), busy = $state(false)
  let point = $state<any>(null), pointErr = $state<unknown>(null)
  let hover = $state<{ x: number; y: number; text: string } | null>(null)
  let values: Float32Array | undefined

  async function load() {
    if (!date) return
    busy = true; err = null
    try { obs = await api(`observed?date=${date}`); all = f32(obs.fields) } catch (e) { err = e; obs = null; all = undefined }
    busy = false; paint()
  }
  function paint() {
    if (!scene) return
    if (!all) { scene.s.drape = 0; scene.s.columns = 0; scene.s.rain = 0; scene.touch(); values = undefined; return }
    values = slice(all, 0, k)
    const ramp = CHANNELS[k].ramp
    scene.setRamp(ramp); scene.setFields(IndiaScene.field(values, ramp))
    // rain as on the Twin: the coloured field (sea included) with rain falling, slanted by the same day's wind
    const wet = k === 1
    scene.s.drape = 1; scene.s.columns = 0; scene.s.mix = 0; scene.s.sea = wet ? 1 : 0
    scene.setRain(wet ? values : null, slice(all, 0, 2), slice(all, 0, 3))
    scene.s.rain = wet ? 1 : 0
    scene.touch()
  }
  $effect(() => { k; paint() })

  function cellAt(lon: number, lat: number) {
    const i = Math.round((lon - GRID.lon0) / GRID.step), j = Math.round((lat - GRID.lat0) / GRID.step)
    return i < 0 || j < 0 || i >= GRID.w || j >= GRID.h || !values ? NaN : values[j * GRID.w + i]
  }
  let down = { x: 0, y: 0 }
  function move(e: PointerEvent) {
    const ll = scene?.pick(e.clientX, e.clientY)
    if (!ll) { hover = null; return }
    const val = cellAt(...ll)
    hover = isFinite(val) ? { x: e.offsetX, y: e.offsetY, text: `${fmt(val, 1)} ${CHANNELS[k].unit}` } : null
  }
  async function click(e: PointerEvent) {
    if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) return
    const ll = scene?.pick(e.clientX, e.clientY)
    if (!ll || !isFinite(cellAt(...ll))) return
    pointErr = null
    try { point = await api(`observed/point?date=${date}&lat=${ll[1].toFixed(2)}&lon=${ll[0].toFixed(2)}`) } catch (er) { pointErr = er }
  }

  onMount(() => {
    scene = new IndiaScene(canvas)
    scene.fit = false
    const s = scene.s
    s.pos.set(0.05, 4.6, 2.5); s.look.set(0.05, 0, -0.05); s.cloud = 0; s.bank = 0; s.lines = 1; s.states = 1
    const ctl = new OrbitControls(scene.camera, canvas)
    ctl.target.copy(s.look); scene.camera.position.copy(s.pos)
    ctl.enableDamping = true; ctl.minDistance = 0.6; ctl.maxDistance = 7; ctl.maxPolarAngle = 1.35; ctl.screenSpacePanning = false
    ctl.addEventListener('change', () => { s.pos.copy(scene!.camera.position); s.look.copy(ctl.target); scene!.touch() })
    scene.onframe = () => { if (ctl.update()) scene!.touch() }
    api('days').then((d) => { first = d.first; last = d.last; if (!date) date = d.interesting.val[0]?.date ?? d.last; scene!.ready.then(load) }).catch((e) => (err = e))
    return () => { ctl.dispose(); scene?.destroy() }
  })
  const c = $derived(CHANNELS[k])
  const show = (v: number) => v * c.scale + c.offset
</script>

<div class="tool">
  <aside class="side">
    <div>
      <h1>Observed</h1>
      <p class="lead">What actually happened: the observed daily fields for any day from 2005 to 2021, on the same grid and in the same colours as the twin. Drag to turn the map, scroll to zoom, select a cell for its last week.</p>
    </div>
    <p class="tag">Observed data, not a forecast</p>
    <div class="stack">
      <label for="date">Day</label>
      <input id="date" type="date" bind:value={date} min={first} max={last} onchange={load} />
    </div>
    <div class="stack">
      <span class="label">Measure</span>
      <div class="grid6">{#each CHANNELS as ch, i}<button aria-pressed={k === i} onclick={() => (k = i)}>{ch.short}</button>{/each}</div>
    </div>
    {#if err}<Missing error={err} what="This day" />{/if}
    {#if obs}
      <dl class="facts">
        <dt>{longDate(obs.date)}</dt><dd></dd>
        <dt>Average over the map</dt><dd>{fmt(show(obs.mean[k]), 1)} {c.unit}</dd>
        <dt>Highest cell</dt><dd>{fmt(show(obs.max[k]), 1)} {c.unit}</dd>
        <dt>Lowest cell</dt><dd>{fmt(show(obs.min[k]), 1)} {c.unit}</dd>
      </dl>
      <a class="btn line small" href="#/twin" onclick={() => { run.date = obs.date }}>Start the twin from this day</a>
    {/if}
    {#if point}
      <div class="stack">
        <span class="label">{c.name} at {point.lat}° N, {point.lon}° E</span>
        <Chart x={point.time} xfmt={(d) => d.slice(8) + '/' + d.slice(5, 7)} unit={c.unit} height={170}
          series={[{ name: 'Observed', values: point.values[k].map((v: number) => +show(v).toFixed(1)), color: k === 1 ? '#1b62a5' : '#dd5a24', kind: k === 1 ? 'bar' : 'line' }]} />
      </div>
    {/if}
    {#if pointErr}<Missing error={pointErr} what="The cell history" />{/if}
  </aside>
  <div class="main">
    <canvas bind:this={canvas} class="globe" onpointermove={move} onpointerleave={() => (hover = null)} onpointerdown={(e) => (down = { x: e.clientX, y: e.clientY })} onpointerup={click} aria-label="3D map of India, observed {c.name}"></canvas>
    {#if hover}<div class="tip" style="left:{hover.x}px;top:{hover.y}px">{hover.text}</div>{/if}
    <div class="over badge">Observed · {obs ? longDate(obs.date) : ''}</div>
    <div class="over leg"><Legend ramp={c.ramp} title={`Observed ${c.name.toLowerCase()}`} />{#if busy}<p class="hint"><Spinner label="Loading the day…" /></p>{/if}</div>
  </div>
</div>

<style>
  .main { background: linear-gradient(180deg, #cfe6ea, #a5d3d5); }
  .globe { position: absolute; inset: 0; width: 100%; height: 100%; display: block; cursor: grab; touch-action: none; }
  .globe:active { cursor: grabbing; }
  .leg { right: 16px; bottom: 16px; }
  .badge { top: 16px; left: 16px; font-weight: 600; border-left: 4px solid var(--ink-2); }
  .tag { align-self: start; font-size: .85rem; font-weight: 620; letter-spacing: .04em; text-transform: uppercase; color: var(--ink-2); border: 1px solid var(--ink-2); padding: 3px 8px; }
  .tip { position: absolute; z-index: 4; pointer-events: none; transform: translate(14px, -50%); background: var(--ink); color: #fff; padding: 6px 10px; font-weight: 600; }
  .grid6 { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid #8fb0b6; background: #fff; gap: 1px; background-color: #8fb0b6; }
  .grid6 button { min-height: 42px; border: 0; background: #fff; cursor: pointer; font-weight: 520; }
  .grid6 button:hover { background: #e7f2f2; }
  .grid6 button[aria-pressed='true'] { background: var(--sea); color: #fff; }
</style>
