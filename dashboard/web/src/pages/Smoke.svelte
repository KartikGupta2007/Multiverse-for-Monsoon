<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import * as maplibregl from 'maplibre-gl'
  import { onDestroy } from 'svelte'
  import CityMap from '../ui/CityMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import Kpis from '../ui/Kpis.svelte'
  import Missing from '../ui/Missing.svelte'
  import Chart from '../ui/Chart.svelte'
  import { api, fmt, u16 } from '../lib/api'
  import { setImage } from '../lib/maplayers'
  import { PM_BANDS, pmBand } from '../lib/ramps'
  import { body, run as twinRun } from '../lib/run.svelte'

  const CASES = {
    punjab_delhi: { name: 'Punjab to Delhi', fuel: 'rice_straw', fire: [75.84, 30.25], dir: 315, center: [76.4, 29.9], zoom: 6.5, bbox: [73.5, 28, 78, 33] },
    uttarakhand: { name: 'Uttarakhand', fuel: 'forest', fire: [79.45, 29.38], dir: 315, center: [79.2, 30.0], zoom: 7.2, bbox: [77.5, 28.7, 81.1, 31.5] },
  } as const
  type Region = keyof typeof CASES
  let region = $state<Region>('punjab_delhi')
  let fires = $state<{ lon: number; lat: number }[]>([{ lon: 75.84, lat: 30.25 }])
  let fuel = $state<'rice_straw' | 'forest'>('rice_straw'), area = $state(10000), burn = $state(6)
  let speed = $state(3), dir = $state(315), blh = $state(1000), hours = $state<24 | 48>(48)
  let source = $state<'page' | 'twin'>('page'), which = $state<'prime' | 'multi'>('multi'), sday = $state(1)
  let res = $state<any>(null), err = $state<unknown>(null), busy = $state(false)
  let frame = $state(0), playing = $state(false)
  let map: maplibregl.Map | undefined
  let markers: maplibregl.Marker[] = []
  let canvas = document.createElement('canvas')
  let timer: number | undefined
  let data: Uint16Array | undefined

  const emitted = $derived(area * ({ rice_straw: 6 * 0.8 * 10, forest: 8 * 0.4 * 13 }[fuel]) / 1000) // tonnes; twin.smoke.PRESETS
  const DIRS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
  const compass = (d: number) => DIRS[Math.round(d / 45) % 8]

  function setCase(r: Region) {
    region = r; const c = CASES[r]
    fires = [{ lon: c.fire[0], lat: c.fire[1] }]; fuel = c.fuel; dir = c.dir; res = null
    map?.flyTo({ center: c.center as [number, number], zoom: c.zoom, duration: 1200 })
    if (map?.getLayer('pm')) map.setLayoutProperty('pm', 'visibility', 'none')
    pins(); labels()
  }
  const RECEPTORS: Record<Region, [string, number, number][]> = { punjab_delhi: [['Delhi', 77.21, 28.61], ['Chandigarh', 76.78, 30.73]], uttarakhand: [['Haldwani', 79.51, 29.22], ['Dehradun', 78.03, 30.32]] }
  let recMarks: maplibregl.Marker[] = []
  function labels() {
    recMarks.forEach((m) => m.remove())
    recMarks = RECEPTORS[region].map(([n, lon, lat]) => { const el = document.createElement('div'); el.className = 'rec-pin'; el.textContent = n; return new maplibregl.Marker({ element: el, anchor: 'left' }).setLngLat([lon, lat]).addTo(map!) })
  }
  function pins() {
    markers.forEach((m) => m.remove())
    markers = fires.map((f, i) => {
      const el = document.createElement('button'); el.className = 'fire-pin'; el.setAttribute('aria-label', `Fire ${i + 1}, select to remove`)
      el.onclick = (e) => { e.stopPropagation(); if (fires.length > 1) { fires = fires.filter((_, j) => j !== i); pins() } }
      return new maplibregl.Marker({ element: el }).setLngLat([f.lon, f.lat]).addTo(map!)
    })
  }

  async function run() {
    busy = true; err = null; stop()
    try {
      res = await api('smoke/run', { region, fires: fires.map((f) => ({ ...f, area_ha: area / fires.length, hours: burn, fuel })), wind: { speed, dir_deg: dir }, blh, hours,
        ...(source === 'twin' ? { twin: body(), which, day: sday } : {}) })
      data = u16(res.frames); frame = 0; paint(); play()
    } catch (e) { err = e } finally { busy = false }
  }
  const RGB = PM_BANDS.map(([, , c]) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)))
  function paint() {
    if (!map || !res || !data) return
    const { w, h } = res, n = w * h; canvas.width = w; canvas.height = h
    const x = canvas.getContext('2d')!, img = x.createImageData(w, h)
    for (let k = 0; k < n; k++) {
      const v = data[frame * n + k] * res.scale
      if (v < 2) continue
      const b = PM_BANDS.findIndex(([hi]) => v <= hi), c = RGB[b < 0 ? 5 : b]
      img.data.set([c[0], c[1], c[2], Math.min(235, 110 + v * 1.6)], k * 4)
    }
    x.putImageData(img, 0, 0)
    const [a, b2, c2, d] = res.bbox
    // tiny frame (90 x 100): an image source updated per frame is simpler and steadier than a canvas source
    setImage(map, 'pm', { url: canvas.toDataURL(), coordinates: [[a, d], [c2, d], [c2, b2], [a, b2]], lo: 0, hi: 0, colors: [] }, 0.85)
    map.setLayoutProperty('pm', 'visibility', 'visible')
    map.triggerRepaint()
  }
  function play() {
    stop(); if (!res) return; playing = true
    if (frame >= res.hours.length - 1) frame = 0
    timer = window.setInterval(() => { if (frame >= res.hours.length - 1) { stop(); return } frame++ }, 380)
  }
  function stop() { playing = false; clearInterval(timer) }
  onDestroy(stop)

  function ready(m: maplibregl.Map) {
    map = m
    pins()
    labels()
    m.on('click', (e) => { if (fires.length >= 5) return; fires = [...fires, { lon: +e.lngLat.lng.toFixed(3), lat: +e.lngLat.lat.toFixed(3) }]; pins() })
  }
  $effect(() => { frame; if (res) paint() })
  const rec = $derived(res?.receptors ?? [])
  const first = $derived(rec[0])
