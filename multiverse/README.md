# Multiverse of Monsoon

A fast digital twin of India's daily weather. From 3 days of state (temperature, rain, wind, pressure, moisture) on a
32 × 36 one-degree grid, it rolls the weather forward day by day ("Timeline Prime"), and replays it with a local shock
such as a warmer Bay of Bengal or a weaker Arabian Sea wind ("Multiverse").

The model server runs offline on a CPU. The impact layers (heat stress, heavy rain, crop water stress) and the dashboard run
on the live output of our own `/simulate`.

## Install
Python 3.11 and [uv](https://docs.astral.sh/uv/). From this folder:
```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/pytest -q                      # all tests should pass
```
On Windows the venv's programs are in `.venv\Scripts\` instead of `.venv/bin/`.

`requirements.txt` is the runtime (server) set: only libraries the grader's sandbox provides. `requirements-dev.txt`
adds what training, evaluation and the tests need.

## Get the data
The provided dataset (`india_climate_train.nc`, 2005–2021 daily, plus `stats.json`) comes from the kit's release page
and goes into `data/` (gitignored, never committed):
```bash
mkdir -p data
gh release download v1.0.0 --repo OfficialAbhinavSingh/yug-monsoon-kit --dir data
(cd data && sha256sum -c --ignore-missing SHA256SUMS.txt)    # macOS: shasum -a 256 -c ...
```
Without `gh`, download `india_climate_train.nc`, `stats.json` and `SHA256SUMS.txt` from
https://github.com/OfficialAbhinavSingh/yug-monsoon-kit/releases/tag/v1.0.0 into `data/`.

Splits are fixed: train 2005–2017, validation 2018–2019, test 2020–2021. Every statistic, threshold and
normalisation comes from the training years only. The validation years only pick checkpoints and ensemble members and
fit the rain factors. The model never uses data from 2022 onward (the optional live mode below feeds the dashboard,
never training).

## Train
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

# score the ensemble (weights/ensemble.json lists the three folders) on the validation years
.venv/bin/python -m eval.run --target monsoon.rollout:simulate --split val
```
Each run writes `model.pt` (weights) and `model.json` (architecture and normalisation, training years only) into its
`--out` folder. Training is in stages: one-step training, then rollout fine-tuning with gradients through several
steps (`--rollouts 1,4,8`), so errors do not drift. `--heavy-weight` adds rain loss where the truth is above 10 mm/day;
`--var-weight` matches the spatial spread so maps stay sharp. The validation years pick each checkpoint.

The shipped model is a small ensemble: `weights/ensemble.json` lists the member folders, and the server averages
their rollouts with fixed equal weights. The trained weights are committed in `weights/`, so you can skip this step.
Retraining reproduces the members closely, but not bit for bit: the seed is fixed (0), but GPU (CUDA), Apple MPS and
CPU kernels differ slightly. `MONSOON_WEIGHTS=<folder>` points the model at one member folder, for scoring a single
member.

## Run the server
```bash
.venv/bin/python serve.py --port 8000        # listens on 0.0.0.0
```
- `POST /health` returns `{"status": "ready", "model_name": ...}` once the model is loaded.
- `POST /simulate` takes `{"init_states": [3,6,32,36], "doy_sincos": [2], "steps": n, "perturbation": [6,32,36] | null}`
  and returns `{"rollout": [steps,6,32,36], "inference_ms": ...}`.
- Channels in order: t2m (K), tp (mm/day), u10 (m/s), v10 (m/s), msl (Pa), tcwv (kg/m²). Always physical units.

## Run the validator
The kit's schema validator (in `team/kit/`), with the server running:
```bash
PYTHONPATH=team/kit .venv/bin/python -m monsoon_r1.schema_validator http://localhost:8000
```
To score the model against "repeat yesterday" and climatology on the validation years (our local grader, built on the
kit's scoring code; the points are our estimate):
```bash
.venv/bin/python -m eval.run --target http://localhost:8000 --split val
```

## Run the sandbox test
Runs `serve.py` in a Docker box like the grader's (no network, read-only repo, write only to `/tmp`, 6 GB RAM,
4 CPUs, only the allowed libraries) and checks it:
```bash
bash tools/sandbox_test.sh
```
It reports the time to `/health` (limit 120 s), the kit validator, the median and max time of 10-step requests (limit
5 s), a 30-step rollout (shape, no NaN/Inf, rain ≥ 0), that a zero shock equals no shock, that the same request
gives the same answer twice, and the peak RAM. The requests use a real 3-day window from `data/`. Without Docker the
same checks run on a plain local server and are marked "NOT sandboxed".

The repo scan (stricter than the grader's: dates, data files, runtime imports, route isolation):
```bash
.venv/bin/python tools/repo_scan.py
```

## Run the dashboard
The dashboard is a web site (Svelte + three.js) with a small FastAPI backend. It needs Node.js for the build.

**Once (needs internet):** install, bake the static map assets, build the site. From this folder:
```bash
uv pip install --python .venv/bin/python -r dashboard/requirements.txt -r bridge/requirements.txt
.venv/bin/python -m dashboard.bake.photos
for s in terrain colour boundary clouds kit; do .venv/bin/python -m dashboard.bake.map $s; done   # one stage per process
.venv/bin/python -m dashboard.bake.city            # optional: needs the city layers (see City extensions)
(cd dashboard/web && npm ci && npm run build)      # bake first: the build copies the baked files into dist/
```
`node_modules/`, `dist/` and the baked files are gitignored; only the commands that rebuild them are committed.

**Run (offline),** in two terminals:
```bash
.venv/bin/python serve.py --port 8000                                                   # the model server
MONSOON_SERVER=http://127.0.0.1:8000 .venv/bin/uvicorn dashboard.server:app --port 8600  # then open http://127.0.0.1:8600
```
Every map comes from a live `/simulate` call; nothing is pre-rendered. The dashboard reaches the model only over HTTP,
through `dashboard/client.py`. `dashboard/DEMO.md` has the 3-minute demo script.

The impact thresholds (`impact/params.npz`) are committed. To rebuild them from the training years:
`.venv/bin/python -m impact.build_params`. To check the impact modules on observed validation data:
`.venv/bin/python -m impact.sanity`.

## City extensions (optional)
The dashboard's **City zoom** page takes the twin's own rollout down to street level: rain in the Bengaluru cell
drives a 30 m flood map with the people and buildings exposed, the cell's air temperature drives a city heat map, and
the twin's winds carry fire smoke (PM2.5 and AQI).

- **Engines.** They live in `bridge/engines/`. They are offline copies of our earlier India Climate Twin engines,
  built in this same hackathon, with no downloaders and no credentials.
- **Dependencies.** On the dashboard machine only, never for the server: `bridge/requirements.txt` (geopandas,
  rasterio, shapely, pysheds and others; included in the install command above).
- **City data.** The static city layers are not in git: DEM, BBMP drains and wards, lakes, OSM buildings, WorldPop
  2020 and WorldCover 2021 land cover. They go in `data/city/` (gitignored; the engines read
  `data/city/processed/blr_layers/`), or point `MONSOON_CITY_DATA` at another folder with the same layout. To
  rebuild the processed layers from `raw/`:
  `.venv/bin/python -c "from bridge.engines.land import build_city; build_city('blr')"`.
- **Heat and vegetation.** City heat uses coefficients fitted on NASA MODIS land-surface temperature
  (`bridge/engines/heat_coefs.json`); without that file it falls back to rough literature coefficients. Vegetation
  comes from the land-cover class defaults.
- **Without the city data,** every other page works as usual; only City zoom needs these layers, and it says what is
  missing.

## Live mode (optional)
The extensions may use recent and live data, always labelled with its source and date on screen (decision D24). The
core model never sees any of it: it is trained on the kit data only and frozen.

- `bridge.live.live_window()` builds today's starting state on the kit grid: the last 3 complete days from ECMWF
  IFS 0.25° via the Open-Meteo API (no key needed), turned into the kit's daily definitions (means of the 00, 06, 12
  and 18 UTC values; rain as the 24-hour total) and the kit's units. The twin then runs from today through
  `/simulate` like any other start.
- It needs internet and caches each day's state for an hour in `data/live/` (gitignored). The server (`serve.py`)
  never needs internet.

## Repo layout
| Path | What |
|---|---|
| `serve.py` | HTTP server for the grader (`/health`, `/simulate`) |
| `monsoon/` | The core: `rollout.py` (the one entry point), `model.py`, `train.py`, `data.py` (loader, training side only), `regions.py` (masks and shocks) |
| `weights/` | `ensemble.json`, one folder per ensemble member in `members/` (`model.pt`, `model.json`), and the two static fields (`static.npz`: land-sea mask, orography) |
| `impact/` | Impact modules (numpy only): heat stress, heavy rain, crop water stress; `params.npz` thresholds |
| `bridge/` | India → street extensions: city flood and heat, smoke, self-correction, ensembles, people affected; the vendored engines are in `bridge/engines/` |
| `dashboard/` | Web dashboard: Svelte + three.js site (`web/`), FastAPI backend (`server.py`, port 8600), bake scripts (`bake/`); the model is reached only through `client.py` (D11) |
| `eval/` | Local grader: rule-picked windows, baselines, metrics |
| `tools/` | Sandbox test, repo scan, population build script |
| `extras/` | Population per grid cell (WorldPop 2020) for the people-affected layer |
| `tests/` | Unit tests (tiny hand-made arrays only) |
| `team/` | Problem statement, plan, interface contract, decision log, the kit's docs and validator |

## Limits
- **Coarse grid.** One-degree cells (about 110 km). A cell's rain is an area mean, much smoother than a rain gauge;
  cities, valleys and coasts are not resolved.
- **Daily means only.** No daily maximum or minimum temperature, so afternoon heat peaks are underestimated.
- **The impact modules are screening models, not full physics.**
  - Heat: a heatwave is a daily mean above the cell's training-years 95th percentile for that time of year (and
    above 25 °C). The humid-heat index is Steadman's apparent temperature, with the dew point estimated from the
    water-vapour column (Reitan 1963), not measured at the surface.
  - Heavy rain: fixed thresholds (10, 20, 50, 64.5 mm/day and a 100 mm 3-day total) on cell means.
  - Crop water stress: one soil-water bucket per land cell with a fixed capacity, a temperature-only evaporation
    estimate (Hargreaves with a fixed diurnal range) and one crop coefficient. No soil types, irrigation or crop
    calendar.
  - Every rough constant sits in one dict per module (`HEAT`, `RAIN`, `CROP`), with a note on where to calibrate it.
- **Learned model.** Skill falls with lead time; rare extremes (cyclones, record rain) are hard to forecast; a shock
  far outside the training range may give unrealistic answers.
- **Data period.** Trained on 2005–2017 only; trends after that are not in the training data.
