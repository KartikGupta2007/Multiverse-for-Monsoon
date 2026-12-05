# Development

How to retrain the model, evaluate it, rebuild the web site, and find your way around the repo. For setup, see
[Quick start](../README.md#quick-start) in the README.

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
```
Each run writes `model.pt` (weights) and `model.json` (architecture and normalisation) into its `--out` folder.
`--rollouts 1,4,8` sets the chain lengths for fine-tuning, `--heavy-weight` adds rain loss where the truth is above
10 mm/day, and `--var-weight` matches the spatial spread so maps stay sharp. `weights/ensemble.json` lists the member
folders; `MONSOON_WEIGHTS=<folder>` points the model at a single member.

Retraining reproduces the members closely, but not bit for bit: the seed is fixed (0), but CUDA, Apple MPS and CPU
kernels differ slightly.

## Evaluate
```bash
.venv/bin/python -m eval.run --target http://localhost:8000 --split val      # skill, heavy rain, sharpness, shocks
.venv/bin/python -m eval.stress --target http://localhost:8000               # 122 windows, 94 shock cases, 100-day runs
bash tools/sandbox_test.sh                                                   # the server in a locked-down Docker box
.venv/bin/python tools/repo_scan.py                                          # no hardcoded dates or data files
```
`eval.run` scores the model against "repeat yesterday" and climatology on rule-picked event windows and random
windows. `tools/sandbox_test.sh` runs `serve.py` with no network, a read-only repo, 6 GB of RAM and 4 CPUs, then checks
startup time, latency, a 30-day rollout, the zero shock, determinism and peak memory.

To check a running server against the API contract:
```bash
PYTHONPATH=team/kit .venv/bin/python -m monsoon_r1.schema_validator http://localhost:8000
```

## Rebuild the web site, impact thresholds or brand
- Web code (needs Node.js): `(cd dashboard/web && npm ci && npm run build)` rebuilds `dashboard/web/dist/`.
- Impact thresholds from the training years: `.venv/bin/python -m impact.build_params`. To check the impact modules
  on observed validation data: `.venv/bin/python -m impact.sanity`.
- The map images and photos in `dashboard/web/public/` were made once by `dashboard/bake/`, which needs internet.
- The logo, banner and social card are drawn from one run of the twin:
  ```bash
  .venv/bin/python -m tools.brand.field          # run the twin once -> assets/brand/field.npz
  uv run --no-project --with numpy --with scipy --with scikit-image --with fonttools --with brotli \
      --with uharfbuzz python tools/brand/draw.py   # -> assets/brand/*.svg, social.png
  ```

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
| `tools/` | Sandbox test, repo scan, brand generator (`tools/brand/`) |
| `assets/brand/` | Logo, favicon, hero animation, social card |
| `extras/` | Population per grid cell (WorldPop 2020) |
| `tests/` | Unit tests on small hand-made arrays |
| `team/` | Interface contract, design notes, and the `monsoon_r1` scoring and validation package (`team/kit/`) |

Deeper documentation: [HLD.md](../HLD.md) (system design and flowcharts) and [FEATURES.md](../FEATURES.md) (every
dashboard feature).

## City layers
The Bengaluru engines are offline copies of the engines from our earlier India Climate Twin project. Their processed
layers ship in git (`data/city/processed/blr_layers/`, 38 MB): Copernicus elevation, ESA WorldCover 2021 land cover,
BBMP drains, lakes, OpenStreetMap buildings and WorldPop 2020 population, plus the BBMP ward map so place names resolve
offline. `MONSOON_CITY_DATA` points the engines at another folder with the same layout. City heat uses coefficients
fitted on NASA MODIS land-surface temperature over Bengaluru (vegetation cools by 9.3 °C per unit of NDVI; water is
3.7 °C cooler than built ground). Those satellite data are from 2023–24 and never reach the forecast model. Without
`data/city`, every page except the city pages still works, and the city pages say what is missing.
