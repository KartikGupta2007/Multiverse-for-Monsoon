# CONTRACT — module interfaces

Every module codes against this file. Change it only when the whole team agrees.
Python 3.12, venv at `.venv/` (`.venv/bin/python`, `.venv/bin/pytest`). Package = `twin/`.

## Conventions
- Coordinates: **EPSG:4326**, lon/lat degrees. Bounding boxes = `(lon_min, lat_min, lon_max, lat_max)` from `twin.config.BBOX`.
- Units: rain **mm**, temperature **°C**, wind **m/s**, BLH **m**, depth **m**, PM2.5 **µg/m³**, area **m²** (UI may show ha).
- Missing data = `np.nan`. Never fill with invented values.
- Paths only via `twin.config` (`RAW`, `PROCESSED`, `MODELS`, `OUTPUTS`). Missing input → `twin.config.need(path, hint)` raises with instructions.
- Credentials only via `twin.config.env("NAME")`.
- **No synthetic data** in training, results or demo. Small hand-made arrays are allowed **only inside `tests/`**.

## National grid
`twin.config.NAT_LAT` (129, 6.5→38.5) × `twin.config.NAT_LON` (135, 66.5→100.0), 0.25°, daily.
Variables: `rain` (mm/day), `tmax`, `tmin` (°C).

## Modules

### `twin.national.data`
```python
build_cube(start=1990, end=2024) -> Path            # raw IMD (imdlib layout) -> PROCESSED/"imd_national.nc"
load_cube() -> xr.Dataset                            # dims (time, lat, lon); vars rain, tmax, tmin
load_state(date: str, days: int = 7) -> xr.Dataset   # last `days` days ending at `date` (inclusive)
land_mask() -> xr.DataArray[bool]                    # (lat, lon) cells with IMD rain data
load_imerg(date: str) -> xr.DataArray                # NASA IMERG rain (mm) on the national grid for IMD day `date`
                                                     # (reads IMERG UTC day date-1: IMD day ends 08:30 IST)
```

### `twin.national.baselines`
```python
persistence(state: xr.Dataset, days: int = 3) -> xr.Dataset   # dims (lead, lat, lon), lead = 1..days
class Climatology:
    fit(cube: xr.Dataset) -> "Climatology"                    # smoothed day-of-year mean
    forecast(dates) -> xr.Dataset                              # dims (lead, lat, lon)
mae(pred, obs) -> float        # NaN-aware, land only
rmse(pred, obs) -> float
skill(mae_model, mae_ref) -> float   # 1 - mae_model / mae_ref
```

### `twin.national.model` / `train` / `forecast` / `evaluate`
```python
# model.py: UNet(in_ch, out_ch, dropout) — GroupNorm + Dropout2d (for MC-dropout)
# train.py: python -m twin.national.train --epochs N --device mps|cuda|cpu  -> MODELS/"unet.pt"
class Forecaster:
    load(path=MODELS/"unet.pt") -> "Forecaster"
    forecast(state: xr.Dataset, days=3, members=10) -> xr.Dataset   # dims (member, lead, lat, lon)
# evaluate.py: python -m twin.national.evaluate -> OUTPUTS/"metrics.csv"
#   columns: var, lead, model, mae, rmse, skill_vs_persistence, skill_vs_climatology
```

### `twin.national.assimilate`
```python
oi_points(xb: xr.DataArray, obs_lon, obs_lat, obs_val, sigma_b, sigma_o, L_km) -> xr.DataArray
oi_gridded(xb: xr.DataArray, y: xr.DataArray, sigma_b, sigma_o, L_cells) -> xr.DataArray
# single obs check: xb=5, y=60, sigma_b=20, sigma_o=10 -> analysis at obs = 49
```

### `twin.land`
```python
@dataclass
class Layers:
    dem: np.ndarray            # m, (H, W)
    lulc: np.ndarray           # uint8, ESA WorldCover codes (10 tree, 20 shrub, 30 grass, 40 crop,
                               #   50 built, 60 bare, 80 water, 90 wetland, 95 mangrove)
    imperv: np.ndarray         # 0..1
    ndvi: np.ndarray           # -1..1
    albedo: np.ndarray         # 0..1
    burned: np.ndarray         # bool
    lake_id: np.ndarray        # int32, 0 = no lake
    transform: affine.Affine   # EPSG:4326
    cell_area_m2: float
    lakes: gpd.GeoDataFrame    # id, name, geometry, storage_depth_m
    drains: gpd.GeoDataFrame   # id, name, kind, geometry, width_m, depth_m, velocity_ms
    assets: gpd.GeoDataFrame   # name, type (underpass|hospital|school|substation|...), geometry
    sources: list[dict]        # emission sources added by edits (factory): lon, lat, pm25_kg_h
    def cn(self) -> np.ndarray # curve number from lulc + imperv + burned

build_city(city="blr") -> Path            # raw DEM/LULC/OSM/OpenCity -> PROCESSED/"blr_layers/"
load_city(city="blr") -> Layers
apply_edits(layers, edits: list[dict]) -> tuple[Layers, list[str]]   # new copy + human-readable notes (Hinglish)
```
Land edit dicts (`geom` = shapely geometry in EPSG:4326 or GeoJSON dict):
```python
{"type": "add_impervious", "pct": 20, "geom": ...optional}
{"type": "build", "kind": "residential"|"factory"|"road", "geom": ..., "pm25_kg_h": 5}   # factory only
{"type": "remove_lake", "id": 5}  # or "name": "Bellandur"; replace_with: "built"
{"type": "narrow_drain", "id": 12, "pct": 30}  # or "name", or "geom" (all drains crossing it)
{"type": "widen_drain", "id": 12, "pct": 30}
{"type": "plant_trees", "geom": ..., "ndvi_add": 0.3}
{"type": "burn", "geom": ...}
{"type": "cool_roof", "albedo_add": 0.3, "geom": ...optional}
```
`build` auto-detects what is underneath (lake / drain / vegetation / open) and adds the matching effect + a note.

