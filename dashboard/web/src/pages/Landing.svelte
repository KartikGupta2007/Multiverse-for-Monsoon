<script lang="ts">
  import { onMount } from 'svelte'
  import gsap from 'gsap'
  import { ScrollTrigger } from 'gsap/ScrollTrigger'
  import { IndiaScene, type FieldTex } from '../lib/IndiaScene'
  import { RAMPS } from '../lib/ramps'
  import { GRID } from '../lib/geo'
  import { fmt, longDate } from '../lib/api'
  import Legend from '../ui/Legend.svelte'
  import Slider from '../ui/Slider.svelte'
  import Closing from './Closing.svelte'

  gsap.registerPlugin(ScrollTrigger)

  type LayerKey = 'relief' | 'rain' | 'tmax' | 'tmin' | 'cloud'
  // Days chosen by rule from the weather data (eval.windows), written by dashboard/bake/map.py into fields.json
  let LAYERS = $state<{ key: LayerKey; name: string; note: string }[]>([
    { key: 'relief', name: 'Terrain', note: 'Elevation and vegetation' },
    { key: 'rain', name: 'Heavy rain day', note: '' },
    { key: 'tmax', name: 'Hottest stretch', note: '' },
    { key: 'tmin', name: 'Winter day', note: '' },
    { key: 'cloud', name: 'Cloud', note: '' },
  ])

  let canvas: HTMLCanvasElement, story: HTMLElement, veil: HTMLElement, sky: HTMLElement
  let scene: IndiaScene | undefined
  let layer = $state<LayerKey>('relief')
  let lines = $state(true)
  let inLayers = $state(false)
  let probe = $state<{ x: number; y: number; title: string; rows: [string, string][] } | null>(null)
  let monsoon = $state({ date: '', total: 0 })
  let storm = $state(50)
  let userStorm = $state(false)
  let cityMeta = $state<{ storms: { rain: number; deep_ha: number }[] } | null>(null)
  let failed = $state(false)

  let meta: any
  const values: Record<string, Float32Array> = {}
  const tex: Record<string, FieldTex> = {}
  let frames: FieldTex[] = []
  let frameVals: Float32Array[] = []
  let rainOn: 'india' | 'city' | null = null // which rain the scene holds now

  // PNG fields: 0 = no data, else 1 + 254 * ((v - lo) / (hi - lo)) ^ gamma, north row first
  function decode(px: Uint8ClampedArray, stride: number, ox: number, oy: number, f: { lo: number; hi: number; gamma: number }) {
    const out = new Float32Array(GRID.w * GRID.h)
    for (let j = 0; j < GRID.h; j++) for (let i = 0; i < GRID.w; i++) {
      const q = px[((oy + j) * stride + ox + i) * 4]
      out[(GRID.h - 1 - j) * GRID.w + i] = q === 0 ? NaN : f.lo + (f.hi - f.lo) * Math.pow((q - 1) / 254, 1 / f.gamma)
    }
    return out
  }
  async function pixels(url: string) {
    const img = new Image(); img.src = url; await img.decode()
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height
    const x = c.getContext('2d', { willReadFrequently: true })!; x.drawImage(img, 0, 0)
    return { px: x.getImageData(0, 0, img.width, img.height).data, w: img.width }
  }
  async function loadFields() {
    meta = await fetch('/geo/fields.json').then((r) => r.json())
    monsoon = meta.monsoon[0]
    for (const f of meta.fields) { const l = LAYERS.find((x) => x.key === f.key); if (l) l.note = `${longDate(f.date)}, daily mean` }
    LAYERS[4].note = `Satellite view, ${longDate(meta.clouds)}`
    await Promise.all(meta.fields.map(async (f: any) => {
      const { px, w } = await pixels(`/geo/field_${f.key}.png`)
      values[f.key] = decode(px, w, 0, 0, f)
      tex[f.key] = IndiaScene.field(values[f.key], RAMPS[f.key])
    }))
    const { px, w } = await pixels('/geo/monsoon.png')
    frameVals = meta.monsoon.map((_: any, i: number) => decode(px, w, (i % meta.cols) * GRID.w, Math.floor(i / meta.cols) * GRID.h, meta.scale))
    frames = frameVals.map((v) => IndiaScene.field(v, RAMPS.rain))
  }

  let shownFrame = -1
  function showMonsoon(p: number) {
    if (!frames.length || !scene) return
    const t = p * (frames.length - 1), i = Math.min(frames.length - 2, Math.floor(t))
    if (i !== shownFrame || rainOn !== 'india') {
      scene.setRamp(RAMPS.rain); scene.setFields(frames[i], frames[i + 1]); shownFrame = i
      scene.setRain(frameVals[i]); rainOn = 'india' // the five-day mean falls as rain over each cell
    }
    scene.s.mix = t - i
    const m = meta.monsoon[Math.round(t)]
    if (m.date !== monsoon.date || !monsoon.total) monsoon = m
  }

  function showLayer(k: LayerKey) {
    layer = k
    if (!scene) return
    const s = scene.s, isField = k === 'rain' || k === 'tmax' || k === 'tmin'
    if (isField && tex[k]) { shownFrame = -1; scene.setRamp(RAMPS[k]); scene.setFields(tex[k]); s.mix = 0 }
    gsap.to(s, { drape: isField ? 1 : 0, cloud: k === 'cloud' ? 1 : 0.0, season: 0, duration: 0.9, ease: 'power2.out', overwrite: 'auto', onUpdate: () => scene!.touch() })
  }

  function onMove(e: PointerEvent) {
    if (!inLayers || !scene || (e.target as HTMLElement).closest('.panel, header')) { probe = null; return }
    const ll = scene.pick(e.clientX, e.clientY)
    if (!ll) { probe = null; return }
    const i = Math.round((ll[0] - GRID.lon0) / GRID.step), j = Math.round((ll[1] - GRID.lat0) / GRID.step)
    const at = (k: string) => (i < 0 || j < 0 || i >= GRID.w || j >= GRID.h || !values[k] ? NaN : values[k][j * GRID.w + i])
    if (!isFinite(at('rain'))) { probe = null; return }
    const rows: [string, string][] = [['Elevation', `${fmt(Math.round(scene.elevation(...ll) / 10) * 10)} m`]]
    if (layer === 'rain') rows.push(['Rain', `${fmt(at('rain'), 1)} mm`])
    if (layer === 'tmax' && isFinite(at('tmax'))) rows.push(['Air', `${fmt(at('tmax'), 1)} °C`])
    if (layer === 'tmin' && isFinite(at('tmin'))) rows.push(['Air', `${fmt(at('tmin'), 1)} °C`])
    probe = { x: e.clientX, y: e.clientY, title: `${ll[1].toFixed(2)}° N, ${ll[0].toFixed(2)}° E`, rows }
  }

  const stormIndex = (mm: number) => mm / 50 // baked storms are every 50 mm, 0 = dry
  const deep = $derived.by(() => {
    if (!cityMeta) return null
    const pts = [{ rain: 0, deep_ha: 0 }, ...cityMeta.storms]
    const i = Math.min(pts.length - 2, Math.floor(storm / 50))
    return pts[i].deep_ha + ((storm - pts[i].rain) / 50) * (pts[i + 1].deep_ha - pts[i].deep_ha)
  })
  $effect(() => {
    const v = stormIndex(storm)
    if (!scene) return
    scene.s.storm = v
    // the 24-hour storm falls on the Bengaluru block: denser, faster and more slanted as the slider rises
    if (scene.s.city > 0.5) { scene.setCityRain(storm); rainOn = 'city' }
    scene.touch()
  })

  onMount(() => {
    try { scene = new IndiaScene(canvas, { bank: true }) } catch { failed = true; return }
    const s = scene.s
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const touch = () => scene!.touch()
    s.pos.set(0.05, 3.15, 4.75); s.look.set(0.02, 0.0, -0.1); s.shift = 0.17
    s.cloud = 0; s.bank = 1; s.lines = 0.0
    let tl: gsap.core.Timeline | undefined
    let built = false
    const intro = { v: 1 }
    // one opening move: the cloud bank thins once so the country shows before any scroll
    let bankScroll = { v: 1 }
    const mixBank = () => { s.bank = intro.v * bankScroll.v; touch() }

    const build = () => {
      if (built) return
      built = true
      const vh = () => innerHeight / 100
      tl = gsap.timeline({
        defaults: { ease: 'none' },
        scrollTrigger: { trigger: story, start: 'top top', end: 'bottom bottom', scrub: still ? true : 0.7, onUpdate: touch },
        onUpdate: () => { mixBank(); touch() },
      })
      const cam = (p: number[], l: number[], shift: number, at: number, dur: number, ease = 'sine.inOut') => {
        tl!.to(s.pos, { x: p[0], y: p[1], z: p[2], duration: dur, ease }, at)
          .to(s.look, { x: l[0], y: l[1], z: l[2], duration: dur, ease }, at)
          .to(s, { shift, duration: dur, ease }, at)
      }
      // 0-100 clouds part, map turns up to face the reader
      cam([0.0, 5.55, 2.6], [0, 0, -0.02], 0.13, 0, 105)
      tl.to(bankScroll, { v: 0, duration: 80, ease: 'power1.in' }, 0)
        .to(s, { cloud: 0, duration: 70 }, 25).to(s, { lines: 1, duration: 40 }, 50).to(s, { states: 1, duration: 40 }, 60)
        .to(sky, { opacity: 0, duration: 80 }, 10)
      // 220-620 the wettest monsoon in the training years
      cam([-1.9, 1.75, 2.75], [-0.12, 0.05, 0.02], 0.14, 220, 100)
      tl.to(s, { drape: 0, duration: 30 }, 225).to(s, { states: 0, duration: 30 }, 225)
        .to(s, { columns: 1, rain: 1, duration: 50 }, 285)
        .to({ p: 0 }, { p: 1, duration: 290, onUpdate() { showMonsoon((this.targets()[0] as any).p) } }, 310)
        .to(s, { season: 1, duration: 200 }, 360)
      cam([1.35, 1.7, 2.95], [0.05, 0.05, 0.0], 0.14, 330, 270, 'none')
      // 600-860 the northern plains, where crop smoke gathers
      tl.to(s, { columns: 0, rain: 0, duration: 40 }, 595).to(s, { season: 0.35, duration: 80 }, 610)
      cam([-1.45, 1.15, 0.55], [-0.42, 0.02, -0.82], 0.15, 605, 90)
      cam([-0.9, 1.02, 0.62], [-0.3, 0.02, -0.8], 0.15, 700, 140, 'none')
      // 840-900 down through cloud to Bengaluru
      cam([-0.52, 0.55, 1.65], [-0.5, 0.0, 0.9], 0, 838, 46, 'power1.in')
      tl.to(bankScroll, { v: 1, duration: 34, ease: 'power1.in' }, 846).to(veil, { opacity: 1, duration: 22 }, 862)
        .to(s, { lines: 0, duration: 1 }, 884).to(s, { city: 1, duration: 1 }, 884)
        .set(s.pos, { x: 1.9, y: 3.0, z: 3.7 }, 886).set(s.look, { x: 0, y: -0.08, z: 0.05 }, 886)
        .to(s, { shift: 0.15, duration: 1 }, 886)
        .call(() => { scene!.setCityRain(storm); rainOn = 'city' }, undefined, 887).to(s, { rain: 1, duration: 4 }, 887)
        .to(veil, { opacity: 0, duration: 26 }, 888).to(bankScroll, { v: 0, duration: 46, ease: 'power1.out' }, 886)
      cam([1.05, 2.15, 2.95], [0, -0.04, 0.06], 0.15, 890, 150, 'sine.out')
      tl.to({ mm: 0 }, { mm: 250, duration: 110, onUpdate() { if (!userStorm) storm = Math.round((this.targets()[0] as any).mm / 5) * 5 } }, 922)
        .to({}, { duration: 8 }, 1032)

      ScrollTrigger.create({ trigger: story, start: () => `top+=${88 * vh()} top`, end: () => `top+=${225 * vh()} top`, onToggle: (t) => {
        inLayers = t.isActive
        if (!t.isActive) { probe = null; if (layer !== 'relief') showLayer('relief') }
      } })
      ScrollTrigger.create({ trigger: story, start: () => `top+=${230 * vh()} top`, onEnter: () => scene!.ensureColumns() })
      ScrollTrigger.create({ trigger: story, start: () => `top+=${560 * vh()} top`, onEnter: () => scene!.ensureCity().catch(() => {}) })
      ScrollTrigger.create({ trigger: story, start: 'top bottom', end: 'bottom top', onToggle: (t) => scene!.setVisible(t.isActive) })
    }

    build()
    scene.ready.then(() => {
      scene!.ensureColumns()
      gsap.to(intro, { v: 0.72, duration: still ? 0 : 2.6, ease: 'power2.inOut', onUpdate: mixBank })
    })
    // the first paint must not wait for data
    const idle = (window as any).requestIdleCallback ?? ((f: () => void) => setTimeout(f, 400))
    idle(() => {
      loadFields().catch(() => {})
      // blr.json comes from dashboard.bake.city, which needs the optional city layers: without it, skip the city chapter data
      fetch('/geo/blr.json').then((r) => (r.ok ? r.json() : null)).then((j) => (cityMeta = j?.storms ? j : null)).catch(() => {})
    })
    document.fonts?.ready.then(() => ScrollTrigger.refresh())
    ;(window as any).__scene = import.meta.env.DEV ? scene : undefined
    return () => { tl?.scrollTrigger?.kill(); tl?.kill(); ScrollTrigger.getAll().forEach((t) => t.kill()); scene?.destroy() }
  })

  const lnk = (h: string) => () => (location.hash = h)
