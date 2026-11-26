# India Climate Twin

A digital twin of India's weather that runs on India's own data, forecasts the next three days, corrects itself with
satellite rain, and turns weather into consequences — flooded streets, buildings at risk, smoke plumes, heat, crop
stress — so a decision can be tested before anyone builds, burns or drains. Built for ISRO's Bharatiya Antariksh
Hackathon 2026, problem statement 5.

**Validated results** (details and method in [VALIDATION.md](VALIDATION.md); nothing below was tuned on its test set):

| What | Result |
|---|---|
| 3-day AI forecast, India 0.25°, test years 2021–2024 | Tmax/Tmin 6–21 % better than persistence and 19–53 % better than climatology (days 1–3); next-day rain 25 % better than persistence, 9 % better than median climatology |
| Heavy-rain alarm (IMD ≥ 64.5 mm), rule chosen on 2019–20 | CSI 0.17 vs persistence 0.13 on 2021–2024 |
| Satellite correction (NASA IMERG), latest 28 days of 2026 | forecast error −14 %, better on 75 % of days |
| Bengaluru flood replay, 5 Sept 2022, vs 36 news-reported flooded places | 12 / 20 named spots caught (60 % vs 39 % by chance); satellite rain alone 1.9× chance; ~742,000 residents in modelled flood cells |
| Forest-fire smoke vs CPCB, Rishikesh Apr–May 2024 | daily correlation 0.75 |
| Heat engine vs NASA MODIS land-surface temperature | vegetation cooling −9.3 °C per unit NDVI (literature −10) |
| Crop water stress | Karnataka 2023 drought 0.28 vs 2022 0.07 |

**Engines** (`twin/`): national forecast (UNet + MC-dropout ensemble) and satellite assimilation · city flood
(SCS-CN runoff → BBMP drains → lake cascade → height above drainage) · smoke (FIRMS fires, ERA5 winds, particles) ·
heat (MODIS-checked) · vegetation / crop water balance · risk and exposure (OSM buildings, WorldPop) · scenario
editor (any decision as an edit; text in Hinglish or English, offline rules when no LLM is reachable).

**Data**: IMD gridded archive 1990–2025 + IMD real-time 2026, NASA IMERG (Final + Late), ERA5, NASA FIRMS, CPCB,
NASA MODIS, Copernicus DEM, ESA WorldCover, OpenStreetMap, BBMP/KSRSAC storm drains, lakes, wards and flood spots
(OpenCity), WorldPop. See [DATA_SOURCES.md](DATA_SOURCES.md).

**Run**: see "Run (code)" below; before a demo `.venv/bin/python -u scripts/prepare_demo.py`, then
`.venv/bin/streamlit run app/app.py`. Demo script and answers to hard questions: [PITCH.md](PITCH.md).

---

# Project notes (design discussion)

> This file sums up our whole discussion: the problem statement, research on ISRO BAH 2026, concepts, and the final architecture.
> Status: **architecture stage** (tasks not divided yet).
> Full list of data and accounts: [DATA_SOURCES.md](DATA_SOURCES.md)

### Decisions taken (team)
| Question | Decision |
|---|---|
| Pre-hackathon code/data | **Allowed** — start code + data now |
| City pilot | **Bengaluru** |
| MVP engines | **All:** Flood + Decision Lab, Smoke, Heat, **Vegetation**, Text-box what-if (LLM), **Built-up types** (building, factory, road — where it is built: lake/drain/open land) |
| Accounts | None yet — create them from [DATA_SOURCES.md](DATA_SOURCES.md) |
| Time | **45 hours in total until submission** (prep + build both included) |
| Team skills | ML/PyTorch, GIS, Frontend/UI, Data engineering — all covered |
| Deliverables | **Live demo (local laptop) + PPT + video + GitHub repo — NO deployment** |
| LLM (text-box what-if) | **We will get an Anthropic API key** (Claude Max has no API credits) |

### Run (code)
```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env                      # fill keys (DATA_SOURCES.md §0)
.venv/bin/python scripts/download_all_noauth.py      # DEM, WorldCover, OSM, IMD
#   OSM slow/blocked? -> curl Geofabrik pbf, then: .venv/bin/python scripts/osm_from_pbf.py
.venv/bin/python -c "from twin.land import build_city; build_city('blr')"
.venv/bin/python -c "from twin.national.data import build_cube; build_cube()"
.venv/bin/python -m twin.national.train --epochs 10 --device mps
.venv/bin/python -m twin.national.evaluate
.venv/bin/python scripts/run_hindcast_smoke.py       # needs FIRMS + ERA5 + OpenAQ
.venv/bin/streamlit run app/app.py
.venv/bin/pytest -q
```
Code map: `twin/` (engines, see CONTRACT.md) · `scripts/` (downloads, hindcasts) · `app/` (dashboard) · `tests/`.

**Implications:**
- MOSDAC approval can take days → it may not arrive within 45 hours. **Fallback:** IMERG (rain), MODIS (LST/AOD). If INSAT data arrives, plug it in; show the ISRO data plan in the pitch.
- The scope is very large (5 engines + LLM + 5 deliverables) → follow the **priority order** strictly; after feature freeze, only bug fixes.
- The live demo must not depend on venue internet → all demo scenarios **pre-computed + cached**; if the LLM fails, use sliders/map.

---

## Index

