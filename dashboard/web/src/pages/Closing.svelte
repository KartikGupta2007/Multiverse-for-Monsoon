<script lang="ts">
  import { onMount } from 'svelte'

  const tools = [
    { k: 'twin', name: 'Twin', text: 'Run India forward from any day, add a shock, and watch Prime and Multiverse side by side.', photo: 'sundarbans', pos: '50% 40%' },
    { k: 'impact', name: 'Impact', text: 'Heatwaves, heavy rain and crop water stress on both timelines.', photo: 'goa', pos: '50% 55%' },
    { k: 'city', name: 'City zoom', text: 'The same run drives Bengaluru flood and heat, self-correction and chance maps.', photo: 'blrflood4', pos: '50% 60%' },
    { k: 'lab', name: 'Decision lab', text: 'Place houses, factories, roads or trees on the city, fill a lake, then see what changes.', photo: 'lakeaerial', pos: '60% 50%' },
    { k: 'smoke', name: 'Smoke', text: 'Light a fire and follow the plume on the twin\'s winds or a wind you set.', photo: 'almora', pos: '50% 45%' },
    { k: 'risk', name: 'Risk', text: 'Hospitals, schools, underpasses and substations ranked by flood chance, with the first action.', photo: 'aerial', pos: '50% 70%' },
  ]
  const sources = [
    ['Weather', 'india_climate_train.nc: daily temperature, rain, wind, pressure and water vapour, 2005–2021, 1° grid'],
    ['Population', 'WorldPop, per 1° cell'],
    ['Terrain', 'SRTM, GMTED2010 and ETOPO1; Copernicus DEM for Bengaluru'],
    ['Vegetation and satellite views', 'NASA GIBS: MODIS NDVI, Blue Marble, VIIRS'],
    ['Land cover, lakes, drains', 'ESA WorldCover, OpenStreetMap, BBMP through OpenCity'],
    ['National outline', 'Survey of India, through DataMeet'],
  ]
  const limits = [
    ['Screening models.', 'The twin is a small neural network on a 1° grid, trained only on 2005–2017 data. It shows direction and spread, not station forecasts.'],
    ['Simple engines.', 'The flood engine is not a 2-D hydraulic model, the smoke engine is not WRF-Chem, and heat change comes from land cover alone.'],
    ['Rain stays as forecast.', 'A lake, a building or a drain does not change rainfall here. It changes where the water goes, how hot the surface gets and how green the ground is.'],
    ['Smoke is added PM2.5.', 'Smoke maps show PM2.5 from the fires in the run, not total air quality.'],
    ['Nothing invented.', 'No AI service writes anything on these pages. A panel without data says so instead of drawing something.'],
  ]
  const attributions = [
    'Weather: the yug-monsoon-kit dataset (india_climate_train.nc), 2005–2021',
    'Satellite imagery: NASA EOSDIS GIBS',
    'Terrain: Copernicus DEM © DLR and Airbus',
    'Land cover: ESA WorldCover 2021',
    'Map data © OpenStreetMap contributors',
    'National outline: DataMeet, CC BY 4.0',
  ]
  let on = $state('twin')
  let credits = $state<{ url: string; artist: string; license: string }[]>([])
  let tiles: HTMLElement
  let near = $state(false)
  onMount(() => {
    const io = new IntersectionObserver((e) => { if (e[0].isIntersecting) { near = true; io.disconnect(); fetch('photos/credits.json').then((r) => r.json()).then((c) => (credits = c)).catch(() => {}) } }, { rootMargin: '900px' })
    io.observe(tiles)
    return () => io.disconnect()
  })
</script>