</script>

<div class="tool">
  <aside class="side">
    <div>
      <h1>Smoke</h1>
      <p class="lead">Light fires, set the wind and follow the plume. The map shows PM2.5 added by these fires only.</p>
    </div>
    <div class="seg">{#each Object.entries(CASES) as [k, c]}<button aria-pressed={region === k} onclick={() => setCase(k as Region)}>{c.name}</button>{/each}</div>

    <div class="stack">
      <span class="label">Fires</span>
      <p class="hint">Click the map to add a fire, up to five. Select a fire mark to remove it. Area is shared between them.</p>
      <div class="seg"><button aria-pressed={fuel === 'rice_straw'} onclick={() => (fuel = 'rice_straw')}>Rice straw</button><button aria-pressed={fuel === 'forest'} onclick={() => (fuel = 'forest')}>Forest litter</button></div>
      <Slider label="Burned area" bind:value={area} min={500} max={50000} step={500} unit="ha" ticks={[500, 25000, 50000]} hint="Emits about {fmt(emitted)} tonnes of PM2.5." />
      <Slider label="Burning time" bind:value={burn} min={1} max={24} unit="h" ticks={[1, 12, 24]} />
    </div>

    <div class="stack">
      <span class="label">Wind</span>
      <div class="seg"><button aria-pressed={source === 'page'} onclick={() => (source = 'page')}>Set here</button><button aria-pressed={source === 'twin'} onclick={() => (source = 'twin')} disabled={!twinRun.date}>From the twin</button></div>
      {#if source === 'twin'}
        <p class="hint">The twin's own 10 m winds, day by day, with a day and night mixing height. Same run as the Twin page.</p>
        <div class="seg"><button aria-pressed={which === 'prime'} onclick={() => (which = 'prime')}>Timeline Prime</button><button aria-pressed={which === 'multi'} onclick={() => (which = 'multi')}>Multiverse</button></div>
        <Slider label="Fires start on forecast day" bind:value={sday} min={1} max={twinRun.steps} ticks={[1, twinRun.steps]} format={(d) => `+${d}`} />
      {:else}
      <div class="wind">
        <svg viewBox="-50 -50 100 100" width="96" height="96" role="img" aria-label="Wind from {compass(dir)}">
          <rect x="-48" y="-48" width="96" height="96" fill="#f2f7f6" />
          {#each DIRS as d, i}<text x={Math.sin((i * Math.PI) / 4) * 38} y={-Math.cos((i * Math.PI) / 4) * 38 + 4} text-anchor="middle">{i % 2 ? '' : d}</text>{/each}
          <g transform="rotate({dir})"><path d="M0 -30 L0 22 M-8 12 L0 24 L8 12" stroke="#07303a" stroke-width="3" fill="none" /></g>
        </svg>
        <div class="stack" style="flex:1"><Slider label="Wind from" bind:value={dir} min={0} max={355} step={5} format={(v) => `${v}°, ${compass(v)}`} ticks={[0, 90, 180, 270]} /></div>
      </div>
      <Slider label="Wind speed" bind:value={speed} min={0.5} max={10} step={0.5} unit="m/s" ticks={[0.5, 5, 10]} />
      <Slider label="Mixing height" bind:value={blh} min={200} max={2000} step={50} unit="m" ticks={[200, 1000, 2000]} hint="Winter nights 200 to 400 m, sunny afternoons 1,500 m and more." />
      {/if}
      <div class="seg"><button aria-pressed={hours === 24} onclick={() => (hours = 24)}>24 hours</button><button aria-pressed={hours === 48} onclick={() => (hours = 48)}>48 hours</button></div>
    </div>
    <button class="btn" onclick={run} disabled={busy}>{#if busy}<Spinner label="Moving the smoke…" />{:else}Run the smoke{/if}</button>
    {#if err}<Missing error={err} what="The smoke run" />{/if}

    {#if res && first}
      <Kpis items={rec.flatMap((r: any) => [
        { label: `Added at ${r.name}`, value: `${fmt(r.mean)} µg/m³`, note: `Mean over ${hours} h` },
        { label: `${r.name}, same smoke on a winter night`, value: r.night != null && r.mean > 0 ? `×${fmt(r.night / r.mean, 1)}` : 'no change', note: r.night != null ? `Mixing height ${blh} m to 300 m` : undefined, tone: 'bad' as const },
      ])} />
      <div class="stack">
        <span class="label">PM2.5 added, µg/m³</span>
        <Chart x={first.series.map((_: any, i: number) => i + 1)} xfmt={(v) => `+${v} h`} unit="µg/m³" height={190}
          series={rec.map((r: any, i: number) => ({ name: r.name, values: r.series, color: i ? '#0f7f8a' : '#c73a1d' }))} />
      </div>
      <p class="hint">Wind: {res.source}. Particles mix evenly up to the mixing height. Screening model, not WRF-Chem.</p>
    {/if}
  </aside>
  <div class="main">
    <CityMap onready={ready} center={CASES.punjab_delhi.center as any} zoom={CASES.punjab_delhi.zoom} pitch={0} />
    {#if res}
      <div class="over timeline">
        <button class="btn small alt" onclick={() => (playing ? stop() : play())}>{playing ? 'Pause' : 'Play'}</button>
        <div class="tl">
          <Slider label="Hours after the fires start" bind:value={frame} min={0} max={res.hours.length - 1} format={(i) => `+${res.hours[i]} h`} tickFormat={(i) => `+${res.hours[i]} h`} ticks={[0, res.hours.length - 1]} onchange={() => stop()} />
        </div>
        <ul class="bands">{#each PM_BANDS as [hi, name, c]}<li><i style="background:{c}"></i>{name}<span>to {hi}</span></li>{/each}</ul>
      </div>
    {/if}
  </div>
</div>

<svelte:window onkeydown={(e) => { if (e.key === ' ' && res && (e.target as HTMLElement).tagName !== 'INPUT') { e.preventDefault(); playing ? stop() : play() } }} />


<style>
  .wind { display: flex; gap: 14px; align-items: center; }
  .wind text { font: 600 11px var(--font); fill: #41626a; }
  .timeline { left: 16px; right: 16px; top: 16px; display: grid; grid-template-columns: auto 1fr; gap: 6px 18px; align-items: center; }
  .bands { grid-column: 1 / 3; display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: .92rem; }
  .bands i { display: inline-block; width: 12px; height: 12px; margin-right: 6px; vertical-align: -1px; }
  .bands span { color: var(--ink-2); margin-left: 4px; }
  :global(.rec-pin) { font: 600 .95rem var(--font); background: var(--ink); color: #fff; padding: 2px 8px; margin-left: 6px; pointer-events: none; }
  :global(.rec-pin)::before { content: ''; position: absolute; left: -7px; top: 50%; width: 8px; height: 8px; margin-top: -4px; background: var(--ink); }
  :global(.fire-pin) { width: 22px; height: 22px; border: 3px solid #fff; background: #c73a1d; cursor: pointer; box-shadow: 0 2px 6px rgba(0, 0, 0, .3); transform: rotate(45deg); }
</style>
