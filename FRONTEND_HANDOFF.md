# Frontend handoff — new backend pieces to show in the app

**Latest changes (after the audit):**
- Model: `models/unet.pt` is now the base-32 UNet (chosen on validation); the base-16 one is `models/unet_b16.pt`.
- `outputs/metrics.csv` has two more rain baselines (`zero_rain`, `median_climatology`) and columns
  `skill_vs_zero_rain`, `skill_vs_median_climatology`. Show rain skill against the **median climatology** (fair);
  the old "vs seasonal average" for rain overstates skill. See VALIDATION.md §1.
- Hazard alarms: `hazards.hazard_outlook(date)` now also returns `heavy_rain_alarm`, `heatwave_alarm` (0/1 maps) from
  rules chosen on validation (`outputs/extremes_rules.json`); `outputs/live_hazards.*` stores them + cell counts.
- Live lake state: `outlook.lake_fill_from_antecedent(date, layers)` (0..1 from the last 10 days of IMD rain);
  `prepare_demo` passes it to the outlook/nowcast and writes it into `live_outlook.json` / `live_nowcast.json`.
- Text parser: reads each clause separately and asks back instead of guessing ("narrow the drains by 20%" →
  "which one?"; a forest fire without hectares → "how many hectares?").
  `scenario.run` puts an edit it cannot apply (unknown lake name)
  into `rejected` with the reason instead of failing.
- A building across a drain now cuts capacity only under its footprint (`layers.drain_cuts`), not along the drain.
- `oi_gridded(..., floor=0.0)` keeps analysed rain non-negative — pass it in the assimilation panel.
- `load_state` raises if IMD has more than 2 unpublished days (refresh with `scripts/prepare_demo.py`).

Backend is in `twin/` (interfaces in `CONTRACT.md`), validated numbers in `VALIDATION.md`. Everything below is
ready to call; nothing here needs UI-side computation beyond plotting.

## National Twin (live)
- `twin.national.data.latest_date()` → last day IMD has published (real-time, provisional). Use it as the default date.
- `load_state(date, days)` / `load_period(start, end)` join the archive (1990–2025) with IMD real-time (2026).
  `state.attrs["filled"]` lists fields IMD has not published yet (e.g. `["tmax 2026-11-25"]`) that were carried
  forward from the day before — show it as a small note. (`app/app.py` already uses this.)
- `load_imerg(date)` now also reads IMERG **Late** for recent days; `.attrs["source"]` says Final or Late.
- Assimilation defaults: read `outputs/assimilation_best.json` → `sigma_b`, `sigma_o`, `L_cells` (10, 10, 1).
  Show the validated average next to the single-day result:
  "Satellite correction cuts forecast error by 15 % on average (28 recent days, scored against IMD gauges)".

## City Flood / Decision Lab
- New forcing: `{"target": "forcing", "var": "lake_fill", "op": "set", "value": 0..1}` = lakes already full before the
  storm (0 empty, 1 brim-full). Suggested slider: "Lakes before the storm: empty ↔ full". Also
  `flood.run(layers, hydro, rain_mm, duration_h, lake_fill=…)`.
- `scenario.run(...)["flood"]["exposure"]` → `{"flooded_cells", "people", "buildings"}` (cells with flood chance ≥ 50 %).
  `people` is WorldPop 2020 (None until the WorldPop layer is built), `buildings` is OSM (837,859 buildings).
  Direct call: `twin.risk.exposure(depth_or_mean_depth, layers, prob=prob)`.
- `layers.buildings` (count per 30 m cell) and `layers.population` (people per cell) for map overlays.
- Text what-if works without an API key: `scenario.parse_text` falls back to `scenario.parse_rules`;
  `scenario.parse_text.last_model` = `"claude-haiku-5-5"`, `"claude-opus-5-5"` or `"rules (offline…)"`.
  Understood phrases:
  `fill / remove <lake>` · `narrow / widen the drains by N%` · `N% extra concrete` ·
  `plant trees in <ward>` · `cool roofs` · `N mm of rain over N days / hours` · `raise / lower the temperature by N degrees` ·
  `monsoon N days / weeks late` · `lakes already full` (lake_fill 1) · `burn N hectares of stubble` (Punjab) ·
  `forest fire in <state>` (Uttarakhand) · `N% less stubble burning` · `build a factory on <lake>` (2 ha site in the lake) ·
  and refusals (earthquake, tsunami, cloud seeding…).