<section class="tools" bind:this={tiles} aria-labelledby="tools-h">
  <div class="photos" aria-hidden="true">
    {#if near}{#each tools as t}<div class:on={on === t.k} style="background-image:url('/photos/{t.photo}.webp');background-position:{t.pos}"></div>{/each}{/if}
  </div>
  <div class="list">
    <h2 id="tools-h">Tools</h2>
    <ul>
      {#each tools as t}
        <li>
          <a href="#/{t.k}" class:on={on === t.k} onpointerenter={() => (on = t.k)} onfocus={() => (on = t.k)}>
            <span class="thumb" style={near ? `background-image:url('/photos/${t.photo}_s.webp');background-position:${t.pos}` : ''}></span>
            <span class="n">{t.name}</span><span class="t">{t.text}</span>
          </a>
        </li>
      {/each}
    </ul>
  </div>
</section>

<section class="base">
  <div>
    <h2>Where the numbers come from</h2>
    <dl class="src">{#each sources as [a, b]}<dt>{a}</dt><dd>{b}</dd>{/each}</dl>
  </div>
  <div class="lim">
    <h2>What it cannot tell you</h2>
    <ul class="pts">{#each limits as [a, b]}<li><b>{a}</b> {b}</li>{/each}</ul>
  </div>
</section>

<footer>
  <div class="brand">
    <b>Multiverse of Monsoon</b>
    <p>A live digital twin of India's daily weather, from the national grid down to a Bengaluru street.</p>
  </div>
  <div>
    <h3>Data and imagery</h3>
    <ul>{#each attributions as a}<li>{a}</li>{/each}</ul>
  </div>
  <div>
    <h3>Photographs</h3>
    <ul>{#each credits as c}<li><a href={c.url}>{c.artist}</a> <span>{c.license}</span></li>{/each}</ul>
  </div>
  <p class="fine">Screening models for exploring what-if questions, not an official forecast.</p>
</footer>

<style>
  .tools { position: relative; min-height: 100vh; display: grid; grid-template-columns: 1fr minmax(0, 46rem); background: var(--ink); overflow: hidden; }
  .photos { position: absolute; inset: 0 min(46rem, 60%) 0 0; }
  .photos div { position: absolute; inset: 0; background-size: cover; opacity: 0; clip-path: inset(0 0 100% 0); transition: clip-path .7s cubic-bezier(.2, .8, .2, 1), opacity 0s .7s; }
  .photos div.on { opacity: 1; clip-path: inset(0); z-index: 1; transition: clip-path .7s cubic-bezier(.2, .8, .2, 1), opacity 0s; }
  .list { grid-column: 2; position: relative; z-index: 2; background: #fff; padding: clamp(40px, 7vh, 88px) var(--gut) clamp(40px, 7vh, 80px) clamp(28px, 3.4vw, 56px); display: flex; flex-direction: column; justify-content: center; }
  .list ul { margin-top: 28px; border-top: 1px solid var(--line); }
  .list a { display: grid; grid-template-columns: 11rem 1fr; gap: 4px 24px; align-items: baseline; padding: 18px 16px; border-bottom: 1px solid var(--line); text-decoration: none; transition: background-color .2s; }
  .list a.on { background: var(--marigold); }
  .n { font-size: 1.5rem; font-weight: 640; letter-spacing: -0.015em; line-height: 1.1; }
  .t { line-height: 1.38; }
  .thumb { display: none; }
  .base { background: var(--cloud); padding: clamp(64px, 11vh, 128px) var(--gut); display: grid; grid-template-columns: 1fr 1fr; gap: clamp(40px, 6vw, 110px); }
  .src { display: grid; grid-template-columns: minmax(9rem, 13rem) 1fr; gap: 12px 24px; margin-top: 28px; line-height: 1.38; }
  .src dt { font-weight: 600; }
  .src dd { color: var(--ink-2); }
  .pts { margin-top: 28px; display: grid; gap: 14px; max-width: 62ch; }
  .pts li { position: relative; padding-left: 22px; line-height: 1.45; color: var(--ink-2); }
  .pts li::before { content: ''; position: absolute; left: 0; top: .62em; width: 8px; height: 8px; background: var(--marigold); }
  .pts b { color: var(--ink); font-weight: 620; }
  footer { background: var(--ink); color: #cfe2e4; padding: 48px var(--gut) 28px; font-size: .97rem; line-height: 1.5;
    display: grid; grid-template-columns: minmax(14rem, 1.1fr) 1.3fr 1.3fr; gap: 28px clamp(28px, 4vw, 72px); }
  footer b { color: #fff; font-size: 1.2rem; font-weight: 640; letter-spacing: -0.01em; }
  footer .brand p { margin-top: 8px; max-width: 34ch; }
  footer h3 { color: #fff; font-size: 1rem; font-weight: 620; margin-bottom: 10px; letter-spacing: .02em; }
  footer ul { display: grid; gap: 6px; }
  footer li { position: relative; padding-left: 16px; overflow-wrap: anywhere; }
  footer li::before { content: ''; position: absolute; left: 0; top: .66em; width: 6px; height: 6px; background: var(--marigold); }
  footer li span { color: #9fc0c4; }
  footer a { color: #fff; text-decoration-color: #6f9da3; }
  footer a:hover { text-decoration-color: #fff; }
  footer .fine { grid-column: 1 / -1; border-top: 1px solid #1d4f5a; padding-top: 18px; color: #9fc0c4; font-size: .9rem; }
  @media (max-width: 900px) {
    .tools { display: block; min-height: 0; }
    .photos { display: none; }
    .list { padding: 56px var(--gut); }
    .list a { grid-template-columns: 96px 1fr; padding: 14px 0; align-items: start; gap: 2px 16px; }
    .list a.on { background: none; }
    .thumb { display: block; grid-row: 1 / 3; height: 84px; background-size: cover; }
    .base { grid-template-columns: 1fr; }
    .src { grid-template-columns: 1fr; gap: 2px; }
    .src dd { margin-bottom: 12px; }
    footer { grid-template-columns: 1fr; }
  }
</style>