### `twin.flood`
```python
runoff_mm(P_mm, cn) -> np.ndarray                    # SCS-CN, Ia = 0.2 S; P=200, CN=80 -> ~139.9
prepare(layers) -> Hydro                             # static: hand, unit (drainage unit id), cached on disk
run(layers, hydro, rain_mm, duration_h) -> np.ndarray   # depth (m), (H, W)
HOTSPOT_DEPTH_M = 0.3
```

### `twin.smoke`
```python
fire_emission_kg(area_ha, fuel_t_ha, combustion, ef_g_kg) -> float      # PM2.5 kg
frp_emission_kg(frp_mw, hours=1.0, ef_g_kg=10.0) -> float              # FRP -> PM2.5 kg
PRESETS = {"rice_straw": {...}, "forest": {...}}
firms_to_sources(df) -> list[dict]                                     # FIRMS csv rows -> sources
run(sources, wind: xr.Dataset | dict, blh, bbox, hours=48, res_deg=0.05, n_per_source=100, seed=0)
    -> xr.DataArray   # pm25 µg/m³, dims (time, lat, lon); wind Dataset has u10, v10 (time, lat, lon)
                       # or dict {"speed": m/s, "dir_deg": from-direction}; blh float or DataArray
aqi_pm25(pm25) -> np.ndarray     # CPCB breakpoints
```
Source dict: `{"lon", "lat", "pm25_kg" (total) or "pm25_kg_h", "start_h": 0, "duration_h": 1}`.

### `twin.heat`
```python
DEFAULT_COEFS                     # rough, flagged until fit_coefs() runs on MODIS LST
fit_coefs(lst, layers) -> dict
lst_delta(before: Layers, after: Layers, coefs=DEFAULT_COEFS) -> np.ndarray     # °C
air_delta(lst_delta, cell_m, coupling=0.3, smooth_m=300) -> np.ndarray          # °C
heat_index(t_c, rh) -> np.ndarray                                              # °C (NWS Rothfusz)
heatwave(tmax, tmax_normal) -> np.ndarray      # 0 none, 1 heatwave, 2 severe (IMD criteria)
```

### `twin.vegetation`
```python
et0_hargreaves(tmax, tmin, lat_deg, doy) -> mm/day
CROPS = {"soybean": {"ky": 0.85, "kc": 1.15}, ...}
crop_season(rain, tmax, tmin, lat_deg, doy0, crop, soil_cap_mm=150) -> {"eta", "etm", "yield_loss"}
yield_loss(ky, eta_sum, etm_sum) -> float     # ky * (1 - eta/etm); soybean 0.6 -> 0.34
angstrom_index(rh, t_c) -> np.ndarray         # < 2.0 = very high fire risk
ndvi_recovery(ndvi_pre, ndvi_burned, days, tau_days=365) -> np.ndarray
```

### `twin.risk`
```python
ensemble(run_fn, n=30, seed=0, rain_spread=0.2, duration_spread=0.25, **base) -> (prob, mean_depth)
assets_at_risk(prob, depth, layers) -> pd.DataFrame   # name, type, prob, depth_m, action
hotspot_clusters(prob, layers, min_prob=0.5) -> gpd.GeoDataFrame
ACTIONS                                               # rules by asset type
```

### `twin.scenario`
```python
validate(edits) -> (ok: list[dict], rejected: list[tuple[dict, str]])
parse_text(text) -> list[dict]           # Anthropic API -> edits JSON (schema validated)
run(edits, base: dict) -> dict           # {"layers", "notes", "flood", "smoke", "heat", "vegetation"}
```
Forcing edit dict:
```python
{"target": "forcing", "var": "rain"|"tmax"|"tmin"|"rh"|"wind_speed"|"wind_dir"|"blh"|"monsoon_onset",
 "op": "set"|"add"|"mul"|"shift_days", "value": float, "where": {...optional}, "when": {"days": 3}}
```
Unsupported variable → rejected with the reason `"This twin does not model: <name>"`.
Land edits never change forcing (scale rule) — `run` adds a note saying so.

### `twin.hindcast`
```python
flood_skill(depth, layers, observed_gdf, radius_m=250, threshold_m=0.3)
    -> {"n_observed", "n_hit", "pod", "flooded_ha", "flooded_frac", "hit": list[bool]}
series_skill(model: pd.Series, obs: pd.Series) -> {"n", "mae", "bias", "r", "peak_lag_h"}
```

### `app/app.py` (Streamlit)
Tabs: National Twin · City Flood Twin · Decision Lab · Smoke & Fire · Risk & Actions · Hindcasts.
If data is missing, the tab shows which file to put where (from the `need()` error) — no fake data.
