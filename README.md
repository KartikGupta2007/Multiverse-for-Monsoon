# Multiverse of Monsoon

**A causal digital twin of India's weather**: an open-source AI weather model for what-if monsoon simulations, from
India-wide shocks down to street-level floods. Change one thing (a warmer Bay of Bengal, a faltering Arabian Sea
wind) and watch the consequence travel: first locally, then across the subcontinent, all the way down to a street in
Bengaluru.

![The Twin page: rain difference five days after the Bay of Bengal warmed by 3 °C](docs/img/twin.jpg)

Weather apps answer whether it will rain tomorrow. Multiverse of Monsoon answers a different question: *what would
India's atmosphere have done if one thing had been different?* From three observed days, a small neural network rolls
the weather forward day by day (**Timeline Prime**). Add a shock to one region and it runs again beside it
(**the Multiverse**). The difference between the two is the shock's own footprint. The dashboard then turns both
timelines into heat stress, heavy rain, crop water stress, city floods and smoke.

- **Fast and offline.** A 10-day forecast takes 0.1–0.15 s on a laptop CPU. No GPU, no internet, no weather service.
- **Live.** Every forecast map on the dashboard is a fresh call to the model, never a pre-rendered picture.
- **Causal by construction.** A shock starts where you put it and spreads outward day by day. A zero shock gives a
  bit-identical forecast.
- **From India to a street.** The twin's own rain over Bengaluru drives a 30 m flood and heat engine.
- **Honest.** Every page that uses a simplified model says so, and a validation page lists what was checked and how.

If this project is useful to you, please **star the repo**. Stars help other people find it.

