# Validation — how every number in the twin was produced

Rule followed everywhere: **whatever is used to fit or choose a model is never used to score it.**
Each section says what was fitted on what, what was held out, and the result on the held-out part, with the script
that reproduces it (outputs land in `outputs/`). An independent code review found no train/test leakage; its
corrections are folded in below.

---

## 1. National forecast (UNet, IMD 0.25°, 3 days ahead)

| Split | Years | Used for |
|---|---|---|
| Train | 1990–2018 | weights, normalisation statistics, day-of-year climatologies |
| Validation | 2019–2020 | early stopping, checkpoint choice, model-size choice, alarm thresholds (§3) |
| **Test** | **2021–2024** | the scores below |

- Inputs: last 7 days of IMD rain / Tmax / Tmin + day-of-year; output: next 3 days; 10-member MC-dropout ensemble.
- Model choice: two sizes trained (base 16 and base 32 channels); the rule "lowest validation loss" picked base 32
  (0.6955 vs 0.6983). Scripts: `python -m twin.national.train`, `python -m twin.national.evaluate` → `metrics.csv`.
- Baselines (all from training years only): persistence ("tomorrow = today"); day-of-year **mean** climatology; and,
  for rain, two MAE-fair references — **"no rain"** and the day-of-year **median** climatology. Rain is skewed, so the
  mean climatology is a weak MAE baseline (always forecasting 0 mm beats it); skill against the median is the
  honest rain number.

**Test-year mean absolute error (all Indian land cells, 2021–2024):**

| Variable | Day | Persistence | Mean clim. | Median clim. | No rain | **UNet** | vs persistence | vs fair climatology* |
|---|---|---|---|---|---|---|---|---|
| Rain (mm) | +1 | 3.81 | 3.97 | 3.14 | 3.28 | **2.85** | 25 % | **9 %** |
| Rain (mm) | +2 | 4.40 | 3.97 | 3.14 | 3.28 | **3.07** | 30 % | 2 % |
| Rain (mm) | +3 | 4.64 | 3.97 | 3.14 | 3.28 | **3.15** | 32 % | ≈ 0 % |
| Tmax (°C) | +1 | 0.94 | 1.70 | – | – | **0.89** | 6 % | 48 % |
| Tmax (°C) | +3 | 1.64 | 1.70 | – | – | **1.38** | 16 % | 19 % |
| Tmin (°C) | +1 | 0.71 | 1.31 | – | – | **0.61** | 14 % | 53 % |
| Tmin (°C) | +3 | 1.22 | 1.31 | – | – | **0.96** | 21 % | 27 % |

\* rain: median climatology; temperature: mean climatology.

Reading: temperatures are skilful at all three days; rain is skilful on day +1 and no better than the seasonal median
by day +3. Rain RMSE: day +1 9.8 mm (best of all methods), days +2/+3 10.5/10.7 mm vs 10.4 for mean climatology —
the model under-predicts rare heavy falls. Example: the 119 mm Bengaluru day (5 Sept 2022) was forecast at ~5 mm
the day before.

## 2. Satellite correction of the forecast (assimilation with NASA IMERG)

- Background = UNet day+1 forecast issued the day before; observation = IMERG daily rain (IMD day D = IMERG UTC day
  D−1); analysis rain floored at 0; scored against **IMD gauges**.
- Settings (σ_b, σ_o, spread) chosen on a **calibration set**: 48 days of 2023 (IMERG V07 Final, which is
  gauge-adjusted with GPCC; some Indian stations may be in it).
- Scored once on an **independent test set**: 28 Oct – 24 Nov 2026 with IMERG V07 Late (near real time, satellite
  only, no gauge adjustment). Script: `scripts/eval_assimilation.py`.

| Set | Days | Error before | Error after | Improvement | Days improved |
|---|---|---|---|---|---|
| Calibration (2023, Final) | 48 | 4.14 mm | 3.48 mm | 16 % | 92 % |
| **Test (Oct–Nov 2026, Late)** | 28 | 1.30 mm | 1.12 mm | **14 %** | 75 % |

