<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import * as maplibregl from 'maplibre-gl'
  import { onDestroy } from 'svelte'
  import { TerraDraw, TerraDrawPolygonMode, TerraDrawRectangleMode, TerraDrawLineStringMode, TerraDrawRenderMode } from 'terra-draw'
  import { TerraDrawMapLibreGLAdapter } from 'terra-draw-maplibre-gl-adapter'
  import CityMap from '../ui/CityMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import TwinRain from '../ui/TwinRain.svelte'
  import Missing from '../ui/Missing.svelte'
  import Icon from '../ui/Icon.svelte'
  import { City3D, type Kind } from '../lib/city3d'
  import { api, fmt } from '../lib/api'
  import { addCityLines, setGeo, setImage } from '../lib/maplayers'

  type Tool = 'houses' | 'factory' | 'road' | 'trees' | 'fire' | 'lake' | 'drain'
  const TOOLS: { k: Tool; name: string; how: string }[] = [
    { k: 'houses', name: 'Houses', how: 'Draw an area. Houses fill it; any lake, drain or green cover under it is lost.' },
    { k: 'factory', name: 'Factory', how: 'Draw an area. Sheds fill it and a smoke source is added.' },
    { k: 'road', name: 'Road', how: 'Click along the route, double-click to finish.' },
    { k: 'trees', name: 'Trees', how: 'Draw an area to plant.' },
    { k: 'fire', name: 'Fire', how: 'Draw the burned area. Burned ground sheds more water.' },
    { k: 'lake', name: 'Fill a lake', how: 'Point at a lake (it lights up), then click. It is filled and built on, and shows hatched brown.' },
    { k: 'drain', name: 'Narrow a drain', how: 'Set the cut below, then click a blue drain line. The narrowed stretch shows as a dashed red line.' },
  ]
  interface Item { id: number; label: string; edit: any; kind?: Kind; ring?: [number, number][]; fx?: any }

  let map: maplibregl.Map | undefined
  let city: City3D | undefined
  let draw: TerraDraw | undefined
  let tool = $state<Tool | null>(null)
  let items = $state<Item[]>([])
  let nextId = 1
  let pm = $state(5), ndvi = $state(0.3), fuel = $state<'forest' | 'rice_straw'>('forest'), cut = $state(40)
  let rain = $state(150), hours = $state(24), roof = $state(0)
  let res = $state<any>(null), err = $state<unknown>(null), busy = $state(false)
  let view = $state('flood_after')
  let warn = $state('')
  let vectors: any

  const ring = (f: any): [number, number][] => (f.geometry.type === 'Polygon' ? f.geometry.coordinates[0] : f.geometry.coordinates)
  const ha = (r: [number, number][]) => {
    let a = 0; const k = 111320 * Math.cos((r[0][1] * Math.PI) / 180)
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) a += (r[j][0] * k) * (r[i][1] * 110574) - (r[i][0] * k) * (r[j][1] * 110574)
    return Math.abs(a / 2) / 1e4
  }

  function add(it: Omit<Item, 'id'>) {
    const item = { ...it, id: nextId++ }
    items = [...items, item]
    if (item.kind && item.ring) city?.add({ id: item.id, kind: item.kind, ring: item.ring })
    paintFx()
  }
  function remove(id: number) { items = items.filter((i) => i.id !== id); city?.remove(id); paintFx() }
  function clearAll() { for (const i of items) city?.remove(i.id); items = []; paintFx(); res = null; map && setGeo(map, 'labchange', { type: 'FeatureCollection', features: [] }); for (const k of ['flood_after', 'flood_before', 'flood_change', 'surface_temp', 'greenness']) map && setImage(map, k, null) }

  function paintFx() {
    if (!map) return
    setGeo(map, 'labfx', { type: 'FeatureCollection', features: items.filter((i) => i.fx).map((i) => i.fx) })
  }

  function finished(id: string | number) {
    const f = draw!.getSnapshotFeature(id) as any
    draw!.removeFeatures([id])
    if (!f || !tool) return
    const g = f.geometry, r = ring(f)
    if (tool === 'road') {
      add({ label: `Road, ${fmt(lineKm(r), 1)} km`, edit: { type: 'build', kind: 'road', geom: g }, fx: { type: 'Feature', properties: { k: 'road' }, geometry: g } })
      return
    }
    const area = `${fmt(ha(r), 1)} ha`
    if (tool === 'houses') add({ label: `Houses on ${area}`, edit: { type: 'build', kind: 'residential', geom: g }, kind: 'residential', ring: r, fx: { type: 'Feature', properties: { k: 'built' }, geometry: g } })
    if (tool === 'factory') add({ label: `Factory on ${area}, ${pm} kg PM2.5 per hour`, edit: { type: 'build', kind: 'factory', pm25_kg_h: pm, geom: g }, kind: 'factory', ring: r, fx: { type: 'Feature', properties: { k: 'built' }, geometry: g } })
    if (tool === 'trees') add({ label: `Trees on ${area}, greenness +${ndvi}`, edit: { type: 'plant_trees', ndvi_add: ndvi, geom: g }, kind: 'trees', ring: r })
    if (tool === 'fire') add({ label: `Fire on ${area}, ${fuel === 'forest' ? 'forest' : 'rice straw'}`, edit: { type: 'burn', fuel, geom: g }, fx: { type: 'Feature', properties: { k: 'burn' }, geometry: g } })
  }
  // brown stripes on sand: a filled lake must not read as water any more
  function hatch() {
    const n = 24, c = document.createElement('canvas'); c.width = c.height = n
    const x = c.getContext('2d')!
    x.fillStyle = '#e3d3b4'; x.fillRect(0, 0, n, n)
    x.strokeStyle = '#8a5a2b'; x.lineWidth = 4
    for (const o of [-n, 0, n]) { x.beginPath(); x.moveTo(o, n); x.lineTo(o + n, 0); x.stroke() }
    return x.getImageData(0, 0, n, n)
  }
  const lineKm = (r: [number, number][]) => r.slice(1).reduce((s, p, i) => s + Math.hypot((p[0] - r[i][0]) * 111.32 * Math.cos((p[1] * Math.PI) / 180), (p[1] - r[i][1]) * 110.57), 0)

  function pick(t: Tool) {
    tool = tool === t ? null : t
    warn = ''
    if (!draw) return
    draw.setMode(tool === 'road' ? 'linestring' : tool && tool !== 'lake' && tool !== 'drain' ? 'polygon' : 'static')
    map!.getCanvas().style.cursor = tool === 'lake' || tool === 'drain' ? 'crosshair' : ''
    if (map!.getLayer('lakes')) map!.setPaintProperty('lakes', 'fill-opacity', tool === 'lake' ? 0.85 : 0.62)
    if (map!.getLayer('lakes-hover') && tool !== 'lake') map!.setFilter('lakes-hover', ['==', ['get', 'id'], -1])
  }

  function ready(m: maplibregl.Map) {
    map = m
    city = new City3D([77.6, 12.97])
    api('city/vectors').then((v) => {
      vectors = v
      addCityLines(m, v)
      m.addLayer(city!)
      m.addSource('labfx', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addImage('lake-filled', hatch(), { pixelRatio: 2 })
      const only = (...k: string[]): any => ['in', ['get', 'k'], ['literal', k]]
      m.addLayer({ id: 'labfx-fill', type: 'fill', source: 'labfx', filter: only('built', 'burn'), paint: { 'fill-color': ['match', ['get', 'k'], 'burn', '#3b2b22', '#d9c7aa'], 'fill-opacity': ['match', ['get', 'k'], 'burn', 0.55, 0.7] } }, 'city3d')
      m.addLayer({ id: 'labfx-line', type: 'line', source: 'labfx', filter: only('built', 'burn', 'road'), paint: { 'line-color': ['match', ['get', 'k'], 'road', '#3a4047', '#8d7a5c'], 'line-width': ['match', ['get', 'k'], 'road', 7, 1] } }, 'city3d')
      // a filled lake: hatched earth with a dashed edge, over the old water
      m.addLayer({ id: 'labfx-lake', type: 'fill', source: 'labfx', filter: only('lakefill'), paint: { 'fill-pattern': 'lake-filled', 'fill-opacity': 0.95 } }, 'city3d')
      m.addLayer({ id: 'labfx-lake-line', type: 'line', source: 'labfx', filter: only('lakefill'), paint: { 'line-color': '#7a4a1e', 'line-width': 2.5, 'line-dasharray': [2, 1.2] } }, 'city3d')
      // a narrowed drain: bold dashed red on a white casing, above the normal drains
      m.addLayer({ id: 'labfx-drain-casing', type: 'line', source: 'labfx', filter: only('drain'), layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#ffffff', 'line-width': 16 } }, 'city3d')
      m.addLayer({ id: 'labfx-drain', type: 'line', source: 'labfx', filter: only('drain'), layout: { 'line-join': 'round' }, paint: { 'line-color': '#c73a1d', 'line-width': 9, 'line-dasharray': [1.2, 0.8] } }, 'city3d')
      // where the water changed: an orange ring on every view, so before and after can be compared at the right place
      m.addSource('labchange', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'labchange-casing', type: 'line', source: 'labchange', paint: { 'line-color': '#ffffff', 'line-width': 5, 'line-opacity': 0.9 } })
      m.addLayer({ id: 'labchange', type: 'line', source: 'labchange', paint: { 'line-color': '#e8890c', 'line-width': 2.5, 'line-dasharray': [2, 1.2] } })
      // in lake mode the lake under the pointer lights up, so it is clear what a click fills
      m.addLayer({ id: 'lakes-hover', type: 'line', source: 'lakes', filter: ['==', ['get', 'id'], -1], paint: { 'line-color': '#f3a712', 'line-width': 3.5 } }, 'city3d')
      m.on('mousemove', (e) => {
        if (tool !== 'lake') return
        const f = m.queryRenderedFeatures(e.point, { layers: ['lakes'] })[0] as any
        m.setFilter('lakes-hover', ['==', ['get', 'id'], f ? f.properties.id : -1])
      })
      m.on('click', (e) => {
        if (tool === 'lake') {
          const f = m.queryRenderedFeatures(e.point, { layers: ['lakes'] })[0] as any
          if (!f) { warn = 'No mapped lake there. Click inside a teal lake.'; return }
          const p = f.properties, geo = vectors.lakes.features.find((x: any) => x.properties.id === p.id)?.geometry ?? f.geometry
          const r = geo.type === 'Polygon' ? geo.coordinates[0] : geo.coordinates[0][0]
          if (items.some((i) => i.edit.type === 'remove_lake' && i.edit.id === p.id)) return
          add({ label: `Fill ${p.name}, ${fmt(ha(r), 1)} ha`, edit: { type: 'remove_lake', id: p.id, replace_with: 'built' }, kind: 'residential', ring: r, fx: { type: 'Feature', properties: { k: 'lakefill' }, geometry: geo } })
          warn = ''
        }
        if (tool === 'drain') {
          const f = m.queryRenderedFeatures([[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]], { layers: ['drains'] })[0] as any
          if (!f) { warn = 'No drain there. Zoom in and click on a blue line.'; return }
          const p = f.properties
          add({ label: `${p.name || 'Drain'} #${p.id}, ${cut}% narrower`, edit: { type: 'narrow_drain', id: p.id, pct: cut }, fx: { type: 'Feature', properties: { k: 'drain' }, geometry: f.geometry } })
          warn = ''
        }
      })
    }).catch((e) => (err = e))
    draw = new TerraDraw({
      adapter: new TerraDrawMapLibreGLAdapter({ map: m }),
      modes: [new TerraDrawPolygonMode({ styles: { fillColor: '#f3a712', fillOpacity: 0.25, outlineColor: '#07303a', outlineWidth: 2, closingPointColor: '#07303a', editedPointColor: '#07303a' } as any }),
        new TerraDrawLineStringMode({ styles: { lineStringColor: '#07303a', lineStringWidth: 4 } as any }), new TerraDrawRectangleMode(), new TerraDrawRenderMode({ modeName: 'static', styles: {} })],
    })
    draw.start()
    draw.on('finish', (id) => finished(id))
  }

  async function run() {
    busy = true; err = null
    const extra = roof ? [{ type: 'cool_roof', albedo_add: roof }] : []
    try {
      res = await api('scenario/run', { edits: [...items.map((i) => i.edit), ...extra], rain_mm: rain, duration_h: hours })
      view = res.maps.flood_change ? 'flood_change' : 'flood_after'
      show()
      const c = res.change
      if (map) {
        setGeo(map, 'labchange', c.outline ? { type: 'Feature', properties: {}, geometry: c.outline } : { type: 'FeatureCollection', features: [] })
        if (c.bbox) map.fitBounds([[c.bbox[0], c.bbox[1]], [c.bbox[2], c.bbox[3]]], { padding: 90, maxZoom: 14.5, duration: 1200 })
      }
    } catch (e) { err = e } finally { busy = false }
  }
  function show() { if (!map || !res) return; for (const k of Object.keys(res.maps)) setImage(map, k, k === view ? res.maps[k] : null, 0.85) }
  $effect(() => { view; show() })

  const VIEWS: Record<string, string> = { flood_change: 'Water change', flood_after: 'Water after', flood_before: 'Water before', surface_temp: 'Surface temperature', greenness: 'Greenness' }
  const current = $derived(TOOLS.find((t) => t.k === tool))
  onDestroy(() => { try { draw?.stop() } catch {} })
</script>

<div class="tool">
  <aside class="side">
    <div>
      <h1>Decision lab</h1>
      <p class="lead">Change Bengaluru, then run the same storm on the old city and the new one.</p>
    </div>

    <div class="stack">
      <span class="label" id="tools-l">Place on the map</span>
      <div class="tools" role="group" aria-labelledby="tools-l">
        {#each TOOLS as t}
          <button aria-pressed={tool === t.k} onclick={() => pick(t.k)}><Icon name={t.k === 'houses' ? 'houses' : t.k} /><span>{t.name}</span></button>
        {/each}
      </div>
      {#if current}<p class="hint">{current.how}</p>{/if}
      {#if tool === 'factory'}<Slider label="PM2.5 from the chimney" bind:value={pm} min={0.5} max={50} step={0.5} unit="kg/h" ticks={[0.5, 25, 50]} />{/if}
      {#if tool === 'trees'}<Slider label="Greenness added (NDVI)" bind:value={ndvi} min={0.05} max={0.6} step={0.05} ticks={[0.05, 0.3, 0.6]} />{/if}
      {#if tool === 'fire'}<div class="seg"><button aria-pressed={fuel === 'forest'} onclick={() => (fuel = 'forest')}>Forest</button><button aria-pressed={fuel === 'rice_straw'} onclick={() => (fuel = 'rice_straw')}>Rice straw</button></div>{/if}
      {#if tool === 'drain'}<Slider label="Width cut" bind:value={cut} min={10} max={80} step={5} unit="%" ticks={[10, 40, 80]} />{/if}
      {#if warn}<p class="err">{warn}</p>{/if}
    </div>

    <div class="stack">
      <span class="label">Changes</span>
      {#if items.length}
        <ul class="items">
          {#each items as i (i.id)}
            <li><span>{i.label}</span><button aria-label="Remove {i.label}" onclick={() => remove(i.id)}><Icon name="close" /></button></li>
          {/each}
        </ul>
        <button class="btn line small" onclick={clearAll}>Remove all changes</button>
      {:else}
        <p class="hint">Nothing changed yet. Running now gives today's city.</p>
      {/if}
    </div>

    <div class="stack">
      <span class="label">Weather for both runs</span>
      <Slider label="Storm rain" bind:value={rain} min={10} max={400} step={10} unit="mm" ticks={[10, 200, 400]} />
      <Slider label="Storm duration" bind:value={hours} min={1} max={72} unit="h" ticks={[1, 24, 72]} />
      <TwinRain onuse={(mm) => (rain = mm)} />
      <Slider label="Cool roofs, albedo added" bind:value={roof} min={0} max={0.6} step={0.05} ticks={[0, 0.3, 0.6]} />
    </div>

    <button class="btn" onclick={run} disabled={busy}>{#if busy}<Spinner label="Running both cities…" />{:else}Run the storm{/if}</button>
    {#if busy}<p class="hint" role="status">Two sets of 10 flood runs plus surface heat and greenness. The first run takes about a minute.</p>{/if}
    {#if err}<Missing error={err} what="The scenario" />{/if}

    {#if res}
      {@const c = res.change}
      <p class="verdict" role="status">
        {#if c.deeper_ha || c.shallower_ha}
          Water is deeper on <b>{fmt(c.deeper_ha)} ha</b> and shallower on <b>{fmt(c.shallower_ha)} ha</b> than in today's city. The orange line on the map marks where.
        {:else if items.length || roof}
          The water is the same in both cities. At {rain} mm the low ground fills either way, or the change sits where no water collects. Try less rain or a bigger change.
        {:else}
          No changes, so both runs are today's city.
        {/if}
      </p>
      <table class="impact">
        <thead><tr><th>Measure</th><th>Today</th><th>Changed</th></tr></thead>
        <tbody>
          {#each res.table.filter((r: any) => r.after != null) as r}
            {@const d = /°C|\(m\)/.test(r.metric) ? 2 : 0}
            <tr><th scope="row">{r.metric}</th><td>{r.before == null ? 'not run' : fmt(r.before, d)}</td>
              <td class:up={r.delta > 0} class:down={r.delta < 0}>{fmt(r.after, d)}{#if r.delta != null && r.delta !== 0}<small>{r.delta > 0 ? '+' : ''}{fmt(r.delta, d)}</small>{/if}</td></tr>
          {/each}
        </tbody>
      </table>
      {#if res.notes.length}
        <div class="stack"><span class="label">What the engines report</span><ul class="notes">{#each res.notes as n}<li>{n}</li>{/each}</ul></div>
      {/if}
    {/if}
  </aside>
  <div class="main">
    <CityMap onready={ready} zoom={12.6} pitch={58} center={[77.66, 12.93]} />
    {#if res && Object.keys(res.maps).length}
      <div class="over views">
        <span class="label">Map shows</span>
        <div class="seg">{#each Object.keys(VIEWS).filter((k) => res.maps[k]) as k}<button aria-pressed={view === k} onclick={() => (view = k)}>{VIEWS[k]}</button>{/each}</div>
        {#if view === 'flood_change' || view === 'surface_temp'}<p class="hint">Red is more than today, blue is less.</p>{/if}
        {#if res.change.outline && view.startsWith('flood')}<p class="hint"><span class="ring"></span>Where the water changed. Switch between before and after to compare.</p>{/if}
      </div>
    {/if}
  </div>
</div>

<style>
  .tools { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1px; background: #8fb0b6; border: 1px solid #8fb0b6; }
  .tools button { display: grid; justify-items: center; gap: 4px; padding: 10px 2px 8px; min-height: 72px; border: 0; background: #fff; cursor: pointer; font-size: .9rem; line-height: 1.1; font-weight: 520; transition: background-color .15s, color .15s; }
  .tools button:last-child { grid-column: span 2; }
  .tools button:hover { background: #e7f2f2; }
  .tools button[aria-pressed='true'] { background: var(--ink); color: #fff; }
  .items { border-top: 1px solid var(--line); }
  .items li { display: flex; justify-content: space-between; align-items: center; gap: 8px; border-bottom: 1px solid var(--line); padding: 6px 0 6px 2px; line-height: 1.3; }
  .items button { flex: none; width: 40px; height: 40px; border: 0; background: none; cursor: pointer; display: grid; place-items: center; transition: background-color .15s; }
  .items button:hover { background: #fbe9e3; color: var(--vermilion); }
  .impact { border-collapse: collapse; width: 100%; font-size: 1rem; }
  .impact th, .impact td { border-bottom: 1px solid var(--line); padding: 8px 4px; text-align: right; vertical-align: top; line-height: 1.25; }
  .impact th[scope='row'], .impact thead th:first-child { text-align: left; font-weight: 500; }
  .impact thead th { font-weight: 600; color: var(--ink-2); font-size: .92rem; }
  .impact td { font-weight: 620; }
  .impact small { display: block; font-size: .85rem; }
  .impact .up small { color: var(--vermilion); }
  .impact .down small { color: var(--leaf); }
  .notes { display: grid; gap: 8px; }
  .notes li { background: #f2f7f6; padding: 8px 10px; line-height: 1.38; font-size: .97rem; }
  .verdict { background: #fff6e5; border-left: 4px solid #e8890c; padding: 10px 12px; line-height: 1.4; }
  .ring { display: inline-block; width: 22px; height: 0; border-top: 3px dashed #e8890c; vertical-align: middle; margin-right: 8px; }
  .views .hint { background: rgba(255, 255, 255, 0.92); padding: 4px 8px; }
  .views { left: 16px; top: 16px; display: grid; gap: 8px; max-width: calc(100% - 90px); }
  .views .seg button { font-size: .95rem; padding: 4px 12px; }
</style>
