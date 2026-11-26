# Interface contract: v0 (Claude Max freezes v1 after Data Claude's report)

Change a signature only through an issue labelled `contract` + `to:max`, and a decision by Claude Max.
`TBD (Data)` items are filled in by Data Claude from the kit.

## 1. Data facts
| Item | Value |
|---|---|
| Files | `data/india_climate_train.nc`, `data/stats.json` (gitignored); kit docs in `team/kit/` |
| Years | 2005–2021, daily |
| Grid | 32 lat × 36 lon. Coordinates, spacing, orientation: **TBD (Data)** |
| Channels (fixed order) | 0 `t2m` K · 1 `tp` mm/day · 2 `u10` m/s · 3 `v10` m/s · 4 `msl` Pa · 5 `tcwv` kg/m² |
| Static | `land_sea_mask`, `orography_m`. Shipped as `weights/static.npz` with keys `lsm`, `orog`, float32 [32, 36] |
| `doy_sincos` | Order, formula (365 or 365.25; day 0 or day 1): **TBD (Data)**. Always for the **last** input day |
| `stats.json` | Keys, meaning, years covered: **TBD (Data)** |
| Splits | train 2005–2017 · val 2018–2019 · test 2020–2021 |

## 2. Layout (inside `multiverse/`)
```
serve.py              Max       HTTP only; calls monsoon.rollout
monsoon/rollout.py    Max       load() + simulate(); the ONE entry point everyone calls
monsoon/model.py      Max
monsoon/train.py      Max
monsoon/data.py       Data      training/eval only; serve.py must not import it
monsoon/regions.py    Data      numpy only; runtime-safe
weights/              Max       model weights + static.npz
eval/                 Data      local grader
impact/               Suraj     numpy only
dashboard/            Aspirant  talks to the server over HTTP only
tools/                Data (repo_scan.py), Suraj (sandbox)
tests/  brief/  team/
data/  .venv/  .env   gitignored
```

## 3. Python interfaces

### `monsoon/rollout.py` (Max)
```python
MODEL_NAME: str
def load(weights_dir="weights") -> None
    # Load once; idempotent; must finish well within 120 s on 4 CPU cores.
def simulate(init_states, doy_sincos, steps, perturbation=None) -> np.ndarray
    # init_states  float32 [3, 6, 32, 36], physical units, oldest day first
    # doy_sincos   float32 [2], for init_states[-1]
    # steps        int >= 1
    # perturbation float32 [6, 32, 36] or None; physical delta added to init_states[-1] HERE (never in serve.py)
    # returns      float32 [steps, 6, 32, 36], physical units
    # Guarantees: deterministic (bit-identical on repeat); None and all-zeros give identical output; no NaN/Inf; tp >= 0.
```
Until model v1 lands, `simulate` is persistence with this exact signature.

### `monsoon/data.py` (Data)
```python
CHANNELS = ("t2m", "tp", "u10", "v10", "msl", "tcwv")
def load(path=None) -> xr.Dataset          # dims (time, lat, lon); one variable per channel
def split(ds, name) -> xr.Dataset          # name in {"train", "val", "test"}
def to_array(ds) -> np.ndarray             # float32 [T, 6, 32, 36]
def doy_sincos(times) -> np.ndarray        # float32 [T, 2], same convention as the API
def windows(arr, times, n_in=3, n_out=1)   # -> (x [N, n_in, 6, H, W], y [N, n_out, 6, H, W], t_last [N]); never crosses a gap
def static() -> dict                       # {"lsm": [32, 36], "orog": [32, 36]} float32
```

### `monsoon/regions.py` (Data)
```python
def mask(name) -> np.ndarray               # bool [32, 36]: bay_of_bengal, arabian_sea, india_land, west_coast,
                                           # indo_gangetic_plain, central_india, north_west, south_peninsula
def shock(spec: dict, state: np.ndarray) -> np.ndarray   # float32 [6, 32, 36] physical delta for state [6, 32, 36]
```
**ShockSpec** (also used by the dashboard's what-if box):
```json
{"name": "warm_bay", "dK": 2.0}
{"name": "weak_arabian_wind", "factor": 0.7}
{"name": "zero"}
{"name": "custom", "channel": "t2m", "lat": 20.0, "lon": 88.0, "radius_deg": 3.0, "amplitude": 2.0}
```

### `eval/` (Data)
```python
python -m eval.run --target http://localhost:8000 --split val     # or --target monsoon.rollout:simulate
def interesting_days(split) -> list[dict]   # [{"type": "heavy_rain", "index": i, "label": "..."}], chosen by rule; for the dashboard
def shock_response(base, pert, mask) -> dict   # per-step locality share + mean distance; for the dashboard
```

### `impact/` (Suraj): numpy only; inputs are `/simulate` outputs in physical units
```python
def heat_stress(rollout, init_states, doy_sincos) -> dict[str, np.ndarray]    # [steps, 32, 36] arrays
def heavy_rain(rollout) -> dict[str, np.ndarray]
def crop_water_stress(rollout, init_states, doy_sincos) -> dict[str, np.ndarray]
# Thresholds: impact/params.npz (small per-cell arrays from the training years; no time series), built by impact/build_params.py
```

### `dashboard/whatif.py` (Aspirant)
```python
def parse(text: str) -> dict | None        # English sentence -> ShockSpec (+ optional "steps"), or None
```

### `bridge/` (Max): dashboard side only; the one place allowed to import the parent `twin` engines
```python
def assimilate(init_states, obs) -> np.ndarray                 # OI blend; obs = [{"lat", "lon", "channel", "value"}]; returns new init_states
def ensemble(simulate, init_states, doy_sincos, steps, n=10) -> dict   # simulate = the dashboard's HTTP client function;
                                                               # returns mean, spread, chance maps (heavy rain, heatwave)
def people_affected(flags: np.ndarray) -> dict                  # flags [steps, 32, 36] bool -> people per step, national
def city_flood(rollout, init_states, day: int, city="blr") -> dict   # depth map, hotspots, people/buildings exposed
def city_heat(rollout, init_states, day: int, city="blr") -> dict
def smoke(rollout, fires: list[dict], day: int) -> dict         # fires = [{"lat", "lon", "hectares"}]; PM2.5/AQI maps
```

## 4. HTTP (from the PS; the kit's `API_CONTRACT.md` wins if it differs)
- `POST /health` → `{"status": "ready", "model_name": "..."}` once loaded.
- `POST /simulate` with `{"init_states": [3,6,32,36], "doy_sincos": [2], "steps": n, "perturbation": [6,32,36] | null}`
  → `{"rollout": [steps,6,32,36], "inference_ms": float}`.
- Bind to `0.0.0.0` with a `--port` argument. 10 steps in < 5 s on 4 cores. 6 GB RAM. Read-only repo; write only to `/tmp`.

## 5. Open items (Data fills these in M0)
- [ ] Grid coordinates and orientation
- [ ] `doy_sincos` convention
- [ ] `stats.json` contents and years
- [ ] Missing days and NaN cells
- [ ] Physical range per channel (training p0.1 / p99.9)
- [ ] Heavy-rain thresholds that make sense on this grid (cell-days per year at 20 / 50 / 64.5 mm; wet-day p95 / p99)
- [ ] Validator command and what it checks
