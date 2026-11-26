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
</script>

<main class="page">
  <header>
    <h1>Validation</h1>
    <p class="lead">How far each part of this dashboard was checked, on what data and when. The twin is scored with the benchmark’s own scoring code; the city engines were checked on real events earlier in this hackathon, in the India Climate Twin. These are reports of checks, not live output.</p>
  </header>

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
      <li><b>Live runs.</b> A run from today has no observed future to score against, so the truth check is hidden for it.</li>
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
