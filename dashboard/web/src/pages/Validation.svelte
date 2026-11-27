<script lang="ts">
  // Static report of checks, not model output: the numbers come from team/FINAL_VAL.md, team/FINAL_TEST.md and the
  // engine checks in the India Climate Twin's VALIDATION.md. Each says what it was scored on and when.
  const twin: [string, string, string][] = [
    ['Estimated benchmark points (forecast and dynamics, of 70)', '68.9', '65.1'],
    ['Qualification gate: valid output, beat “repeat yesterday” at day 4, local shocks', 'Pass', 'Pass'],
    ['Skill against the better of persistence and climatology, event windows', '0.140', '0.186'],
    ['Same, 20 random windows', '0.142', '0.127'],
    ['Heavy-rain (over 10 mm/day) CSI skill, event / random windows', '0.119 / 0.112', '0.077 / 0.094'],
    ['Day-4 skill against “repeat yesterday”, event / random windows', '0.255 / 0.277', '0.390 / 0.269'],
    ['Points by part: error, heavy rain, sharpness, shocks', '30 · 15 · 10 · 13.9', '30 · 11.6 · 10 · 13.5'],
    ['Median time for a 10-day run (benchmark limit 5 s)', '0.099 s', '0.145 s'],
  ]
  const weak = [
    ['Extreme rain is under-forecast.', 'Above 50 mm/day the model rarely fires (validation POD 0.03).'],
    ['Skill fades by day 8.', 'At day 8 the forecast is close to climatology on every channel.'],
    ['A weaker Arabian Sea wind spreads too little.', 'Its effect stays near the box in 3 of 5 validation windows.'],
    ['Small-scale rain is smoothed.', 'Fine detail in day-8 rain maps is about half the observed amount.'],
  ]
  const engines = [
    {
      name: 'Flood', where: 'Bengaluru, the storm of 5 September 2022',
      result: '12 of 20 named flooded places hit within 300 m (60 %), where random placement of the same flooded area gives 39 %: 1.5 times chance. With satellite rain only, 8 of 20 (40 %) against 21 %: 1.9 times chance.',
      how: 'Drain capacity and floodplain stage were chosen on BBMP flood-prone points (OpenCity); the 20 places come from news reports with a quote and link, scored after that choice. Lakes were full before the storm, as the city reported.',
      caveat: 'One storm, and the places cluster in the east of the city, so the lift is indicative, not proven. With lakes assumed empty, only 1 of 20 is hit: lake level matters.',
    },
    {
      name: 'Smoke', where: 'Uttarakhand forest fires, April and May 2024; Delhi crop burning, October and November 2024',
      result: 'Daily correlation with CPCB PM2.5 stations: Rishikesh 0.75, Dehradun 0.32, Kashipur 0.18, Delhi 0.23.',
      how: 'Fires from NASA FIRMS, winds and mixing height from ERA5; the background is the 10th percentile of each station in the 30 days before the event, so nothing from the scored period is used.',
      caveat: 'Delhi is dominated by local traffic and industry under a shallow boundary layer, which the engine does not model.',
    },
    {
      name: 'Heat', where: 'Bengaluru, NASA MODIS land-surface temperature, March to May 2023 and 2024',
      result: 'Vegetation cools: −9.3 °C per unit of NDVI (the literature value is about −10); water is 3–4 °C cooler than built ground.',
      how: 'A fit of land-surface temperature on vegetation, sealed ground and water, then a spatial hold-out (fit one half of the city, score the other): R² 0.05 and 0.28, which is weak.',
      caveat: 'The heat engine uses these fitted coefficients (decision D24 allows data outside the kit window in the city engines, labelled). The sealed-ground term is set to 0 because no daytime fit supported it, and albedo keeps a literature value (there is no measured albedo layer).',
    },
  ]
  // What holds up: every number is from team/FINAL_TEST.md, team/FINAL_VAL.md, eval/stress.py or tools/sandbox_test.sh
  const headline: [string, string, string][] = [
    ['65.1 / 70', 'Estimated forecast and dynamics points on the never-seen test years', 'Scored once after the freeze with the benchmark’s own scoring code; 68.9 on validation. Qualification gate: pass.'],
    ['Beats both', '“Repeat yesterday” and climatology, on unseen years', 'Skill 0.186 (event) and 0.127 (random windows) against the better of the two; at day 4, 0.39 and 0.27 against repeat-yesterday.'],
    ['83–95 %', 'Of a shock’s day-1 effect stays at the shock', 'Then it spreads outward day by day; a zero shock gives a bit-identical forecast in every window tested (47 of 47).'],
    ['0.5 s', 'For a 10-day forecast in the offline sandbox', 'Limit 5 s; no network, 4 CPUs, 6 GB: ready in 1.5 s, about 210 MB of memory. 0.1–0.15 s on a laptop.'],
    ['No overfit', 'Seen and unseen years score alike', 'Skill on random windows: 0.169 training, 0.142 validation, 0.127 test; the later years are no worse than the early ones (0.171 vs 0.177).'],
    ['122 / 122', 'Valid forecasts in our stress test', 'Five windows per event type plus 100 random; day 4 beats repeat-yesterday in 99 % of them; 100-day runs stay physical.'],
    ['15 / 15', 'On the benchmark’s own repo scan', 'Runs offline, calls no weather service, no hardcoded dates, no data archives, real training code, weights in the repo.'],
  ]
  const data: [string, string][] = [
    ['The twin (what the benchmark scores)', 'Only the kit file, india_climate_train.nc. Training 2005–2017, every choice on 2018–2019, test 2020–2021 scored once. Nothing from 2022 onward and no outside weather data; normalisation, thresholds and climatology come from the training years only.'],
    ['Impact pages', 'Thresholds from the training years only (heat percentiles, soil water), shipped in impact/params.npz.'],
    ['Bengaluru maps (static, not weather)', 'Elevation (Copernicus GLO-30), land cover (ESA WorldCover 2021), population (WorldPop 2020), drains and lakes (OpenStreetMap, BBMP), the BBMP ward map.'],
    ['Checks of the city engines (below)', 'Real events from 2022–2024 and MODIS surface temperature for 2023–24, used only to test and tune the flood, smoke and heat engines. None of it ever reaches the twin.'],
  ]