## 3. Extremes: can the forecast see heavy rain and heatwaves coming? (day +1)

A model trained on mean error smooths extremes, so the alarm rule is chosen on validation years (2019–2020) from a
fixed list — UNet thresholds alone, combined OR / AND with persistence, and persistence itself — by best CSI, then
scored once on 2021–2024. Script: `scripts/eval_extremes.py` → `extremes_skill.csv`, `extremes_rules.json`.

| Event (IMD definition) | Rule chosen on validation | Test POD | Test FAR | **Test CSI** | Persistence CSI |
|---|---|---|---|---|---|
| Heavy rain ≥ 64.5 mm | UNet mean ≥ 20 mm | 0.30 | 0.72 | **0.172** | 0.131 |
| Heatwave (IMD plains) | UNet mean Tmax + 0.5 °C | 0.62 | 0.44 | **0.415** | 0.452 |

Heavy-rain alarms beat persistence on unseen years. For heatwaves the rule that won on validation does **not** beat
persistence on the test years (heatwaves persist for days; the plains criterion is also applied to coastal and hill
cells) — reported as it is.

## 4. Bengaluru flood engine — Sept 2022 hindcast

Storm: IMD rain for 5 Sept 2022 (24 h to 08:30 IST; 119 mm in the wettest cell), duration 5 h measured from IMERG
half-hourly (80 % of the rain fell 23:30–04:30 IST). Lakes full before the storm — **from reports, not tuned**:
"rains from August 30 to September 4 were five times the normal rainfall, leading to 162 lakes filling up in full
capacity" (BBMP chief commissioner, Indian Express, 6 Sept 2022); Bellandur and Varthur overflowing (The Hindu,
6 Sept 2022). Live outlooks estimate lake state from the previous 10 days of IMD rain (full at 150 mm, a prior).

| Data | Role |
|---|---|
| BBMP flood-prone (70) + flood-vulnerable (200) + low-lying (129) points (OpenCity) | **Calibration**: drain capacity factor × floodplain stage on a 3 × 2 grid, chosen by one rule — maximum lift (hit rate ÷ chance) within 250 m (`scripts/calibrate_flood.py` → capacity 0.5, stage 1 m) |
| 36 places reported flooded on 4–6 Sept 2022, each with a news/report URL and quote, OSM-geocoded (`data/raw/flood_events/`, `scripts/build_flood_truth.py`) | **Test**, scored after the choice (`scripts/run_hindcast_flood.py`) |

Chance level = share of the city area within the same distance of a modelled flood cell (random placement of the
same flooded area).

| Test (news-sourced, Sept 2022) | Hit | Hit rate | Chance | Lift |
|---|---|---|---|---|
| Named spots (layouts, tech parks, underpasses), 300 m | 12 / 20 | **60 %** | 39 % | 1.5× |
| Same spots, **satellite rain only** (IMERG instead of IMD, no re-tuning) | 8 / 20 | 40 % | 21 % | **1.9×** |
| Whole localities (suburbs), 1 km | 13 / 16 | 81 % | 76 % | ≈ chance (no claim) |
| Calibration list (BBMP, 250 m) — in-sample | 215 / 399 | 54 % | 34 % | 1.6× |

Caveats on the test: the same storm was used for calibration (on a different, generic list); 5 of the 20 spots lie
within 300 m of a BBMP calibration point; 7 of 20 sit in the Bellandur–Yemalur cluster, so the spots are not
independent (12/20 vs 39 % would give p ≈ 0.05 if they were). Treat the lift as indicative, not proven.

**Same storm, lakes assumed empty**: named spots 1 / 20 (5 %, below chance 17 %). Whether the east-Bengaluru lake
valley floods depends on how full the lakes are — lake level belongs in the twin as a live input.

**Forecast-driven outlook** (`twin.outlook.city_flood_outlook`): the forecast issued on 4 Sept 2022 gave ~3 mm for
5 Sept and raised no warning; the satellite nowcast above is the path that caught it.

