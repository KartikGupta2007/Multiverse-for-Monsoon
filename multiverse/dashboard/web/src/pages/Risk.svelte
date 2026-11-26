<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import * as maplibregl from 'maplibre-gl'
  import CityMap from '../ui/CityMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import TwinRain from '../ui/TwinRain.svelte'
  import Missing from '../ui/Missing.svelte'
  import { api, fmt } from '../lib/api'
  import { addCityLines, setGeo } from '../lib/maplayers'

  type Row = { name: string; type: string; prob: number; depth_m: number | null; severity: 'high' | 'medium' | 'low'; action: string; lon: number; lat: number }
  const SEV = { high: ['High', '#c73a1d'], medium: ['Medium', '#e08a00'], low: ['Low', '#0f7f8a'] } as const
  const TYPES: Record<string, string> = { hospital: 'Hospital', school: 'School', underpass: 'Underpass', substation: 'Substation', industrial: 'Industrial' }

  let map: maplibregl.Map | undefined
  let rain = $state(150), hours = $state(24)
  let rows = $state<Row[]>([]), err = $state<unknown>(null), busy = $state(false), loaded = $state(false)
  let kind = $state('all')
  let picked = $state<number | null>(null)
  const shown = $derived(rows.filter((r) => kind === 'all' || r.type === kind))
  const count = (s: string) => rows.filter((r) => r.severity === s).length

  async function run() {
    busy = true; err = null
    try { rows = (await api<Row[]>(`city/assets?rain=${rain}&hours=${hours}`)).filter((r) => r.prob > 0); loaded = true; draw() } catch (e) { err = e } finally { busy = false }
  }
  function draw() {
    if (!map) return
    setGeo(map, 'assets', { type: 'FeatureCollection', features: shown.filter((r) => r.lon != null).map((r, i) => ({
      type: 'Feature', id: i, properties: { i, sev: r.severity }, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) })
    if (!map.getLayer('assets')) {
      map.addLayer({ id: 'assets', type: 'circle', source: 'assets', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 3, 15, 8],
        'circle-color': ['match', ['get', 'sev'], 'high', SEV.high[1], 'medium', SEV.medium[1], SEV.low[1]],
        'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5 } })
      map.on('click', 'assets', (e) => { picked = (e.features![0].properties as any).i; document.getElementById(`a${picked}`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) })
      map.on('mouseenter', 'assets', () => (map!.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', 'assets', () => (map!.getCanvas().style.cursor = ''))
    }
  }
  $effect(() => { kind; draw() })
  function fly(i: number) { picked = i; const r = shown[i]; if (map && r.lon != null) map.flyTo({ center: [r.lon, r.lat], zoom: 15, pitch: 55, duration: 1400 }) }
  function csv() {
    const head = 'name,type,flood_chance,depth_m,severity,action\n'
    const body = rows.map((r) => [r.name, r.type, r.prob.toFixed(2), r.depth_m?.toFixed(2) ?? '', r.severity, r.action].map((v) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n')
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([head + body], { type: 'text/csv' }))
    a.download = `blr_assets_at_risk_${rain}mm_${hours}h.csv`; a.click()
  }
  function ready(m: maplibregl.Map) { map = m; api('city/vectors').then((v) => addCityLines(m, v)).catch(() => {}); run() }
</script>

<div class="tool">
  <aside class="side">
    <div>
      <h1>Risk</h1>
      <p class="lead">Hospitals, schools, underpasses and substations that sit in flooded cells, ranked by flood chance.</p>
    </div>
    <div class="stack">
      <Slider label="Storm rain" bind:value={rain} min={10} max={400} step={10} unit="mm" ticks={[10, 100, 200, 300, 400]} onchange={run} />
      <Slider label="Storm duration" bind:value={hours} min={1} max={72} unit="h" ticks={[1, 24, 48, 72]} onchange={run} />
      <TwinRain onuse={(mm) => { rain = mm; run() }} />
    </div>
    {#if busy && !loaded}<p class="hint"><Spinner label="Running 30 storms on the city. The first run takes about a minute." /></p>{/if}
    {#if err}<Missing error={err} what="The asset ranking" />{/if}
    {#if loaded}
      <dl class="facts">
        <dt>Assets with any flood chance</dt><dd>{fmt(rows.length)}</dd>
        <dt><i class="dot" style="background:{SEV.high[1]}"></i>High, chance 70% or more</dt><dd>{fmt(count('high'))}</dd>
        <dt><i class="dot" style="background:{SEV.medium[1]}"></i>Medium, 40 to 70%</dt><dd>{fmt(count('medium'))}</dd>
      </dl>
      <div class="stack">
        <label for="kind">Asset type</label>
        <select id="kind" bind:value={kind}>
          <option value="all">All types</option>
          {#each Object.entries(TYPES) as [k, v]}<option value={k}>{v}</option>{/each}
        </select>
      </div>
      <button class="btn line small" onclick={csv} disabled={!rows.length}>Download the list as CSV</button>
    {/if}
  </aside>
  <div class="main split">
    <div class="mapbox"><CityMap onready={ready} pitch={30} /></div>
    {#if loaded}
      <ol class="list" aria-label="Assets ranked by flood chance">
        {#each shown.slice(0, 60) as r, i}
          <li id="a{i}" class:on={picked === i}>
            <button onclick={() => fly(i)}>
              <span class="rank">{i + 1}</span>
              <span class="what"><b>{r.name}</b><span>{TYPES[r.type] ?? r.type}</span></span>
              <span class="num"><b style="color:{SEV[r.severity][1]}">{Math.round(r.prob * 100)}%</b><span>{r.depth_m == null ? 'depth unknown' : `${fmt(r.depth_m, 2)} m deep`}</span></span>
              <span class="act">{r.action}</span>
            </button>
          </li>
        {:else}<li class="empty">No mapped asset of this type sits in a flooded cell for this storm.</li>{/each}
      </ol>
    {/if}
  </div>
</div>

<style>
  .split { display: grid; grid-template-columns: 1fr minmax(320px, 430px); }
  .mapbox { position: relative; min-height: 300px; }
  .list { overflow-y: auto; background: #fff; border-left: 1px solid var(--line); scrollbar-width: thin; }
  .list button { width: 100%; display: grid; grid-template-columns: 2.2rem 1fr auto; gap: 2px 10px; padding: 14px 18px; border: 0; border-bottom: 1px solid var(--line); background: none; text-align: left; cursor: pointer; line-height: 1.3; transition: background-color .15s; }
  .list button:hover { background: #eef6f6; }
  .on button { background: #fdf1d6; }
  .rank { color: var(--ink-2); font-weight: 600; }
  .what, .num { display: grid; }
  .what span, .num span { color: var(--ink-2); font-size: .92rem; }
  .num { text-align: right; }
  .num b { font-size: 1.2rem; }
  .act { grid-column: 2 / 4; font-size: .95rem; margin-top: 4px; }
  .empty { padding: 20px; }
  .dot { display: inline-block; width: 10px; height: 10px; margin-right: 8px; }
  @media (max-width: 900px) { .split { grid-template-columns: 1fr; } .list { max-height: none; } }
</style>