- A build on a named place (text) is a 2 ha site inside that ward/lake, not the whole area.

## Forecast → impact (new module `twin.outlook`)
- `city_flood_outlook(date, layers, hydro, days=3, lake_fill=0)` → per day: `valid`, `rain_mean_mm`, `rain_max_mm`,
  `prob` (flood chance map from the 10 forecast members), `mean_depth`, `flooded_ha`, `exposure`. ~30 s for 3 days.
  Live today (dry season) it correctly shows no flood risk.
- `city_flood_nowcast(date, layers, hydro, source="imerg"|"imd", lake_fill=…)` → flood map from observed rain
  (satellite or gauges). For the Sept 2022 storm the satellite version catches 8 / 20 reported spots vs 21 % by chance.

## National hazards (new module `twin.hazards`)
- `hazard_outlook(date)` → per day: `heavy_rain`, `very_heavy_rain`, `heatwave` chance maps (0..1, share of the 10
  forecast members meeting the IMD definition; heatwave normal = training-years climatology).
- `kharif_stress(end, crop="rice", sow="06-15")` → season-to-date yield-loss proxy map (0..1, FAO-33 water balance from
  observed IMD data; ignores irrigation). Check: Karnataka 2023 (declared drought) 0.28 vs 2022 0.07.

## Precomputed live outputs (`scripts/prepare_demo.py`, run before the demo)
- `outputs/live_outlook.json` + `.npz` (`prob_d1..d3` flood chance maps on the city grid): 3-day flood outlook issued
  on the latest IMD day, with rain stats, flooded ha and exposure per day.
- `outputs/live_nowcast.json` + `.npz` (`prob`, `mean_depth`): flood map from the latest IMERG Late satellite rain.
- `outputs/live_hazards.json` + `.npz` (`heavy_rain_d1..3`, `very_heavy_rain_d1..3`, `heatwave_d1..3` on the
  national grid `twin.config.NAT_LAT/NAT_LON`).
- `outputs/kharif_stress.json` + `.npz` (`yield_loss` on the national grid).

## Hindcasts
`outputs/hindcast_blr_flood_2022.json` (from `scripts/run_hindcast_flood.py`):
- `news_sept2022.spot` / `.locality`: n, hit, pod, chance, radius_m — the independent test. Headline:
  **12 of 20 reported flood spots caught (60 %) vs 39 % by chance.**
- `news_points`: list of {locality, lat, lon, level, hit, source_url} → map pins (hit/miss colour, link to source).
- `if_lakes_empty`: same storm with empty lakes (1 of 20 spots) — the "why lake levels matter" story.
- `satellite_nowcast`: same storm driven by NASA IMERG rain only (8 of 20 spots, 1.9× chance).
- `exposure`: buildings (and people once WorldPop is built) in flooded cells; `lake_fill`, `lake_fill_source`.
- `outputs/hindcast_blr_flood_2022.npz`: prob, mean_depth, rain arrays on the city grid.

`outputs/hindcast_delhi_smog_2024.csv`, `outputs/hindcast_uk_fire_2024.csv`: columns
`time, observed, fire_increment, background, model, city` (UTC); background now comes from the 30 days before the
event. Daily correlation is the fair headline (Rishikesh 0.75).

## Heat
- `twin.heat.current_coefs()` → MODIS-checked coefficients (`data/processed/heat_coefs.json`); scenarios use them.
  Report: `outputs/heat_calibration.json` (NDVI −9.3 °C per unit, water vs built −3.7 °C, imperviousness 0 with reason).
- City NDVI layer is now MODIS (2023–24 median), `layers.meta["ndvi_source"]`.

## Numbers for About / pitch
See `VALIDATION.md` (tables ready to paste).