1. [Problem Statement](#1-problem-statement)
2. [ISRO BAH 2026 — PS5 research](#2-isro-bah-2026--ps5-research)
3. [Our thinking — what is right, what to correct](#3-our-thinking--what-is-right-what-to-correct)
4. [Concepts explained](#4-concepts-explained)
   - 4.1 Baselines (persistence, climatology)
   - 4.2 Data assimilation
   - 4.3 Bengaluru rajakaluve (narrowing a drain)
   - 4.4 Crop-residue burning and forest fire
   - 4.5 What changes if a lake or river is removed to build houses
5. [Final Architecture](#5-final-architecture)
6. [Appendix A — Earlier execution plan (team + timeline)](#appendix-a--earlier-execution-plan-team--timeline)
7. [Appendix B — Unverified items / open questions](#appendix-b--unverified-items--open-questions)

---

## 1. Problem Statement

**Original (our version):**

> Dynamic system modelling. A twin of India's climate and weather system which is accurate for India specifically. This is a PS from ISRO so a lot of datasets required also come from there. How this is different from something like Windy is that instead of just seeing globally, you look at India in particular so the accuracy could be better and you're not just looking but also taking decisions based on that by testing hypothetical scenarios — like what will the weather be if a forest fire happened, or will it flood if it rained for this long here, will crops survive etc.

### What it means

Build a **digital twin** — a live, data-driven computer copy of India's weather. Two jobs:

1. **Mirror (nowcast + forecast):** take real data from satellites, ground stations and radar, build a gridded picture (rain, temperature, humidity, wind, soil moisture, river level, greenery) and keep updating it.
2. **Simulator (what-if):** change something, run the model forward, and see the effect — on weather, floods, crops, people.

### Difference from Windy

| | Windy | Our twin |
|---|---|---|
| Scope | Global | India only, finer detail |
| Data | Global models (ECMWF, GFS), 9–25 km | Global + India data from ISRO/IMD |
| Use | View the forecast | Ask questions, take decisions |
| Interaction | Read only | Change inputs, simulate, compare |

Global models miss things specific to India: monsoon onset, Western Ghats rain, Bay of Bengal cyclones, Himalayan cloudbursts, the urban heat island. Within one city, rain differs over 2 km — a 9–25 km grid cannot capture this.

### What-if examples
- **Forest fire:** X km² burned → where the smoke went, AQI, local temperature.
- **Flood:** 150 mm/day for 3 days → which villages flood, when the river peaks.
- **Crops:** monsoon 2 weeks late, or a heatwave during grain-filling → yield loss, which districts are at risk.
- Also: dam release, cyclone landfall shift, deforestation, urban heat island.

---

## 2. ISRO BAH 2026 — PS5 research

### Which PS it is
- **Hackathon:** Bharatiya Antariksh Hackathon (BAH) 2026 — ISRO + Hack2skill, 3rd edition.
- **Problem Statement #5:** *"AI-Powered Digital Twin of India's Climate using India's National Data"*
- **Timeline:** launch 10 June 2026 → explainer sessions 15–16 June → idea submission 1 July → shortlist 16/20 July → **Grand Finale 6–7 Aug 2026, NRSC Hyderabad** (30 hours).
- 15 PS, 1 lakh+ registrations, 15,104 teams, 34 finalist teams.
- The "Jan 2026" memory probably comes from an IIRS article (12 Jan 2026) — it is an explainer, not a PS: [How Digital Twins of the Earth Are Changing Decision-Making](https://science.iirs.gov.in/how-digital-twins-of-the-earth-are-changing-decision-making/) (examples: DestinE, Virtual Singapore, Netherlands flood twins).

### What PS5 asks for (from the PS text a participant copied)
1. **Live state** — from national data (INSAT, Oceansat, IMD, reanalysis, hydrology).
2. **AI/ML forecast** — rain + temperature, better than baselines.
3. **Data assimilation** — observations continuously correct the model state.
4. **Uncertainty** — several models / ensemble.
5. **Sector applications** — agriculture, water, disaster, cities, health.
6. **What-if** — climate change, urbanisation, land-use change.
7. **Interactive geospatial dashboard**, scalable to all of India.
8. Capture monsoon variability, extremes, drought.

### Results
- **PS5 finalists:** M.A.U.S.A.M (IIT Patna), 'A' GAME / project AGNI, MausamSetu (UIET MDU Rohtak).
- **Overall winners (none from PS5):** Winner — The Fellowship of the Ring (PS12), 1st runner-up — Flux Fixers (PS1), 2nd runner-up — ASAP (PS9). Consolation — I.N.T.E.R.S.T.E.L.L.A.R (PS6), Cosmic Crasherzzz (PS8).
- The finalists' code was not found in public.

### Existing solutions

| Project | Approach | Link |
|---|---|---|
| **VARUNA** (most complete) | IMD gridded 1981–2024 + INSAT-3DR LST. ClimateUNet 10-day forecast. Optimal Interpolation assimilation, ensemble uncertainty, physics checks. What-if: temp/rain/greening/cool-roof → heat + AQI. Temp MAE 0.6–0.8 °C. | [GitHub](https://github.com/Aditya060806/VARUNA) · [Demo](https://huggingface.co/spaces/Aditya1002/VARUNA) |
| **MIRR** | IMD binary + MOSDAC INSAT-3D decode, ConvLSTM, SPI/CWSI indices, ENSO/IOD, river-basin. MIT license. | [GitHub](https://github.com/FTS18/ISRO-BAH-2026) · [Demo](https://ananaydubey-mirr.hf.space) |
| **Project Meghdoot** | Physics-informed FNO surrogate, what-if: ocean heat, aerosol, NDVI. Open-Meteo data (not ISRO data). | [GitHub](https://github.com/Sangramjeet18/Project-Meghdoot) |
| **climate-twin** | RF/XGBoost per state, Streamlit, what-if → crop/reservoir/heat. | [GitHub](https://github.com/Dhanveer-7/climate-twin-) |
| M.A.U.S.A.M (finalist) | GNN + temporal transformer, 7-day forecast, monsoon-delay/El Niño what-if, ESP32 weather station. | [LinkedIn](https://www.linkedin.com/posts/nikhil1901_isro-nrsc-bah2026-activity-7492523443494518784-oh27) |
| INDRA-DT | VAE-compressed 3D-Var, Swin transformer, NeuralGCM, GenCast ensemble (claims). | [LinkedIn](https://www.linkedin.com/posts/reetabrata-mandal-8740bb385_isro-hackathon-ai-activity-7491850747551162368-gUCG) |
| VYOMFORGE | Idea-round deck. | [SlideShare](https://www.slideshare.net/slideshow/ai-powered-digital-twin-of-india-s-climate-using-national-data/288591023) |

**Common in strong teams:** real IMD + MOSDAC data (not synthetic), deep learning forecast, an assimilation step, uncertainty, sector impact from what-if sliders, skill against baselines.

**Note:** before reusing code from any repo, check the hackathon rules and the repo licence (only MIRR's MIT licence is confirmed).

### Sources
- [ISRO — BAH 2026 Grand Finale](https://www.isro.gov.in/ISRO%5FEN/Bharatiya_Antariksh_Hackathon_2026_Grand_Finale.html)
- [ISRO — Shortlisted teams PDF](https://www.isro.gov.in/media_isro/pdf/BAH_2026_Shortlisted_Teams_16072026_Publication.pdf)
- [Hack2skill — BAH 2026](https://hack2skill.com/event/bah2026)
- [Winners post (LinkedIn)](https://www.linkedin.com/feed/update/urn:li:activity:7491732885893275648)

---

## 3. Our thinking — what is right, what to correct

Our thinking: *"Take all of India's data, predict the future from the past, and see the effect of decisions (like narrowing a river by 10–15 m for a bridge). If it rains for 24–48 hours in Bangalore, where will water collect? Weather differs in every small part of India; we must go below 9–25 km. After predicting the rain, simulate the consequences (±), and fix first what is most likely to fail."*

**The direction is right. 4 corrections:**

### 3.1 A twin does not only predict from the past
A twin has 3 jobs:
- **Train on past data** (offline, once).
- **Correct daily with live data** (assimilation) — the model is not retrained; only the state is updated.
- **What-if** — change an input, see the effect.

"Training the model live" is wrong. The model is trained offline; live data only corrects the state.

### 3.2 Small decisions change the impact, not the weather
Narrowing a river by 10–15 m **will not change rain or temperature** (weather works at km scale). The effect is on **how water flows**:
- Same water, narrower channel → the upstream level rises (afflux/backwater). Rough: width 100 → 85 m, depth rises ~15–18% for the same flow.
- Water is faster under the bridge → soil erodes under the pillars (scour).
- Upstream colonies that were safe can flood.

```
Weather layer  -> how much rain (input)
Hydrology      -> how much water in the river/drain (runoff)
Hydraulics     -> river narrower, so how much higher the level (the decision acts here)
Impact         -> which colony, road, bridge is at risk
```

Weather changes only when the decision is very large (thousands of km² of deforestation, a big dam, a whole city in concrete).

### 3.3 "Where will water collect" — not from sensors alone
| Item | Source |
|---|---|
| Ground elevation | DEM — CartoDEM (Bhuvan) / SRTM 30 m |
| How much concrete | Land use (Bhuvan LULC) |
| Drains, lakes | OpenStreetMap, BBMP storm-drain maps |
| Where it flooded before | BBMP flood-prone list, news (training labels) |
| Live rain | KSNDMC telemetric rain gauges (thousands in Karnataka), IMD AWS, IMD Doppler radar |
| Live drain level | BBMP storm-drain water-level sensors (some places) |

Flow: forecast → runoff (more concrete = more water) → water flows downhill along the DEM → where drain capacity falls short, water collects → check against past waterlogging spots.

**Risk:** live data mostly has no clean public API — we must scrape it or request it officially. Backup: IMERG satellite (~10 km, ~30 min delay) or historical replay.

### 3.4 Going below 9–25 km: downscaling
- **Input:** coarse grid (ERA5 25 km, IMD 0.25°) + fine static data (DEM 30 m, land use, coast distance, urban fraction).
- **Target (ground truth):** dense ground stations (KSNDMC), radar (~1 km), INSAT rain (~4 km).
- The model learns: "this hilly/concrete patch gets this much more/less rain than average."
- It works only where ground truth is dense → **a one-city pilot** (Bengaluru is best). National view coarse, pilot fine.

### 3.5 Steps after the rain — this thinking is right (stress-testing)
1. **Ensemble:** 20–50 forecasts (rain ±10%, ±20 mm, timing earlier/later).
2. A **consequence chain** for each run: rain → drain overflow → underpass/road closed → ambulance route → water in a substation → power cut → lake breach → slum flooded.
3. **Ranking:** "Silk Board underpass floods in 38 of 50 runs" = 76% risk → fix it first.
4. **First actions:** drain cleaning, pumps, close the underpass, evacuation.

Windy does not do this — this is the real USP.

---

## 4. Concepts explained

### 4.1 Baselines — persistence and climatology

The model must prove it beats **no-skill methods**:

- **Persistence:** "tomorrow same as today." Pune is 32 °C today → tomorrow's forecast is 32 °C. Weather changes slowly, so this is not easy to beat.
- **Climatology:** "what happens on this day every year." The 30-year average for 15 July is 29.5 °C → forecast 29.5 °C.

**Example (actual = 31 °C):**

| Method | Forecast | Error |
|---|---|---|
| Persistence | 32 °C | 1.0 °C |
| Climatology | 29.5 °C | 1.5 °C |
| **Our model** | 30.8 °C | **0.2 °C** |

Average error over every day of the 4 test years (2021–2024), in every cell = **MAE**. If persistence MAE is 1.0 and model MAE is 0.8 → **skill = 1 − 0.8/1.0 = 20%** ("20% better than persistence").

Why it matters: judges ask exactly this; "90% accurate" without a comparison is useless; if the model cannot beat persistence, there is a bug.

Optional third comparison: a **global model** (ECMWF/GFS from Open-Meteo). If we beat it over India, that is direct proof of "built for India".

### 4.2 Data assimilation

The model forecasts last night; real data arrives this morning; the two differ. **Assimilation** = move the model value toward the real data, and start the next forecast from the corrected value.

**Analogy:** in a tunnel, Google Maps guesses your position from speed (model); once you are out, the GPS signal moves the blue dot to the right place (assimilation).

**Example — Kolhapur:**
- Model: 5 mm. Satellite (IMERG): 60 mm.
- Typical model error ±20 mm, satellite error ±10 mm.

```
K = 20² / (20² + 10²) = 400 / 500 = 0.8
corrected = model + K × (satellite − model)
          = 5 + 0.8 × (60 − 5) = 49 mm
```

Nearby cells are corrected a little too (less the farther away they are) — **Optimal Interpolation (OI)**.

```
Day 1: forecast
Day 2: real data -> correct -> new forecast
Day 3: real data -> correct -> new forecast ...
```

**No twin without it:** without assimilation the model drifts into its own world (a simulation). Assimilation **syncs** the virtual India with the real India every day — a mirror. That is why the PS lists "data assimilation" separately.

**Demo:** error 12 mm before → 4 mm after, and the next day's forecast is better too.

(±20/±10 mm are for explanation; real values must come from gauge data.)

### 4.3 Bengaluru rajakaluve — "narrow the drain"

**Rajakaluve:** Bengaluru has no river; it has a **chain of lakes**. When one lake fills, the extra water flows through a drain to the next lake. These large storm-water drains are called rajakaluve (~800+ km network).

**Problem:** encroachment on drains — walls, compounds, buildings, drains covered for parking. A 10 m drain shrank to 5–6 m, and in places it vanished. Lakes are encroached too. In the **Sept 2022** flood ORR, Yemalur and Bellandur flooded; later BBMP ran an encroachment drive.

**Link to the bridge idea:** Bengaluru has already seen this — encroachment instead of a bridge. Same physics: *same water, narrower path, what cannot get out spreads.*

**Numbers (simplified):** catchment 5 km², 100 mm rain in 3 hours, ~70 mm runoff → 5,000,000 m² × 0.07 m = **3,50,000 m³**.

| | Original drain (10 m) | After encroachment (6 m) |
|---|---|---|
| Capacity | 10 × 2 × 1.5 = 30 m³/s | 6 × 2 × 1.5 = 18 m³/s |
| Drained in 3 hours | 3,24,000 m³ | 1,94,400 m³ |
| **Water left over** | 26,000 m³ | **1,55,600 m³** |
| If spread 0.5 m deep | ~5 ha | **~31 ha** |

Drain 40% narrower → flooded area ~**6 times** larger.

**3 uses in the twin:**
1. **Hindcast proof:** run Sept 2022 with today's narrowed drains → if the same places flood, we can trust it.
2. **Repair what-if:** "widen these 5 drains back → how many fewer hotspots?" → which encroachment to remove first.
3. **Test a new decision:** a builder wants 3 m of a drain → check it on the twin before approval.

**Difficulty:** data on real drain widths is hard to get — use assumptions (primary ~10 m, secondary ~4 m) and say so clearly in the pitch.

### 4.4 Crop-residue burning and forest fire

Both have the same physics: **fire → smoke → wind carries it → the air somewhere else gets worse.**

#### Case 1: Crop-residue burning → Delhi AQI
- In Oct–Nov, paddy residue is burned in Punjab-Haryana.
- The wind blows from the north-west (Punjab → Delhi).
- In winter the **BLH (boundary layer height, the "ceiling" of the air)** drops to 200–300 m → smoke is trapped near the ground.

**Chain:**
```
1. Where the fires are -> satellite fire points
2. How much smoke      -> burned area × residue × emission factor
3. Where wind took it  -> particles move with the wind forecast
4. How dense           -> smoke ÷ (area × BLH)
5. AQI                 -> AQI from PM2.5 (CPCB formula)
6. Action              -> alert, close schools, construction ban, burning enforcement
```

**Data:** NASA FIRMS (VIIRS 375 m), ISRO/IARI crop-residue monitoring, Bhuvan fire alerts · ERA5/Open-Meteo (wind, BLH) · CPCB stations / OpenAQ · **INSAT-3D/3DR AOD (MOSDAC)**.

**Numbers (rough):** 10,000 ha burned.
```
Residue ~6 t/ha, ~80% burned -> 4800 kg/ha
PM2.5 ~10 g/kg -> 48 kg/ha
Total = 48 kg × 10,000 ha = 480 tonne PM2.5
```
5% (24 t) reaches Delhi (~1500 km²):

| | BLH 300 m (winter night) | BLH 1000 m (sunny afternoon) |
|---|---|---|
| Volume | 4.5 × 10¹¹ m³ | 15 × 10¹¹ m³ |
| **Extra PM2.5** | **~53 µg/m³** | **~16 µg/m³** |

Same smoke, **3 times the harm** in winter — the weather decides too.

**What-ifs:** 50% less burning (Happy Seeder/bio-decomposer) → how much AQI drops · on which day burning is most dangerous (wind toward Delhi + low BLH) → strict enforcement that day · wind direction changes → where the smoke goes.

#### Case 2: Forest fire — 5,000 ha near Nainital
1. **Smoke (immediate):** Haldwani/Dehradun AQI for the next 48 hours.
2. **Ground heats up (weeks):** NDVI drops, LST rises.
3. **Flood/landslide in the monsoon:** burned ground does not absorb water → CN 70 → ~85–90 → more runoff, soil washes away, landslide risk.

```
Fire (April) -> smoke -> AQI worse
             -> forest gone -> ground heats up
             -> CN up -> more runoff in monsoon (July) -> flash flood/landslide
```

One event affects another system months later — this is what a twin really means.

Optional: **fire danger index** (temperature, humidity, wind, dry days) → what-if "+2 °C, −20% humidity → which forests are in the red zone."

**Simple smoke model:** 100 particles from each fire point; every hour, move them with the wind + random spread + some settle out; count per cell ÷ BLH = concentration. The map animation looks good.

**Proof events:** Delhi Nov 2024 smog ("severe+") · Uttarakhand Apr–May 2024 fires.

(Numbers are rough; they need literature + CPCB calibration. This is simple dispersion, not WRF-Chem.)

### 4.5 What changes if a lake or river is removed to build houses?

**Rain will not change — not even by ±1 mm.** One lake or colony is too small for its effect on rain to be measured. Rain changes a little only when a **whole city** is concrete (a few % on the downwind side of large cities).

**What will change (example: a 2 ha lake filled for a colony):**

| What changed | How much (rough) | Why |
|---|---|---|
| Space to hold water | 2 ha × 1.5 m = **30,000 m³ of storage lost** | The lake's water now goes onto roads/colonies |
| Flood | **~10 ha of new area** if spread 0.3 m deep | Downstream/low-lying |
| Runoff | CN ~98 on those 2 ha | Flows straight off |
| Ground temperature (LST) | Water ~28 °C → roofs ~45 °C = **+10–15 °C** (hot afternoon) | Evaporative cooling is lost, concrete absorbs heat |
| Air temperature (nearby) | **~+0.5–1.5 °C** | The air mixes |
| Humidity | Slightly lower | Evaporation stops |
| Groundwater | Less recharge, borewell levels drop | Lake water used to soak into the ground |
| Drain chain | Path to the next lake broken | Water finds a new path, often a road |

**Narrower river / houses on the floodplain:** the upstream level rises · faster water in the narrow part erodes soil at the banks and under pillars · the floodplain's extra water now goes into homes.

**In the twin:**
1. Select a lake on the map → "Remove + build houses".
2. Layers update: LULC water → concrete, storage 0, CN 98, drain chain broken.
3. Flood engine runs again → new hotspots in red.
4. Heat engine runs again → LST hotter.
5. Before/after side-by-side + table: "+10 ha flood, +12 °C LST, 3 new hotspots".

---

## 5. Final Architecture

### In one line
"A twin of India that predicts the weather, corrects itself daily with new data, and shows in advance the effect of any decision (narrowing a drain, filling a lake, burning crop residue, a forest fire) — where water will collect, where smoke will go, where heat will rise, and what to fix first."

### Core idea
```
Weather (rain, temperature, wind)                         -> INPUT
        +
Land condition (land use, drains, lakes, burned area)     -> changed by a DECISION
        =
Impact (flood, smoke/AQI, heat)                           -> OUTPUT
```
Small decisions change **the impact of the weather**, not **the weather**. Every decision = **an edit to the land layers**, then the engines run again.

### Two levels
| Layer | Scale | Job |
|---|---|---|
| **National twin** | All India, 0.25° (~25 km), daily | State, 3-day ML forecast, assimilation, skill — PS requirements |
| **City twin (pilot)** | Bengaluru, 30 m DEM | Flood map, ensemble risk, Decision Lab, actions — USP |
| **Regional smoke** | Punjab → Delhi, Uttarakhand | Smoke from crop-residue burning + forest fires |

**Why Bengaluru:** hindcast proof from the Sept 2022 flood; rajakaluve encroachment = a natural "narrow the drain" what-if; dense KSNDMC gauges.

### Diagram
```
                 ┌──────────────────────────────────────────────────┐
DATA             │ IMD grids · INSAT/MOSDAC · IMERG · ERA5 wind/BLH │
                 │ DEM · LULC · OSM (drains, lakes, assets)         │
                 │ FIRMS fire points · CPCB AQI                     │
                 └──────────────────────┬───────────────────────────┘
                                        │
STATE            ┌──────────────────────▼───────────────────────────┐
                 │ 1. Weather state (national 0.25°, daily)         │
                 │ 2. Land layers (city 30 m): LULC, CN,            │
                 │    storage, drains, lakes, burned area           │
                 └───────┬──────────────────────────┬───────────────┘
                         │                          │
FORECAST         ┌───────▼────────┐        ┌────────▼─────────┐
                 │ ML forecast    │◄──────►│ Assimilation     │
                 │ (3 days, 10    │ daily  │ (new data in,    │
                 │  members)      │ correct│  state corrected)│
                 └───────┬────────┘        └──────────────────┘
                         │
DECISION         ┌───────▼──────────────────────────────────────────┐
(what-if)        │ Scenario editor                                  │
                 │ - forcing edit: rain ×, hours, wind              │
                 │ - land edit: narrow drain, remove lake,          │
                 │   add concrete, burn crop residue/forest         │
                 └───────┬──────────────────────────────────────────┘
                         │
IMPACT           ┌───────▼──────┐ ┌──────────────┐ ┌─────────────┐ ┌──────────────┐
ENGINES          │ Flood        │ │ Smoke        │ │ Heat        │ │ Vegetation   │
                 │ CN + HAND    │ │ particles +  │ │ land use -> │ │ NDVI, crop   │
                 │              │ │ wind + BLH   │ │ LST change  │ │ stress, fuel │
                 └───────┬──────┘ └──────┬───────┘ └──────┬──────┘ └──────┬───────┘
                         └───────────────┴────────┬───────┴───────────────┘
                                          │
RISK             ┌────────────────────────▼─────────────────────────┐
                 │ Ensemble (30 runs) -> probability -> ranking     │
                 │ -> action list (what to fix first)               │
                 └────────────────────────┬─────────────────────────┘
                                          │
UI               ┌────────────────────────▼─────────────────────────┐
                 │ Streamlit dashboard (map + sliders + tables)     │
                 └──────────────────────────────────────────────────┘
```

### Modules

**1. National forecast**
- IMD 1990–2024 (rain 0.25°, temperature 1° → 0.25°).
- UNet: 7 days in → 3 days out. 10 members (MC-dropout).
- Train 1990–2018, validate 2019–2020, test 2021–2024.
- Compare with persistence + climatology (MAE, skill %).
- Fallback: XGBoost.

**2. Assimilation**
- `corrected = model + K × (observation − model)` (Optimal Interpolation).
- The next forecast starts from the corrected value. Demo: error before vs after.

**3. Land layers (decisions are applied here)** — Bengaluru 30 m:

| Layer | What it tells |
|---|---|
| LULC | Concrete, trees, farmland, water |
| CN | How much water will run off |
| Storage | How much a lake/pond can hold |
| Drains | Path + capacity |
| Burned | Burned area |

**4. Flood engine**
1. Runoff: `Q = (P − 0.2S)² / (P + 0.8S)`, `S = 25400/CN − 254`. CN: concrete 98, open 79, trees 70, water 100. (P = 200, CN = 80 → ~140 mm.)
2. Drain capacity = width × depth × speed; anything above it = extra water.
3. Extra water fills the lakes first, then spreads.
4. HAND (Height Above Nearest Drainage): find the level h where Σ max(h − HAND, 0) × cell area = extra volume; depth = max(h − HAND, 0). `compute_hand` in `pysheds`.
4b. **Routing (cascade):** ~1 km units are linked upstream → downstream. Each unit: its own runoff + water from upstream → fill the lake → pass water on up to the drain capacity → hold up to 2 m on the floodplain → the rest flows on. (Like Bengaluru's lake chain.) On the real DEM: prepare ~20 s (cached), one run ~0.3 s, 30-run ensemble ~10 s.
5. Depth > 0.3 m = **hotspot**.

**5. Smoke engine** — FIRMS points (or a fire the user places) → emission → particles move with the wind → ÷ (area × BLH) → PM2.5 → AQI. Check: CPCB + INSAT AOD.

**6. Heat engine** — learn the typical LST of each land type from satellite; when land use changes, show the LST difference on the map.

**6b. Vegetation engine**
- **What it does:** greenery (NDVI), crop water shortage (crop water stress), the cooling effect of trees/parks, and how dry the forest is (fire fuel).
- **Input:** rain, temperature, soil moisture (SMAP), NDVI history (MODIS/VEDAS), land use.
- **Output:**
  - NDVI change map (trees planted → up, forest cut/burned → down, then slow recovery).
  - Crop stress + yield loss: `loss = Ky × (1 − ETa/ETm)` (soybean Ky ≈ 0.85 → ~34% loss at ETa/ETm 0.6).
  - Fuel dryness → fire danger index (feeds the smoke engine).
- **Links to other engines:** NDVI ↑ → heat engine (LST ↓) + flood (CN ↓, less runoff) · burned → NDVI ↓ → CN ↑ · dry forest → fire risk ↑.
- **What-ifs:** "10,000 trees/park in this polygon", "cut the forest", "monsoon 2 weeks late → crops", "heatwave during grain-filling".

**6c. Built-up types (what is built, and where)**

Not all construction is the same. Both **type** and **location** matter:

| Type | CN | Heat | Extra effect |
|---|---|---|---|
| House/building (residential) | ~92–98 | LST ↑ | — |
| **Factory** | ~98 | LST ↑ + the factory's own heat (anthropogenic heat) | **Emission source** → smoke engine (PM2.5 per hour, from user/category) |
| Road / parking | ~98 | LST ↑ (dark surface) | — |
| Solar farm / open | CN slightly ↑ | — | — |

| Where it is built | Extra effect |
|---|---|
| **On a lake/pond** | Storage lost (e.g. 2 ha × 1.5 m = 30,000 m³), drain chain broken, LST +10–15 °C on the patch |
| **On or beside a drain/river** | Drain width ↓ → capacity ↓, upstream level ↑ |
| **On forest/greenery** | NDVI ↓, LST ↑, CN ↑ |
| **Open/high ground** | Only its own runoff + heat — least harm |

The system will **detect by itself** what the polygon sits on (from the layers) and apply the right effect. This gives a direct comparison such as "factory on a lake vs on open land".

**7. Cascade** — one edit ("forest burned") flows through all engines: smoke → AQI, trees gone → heat + NDVI ↓, CN up → monsoon flood risk.

**8. Ensemble and risk**
- Perturb inputs (rain ±20%, timing ±, wind direction ±), 30 runs → probability.
- Assets (OSM: underpass, hospital, substation, school, slum) × probability → ranking.
- **Action rules:** underpass → close · drain → clean/pump · substation → shut down first · hospital → keep the route open · slum → alert · AQI severe → close schools, construction ban, strict burning enforcement.

### Scenario list

| Type | Scenario | Engine |
|---|---|---|
| Weather | Rain ×1.5, 48 hours | Flood |
| Weather | +2 °C | Heat |
| Weather | Wind direction changed | Smoke |
| Land | Drain 30% narrower | Flood |
| Land | Remove lake, build houses | Flood + Heat |
| Land | 20% extra concrete | Flood + Heat |
| Land | Remove encroachment, widen drain back | Flood (repair) |
| Fire | X ha of crop residue in Punjab | Smoke |
| Fire | 50% less crop-residue burning | Smoke (repair) |
| Fire | Uttarakhand 5,000 ha forest | Smoke + Heat + Flood (monsoon) |

The list above is only examples. What-if is **open-ended** — see below.

### What-if: any condition (open-ended)

The user is not limited to fixed sliders. **Any condition** breaks down into 4 questions:

| Question | Example |
|---|---|
| **What** (which variable/layer) | rain, temperature, wind, humidity, BLH, land use, NDVI, albedo, drain, lake, fire |
| **Where** | all of India, state, district, city, ward, polygon drawn on the map, point, one lake/drain |
| **When** | the next 3 days, monsoon onset, specific dates, how many hours |
| **How much** (operation) | set (= 150 mm), add (+2 °C), multiply (×1.5), shift (monsoon 14 days late), remove/replace (lake → concrete) |

Every condition becomes a **structured edit**. Two targets:
- **forcing** (weather input): `rain, tmax, tmin, humidity, wind_speed, wind_dir, blh, monsoon_onset`
- **land** (land layers): `lulc, impervious_pct, ndvi, albedo, drain_width, lake_storage, burned, fire_emission`

```json
{
  "edits": [
    {"target": "forcing", "var": "rain", "op": "set", "value": 150, "unit": "mm/day",
     "where": {"type": "district", "name": "Bengaluru Urban"},
     "when": {"start": "D+0", "days": 3}},
    {"target": "land", "layer": "lulc", "op": "replace", "value": "built",
     "where": {"type": "lake", "name": "Bellandur"}}
  ]
}
```

**3 ways to give input:**
1. **Sliders** — for common things (minimum list below).
2. **Draw on the map** — draw a polygon → choose "what to change" (remove lake, concrete, fire, plant trees).
3. **Text box (natural language)** — *"Fill Bellandur lake and make it rain 150 mm for 3 days"* → the LLM turns this into the JSON above (validated against the schema) → the user sees the parsed edits to confirm → the engines run. **The LLM only translates; it does no calculation.**

**Coverage matrix — which edit runs which engine:**

| Edit | Flood | Smoke | Heat | Vegetation | Forecast |
|---|---|---|---|---|---|
| rain | ✅ | (washout) | (humidity) | ✅ | ✅ |
| tmax/tmin, humidity | | | ✅ | ✅ | ✅ |
| wind, blh | | ✅ | | | |
| monsoon_onset | ✅ | | ✅ | ✅ | ✅ |
| lulc, impervious_pct | ✅ | | ✅ | ✅ | |
| build (kind = residential/factory/road) | ✅ | ✅ (factory) | ✅ | ✅ | |
| ndvi, albedo, plant_trees | ✅ (CN) | | ✅ | ✅ | |
| drain_width, lake_storage | ✅ | | | | |
| burned, fire_emission | ✅ (CN) | ✅ | ✅ | ✅ | |

**Honest rules (never give a physically wrong answer):**
- **Scale rule:** a small edit (one lake, one building, one drain) **will not change** the forcing (rain/temperature field); only the impact engines run. The twin will explain: *"A change this small has no measurable effect on rain; the effect is on flooding/heat."*
- **Unsupported:** a variable that no engine models (e.g. earthquake, cloud seeding) → *"This twin does not model this"* — do not guess.
- **Combine + compare:** several edits at once; Scenario A vs B vs baseline side-by-side.

**Minimum sliders that must work** (parity with existing solutions such as VARUNA + our extras):

| Slider | Range (draft) | Impact |
|---|---|---|
| Δ Air temperature | −3 to +5 °C | Heat stress, heatwave days |
| Δ Rainfall | −50% to +200% | Flood, drought, crop stress |
| Urban greening (NDVI) | 0 to +0.6 | Cooling (LST ↓) |
| Cool-roof albedo | 0 to +0.6 | Cooling (LST ↓) |
| Added built-up | 0 to +50% | Runoff ↑, LST ↑ |
| Rain duration | 1–72 hours | Flood |
| Drain width cut | 0–80% | Flood |
| Lake encroachment | on/off per lake | Flood + Heat |
| Fire area / crop-residue burning | 0–50,000 ha | Smoke/AQI |
| Wind direction / BLH | ±90°, 200–2000 m | Smoke/AQI |

Impact layers (output): **heat-stress index, AQI, cooling Δ °C, flood depth/probability, hotspots + actions.**

```python
# Scenario interface
scenario.parse(text) -> edits          # LLM -> JSON, schema-validated
scenario.validate(edits) -> (ok_edits, rejected_with_reason)
scenario.run(edits, base_state) -> {flood, smoke, heat, risk}
scenario.compare(run_a, run_b) -> diff maps + table
```

### Data sources

| Item | Source |
|---|---|
| Rain/temperature history | IMD gridded (`imdlib`) |
| Satellite rain | NASA IMERG (Earthdata login), INSAT-3DR (MOSDAC) |
| LST, AOD | INSAT-3D/3DR (MOSDAC), MODIS |
| Wind, BLH | ERA5 / Open-Meteo |
| DEM | CartoDEM (Bhuvan) / SRTM 30 m |
| Land use | Bhuvan LULC / ESA WorldCover 10 m |
| Drains, lakes, assets | OpenStreetMap, BBMP maps |
| Fire | NASA FIRMS, Bhuvan fire alerts |
| AQI | CPCB stations, OpenAQ |
| Flood ground truth | BBMP flood-prone list, news |
| Live gauges (stretch) | KSNDMC, IMD AWS, IMD Doppler radar |

### Interfaces (contract)

```python
# Weather
national.load_state(date) -> Dataset[rain, tmax, tmin]          # 0.25°
national.forecast(state, days=3, members=10) -> Dataset
national.assimilate(xb, obs) -> Dataset

# Land + decisions
land.load(city="blr") -> Layers                                   # LULC, CN, storage, drains, burned
land.apply_edits(layers, edits) -> Layers
# edits = [{"type": "narrow_drain", "id": 12, "pct": 30},
#          {"type": "remove_lake", "id": 5, "replace_with": "built"},
#          {"type": "add_impervious", "pct": 20},
#          {"type": "burn", "geom": polygon},
#          {"type": "build", "kind": "factory", "geom": polygon, "emission_pm25_kg_h": 5},
#          {"type": "plant_trees", "geom": polygon, "ndvi_add": 0.3}]
# for "build", the system detects by itself whether geom is on a lake/drain/forest/open land

# Engines
flood.run(rain_series, layers) -> depth[H, W]
smoke.run(fires + factory_sources, wind, blh, hours=48) -> pm25[T, H, W]
heat.run(layers_before, layers_after) -> lst_delta[H, W]
vegetation.run(weather, layers) -> {ndvi_delta[H, W], crop_stress, yield_loss, fuel_dryness}

# Risk
risk.ensemble(engine, inputs, n=30) -> (prob[H, W], hotspots)
risk.actions(hotspots) -> table[name, type, prob, value, action]
```

Stack: Python, xarray, imdlib, torch, pysheds, rasterio, geopandas, osmnx, streamlit, pydeck. No separate backend — Streamlit calls the functions directly.

### Dashboard tabs
1. **National Twin** — today's weather, 3-day forecast, accuracy, assimilation before/after.
2. **City Flood Twin** — Bengaluru flood probability map.
3. **Decision Lab** — sliders + draw on the map + text box (any condition), confirm parsed edits, before/after and Scenario A vs B side-by-side.
4. **Smoke & Fire** — crop-residue burning → Delhi, forest fire → Uttarakhand, smoke animation.
5. **Risk & Actions** — top 10 hazards + actions.
6. **Hindcasts** — three real events.

### Proof (real events)
| Event | What to show |
|---|---|
| Bengaluru Sept 2022 flood | Model hotspots vs places that really flooded |
| Delhi Nov 2024 smog | AQI spike from fire points + wind (CPCB compare) |
| Uttarakhand Apr–May 2024 fires | Smoke path + NDVI/LST change |

### Demo flow (3–4 min)
1. India forecast + accuracy + assimilation.
2. Alert: heavy rain in Bengaluru.
3. Flood probability map → top 10 hazards + actions.
4. **Decision Lab:** remove a lake → +10 ha flood, LST hotter; widen a drain back → fewer hotspots.
5. **Smoke:** Punjab crop-residue burning → Delhi AQI, "3 times the harm on a winter night".
6. **Cascade:** forest fire → flood risk in July.
7. Hindcast proof → limits → next steps (radar, KSNDMC, more cities).

### What not to build
- A large model like WRF / WRF-Chem.
- Live model retraining.
- All of India at 1 km.
- A separate React frontend/backend.
- The effect of small decisions on rain (not physically correct).

**If time is left:** Bengaluru rain downscaled to 1 km, KSNDMC gauge data, INSAT LST layer, fire danger index.

### Priority (the team kept everything in the MVP — use this order only if something gets stuck)
1. National forecast + assimilation (PS base).
2. Flood engine + Decision Lab + built-up types (main USP).
3. Heat + Vegetation engine (VARUNA parity sliders).
4. Smoke engine + cascade.
5. Text-box what-if (LLM) — sliders/map are always the backup.

### Principles
- **Never synthetic data** — if data is missing, stop and say so.
- A small test for every formula (e.g. P = 200, CN = 80 → ~140 mm).
- All engines are **screening models**, not full hydraulic/chemistry simulations — say exactly this in the pitch.

### Risks
- Large scope (3 engines) → follow the priority order.
- Slow downloads (Bhuvan, Earthdata, MOSDAC) → accounts + downloads first.
- A live sensor API may not exist → replay mode as the safety net.
- Data on drain widths / lake depths is hard to get → use assumptions and state them clearly.

---

## Appendix A — Earlier execution plan (team + timeline)

> Still at the architecture stage; tasks will be divided later. Kept for reference (45 hours, 4 people, Claude Max).

**Roles (draft):**
- **P1 Data:** downloads (IMD, IMERG, DEM, LULC, OSM, BBMP list), later the live fetcher + smoke data (FIRMS, wind, CPCB).
- **P2 ML:** baselines, UNet, ensemble, assimilation, metrics.
- **P3 City engine:** runoff, flood (HAND), ensemble, actions, tests.
- **P4 Product:** Streamlit skeleton (mock data), tabs, hindcast story, slides, video, deploy.

**Timeline (draft):**

| Hour | Milestone |
|---|---|
| 0–2 | Contract, repo, setup, start downloads, dashboard skeleton |
| 2–12 | Parallel build (against stubs) |
| **12** | **Checkpoint 1:** rough end-to-end (national map + Bengaluru flood map) |
| 12–24 | Real model, ensemble, what-if, assimilation |
| **24** | **Checkpoint 2:** all features on real data |
| 24–34 | Hindcast, accuracy, actions, polish |
| **34** | **Feature freeze** |
| 34–40 | Deploy, slides, video |
| 40–45 | Practice ×2, buffer |

Sleep: 5 hours each, staggered in pairs; nobody sleeps at a checkpoint.

**Do in advance (if the rules allow):** MOSDAC registration (approval can take days), NASA Earthdata login, pre-download data, check the hackathon rules on pre-written code / repo reuse.

**Claude rules:** every session reads `CLAUDE.md` + `CONTRACT.md` · work in your own folder · no synthetic data · a test for every formula · commit every 2 hours · change the contract only with the agreement of all four.

---

## Appendix B — Unverified items / open questions

- Official PS5 PDF not found — the PS summary comes from a participant's copy.
- `imdlib` real-time data, the BBMP flood-prone list, OSM coverage of Bengaluru drains/lakes — not checked.
- In what form KSNDMC / BBMP / IMD AWS live data is available, and whether there is an API — **the biggest blocker**, confirm first.
- MOSDAC format of INSAT AOD, whether IARI crop-residue reports are public — not checked.
- All example numbers (afflux 15–18%, runoff 70 mm, drain speed 1.5 m/s, crop residue 6 t/ha, EF 10 g/kg, 5% reaching Delhi, lake 1.5 m storage, LST +10–15 °C) are **rough, for explanation** — real values must come from literature/data.
- Existing repos were not run or audited; their accuracy numbers are their own claims.
- Approval times, training time, hindcast fit — estimates, not tested.
