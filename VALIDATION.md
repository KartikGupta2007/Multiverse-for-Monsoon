# Validation — how every number in the twin was produced

Rule followed everywhere: **whatever is used to fit or choose a model is never used to score it.**
Each section says what was fitted on what, what was held out, and the result on the held-out part.
All numbers are reproducible with the scripts named; outputs land in `outputs/`.

---

## 1. National forecast (UNet, IMD 0.25°, 3 days ahead)

| Split | Years | Used for |
|---|---|---|
| Train | 1990–2018 | weights, normalisation statistics, day-of-year climatology |
| Validation | 2019–2020 | early stopping / checkpoint choice, model-size choice |
| **Test** | **2021–2024** | final scores below, computed once per chosen model |

- Inputs: last 7 days of IMD rain / Tmax / Tmin + day-of-year. Output: next 3 days. 10-member MC-dropout ensemble.
- Baselines: persistence ("tomorrow = today") and climatology (day-of-year mean **of the training years only**).
- Script: `python -m twin.national.train` → `python -m twin.national.evaluate` → `outputs/metrics.csv`.

**Test-year mean absolute error (all Indian land cells, 2021–2024):**

| Variable | Day | Persistence | Climatology | **UNet** | Better than persistence | Better than climatology |
|---|---|---|---|---|---|---|
| Rain (mm) | +1 | 3.81 | 3.97 | **2.91** | 24 % | 27 % |
| Rain (mm) | +2 | 4.40 | 3.97 | **3.08** | 30 % | 22 % |
| Rain (mm) | +3 | 4.64 | 3.97 | **3.16** | 32 % | 20 % |
| Tmax (°C) | +1 | 0.94 | 1.70 | **0.91** | 3 % | 47 % |
| Tmax (°C) | +3 | 1.64 | 1.70 | **1.39** | 16 % | 19 % |
| Tmin (°C) | +1 | 0.71 | 1.31 | **0.64** | 10 % | 51 % |
| Tmin (°C) | +3 | 1.22 | 1.31 | **0.95** | 22 % | 27 % |

Known weakness: for rain on days +2/+3 the RMSE is slightly above climatology (10.6 vs 10.4 mm) — the model lowers
typical error but under-predicts rare heavy falls. Example: the 119 mm Bengaluru day (5 Sept 2022) was forecast at
~5 mm the day before. Localised convective bursts are the hardest case for any daily-grid forecast.

## 2. Satellite correction of the forecast (assimilation with NASA IMERG)

- Background = UNet day+1 forecast issued the day before; observation = IMERG daily rain (IMD day D = IMERG UTC day D−1);
  scored against **IMD gauges**, which IMERG never sees.
- Settings (σ_b, σ_o, spread) chosen on a **calibration set**: 48 days of 2023 (IMERG V07 Final).
- Scored once on an **independent test set**: the latest 28 days, 28 Oct – 24 Nov 2026 (IMERG V07 Late, near real time).
- Script: `scripts/eval_assimilation.py` → `outputs/assimilation_best.json`, `outputs/assimilation_skill.csv`.

| Set | Days | Error before | Error after | Improvement | Days improved |
|---|---|---|---|---|---|
| Calibration (2023, Final) | 48 | 4.23 mm | 3.51 mm | 17 % | 98 % |
| **Test (Oct–Nov 2026, Late)** | 28 | 1.32 mm | 1.13 mm | **15 %** | 79 % |

## 3. Bengaluru flood engine — Sept 2022 hindcast

Storm: IMD rain for 5 Sept 2022 (24 h to 08:30 IST; 119 mm in the wettest cell), duration 5 h measured from IMERG
half-hourly (80 % of the rain fell between 23:30 and 04:30 IST). Lakes full before the storm — **set from reports,
not tuned**: "rains from August 30 to September 4 were five times the normal rainfall, leading to 162 lakes filling up
in full capacity" (BBMP chief commissioner, Indian Express, 6 Sept 2022); Bellandur and Varthur overflowing
(The Hindu, 6 Sept 2022). Script: `scripts/run_hindcast_flood.py` → `outputs/hindcast_blr_flood_2022.json`.

| Data | Role |
|---|---|
| BBMP flood-prone (70) + flood-vulnerable (200) + low-lying (129) points (OpenCity) | **Calibration**: drain capacity factor and floodplain stage chosen by one rule — maximum lift (hit rate ÷ chance) |
| 36 places reported flooded on 4–6 Sept 2022, each with a news/report URL and quote, OSM-geocoded (`data/raw/flood_events/`) | **Independent test**, scored once after the choice |