Exposure (whole study box, 77.30–77.90 E × 12.70–13.25 N ≈ 3,960 km²): ~14,000 ha deeper than 0.3 m, holding
~742,000 residents (WorldPop 2020) and ~33,000 OSM buildings; 4,118 ha of that is inside BBMP. With empty lakes:
~479,000 residents, ~16,000 buildings.

Limits: screening model (runoff → drain capacity → cascade between ~1 km reaches → fill by height above drainage),
not a hydraulic solver; DEM is a surface model (buildings included); drain widths are class defaults; one event.

## 5. Smoke from fires (FIRMS + ERA5 + particle model) vs CPCB stations

- Background PM2.5 = 10th percentile of each city's CPCB series **in the 30 days before the event** (nothing from the
  scored period); model = background + modelled fire smoke, sampled at each station's coordinates.
- Uttarakhand BLH: Open-Meteo has none for Jan–Jun 2024, so ERA5 BLH for Apr–May 2024 comes straight from Copernicus
  CDS (`scripts/download_cds_blh.py`). (An earlier run borrowed the 2023 season: Kashipur 0.30, Dehradun 0.29.)
- Script: `scripts/run_hindcast_smoke.py` → `outputs/hindcast_*.csv`.

| Station | Daily correlation | Note |
|---|---|---|
| Rishikesh (forest fires, Apr–May 2024) | **0.75** | fire-smoke timing captured |
| Kashipur | 0.18 | |
| Dehradun | 0.32 | |
| Delhi (crop-residue burning, Oct–Nov 2024) | 0.23 | bias −194 µg/m³: local traffic/industry under a shallow boundary layer dominate, not modelled |

A "local emissions ÷ ventilation" term for Delhi was fitted on the first half and scored on the second; it did not
help (test r 0.14 vs 0.12) and was dropped.

## 6. Heat engine — checked against NASA MODIS land-surface temperature

- MODIS MOD11A1 daytime LST (good-quality pixels) and MOD13Q1 NDVI (2023–24 median), 1 km; script
  `scripts/calibrate_heat.py` → `outputs/heat_calibration.json` (all fits below are in its `robustness` block).
- Model: LST = b0 + (1−water)·(a·NDVI + b·imperviousness) + water·k; water = WorldCover water or a mapped lake (the
  engine uses the same definition).

| Fit | Cells | NDVI (°C/unit) | Imperviousness (°C) | Water vs built (°C) | R² |
|---|---|---|---|---|---|
| Whole box, Mar–May | 4,559 | −9.3 | −4.4 | −3.7 | 0.38 |
| BBMP only, Mar–May | 663 | −5.4 | −2.1 | −3.2 | 0.09 |
| Whole box, Oct–Jan | 4,555 | −4.5 | −1.5 | −2.8 | 0.20 |
| BBMP only, Oct–Jan | 659 | −3.1 | −0.1 | −3.0 | 0.17 |

Spatial check (fit west half, score east half / reverse): R² 0.05 / 0.28 — weak, so only signs that hold in every fit
are used: NDVI cooling (−9.3 from the strongest fit; literature −10) and water ~3–4 °C cooler than built (−3.7). The
imperviousness term is ≤ 0 in every daytime fit, never the +6 °C literature value, so it is set to 0: in daytime MODIS
data concrete heats a place through the vegetation it removes. Albedo has no measured layer (literature value kept).

## 7. Crop water stress (FAO-33 water balance on observed IMD data)

No yield data were used: a plausibility check on a known event (`scripts/check_crop.py`). Rice sown 15 June, to
30 Sept (season capped at crop duration). Karnataka box mean yield-loss proxy **0.28 in 2023** (deficient monsoon;
most taluks declared drought) vs **0.07 in 2022**; India mean 0.18 vs 0.12. Irrigation is ignored.

## 8. What is not validated

- Crop-yield numbers themselves (§7), heatwave thresholds for coastal/hill regions, vegetation recovery after fire.
- The LLM text parser (needs a working API key); the offline rule parser is unit-tested on 30+ sentences.
- Live outputs (2026) rely on IMD real-time data, which IMD marks provisional.