</script>

<main class="page">
  <header>
    <h1>Validation</h1>
    <p class="lead">How far each part of this dashboard was checked, on what data and when. The twin is scored with the benchmark’s own scoring code; the city engines were checked on real events earlier in this hackathon, in the India Climate Twin. These are reports of checks, not live output.</p>
  </header>

  <section class="head">
    <div class="txt">
      <h2>What holds up</h2>
      <p>The checked facts, in one place. Each one comes from a run anyone can repeat with the commands in the README.</p>
    </div>
    <div class="tiles">
      {#each headline as [big, what, how]}
        <article><p class="big">{big}</p><p class="what">{what}</p><p class="how">{how}</p></article>
      {/each}
    </div>
  </section>

  <section>
    <div class="txt">
      <h2>Data used, strictly</h2>
      <p>What each part of this dashboard learned from or reads. The forecast model never sees anything outside the kit.</p>
    </div>
    <dl class="data">{#each data as [k, v]}<dt>{k}</dt><dd>{v}</dd>{/each}</dl>
  </section>

  <section>
    <div class="txt">
      <h2>The twin’s forecast</h2>
      <p>Choices were made on the validation years only. The test years were scored once, after the model was frozen; nothing changed after that run.</p>
      <p class="hint">Five rule-picked event windows (onset, heavy rain, heatwave, cyclone, winter disturbance) and 20 random windows per period; each window is 3 observed days and a 10-day forecast. Points are our estimate with the benchmark kit’s scoring code.</p>
    </div>
    <div>
      <table>
        <thead><tr><th></th><th>Validation<br /><span>2018–2019</span></th><th>Test, run once<br /><span>2020–2021</span></th></tr></thead>
        <tbody>{#each twin as [k, v, t]}<tr><td>{k}</td><td>{v}</td><td>{t}</td></tr>{/each}</tbody>
      </table>
      <h3>Known weak spots</h3>
      <ul class="pts">{#each weak as [a, b]}<li><b>{a}</b> {b}</li>{/each}</ul>
    </div>
  </section>

  <section>
    <div class="txt">
      <h2>The city engines</h2>
      <p>Earlier checks of the flood, smoke and heat engines that City zoom, Flood, Lab, Smoke and Risk run on. The events fall outside the kit’s 2005–2021 window; they are cited only as checks of the engines, never used to train or tune the twin.</p>
    </div>
    <div class="cards">
      {#each engines as e}
        <article>
          <h3>{e.name}</h3>
          <p class="where">{e.where}</p>
          <p class="res">{e.result}</p>
          <dl>
            <dt>How it was scored</dt><dd>{e.how}</dd>
            <dt>Limits</dt><dd>{e.caveat}</dd>
          </dl>
        </article>
      {/each}
    </div>
  </section>

  <section>
    <div class="txt">
      <h2>Not validated</h2>
    </div>
    <ul class="pts">
      <li><b>Impact rules.</b> Heat stress, heavy rain and crop water stress are screening rules with thresholds from the training years, not fitted to losses or yields.</li>
      <li><b>Storm factor.</b> The knob that turns 1° cell rain into a city storm is a rough downscaling choice, not a fitted model.</li>
    </ul>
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
  table { width: 100%; border-collapse: collapse; }
  th { text-align: right; font-weight: 620; padding: 0 0 10px 16px; vertical-align: bottom; line-height: 1.2; }
  th span { color: var(--ink-2); font-weight: 480; font-size: .95rem; }
  td { border-top: 1px solid var(--line); padding: 10px 0; line-height: 1.35; }
  td + td { text-align: right; padding-left: 16px; font-weight: 620; white-space: nowrap; font-variant-numeric: tabular-nums; }
  h3 { margin: 28px 0 12px; }
  .pts { display: grid; gap: 12px; max-width: 70ch; }
  .pts li { position: relative; padding-left: 22px; line-height: 1.45; color: var(--ink-2); }
  .pts li::before { content: ''; position: absolute; left: 0; top: .62em; width: 8px; height: 8px; background: var(--marigold); }
  .pts b { color: var(--ink); font-weight: 620; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); border-top: 1px solid var(--line); border-left: 1px solid var(--line); }
  .tiles article { background: #fff; padding: 18px 20px; display: grid; gap: 6px; align-content: start; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); }
  .big { font-size: 1.9rem; font-weight: 700; color: var(--ink); line-height: 1.1; font-variant-numeric: tabular-nums; }
  .what { font-weight: 600; color: var(--ink); line-height: 1.35; }
  .how { color: var(--ink-2); font-size: .95rem; line-height: 1.42; }
  .data { display: grid; grid-template-columns: 16rem 1fr; gap: 12px 24px; line-height: 1.45; max-width: 100ch; }
  .data dt { font-weight: 620; color: var(--ink); }
  .data dd { color: var(--ink-2); }
  .cards { display: grid; gap: 1px; background: var(--line); border: 1px solid var(--line); }
  article { background: #fff; padding: 20px 22px; display: grid; gap: 8px; }
  article h3 { margin: 0; font-size: 1.5rem; }
  .where { color: var(--ink-2); font-size: .97rem; }
  .res { font-size: 1.12rem; line-height: 1.4; font-weight: 520; }
  dl { display: grid; grid-template-columns: 11rem 1fr; gap: 6px 18px; margin-top: 4px; line-height: 1.42; }
  dt { color: var(--ink-2); font-size: .95rem; }
  dd { color: var(--ink-2); }
  @media (max-width: 900px) { section, dl { grid-template-columns: 1fr; } td + td { white-space: normal; } }
</style>