## Contents
[What you can do](#what-you-can-do) ·
[How it works](#how-it-works) ·
[How good is it](#how-good-is-it) ·
[A worked example](#a-worked-example-a-stalled-monsoon) ·
[Quick start](#quick-start) ·
[Train and evaluate](#train-and-evaluate) ·
[Project layout](#project-layout) ·
[Limits](#limits) ·
[FAQ](#faq) ·
[Data and credits](#data-and-credits)

## What you can do

The dashboard has 12 pages. These are the main ones.

**Twin: "What if the Bay of Bengal were 3 °C warmer?"** Pick a start day (or let the dashboard pick an interesting one
by rule), choose a shock, and run. Timeline Prime and the Multiverse unfold side by side on a 3D India, with a
difference map that isolates the shock's footprint. A shock can be picked from presets, drawn anywhere on the map, or
typed in plain English ("cool the area around Delhi by 3 degrees and run 15 days"). Fixed offline rules read the
sentence; no AI service is involved. Anything they cannot read comes back as a question.

<table>
<tr>
<td width="50%"><img src="docs/img/impact.jpg" alt="Impact page"><br>
<b>Impact: "Who actually feels it?"</b> Heatwave days and dangerous humid heat, heavy-rain flags and kharif crop water
stress for every Indian land cell, on both timelines.</td>
<td width="50%"><img src="docs/img/city.jpg" alt="City zoom page"><br>
<b>City zoom: "Will my street flood?"</b> The twin's rain over Bengaluru drives a 30 m flood engine built on the city's
terrain, drains and lakes: water depth, hotspots, and the people and buildings in water. Chance maps show how sure
the twin is, and one real station reading can correct its starting point.</td>
</tr>
<tr>
<td><img src="docs/img/lab.jpg" alt="Decision lab page"><br>
<b>Decision lab: "What should we build?"</b> Fill a lake, narrow a drain, add houses, trees or cool roofs, or describe
the change in words ("plant trees in Koramangala"). The same storm then falls on today's city and tomorrow's.</td>
<td><img src="docs/img/risk.jpg" alt="Risk page"><br>
<b>Risk: "What should we protect?"</b> Hospitals, schools, underpasses and substations ranked by their chance of
flooding, with the first action to take.</td>
</tr>
<tr>
<td><img src="docs/img/flood.jpg" alt="Flood page"><br>
<b>Flood.</b> Where Bengaluru holds water after a storm of any size and duration. Thirty engine runs with varied rain
and duration give each street a flood chance.</td>
<td><img src="docs/img/smoke.jpg" alt="Smoke page"><br>
<b>Smoke.</b> Light a crop or forest fire and follow the plume on the twin's winds (or a wind you set), as PM2.5 and an
air-quality index.</td>
</tr>
<tr>
<td><img src="docs/img/observed.jpg" alt="Observed page"><br>
<b>Observed.</b> What actually happened on any day from 2005 to 2021, on the same grid and in the same colours as the
twin, so forecast and reality are easy to compare.</td>
<td><img src="docs/img/past.jpg" alt="Past page"><br>
<b>Past.</b> The wettest week Bengaluru's grid cell saw in the data, run again through the flood engine.</td>
</tr>
<tr>
<td><img src="docs/img/checks.jpg" alt="Checks page"><br>
<b>Checks.</b> Science checks run on demand: a bigger shock gives a bigger answer, and neighbours matter more than
distant regions.</td>
<td><img src="docs/img/validation.jpg" alt="Validation page"><br>
<b>Validation.</b> What each part was checked against, on which data, and what was not checked.</td>
</tr>
</table>

## How it works

```mermaid
flowchart LR
  subgraph learn["Learn (offline, once)"]
    D["Weather data<br/>6 fields, 1° grid<br/>2005–2021"] --> T["Training<br/>1-day, then 4- and 8-day chains"]
    T --> E["Ensemble of 3 small CNNs<br/>weights in git, 7.9 MB"]
  end
  subgraph serve["Serve (live, every request)"]
    S["serve.py<br/>POST /simulate<br/>3 days in, N days out"]
    S --> P["Timeline Prime"]
    S --> M["Multiverse<br/>(with shock)"]
  end
  E --> S
  P & M --> C["Consequences<br/>heat, heavy rain, crops<br/>Bengaluru flood, heat, smoke<br/>chance maps, people at risk"]
  C --> B["Dashboard<br/>Svelte + three.js"]
```

The model sees 3 days of India's weather on a 32 × 36 grid of one-degree cells (about 110 km each): temperature, rain,
two wind components, sea-level pressure and water vapour. It predicts the next day, then feeds its own output back in,
as many times as you ask.

**Designed to behave like weather:**
- **Residual.** Each network predicts only the change from yesterday, so it starts life as "repeat yesterday" and every
  bit of skill is earned on top of that.
- **Causal.** Only 3 × 3 convolutions, no pooling and no attention, so information cannot jump across the map. On
  unseen years, 83–95 % of a shock's day-1 effect stays inside the shocked area, then spreads day by day.
- **Physical.** Rain is modelled as log(1 + mm), so it can never go negative. Water vapour is clipped at zero, and
  per-field limits from the training range keep even 100-day runs realistic.
- **Lean.** Three members (0.52 M, 0.52 M and 0.92 M parameters), averaged with fixed equal weights.

**Trained to stay sharp and stable:**
- **Learning from its own mistakes.** After one-day training, each member is fine-tuned on 4- and 8-day chains with
  gradients through the whole chain, so it learns to recover from its own errors rather than compound them.
- **No blur.** A spatial-variance loss term rewards crisp maps: day-8 fields keep 60–103 % of the real spatial
  variation.
- **Heavy rain.** Extra loss weight on rain above 10 mm/day, plus a per-lead rain factor applied to the output only
  (never fed back). Fitted on 2018 alone or 2019 alone, the factor lands on almost the same value.
- **Clean splits.** Train 2005–2017, every choice on 2018–2019, and the test years 2020–2021 scored once at the end.
  Statistics, thresholds and normalisation come from the training years only.

The dashboard reaches the model only over HTTP (`dashboard/client.py`), exactly like any other client.

## How good is it

All numbers below are on the **test years 2020–2021**, which the model never saw during training or tuning. Weather
forecasts are judged against two simple baselines: **"repeat yesterday"** (persistence) and **the long-term average
for that date** (climatology). Skill is `1 − model error / baseline error`, so 0 means no better and 1 means perfect.

| What | Result |
|---|---|
| Day-1 temperature error | **0.76 °C** (1.4 °C at day 4, 1.7 °C at day 8) |
| Day-1 error vs "repeat yesterday" | **about 30 % smaller**, averaged over all six fields |
| Day-4 skill vs "repeat yesterday" | **0.39** on event windows, **0.27** on random windows |
| Skill vs the better of the two baselines | 0.186 (event windows), 0.127 (random windows) |
| Rain days above 10 mm caught | **61–74 %**, with about 45 % false alarms (CSI 0.40–0.46) |
| Shock stays local on day 1 | **83–95 %** of the effect inside the shocked area |
| Zero shock | bit-identical to no shock in 47 of 47 windows |
| Stress test | 122 of 122 forecasts valid; 100-day runs stay physical |
| Speed | 0.1–0.15 s per 10-day forecast on a laptop; 0.5 s in a locked-down box (4 CPUs, 6 GB, no network), ready in 1.5 s, about 210 MB of memory |

Event windows are five windows picked by rule (monsoon onset, heavy rain, heatwave, cyclone, winter disturbance); random
windows are 20 per period. Skill on random windows is 0.169 on the training years, 0.142 on validation and 0.127 on
test, so the model does not overfit.

| Skill by lead time | Heavy-rain hits by lead time | How a shock spreads |
|---|---|---|
| ![Skill fades with lead; unseen years track the training years](docs/img/chart_skill_by_lead.png) | ![Heavy-rain CSI: the twin beats both baselines at every lead](docs/img/chart_rain_csi.png) | ![A +2 K Bay of Bengal shock starts at the box, then spreads](docs/img/chart_shock_spread.png) |

**The city engines** were checked on real events:
- **Flood.** For the Bengaluru storm of 5 September 2022, 12 of 20 reported flood sites fell within 300 m of the
  engine's flooded cells (60 %). Random placement of the same flooded area hits 39 %, so the engine does 1.5 times
  better than chance.
- **Smoke.** Daily correlation with CPCB PM2.5 stations during the 2024 fire seasons: Rishikesh 0.75, Dehradun 0.32,
  Delhi 0.23.

**Where it falls short:**
- **The horizon.** By day 8 its skill converges on the seasonal average. The maps are still sharp and physical, but no
  longer ahead of climatology.
- **The extremes.** Above 50 mm a day it rarely fires (validation hit rate 0.03). 17 years hold too few cyclones.
- **A gentle shock.** A weaker Arabian Sea wind tends to fade before it travels, so it seldom leaves its region.
- **The grid.** A one-degree cell averages away a city cloudburst. The city engines scale cell rain with a stated
  storm factor, not a fitted law.

## A worked example: a stalled monsoon

At the onset of a validation-year monsoon, we weakened the Arabian Sea wind to 60 % of its strength and let both
timelines run for ten days. The story is coherent. Less moist air reaches the west coast, so rain fails there first.
The drier land then heats, and inland heatwave days climb. Crops barely react in ten days: soils at onset are already
dry, and soil water responds over weeks, not days.

| India land cells, 10 days | Prime | Stalled monsoon |
|---|---|---|
| West-coast rain, mean | 15.5 mm/day | 12.8 mm/day (−18 %) |
| Cell-days with rain above 10 mm | 796 | 770 |
| Cell-days in a heatwave | 237 | 267 (+30) |
| Crop water stress, day 10 | 0.57 | 0.58 |

Reproduce it with `.venv/bin/python -m impact.worked_example`.

**And in one city.** With the Bay of Bengal 3 °C warmer (start 25 July 2019), more of Bengaluru floods: 216 → 280 ha
under more than 0.3 m of water, and 70 → 74 hotspots (storm factor × 8). In the Decision lab, 20 % more concrete turns
a 100 mm storm's 8,106 flooded hectares into 9,555.

## Quick start

### 1. Install
Python 3.11 and [uv](https://docs.astral.sh/uv/). From the repo root:
```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt -r dashboard/requirements.txt -r bridge/requirements.txt
.venv/bin/pytest -q                      # all tests should pass
```
On Windows the venv's programs are in `.venv\Scripts\` instead of `.venv/bin/`.

`requirements.txt` is the model server's set (torch on CPU, numpy, FastAPI and a few others).
`requirements-dev.txt` adds training, evaluation and tests. The dashboard and city engines need the other two files.

### 2. Get the weather data
The dataset (`india_climate_train.nc`, daily 2005–2021, plus `stats.json`) is published as a release of
yug-monsoon-kit. It goes into `data/`, which git ignores:
```bash
mkdir -p data
gh release download v1.0.0 --repo OfficialAbhinavSingh/yug-monsoon-kit --dir data
(cd data && sha256sum -c --ignore-missing SHA256SUMS.txt)    # macOS: shasum -a 256 -c ...
```
Without `gh`, download `india_climate_train.nc`, `stats.json` and `SHA256SUMS.txt` from
https://github.com/OfficialAbhinavSingh/yug-monsoon-kit/releases/tag/v1.0.0 into `data/`.

The trained weights are already in `weights/`, so there is nothing to train before running.

### 3. Run
In two terminals:
```bash
.venv/bin/python serve.py --port 8000                                                    # the model server
MONSOON_SERVER=http://127.0.0.1:8000 .venv/bin/uvicorn dashboard.server:app --port 8600   # the dashboard
```
Open http://127.0.0.1:8600. Everything works offline: the built site, its map images and the Bengaluru city layers
ship in git, so there is no build step and no Node.js needed.

### The model API
`serve.py` is a small FastAPI server, usable on its own:
- `GET` or `POST /health` returns `{"status": "ready", "model_name": ...}` once the model is loaded.
- `POST /simulate` takes `{"init_states": [3,6,32,36], "doy_sincos": [2], "steps": n, "perturbation": [6,32,36] | null}`
  and returns `{"rollout": [steps,6,32,36], "inference_ms": ...}`.
- Fields in order: t2m (K), tp (mm/day), u10 (m/s), v10 (m/s), msl (Pa), tcwv (kg/m²). Always physical units.

To check a running server against the API contract:
```bash
PYTHONPATH=team/kit .venv/bin/python -m monsoon_r1.schema_validator http://localhost:8000
```

## Train and evaluate

### Train
The shipped model (`monsoon-cnn-ens3`) averages three members. To rebuild them:
```bash
# member 1: the base model plus a per-lead rain factor
.venv/bin/python -m monsoon.train --out weights/members/v0cal --name monsoon-cnn-v0
MONSOON_WEIGHTS=weights/members/v0cal .venv/bin/python -m eval.rain_calibration --target monsoon.rollout:simulate
#   then copy the reported per-lead factor list into weights/members/v0cal/model.json as "tp_factor"
#   (fitted on the validation years only)

# member 2: extra weight on heavy rain, plus anti-blur
.venv/bin/python -m monsoon.train --out weights/members/G --name G_heavy2_var01 --heavy-weight 2 --var-weight 0.1

# member 3: wider network, extra weight on heavy rain, anti-blur, plus its own per-lead rain factor
.venv/bin/python -m monsoon.train --out weights/members/H --name H_w128 --width 128 --heavy-weight 2 --var-weight 0.1
MONSOON_WEIGHTS=weights/members/H .venv/bin/python -m eval.rain_calibration --target monsoon.rollout:simulate
#   then copy the reported per-lead factor list into weights/members/H/model.json as "tp_factor"
```
Each run writes `model.pt` (weights) and `model.json` (architecture and normalisation) into its `--out` folder.
`--rollouts 1,4,8` sets the chain lengths for fine-tuning, `--heavy-weight` adds rain loss where the truth is above
10 mm/day, and `--var-weight` matches the spatial spread so maps stay sharp. `weights/ensemble.json` lists the member
folders; `MONSOON_WEIGHTS=<folder>` points the model at a single member.

Retraining reproduces the members closely, but not bit for bit: the seed is fixed (0), but CUDA, Apple MPS and CPU
kernels differ slightly.

### Evaluate
```bash
.venv/bin/python -m eval.run --target http://localhost:8000 --split val      # skill, heavy rain, sharpness, shocks
.venv/bin/python -m eval.stress --target http://localhost:8000               # 122 windows, 94 shock cases, 100-day runs
bash tools/sandbox_test.sh                                                   # the server in a locked-down Docker box
.venv/bin/python tools/repo_scan.py                                          # no hardcoded dates or data files
```
`eval.run` scores the model against "repeat yesterday" and climatology on rule-picked event windows and random
windows. `tools/sandbox_test.sh` runs `serve.py` with no network, a read-only repo, 6 GB of RAM and 4 CPUs, then checks
startup time, latency, a 30-day rollout, the zero shock, determinism and peak memory.

### Rebuild the web site or impact thresholds
- Web code (needs Node.js): `(cd dashboard/web && npm ci && npm run build)` rebuilds `dashboard/web/dist/`.
- Impact thresholds from the training years: `.venv/bin/python -m impact.build_params`. To check the impact modules
  on observed validation data: `.venv/bin/python -m impact.sanity`.
- The map images and photos in `dashboard/web/public/` were made once by `dashboard/bake/`, which needs internet.

## Project layout

| Path | What |
|---|---|
| `serve.py` | Model server (`/health`, `/simulate`) |
| `monsoon/` | The model: `rollout.py` (the one entry point), `model.py`, `train.py`, `data.py` (loader), `regions.py` (masks and shocks) |
| `weights/` | The ensemble (`ensemble.json`, one folder per member) and two static fields (land-sea mask, orography) |
| `impact/` | National impact modules (numpy only): heat stress, heavy rain, crop water stress |
| `bridge/` | India-to-street layer: Bengaluru flood and heat, smoke, self-correction, chance maps, people affected; engines in `bridge/engines/` |
| `dashboard/` | Svelte + three.js site (`web/`, built site in `web/dist/`) and its FastAPI backend (`server.py`) |
| `data/` | The weather data (downloaded, not in git) and the Bengaluru city layers (`data/city/`, in git) |
| `eval/` | Evaluation: rule-picked windows, baselines, metrics, stress test |
| `tools/` | Sandbox test, repo scan |
| `extras/` | Population per grid cell (WorldPop 2020) |
| `tests/` | Unit tests on small hand-made arrays |
| `team/` | Interface contract, design notes, and the `monsoon_r1` scoring and validation package (`team/kit/`) |

Deeper documentation: [HLD.md](HLD.md) (system design and flowcharts) and [FEATURES.md](FEATURES.md) (every
dashboard feature).

### City layers
The Bengaluru engines are offline copies of the engines from our earlier India Climate Twin project. Their processed
layers ship in git (`data/city/processed/blr_layers/`, 38 MB): Copernicus elevation, ESA WorldCover 2021 land cover,
BBMP drains, lakes, OpenStreetMap buildings and WorldPop 2020 population, plus the BBMP ward map so place names resolve
offline. `MONSOON_CITY_DATA` points the engines at another folder with the same layout. City heat uses coefficients
fitted on NASA MODIS land-surface temperature over Bengaluru (vegetation cools by 9.3 °C per unit of NDVI; water is
3.7 °C cooler than built ground). Those satellite data are from 2023–24 and never reach the forecast model. Without
`data/city`, every page except the city pages still works, and the city pages say what is missing.

## Limits
- **Coarse grid.** One-degree cells (about 110 km). A cell's rain is an area mean, much smoother than a rain gauge;
  cities, valleys and coasts are not resolved.
- **Daily means only.** No daily maximum or minimum temperature, so afternoon heat peaks are underestimated.
- **Screening models, not full physics.**
  - Heat: a heatwave is a daily mean above the cell's training-years 95th percentile for that time of year (and above
    25 °C). Humid heat is Steadman's apparent temperature, with the dew point estimated from the water-vapour column.
  - Heavy rain: fixed thresholds (10, 20, 50 and 64.5 mm/day, and a 100 mm 3-day total) on cell means.
  - Crops: one soil-water bucket per land cell, a temperature-only evaporation estimate (Hargreaves) and one crop
    coefficient. No soil types, irrigation or crop calendar.
  - The flood engine is not a 2-D hydraulic model, the smoke engine is not a chemistry model, and city heat comes from
    land cover alone.
- **Learned model.** Skill falls with lead time, rare extremes are hard to forecast, and a shock far outside the
  training range may give unrealistic answers.
- **Data period.** Trained on 2005–2017 only; trends after that are not in the training data.

## FAQ

**Is there an open-source digital twin or AI weather model for India?**
Yes. Multiverse of Monsoon is an open-source causal digital twin of India's weather. An ensemble of three small PyTorch
CNNs forecasts temperature, rain, wind, pressure and water vapour on a 1° grid over India, day by day, from three
observed days. The trained weights ship in this repo.

**How do I run a what-if (counterfactual) monsoon or climate simulation?**
Start the model server and the dashboard ([Quick start](#quick-start)), open the Twin page, pick a start day and a
shock (for example "Bay of Bengal 3 °C warmer"), and run. The twin runs the forecast with and without the shock, and
the difference map shows the shock's own effect. You can also call `POST /simulate` with a `perturbation` directly.

**Can a weather forecast model run on a laptop without a GPU or internet?**
Yes. A 10-day forecast takes 0.1–0.15 s on a laptop CPU, fully offline. The model server needs about 210 MB of memory.

**How accurate is it?**
On unseen test years (2020–2021) the day-1 temperature error is 0.76 °C, and the day-1 error is about 30 % smaller than
"repeat yesterday". It catches 61–74 % of days with more than 10 mm of rain. By day 8 its skill falls to the seasonal
average. See [How good is it](#how-good-is-it).

**Can it model urban flooding, heat or air pollution in Indian cities?**
For Bengaluru, yes. The twin's rain drives a 30 m flood engine built on the city's terrain, drains and lakes, plus a
city heat model and a smoke (PM2.5) model. Other cities need their own city layers. See [Limits](#limits).

**What does "causal" mean here?**
The networks use only 3 × 3 convolutions, with no pooling or attention, so a shock cannot jump across the map. On
unseen years 83–95 % of a shock's day-1 effect stays inside the shocked area, and it then spreads day by day, like real
weather. A zero shock gives a bit-identical forecast.

**How do I cite it?**
Use the "Cite this repository" button on GitHub, which reads [CITATION.cff](CITATION.cff).

## Data and credits
- Weather: the yug-monsoon-kit dataset (`india_climate_train.nc`), daily, 2005–2021, 1° grid
- Population: WorldPop
- Terrain: SRTM, GMTED2010 and ETOPO1; Copernicus DEM © DLR and Airbus for Bengaluru
- Satellite imagery and vegetation: NASA EOSDIS GIBS (MODIS NDVI, Blue Marble, VIIRS)
- Land cover, lakes and drains: ESA WorldCover 2021, OpenStreetMap contributors, BBMP through OpenCity
- National outline: Survey of India, through DataMeet (CC BY 4.0)

The code is released under the [Apache License 2.0](LICENSE). The data layers listed above keep their own licences.
