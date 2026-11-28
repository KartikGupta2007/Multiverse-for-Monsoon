<script lang="ts">
  import Spinner from '../ui/Spinner.svelte'
  import { onMount } from 'svelte'
  import type { Map as MLMap } from 'maplibre-gl'
  import Chart from '../ui/Chart.svelte'
  import Missing from '../ui/Missing.svelte'
  import Slider from '../ui/Slider.svelte'
  import CityMap from '../ui/CityMap.svelte'
  import LakeGauge from '../ui/LakeGauge.svelte'
  import { api, fmt, longDate } from '../lib/api'
  import { setImage, addCityLines } from '../lib/maplayers'

  // A replay chosen by rule, never by date: the 7 wettest days in Bengaluru's 1° cell in the weather data (2005–2021).
  let res = $state<any>(null), err = $state<unknown>(null), busy = $state(false), factor = $state(1)
  let map: MLMap | undefined
  async function load() {
    busy = true; err = null
    try { res = await api(`past?factor=${factor}`); if (map) setImage(map, 'eng', res.depth, 0.9) } catch (e) { err = e }
    busy = false
  }
  function ready(m: MLMap) {
    map = m
    api('city/vectors').then((v) => addCityLines(m, v)).catch(() => {})
    if (res) setImage(m, 'eng', res.depth, 0.9)
  }
  onMount(load)
  const short = (d: string) => new Date(d + 'T00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
</script>

<main class="past">
  <header class="head" style="background-image:url('photos/blrflood4.webp')">
    <div class="in">
      <h1>Past</h1>
      <p>A real week from the weather data, run again through the Bengaluru flood engine. The week is picked by rule: the wettest seven days in Bengaluru's one-degree cell from 2005 to 2021.</p>
    </div>
  </header>

  <section class="ev">
    <div class="txt">
      {#if res}
        <h2>The wettest week, {longDate(res.time[0])} to {longDate(res.time.at(-1))}</h2>
        <p class="big"><b>{fmt(res.week_mm)} mm</b> in seven days over the cell; the wettest day was {longDate(res.peak)}.</p>
        <p>A one-degree cell averages rain over about 100 km, so a city storm on the same day is heavier. The storm factor turns the cell's rain into a city storm; it is a rough knob, not a fitted model.</p>
        <Slider label="Storm factor" bind:value={factor} min={1} max={8} step={0.5} format={(v) => `× ${v}`} onchange={load} />
        <dl class="facts">
          <dt>Storm rain on the wettest day</dt><dd>{fmt(res.rain_mm)} mm</dd>
          <dt>Flooded deeper than 0.3 m</dt><dd>{fmt(res.deep_ha)} ha</dd>
          <dt>Flood hotspots</dt><dd>{fmt(res.n_hotspots)}</dd>
          <dt>Deepest water</dt><dd>{fmt(res.max_depth, 2)} m</dd>
        </dl>
        <LakeGauge label="Lakes already full from the days before" value={res.lake_fill} />
        <p class="hint">Full lakes cannot take more storm water, so it runs on to the streets.</p>
      {:else if !err}<p class="hint"><Spinner label="Finding the week and running the flood engine…" /></p>{/if}
      {#if busy && res}<p class="hint"><Spinner label="Running the flood engine…" /></p>{/if}
      {#if err}<Missing error={err} what="The replay" />{/if}
    </div>
    <div class="fig">
      {#if res}
        <Chart x={res.time} xfmt={short} unit="mm" height={220} series={[{ name: 'Rain in the cell, observed (weather data)', values: res.rain, color: '#1b62a5', kind: 'bar' }]} />
      {/if}
      <div class="box"><CityMap onready={ready} pitch={30} zoom={10.4} /></div>
      <p class="hint">Water depth on the wettest day. Screening model on 30 m terrain, drains and lakes.</p>
    </div>
  </section>
</main>

<style>
  .past { background: var(--paper); min-height: 100dvh; }
  .head { min-height: 360px; background: center/cover no-repeat var(--ink); display: flex; align-items: flex-end; padding: calc(var(--nav) + 40px) var(--gut) 40px; }
  .in { background: #fff; padding: 24px 28px; max-width: 640px; display: grid; gap: 10px; }
  h1 { font-size: 2.4rem; }
  .ev { display: grid; grid-template-columns: minmax(280px, 1fr) 1.6fr; gap: 32px 56px; padding: 48px var(--gut) 80px; }
  .txt { display: grid; gap: 14px; align-content: start; }
  .txt p { color: var(--ink-2); }
  .big { font-size: 1.15rem; color: var(--ink) !important; }
  .big b { font-size: 2.2rem; font-weight: 640; letter-spacing: -0.02em; margin-right: 6px; }
  .fig { display: grid; gap: 14px; align-content: start; }
  .box { position: relative; height: 460px; border: 1px solid var(--line); }
  @media (max-width: 900px) { .ev { grid-template-columns: 1fr; } .box { height: 50dvh; } }
</style>