</script>

<svelte:window onpointermove={onMove} />

<main>
  <div class="story" bind:this={story}>
    <div class="stage">
      <div class="sky"></div>
      <div class="sky photo" bind:this={sky}></div>
      <canvas bind:this={canvas} aria-label="3D relief map of India"></canvas>
      <div class="veil" bind:this={veil}></div>
      {#if failed}<p class="nogl">This browser has WebGL turned off, so the 3D map cannot draw. The tools in the menu still work.</p>{/if}
    </div>

    <section class="hero" style="height:100vh">
      <div class="copy">
        <h1>Multiverse<br />of Monsoon</h1>
        <p>Our model of India's daily weather, run live. Start from any day between 2005 and 2021, add a shock, and follow it across the country and down to a Bengaluru street.</p>
        <div class="acts">
          <a class="btn" href="#/twin">Open the twin</a>
          <a class="btn alt" href="#/observed">See what happened</a>
        </div>
      </div>
    </section>

    <section style="height:220vh">
      <div class="pin">
        <div class="panel">
          <h2>Daily weather on a 1° grid</h2>
          <p>The data our twin learned from: rain and air temperature for every day from 2005 to 2021, one value per 110 km cell. Pick a layer, then move over the map to read a cell.</p>
          <ul class="layers">
            {#each LAYERS as l}
              <li><button aria-pressed={layer === l.key} onclick={() => showLayer(l.key)}><b>{l.name}</b><span>{l.note}</span></button></li>
            {/each}
          </ul>
          <label class="check"><input type="checkbox" bind:checked={lines} onchange={() => { if (scene) gsap.to(scene.s, { states: lines ? 1 : 0, duration: 0.4, onUpdate: () => scene!.touch() }) }} /> State lines</label>
          {#if layer === 'rain' || layer === 'tmax' || layer === 'tmin'}
            <Legend ramp={RAMPS[layer]} title={LAYERS.find((l) => l.key === layer)!.name} />
          {/if}
        </div>
      </div>
    </section>

    <section style="height:300vh">
      <div class="pin">
        <div class="panel">
          <h2>The {monsoon.date ? monsoon.date.slice(0, 4) : ''} monsoon, five days at a time</h2>
          <p>The wettest monsoon in the training years, from the weather data. Column height is rainfall in that cell. Ground colour is satellite vegetation, moving from May to September.</p>
          <dl class="read">
            <div><dt>Five days from</dt><dd>{monsoon.date ? longDate(monsoon.date) : ''}</dd></div>
            <div><dt>Average rain over India since 1 May</dt><dd>{fmt(monsoon.total)} mm</dd></div>
          </dl>
          <Legend ramp={RAMPS.rain} title="Rainfall" />
        </div>
      </div>
    </section>

    <section style="height:240vh">
      <div class="pin">
        <div class="panel">
          <h2>Crop smoke over the northern plains</h2>
          <p>Every autumn, burning rice straw in Punjab and Haryana sends smoke down the plains. The smoke tool carries it on the twin's own winds, or on a wind you set, and mixes it up to the boundary layer.</p>
          <h3>Worked example: 10,000 ha of rice straw</h3>
          <dl class="read two">
            <div><dt>PM2.5 released</dt><dd>480 tonnes</dd></div>
            <div><dt>Added over Delhi, 300 m layer</dt><dd>53 µg/m³</dd></div>
            <div><dt>Added over Delhi, 1,000 m layer</dt><dd>16 µg/m³</dd></div>
          </dl>
          <p class="hint">Assumes 5% of the smoke spreads over 1,500 km² of Delhi.</p>
          <a class="btn" href="#/smoke">Move the smoke</a>
        </div>
      </div>
    </section>

    <section style="height:280vh">
      <div class="pin">
        <div class="panel">
          <h2>Bengaluru under 24 hours of rain</h2>
          <p>Dark blue is standing water from the flood engine on 30 m ground. Lakes stay teal.</p>
          <Slider label="Rain in 24 hours" bind:value={storm} min={0} max={250} step={5} unit="mm" ticks={[0, 50, 100, 150, 200, 250]} onchange={() => (userStorm = true)} />
          <dl class="read"><div><dt>Ground deeper than 0.3 m</dt><dd>{deep == null ? 'loading' : `${fmt(Math.round(deep / 10) * 10)} ha`}</dd></div></dl>
          <p class="hint">Introduction only: the flood engine was run once for 0–250 mm in 50 mm steps, and values in between are interpolated. Live runs driven by the twin are on City zoom, Flood and the Decision lab. Screening model: curve-number runoff, drain capacity and height above the nearest drain.</p>
          <a class="btn" href="#/lab">Build on this ground</a>
        </div>
      </div>
    </section>

    {#if probe && inLayers}
      <div class="probe" style="left:{probe.x}px;top:{probe.y}px">
        <b>{probe.title}</b>
        {#each probe.rows as [k, v]}<span>{k} <em>{v}</em></span>{/each}
      </div>
    {/if}
  </div>

  <Closing />
</main>

<style>
  .story { position: relative; background: var(--sky); }
  .stage { position: sticky; top: 0; height: 100vh; overflow: hidden; }
  .stage canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: pan-y; }
  .sky { position: absolute; inset: 0; background: linear-gradient(180deg, #cfe6ea 0%, #d8ebec 30%, #a5d3d5 100%); }
  .photo { background: url('/photos/above.webp') 50% 12% / cover; }
  .veil { position: absolute; inset: 0; background: #eef6f7; opacity: 0; pointer-events: none; }
  .nogl { position: absolute; right: var(--gut); bottom: 40px; max-width: 40ch; background: #fff; padding: 16px; }

  section { position: relative; pointer-events: none; }
  .hero { margin-top: -100vh; }
  .copy { position: absolute; left: var(--gut); bottom: clamp(40px, 9vh, 96px); max-width: 33rem; pointer-events: auto; }
  h1 { font-size: clamp(3.1rem, 6.6vw, 6rem); font-weight: 700; font-stretch: 92%; line-height: .9; letter-spacing: -0.035em; }
  .copy p { margin-top: 22px; font-size: clamp(1.1rem, 1.35vw, 1.3rem); line-height: 1.42; max-width: 31rem; font-weight: 480; }
  .acts { display: flex; gap: 12px; margin-top: 30px; flex-wrap: wrap; }

  .pin { position: sticky; top: 0; height: 100vh; display: flex; align-items: center; padding: calc(var(--nav) + 16px) var(--gut) 24px; }
  .panel { width: min(400px, 100%); max-height: 100%; overflow: auto; background: #fff; padding: 32px; pointer-events: auto; display: grid; gap: 18px; align-content: start; }
  .panel h2 { font-size: clamp(1.7rem, 2.3vw, 2.25rem); }
  .panel h3 { margin-top: 6px; }
  .layers button { width: 100%; display: grid; grid-template-columns: 1fr; text-align: left; border: 0; border-top: 1px solid var(--line); background: none; padding: 11px 12px; min-height: 48px; cursor: pointer; line-height: 1.22; transition: background-color .15s, color .15s; }
  .layers li:last-child button { border-bottom: 1px solid var(--line); }
  .layers b { font-weight: 600; }
  .layers span { color: var(--ink-2); font-size: .95rem; }
  .layers button:hover { background: #e7f2f2; }
  .layers button[aria-pressed='true'] { background: var(--sea); color: #fff; }
  .layers button[aria-pressed='true'] span { color: #dff1f1; }
  .check { display: flex; align-items: center; gap: 10px; min-height: 32px; cursor: pointer; }
  .check input { width: 18px; height: 18px; accent-color: var(--sea); }
  .read { display: grid; gap: 14px; }
  .read dt { color: var(--ink-2); font-size: 1rem; line-height: 1.25; }
  .read dd { font-size: 1.75rem; font-weight: 640; line-height: 1.15; letter-spacing: -0.015em; }
  .read.two dd { font-size: 1.4rem; }
  .probe { position: fixed; z-index: 20; pointer-events: none; transform: translate(18px, -50%); background: var(--ink); color: #fff; padding: 10px 14px; display: grid; gap: 2px; font-size: .97rem; line-height: 1.3; }
  .probe em { font-style: normal; font-weight: 640; }
  @media (max-width: 900px) {
    .pin { align-items: flex-end; padding: 0; }
    .panel { width: 100%; padding: 22px 20px 26px; max-height: 58vh; gap: 12px; }
    .copy { right: var(--gut); }
  }
</style>
