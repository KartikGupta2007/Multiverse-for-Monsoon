<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import * as maplibregl from 'maplibre-gl'
  import CityMap from '../ui/CityMap.svelte'
  import Slider from '../ui/Slider.svelte'
  import TwinRain from '../ui/TwinRain.svelte'
  import Kpis from '../ui/Kpis.svelte'
  import Missing from '../ui/Missing.svelte'
  import { api, fmt } from '../lib/api'
  import { addCityLines, setGeo, setImage } from '../lib/maplayers'
  import { gradient } from '../lib/ramps'

  let map: maplibregl.Map | undefined
  let rain = $state(150), hours = $state(24)
  let show = $state<'prob' | 'depth'>('prob')
  let res = $state<any>(null), err = $state<unknown>(null), busy = $state(false)
  let ctrl: AbortController | undefined

  async function run() {
    ctrl?.abort(); ctrl = new AbortController(); busy = true; err = null
    try { res = await api(`city/flood?rain=${rain}&hours=${hours}`, undefined, ctrl.signal); draw() }
    catch (e) { if ((e as Error).name !== 'AbortError') err = e }
    finally { busy = false }
  }
  function draw() {
    if (!map || !res) return
    setImage(map, 'flood', res[show])
    setGeo(map, 'hot', res.hotspots)
    if (!map.getLayer('hot')) {
      map.addLayer({ id: 'hot', type: 'line', source: 'hot', paint: { 'line-color': '#e08a00', 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.5, 13, 1.5, 16, 3], 'line-opacity': ['interpolate', ['linear'], ['zoom'], 10, 0.55, 13, 1] } })
      map.on('click', 'hot', (e) => {
        const p = e.features![0].properties as any
        new maplibregl.Popup({ closeButton: false }).setLngLat(e.lngLat)
          .setHTML(`<b>Hotspot near ${p.nearest_asset ?? 'unnamed ground'}</b><br>${fmt(p.area_ha, 1)} ha, peak chance ${Math.round(p.max_prob * 100)}%`).addTo(map!)
      })
      map.on('mouseenter', 'hot', () => (map!.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', 'hot', () => (map!.getCanvas().style.cursor = ''))
    }
  }
  function ready(m: maplibregl.Map) {
    map = m
    api('city/vectors').then((v) => addCityLines(m, v)).catch(() => {})
    run()
  }
  $effect(() => { show; draw() })
  const legend = $derived(res ? res[show] : null)
</script>

<div class="tool">
  <aside class="side">
    <div>
      <h1>City flood</h1>
      <p class="lead">Where Bengaluru holds water after a storm. Thirty engine runs vary rain by ±20% and duration by ±25%.</p>
    </div>
    <div class="stack">
      <Slider label="Storm rain" bind:value={rain} min={10} max={400} step={10} unit="mm" ticks={[10, 100, 200, 300, 400]} onchange={run} />
      <Slider label="Storm duration" bind:value={hours} min={1} max={72} unit="h" ticks={[1, 24, 48, 72]} onchange={run} />
      <TwinRain onuse={(mm) => { rain = mm; run() }} />
    </div>
    <div class="stack">
      <span class="label">Show</span>
      <div class="seg">
        <button aria-pressed={show === 'prob'} onclick={() => (show = 'prob')}>Flood chance</button>
        <button aria-pressed={show === 'depth'} onclick={() => (show = 'depth')}>Water depth</button>
      </div>
    </div>
    {#if busy && !res}<p class="hint"><Spinner label="Running 30 storms on the city. The first run takes about a minute." /></p>{/if}
    {#if err}<Missing error={err} what="The flood map" />{/if}
    {#if res}
      <Kpis items={[
        { label: 'Likely flooded', value: `${fmt(res.likely_ha)} ha`, note: 'Chance of 0.3 m or more is at least half' },
        { label: 'Hotspots', value: fmt(res.n_hotspots), note: 'Connected wet areas over 1 ha' },
        { label: 'Deepest mean water', value: `${fmt(res.max_depth, 2)} m` },
        { label: 'Deeper than 0.3 m', value: `${fmt(res.deep_ha)} ha`, note: 'Mean of the 30 runs', tone: 'bad' },
      ]} />
      <p class="hint">Marigold outlines are hotspots; select one for the nearest named place. Screening model: curve-number runoff, drain capacity and height above the nearest drain.</p>
      <a class="btn alt" href="#/risk">Rank assets for this storm</a>
    {/if}
  </aside>
  <div class="main">
    <CityMap onready={ready} pitch={40} />
    {#if legend}
      <div class="over legend" class:busy>
        <p class="label">{show === 'prob' ? 'Chance of water over 0.3 m' : 'Mean water depth, m'}</p>
        <div class="bar" style="background:{gradient(legend.colors.map((c: string, i: number) => [i / (legend.colors.length - 1), c]))}"></div>
        <div class="ends"><span>{show === 'prob' ? '5%' : '0.05'}</span><span>{show === 'prob' ? '100%' : fmt(legend.hi, 1)}</span></div>
        {#if busy}<p class="hint"><Spinner label="Running 30 storms…" /></p>{/if}
      </div>
    {/if}
  </div>
</div>

<style>
  .legend { left: 16px; top: 16px; width: 250px; }
  .bar { height: 10px; margin-top: 6px; }
  .ends { display: flex; justify-content: space-between; font-size: .9rem; margin-top: 2px; }
  .busy .bar { opacity: .5; }
</style>