Chance level = share of the city's area that lies within the same distance of a modelled flood cell (what random
guessing with the same flooded area would score).

| Test (news-sourced, Sept 2022) | Hit | Hit rate | Chance | Lift |
|---|---|---|---|---|
| Named spots (layouts, tech parks, underpasses), 300 m | 12 / 20 | **60 %** | 39 % | **1.5×** |
| Whole localities (suburbs), 1 km | 13 / 16 | 81 % | 76 % | ≈ chance (no claim) |
| Calibration list (BBMP, 250 m) — in-sample | 215 / 399 | 54 % | 34 % | 1.6× |

**Satellite-only nowcast** (NASA IMERG rain for the same day instead of IMD gauges; same lakes, same parameters,
no re-tuning): named spots **8 / 20 (40 %) vs 21 % by chance = 1.9×**; localities 13 / 16 (81 %) vs 51 % = 1.6×.
Satellite rain alone points to the right streets, and flags less of the city than the gauge run. (2022 uses IMERG
Final; live use would rely on IMERG Late, available ~14 h after the day.)

**Forecast-driven outlook** (`twin.outlook.city_flood_outlook`, UNet members → flood engine): the forecast issued on
4 Sept 2022 gave ~3 mm for 5 Sept, so it raised no warning — the forecast, not the flood engine, is the weak link
for sudden convective bursts; the satellite nowcast above is the path that worked.

**Same storm, lakes assumed empty**: named spots 1 / 20 (5 %, below chance 17 %). The state of the lakes decides
whether the east-Bengaluru lake valley floods — the twin needs lake levels as a live input.

Exposure in that run: 4,118 ha flooded > 0.3 m inside BBMP; ~33,000 OSM buildings in flooded cells
(~16,000 if the lakes had been empty).

Limits: screening model (runoff → drain capacity → cascade between ~1 km reaches → fill by height above drainage),
not a hydraulic solver; DEM is a surface model (buildings included); drain widths are class defaults; one event.

## 4. Smoke from fires (FIRMS + ERA5 + particle model) vs CPCB stations

- Background PM2.5 = 10th percentile of each city's CPCB series **in the 30 days before the event** (no observation
  from the scored period enters the model). Model = background + modelled fire smoke.
- Uttarakhand BLH: Open-Meteo has none for Jan–Jun 2024, so the same season of 2023 (real ERA5) is used.
- Script: `scripts/run_hindcast_smoke.py` → `outputs/hindcast_*.csv`.

| Station | Daily correlation | Note |
|---|---|---|
| Rishikesh (forest fires, Apr–May 2024) | **0.75** | fire smoke timing captured |
| Kashipur | 0.30 | |
| Dehradun | 0.29 | |
| Delhi (parali, Oct–Nov 2024) | 0.23 | bias −194 µg/m³: local traffic/industry under low BLH dominate, not modelled |

An attempted "local emissions ÷ ventilation" term for Delhi was fitted on the first half and scored on the second
half; it did not help (test r 0.14 vs 0.12) and was dropped.

## 5. Heat engine — checked against NASA MODIS land-surface temperature

- MODIS MOD11A1 daytime LST (good-quality pixels), Mar–May 2023–2024, 1 km; MODIS MOD13Q1 NDVI 2023–24 median.
- Fit: LST = b0 + (1−water)·(a·NDVI + b·imperviousness) + water·k, 4,559 cells; R² 0.38;
  spatial check (fit west half → score east half / reverse): R² 0.05 / 0.28 — weak, so only robust signs are used.
- Used: **NDVI −9.3 °C per unit** (literature −10), **water vs built −3.7 °C**. The imperviousness term came out
  between −4.4 and −0.1 °C in every daytime fit (whole box, BBMP only, hot and cool season), never the +6 °C
  literature value, so it is set to 0: in daytime MODIS data concrete heats a place through the vegetation it removes.
  Albedo has no measured layer and keeps its literature value. Script: `scripts/calibrate_heat.py`.

## 6. Crop water stress (FAO-33 water balance on observed IMD data)

No yield data were used, so this is a plausibility check only: rice sown 15 June, scored to 30 Sept.
Karnataka box mean yield-loss proxy **0.28 in 2023** (deficient monsoon; most taluks declared drought) vs **0.07 in
2022**. India mean 0.19 vs 0.12. Ignores irrigation (irrigated Punjab/Haryana rice shows stress it does not feel).

## 7. What is not validated

- Crop-yield numbers themselves (see 6) — no yield ground truth used.
- Text what-if parsing — rule-based fallback is unit-tested; the LLM path needs a working API key.
- Live forecasts (2026) rely on IMD real-time data, which IMD marks provisional.
