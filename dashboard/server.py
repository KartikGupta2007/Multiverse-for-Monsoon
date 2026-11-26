"""Dashboard backend: the JSON API behind the Svelte site, plus the built site itself (D18).

Run from the repo root:  .venv/bin/uvicorn dashboard.server:app --port 8600     (model server: serve.py on :8000)
Build the site once:   cd dashboard/web && npm ci && npm run build

- The model is reached only through dashboard/client.py (D11); this file never names the model route.
- City engines come from bridge/ (D5, D12). Weather data only from the kit file, 2005-2021 (D14). No LLM (D18).
- Missing data answers 424 with a short public note; paths, URLs and commands stay in the server log.
  Nothing is invented.
- At startup a background thread pre-loads the kit, the city layers and the default flood run (about 15 s).
"""

from __future__ import annotations

import base64
import io
import json
import logging
import threading
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from dashboard import client, config, whatif
from monsoon import data, regions

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=_prewarm, name="prewarm", daemon=True).start()
    yield


app = FastAPI(title="Multiverse of Monsoon dashboard API", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=2000)

CH = ("t2m", "tp", "u10", "v10", "msl", "tcwv")
BLR = (12.97, 77.59)
RECEPTORS = {
    "punjab_delhi": {"Delhi": (77.21, 28.61), "Chandigarh": (76.78, 30.73)},
    "uttarakhand": {"Haldwani": (79.51, 29.22), "Dehradun": (78.03, 30.32)},
}
RAMPS = {
    "flood": ["#6cc6ef", "#2f93dc", "#1b67c4", "#0f449f", "#0a2766"],  # shallow water already a clear blue
    "delta": ["#0d5f86", "#7fc0cf", "#f4f6f2", "#f0a35c", "#b5361f"],
    "ndvi": ["#8a5a24", "#d9b982", "#f4f6f2", "#8fc07a", "#1f6b3a"],
    "heat": ["#2f7f8f", "#9ecb9a", "#f6dc7a", "#f3a12b", "#dd5a24", "#8f1d2c"],
}
BOUNDS = np.array([[180.0, 340.0], [0.0, 800.0], [-60.0, 60.0], [-60.0, 60.0], [85000.0, 110000.0], [0.0, 120.0]])


# ---------------------------------------------------------------- errors
def public_note(e: Exception) -> str:
    """What a visitor sees for missing data: what is missing, never a local path, URL or command."""
    s = str(e)
    if "blr" in s or "city" in s.lower():
        return "The Bengaluru city layers are not installed on this server."
    if "Kit data" in s or "india_climate_train" in s:
        return "The weather data is not installed on this server."
    if isinstance(e, ModuleNotFoundError):
        return "A component this page needs is not installed on this server."
    return "Data for this view is not installed on this server."


@app.exception_handler(FileNotFoundError)
@app.exception_handler(ModuleNotFoundError)
def missing(_: Request, e: Exception):
    log.warning("missing data: %s", e)
    return JSONResponse({"missing": public_note(e)}, status_code=424)


@app.exception_handler(requests.ConnectionError)
@app.exception_handler(requests.Timeout)
def no_model(_: Request, e: Exception):
    log.warning("model server %s not answering: %s", config.SERVER_URL, e)
    return JSONResponse(
        {"missing": "The model server is not answering. Please try again in a moment."}, status_code=424
    )


@app.exception_handler(ValueError)
@app.exception_handler(KeyError)
def bad_value(_: Request, e: Exception):
    return JSONResponse({"detail": str(e).strip("'\"")}, status_code=422)


# ---------------------------------------------------------------- helpers
def b64(a, dtype="<f4") -> str:
    return base64.b64encode(np.ascontiguousarray(np.asarray(a), dtype=dtype).tobytes()).decode()


def num(v, d=3):
    v = float(v)
    return round(v, d) if np.isfinite(v) else None


def raster(z, transform, ramp: str, lo: float, hi: float, hide_below=None, zero_clear=None, how="max") -> dict:
    """30 m city raster -> transparent PNG data URL + corner coordinates (MapLibre image source order)."""
    z = np.asarray(z, dtype="float32")
    s = max(1, int(np.ceil(max(z.shape) / 1100)))
    H, W = z.shape[0] // s * s, z.shape[1] // s * s
    blocks = np.nan_to_num(z[:H, :W]).reshape(H // s, s, W // s, s)
    zc = blocks.max((1, 3)) if how == "max" else blocks.mean((1, 3))
    t = np.clip((zc - lo) / max(hi - lo, 1e-9), 0, 1)
    stops = np.array([[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in RAMPS[ramp]], float)
    xs = np.linspace(0, 1, len(stops))
    rgba = np.zeros((*zc.shape, 4), "uint8")
    for k in range(3):
        rgba[..., k] = np.interp(t, xs, stops[:, k])
    if hide_below is not None:
        rgba[..., 3] = np.where(zc >= hide_below, 185 + 65 * t, 0)  # waterlogging must read over any basemap
    elif zero_clear is not None:
        rgba[..., 3] = np.where(np.abs(zc) < zero_clear, 0, 150 + 100 * np.abs(2 * t - 1))  # small changes stay visible
    else:
        rgba[..., 3] = np.where(np.isfinite(z[:H, :W].reshape(H // s, s, W // s, s).mean((1, 3))), 200, 0)
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG", optimize=True)
    west, north = transform.c, transform.f
    east, south = west + transform.a * W, north + transform.e * H
    return {
        "url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
        "coordinates": [[west, north], [east, north], [east, south], [west, south]],
        "lo": lo,
        "hi": hi,
        "colors": RAMPS[ramp],
    }


def features(gdf, cols, simplify=0.00005) -> dict:
    g = gdf[[c for c in cols if c in gdf] + ["geometry"]].copy()
    g["geometry"] = g.geometry.simplify(simplify)
    return json.loads(g[~g.geometry.is_empty & g.geometry.notna()].to_json())


# ---------------------------------------------------------------- kit data (2005-2021 only, D14)
@lru_cache(1)
def kit():
    """(arr float32 [T, 6, 32, 36], times, lat, lon, lsm)."""
    if not config.DATA_PATH.exists():
        raise FileNotFoundError(
            f"Kit data not found at {config.DATA_PATH}. Download it (team/DATA_REPORT.md section 1) "
            "or set MONSOON_DATA."
        )
    ds = data.load(config.DATA_PATH)
    return (
        data.to_array(ds),
        pd.DatetimeIndex(ds.time.values),
        ds.lat.values,
        ds.lon.values,
        data.static(config.DATA_PATH)["lsm"],
    )


def index_of(date: str) -> int:
    arr, times, *_ = kit()
    i = times.get_indexer([pd.Timestamp(date)])[0]
    if i < 0:
        raise ValueError(f"{date} is not in the kit data ({times[0].date()} to {times[-1].date()})")
    return int(i)


def init_window(date: str):
    """3 consecutive observed days ending at `date` -> (init_states, doy_sincos, index)."""
    arr, times, *_ = kit()
    i = index_of(date)
    if i < 2 or times[i] - times[i - 2] != pd.Timedelta(days=2):
        raise ValueError(f"{date} does not have 3 consecutive observed days before it")
    return arr[i - 2 : i + 1], data.doy_sincos(times[i : i + 1])[0], i


def delta(spec: dict | None, state) -> np.ndarray | None:
    """ShockSpec -> physical delta. 'region' (sensitivity only): t2m + dK over one monsoon.regions mask."""
    if spec is None:
        return None
    if spec["name"] != "region":
        return regions.shock(spec, state)
    d = np.zeros((6,) + state.shape[1:], np.float32)
    d[0][regions.mask(spec["region"])] = float(spec["dK"])
    return d


def shock_area(spec: dict | None):
    if spec is None or spec["name"] == "zero":
        return None
    if spec["name"] == "custom":
        _, _, lat, lon, _ = kit()
        return np.hypot(lat[:, None] - spec["lat"], lon[None, :] - spec["lon"]) <= spec["radius_deg"]
    if spec["name"] == "region":
        return regions.mask(spec["region"])
    return regions.mask("bay_of_bengal" if spec["name"] == "warm_bay" else "arabian_sea")


def describe(spec: dict | None) -> str:
    if spec is None:
        return "no shock"
    if spec["name"] == "warm_bay":
        return f"Bay of Bengal temperature {spec.get('dK', 3.0):+g} K"
    if spec["name"] == "weak_arabian_wind":
        return f"Arabian Sea wind × {spec.get('factor', 0.6):g}"
    if spec["name"] == "zero":
        return "zero shock"
    if spec["name"] == "region":
        return f"{spec['region'].replace('_', ' ')} {spec['dK']:+g} K"
    unit, scale = {
        "t2m": ("K", 1),
        "tp": ("mm/day", 1),
        "u10": ("m/s", 1),
        "v10": ("m/s", 1),
        "msl": ("hPa", 0.01),
        "tcwv": ("kg/m²", 1),
    }[spec["channel"]]
    return (
        f"{spec['channel']} {spec['amplitude'] * scale:+g} {unit} within {spec['radius_deg']:g}° of "
        f"{spec['lat']:.1f}°N {spec['lon']:.1f}°E"
    )


@lru_cache(128)
def call(date: str, steps: int, spec_json: str):
    """One live model call per (start day, steps, shock), cached. spec_json 'null' = Timeline Prime."""
    init, doy, _ = init_window(date)
    spec = json.loads(spec_json)
    roll, ms = client.simulate(config.SERVER_URL, init, doy, steps, delta(spec, init[-1]), timeout=config.TIMEOUT_S)
    return roll, ms


class Run(BaseModel):
    date: str
    steps: int = Field(10, ge=1, le=30)
    shock: dict | None = None
    text: str | None = Field(None, max_length=300)


def resolve(r: Run) -> tuple[str, int, dict | None]:
    """The run's (date, steps, ShockSpec). A sentence wins over the shock controls, as in the old dashboard."""
    spec, steps = r.shock, r.steps
    if r.text and r.text.strip():
        p = whatif.parse(r.text)
        if p is None:
            raise ValueError(f"Not sure what that means. {whatif.HINT}")
        steps = int(p.pop("steps", steps))
        spec = p
    if spec is not None:
        delta(spec, np.ones((6, 32, 36), np.float32))  # validates the spec (unknown name, missing fields)
    return r.date, steps, spec


def runs(r: Run):
    """Prime, Multiverse and zero-shock rollouts for one request, plus everything needed around them."""
    date, steps, spec = resolve(r)
    init, doy, i = init_window(date)
    prime, ms_p = call(date, steps, "null")
    multi, ms_m = call(date, steps, json.dumps(spec, sort_keys=True))
    zero, _ = call(date, steps, json.dumps({"name": "zero"}))
    init_m = init.copy()
    d = delta(spec, init[-1])
    if d is not None:
        init_m[-1] = init_m[-1] + d
    return dict(
        date=date,
        steps=steps,
        spec=spec,
        init=init,
        init_m=init_m,
        doy=doy,
        i=i,
        prime=prime,
        multi=multi,
        zero=zero,
        ms_prime=ms_p,
        ms_multi=ms_m,
    )


@lru_cache(1)
def model_name() -> str:
    return client.health(config.SERVER_URL).get("model_name", "?")


# ---------------------------------------------------------------- status, days, what-if
@app.get("/api/status")
def status():
    try:
        h = client.health(config.SERVER_URL)
    except requests.RequestException:
        h = None
    city = Path(__import__("bridge.engines.config", fromlist=["PROCESSED"]).PROCESSED) / "blr_layers"
    return {
        "model": h,
        "checks": [
            {"name": "Model server", "detail": h["model_name"] if h else "not answering", "ready": bool(h)},
            {"name": "Kit data", "detail": "india_climate_train.nc, 2005–2021", "ready": config.DATA_PATH.exists()},
            {"name": "Bengaluru layers", "detail": "Elevation, land cover, drains, lakes", "ready": city.exists()},
        ],
    }


@app.get("/api/days")
def days():
    from eval.windows import interesting_days

    _, times, lat, lon, _ = kit()
    out = {}
    for split in ("val", "test", "train"):
        out[split] = [
            {
                "type": p["type"],
                "label": p["label"],
                "date": str((pd.Timestamp(p["event_day"]) - pd.Timedelta(days=1)).date()),
            }
            for p in interesting_days(split)
        ]
    return {
        "first": str(times[2].date()),
        "last": str(times[-1].date()),
        "interesting": out,
        "lat": lat.tolist(),
        "lon": lon.tolist(),
    }


class Text(BaseModel):
    text: str = Field(max_length=300)


@app.post("/api/whatif")
def what_if(body: Text):
    p = whatif.parse(body.text)
    if p is None:
        return {"spec": None, "hint": whatif.HINT}
    steps = p.pop("steps", None)
    return {"spec": p, "steps": steps, "describe": describe(p)}


# ---------------------------------------------------------------- twin: Prime vs Multiverse
@app.post("/api/twin")
def twin(r: Run):
    from eval.metrics import shock_response
    from team.kit.monsoon_r1.scoring import rmse_lat

    R = runs(r)
    arr, times, lat, lon, lsm = kit()
    init, prime, multi, steps, i = R["init"], R["prime"], R["multi"], R["steps"], R["i"]
    area = shock_area(R["spec"])
    spread = None
    if area is not None and np.abs(multi - prime).max() > 0:
        s = shock_response(prime, multi, area)
        spread = {"share": s["share_k0"], "dist": s["mean_dist"]}
    truth = None
    j = i + steps
    if j < len(times) and times[j] - times[i] == pd.Timedelta(days=steps):
        obs = arr[i + 1 : j + 1]
        pers = np.repeat(init[-1:], steps, axis=0)
        truth = {
            "obs": b64(obs),
            "rmse_model": [rmse_lat(prime[n], obs[n]).tolist() for n in range(steps)],
            "rmse_persist": [rmse_lat(pers[n], obs[n]).tolist() for n in range(steps)],
        }
    mn, mx = prime.min(axis=(0, 2, 3)), prime.max(axis=(0, 2, 3))
    sd0 = init[-1].std(axis=(1, 2))
    blur = prime[-1].std(axis=(1, 2)) / np.maximum(sd0, 1e-9)
    dq = np.diff(np.concatenate([init[-1:, 5], prime[:, 5]]), axis=0).ravel()
    health = {
        "finite": bool(np.isfinite(prime).all()),
        "min": mn.tolist(),
        "max": mx.tolist(),
        "in_bounds": bool(((mn >= BOUNDS[:, 0]) & (mx <= BOUNDS[:, 1])).all()),
        "blur": blur.tolist(),
        "drift": ((prime.mean(axis=(2, 3)) - init[-1].mean(axis=(1, 2))) / np.maximum(sd0, 1e-9)).tolist(),
        "rain_vs_moisture": num(np.corrcoef(prime[:, 1].ravel(), dq)[0, 1], 2),
    }
    if truth is not None:
        ob = arr[i : j + 1]
        health["rain_vs_moisture_obs"] = num(np.corrcoef(ob[1:, 1].ravel(), np.diff(ob[:, 5], axis=0).ravel())[0, 1], 2)
    return {
        "date": R["date"],
        "steps": steps,
        "spec": R["spec"],
        "describe": describe(R["spec"]),
        "model": model_name(),
        "ms_prime": num(R["ms_prime"], 1),
        "ms_multi": num(R["ms_multi"], 1),
        "zero_max": float(np.abs(R["zero"] - prime).max()),
        "lat": lat.tolist(),
        "lon": lon.tolist(),
        "lsm": b64(lsm),
        "prime": b64(np.concatenate([init[-1:], prime])),
        "multi": b64(np.concatenate([R["init_m"][-1:], multi])),
        "area": b64(area.astype("float32")) if area is not None else None,
        "spread": spread,
        "truth": truth,
        "health": health,
    }


@app.post("/api/impact")
def impact(r: Run):
    from impact import crop_water_stress, heat_stress, heavy_rain

    R = runs(r)
    land = regions.mask("india_land")
    out = {}
    for key, roll, init in (("prime", R["prime"], R["init"]), ("multi", R["multi"], R["init_m"])):
        h, rn, c = heat_stress(roll, init, R["doy"]), heavy_rain(roll), crop_water_stress(roll, init, R["doy"])
        out[key] = {
            "heatwave": (h["heatwave"] & land).sum((1, 2)).tolist(),
            "humid": (h["humid_heat_danger"] & land).sum((1, 2)).tolist(),
            "rain10": rn["rain_gt10"].sum((1, 2)).tolist(),
            "stress": [num(v, 3) for v in np.nanmean(c["stress"], axis=(1, 2))],
            "feels": b64(h["apparent_temp_c"]),
            "acc3": b64(rn["acc3_mm"]),
            "crop": b64(c["stress"]),
        }
    return {"describe": describe(R["spec"]), "steps": R["steps"], **out}


# ---------------------------------------------------------------- science checks
class Dose(Run):
    kind: Literal["warm_bay", "weak_arabian_wind"] = "warm_bay"
    channel: Literal[0, 1] = 0


@app.post("/api/science/dose")
def dose(r: Dose):
    date, steps, _ = resolve(r)
    india = regions.mask("india_land")
    prime, _ = call(date, steps, "null")
    sizes = [0.0, 1.0, 2.0, 3.0, 4.0] if r.kind == "warm_bay" else [1.0, 0.8, 0.6, 0.4, 0.2]
    key = "dK" if r.kind == "warm_bay" else "factor"
    resp = []
    for v in sizes:
        roll = prime if v == sizes[0] else call(date, steps, json.dumps({"name": r.kind, key: v}, sort_keys=True))[0]
        resp.append([float((roll[d, r.channel] - prime[d, r.channel])[india].mean()) for d in range(steps)])
    return {"sizes": sizes, "response": resp}  # response[size][day], physical units (K or mm/day)


class Sens(Run):
    target: str = "central_india"
    day: int = Field(4, ge=1, le=30)
    channel: Literal[0, 1] = 0


@app.post("/api/science/sensitivity")
def sensitivity(r: Sens):
    date, steps, _ = resolve(r)
    day = min(r.day, steps)
    prime, _ = call(date, steps, "null")
    tm = regions.mask(r.target)
    sources = [g for g in regions.REGIONS if g != "india_land"]
    eff = {}
    for g in sources:
        roll, _ = call(date, steps, json.dumps({"name": "region", "region": g, "dK": 2.0}, sort_keys=True))
        eff[g] = float((roll[day - 1, r.channel] - prime[day - 1, r.channel])[tm].mean())
    z = np.full(tm.shape, np.nan, np.float32)
    for g in sorted(sources, key=lambda g: regions.mask(g).sum(), reverse=True):  # small regions drawn last, on top
        z[regions.mask(g)] = eff[g]
    return {"effects": eff, "map": b64(z), "target": b64(tm.astype("float32")), "day": day}


# ---------------------------------------------------------------- observed kit fields (the map page)
@app.get("/api/observed")
def observed(date: str):
    arr, times, lat, lon, lsm = kit()
    i = index_of(date)
    v = arr[i]
    return {
        "date": str(times[i].date()),
        "lat": lat.tolist(),
        "lon": lon.tolist(),
        "fields": b64(v),
        "mean": v.mean(axis=(1, 2)).tolist(),
        "min": v.min(axis=(1, 2)).tolist(),
        "max": v.max(axis=(1, 2)).tolist(),
    }


@app.get("/api/observed/point")
def observed_point(date: str, lat: float, lon: float):
    arr, times, la, lo, _ = kit()
    i = index_of(date)
    a, b = int(np.abs(la - lat).argmin()), int(np.abs(lo - lon).argmin())
    k = slice(max(0, i - 6), i + 1)
    return {
        "lat": float(la[a]),
        "lon": float(lo[b]),
        "time": [str(t.date()) for t in times[k]],
        "values": arr[k, :, a, b].T.tolist(),
    }


# ---------------------------------------------------------------- self-correction and chance maps
class Obs(BaseModel):
    channel: Literal["t2m", "tp", "tcwv"]
    lat: float
    lon: float
    value: float  # physical units


class Assim(Run):
    obs: Obs


@app.post("/api/assimilate")
def assimilate(r: Assim):
    from bridge import sim

    date, steps, _ = resolve(r)
    init, doy, _ = init_window(date)
    prime, _ = call(date, steps, "null")
    fixed_init = sim.assimilate(init, [r.obs.model_dump()])
    fixed, ms = client.simulate(config.SERVER_URL, fixed_init, doy, steps, timeout=config.TIMEOUT_S)
    k = CH.index(r.obs.channel)
    return {
        "ms": num(ms, 1),
        "before": b64(np.concatenate([init[-1:, k], prime[:, k]])),
        "after": b64(np.concatenate([fixed_init[-1:, k], fixed[:, k]])),
    }


@lru_cache(8)
def _chance(date: str, steps: int, spec_json: str) -> dict:
    from bridge import sim

    init, doy, _ = init_window(date)
    d = delta(json.loads(spec_json), init[-1])
    base = init.copy()
    if d is not None:
        base[-1] = base[-1] + d
    e = sim.ensemble(
        lambda a, b, c, p: client.simulate(config.SERVER_URL, a, b, c, p, timeout=config.TIMEOUT_S)[0],
        base,
        doy,
        steps,
        n=10,
    )
    return {"chance": e["chance"]["tp>10mm"], "members": e["members"]}


@app.post("/api/chance")
def chance(r: Run):
    from bridge import sim

    date, steps, spec = resolve(r)
    cp, cm = _chance(date, steps, "null"), _chance(date, steps, json.dumps(spec, sort_keys=True))
    pp = sim.people_affected(cp["members"][0][:, 1] > 10.0)["per_day"]
    pm = sim.people_affected(cm["members"][0][:, 1] > 10.0)["per_day"]
    return {
        "prime": b64(cp["chance"]),
        "multi": b64(cm["chance"]),
        "people_prime": np.asarray(pp).tolist(),
        "people_multi": np.asarray(pm).tolist(),
    }


# ---------------------------------------------------------------- Bengaluru: the twin's own rain, and the flood engine
def city():
    from bridge.city import _city  # one cached city load (about a minute cold) shared with bridge.city

    return _city("blr")[0]


def hydro():
    from bridge.city import _city

    return _city("blr")[1]


@lru_cache(16)
def flood_ensemble(rain: float, hours: float, lake_fill: float = 0.0, n: int = 30):
    from bridge.engines import flood, risk

    return risk.ensemble(
        flood.run, n=n, layers=city(), hydro=hydro(), rain_mm=rain, duration_h=hours, lake_fill=lake_fill
    )


@app.post("/api/city/rain")
def city_rain(r: Run):
    """The twin's rain in Bengaluru's 1-degree cell: 3 input days, then every forecast day (mm/day)."""
    from bridge.city import city_rain_series, lake_fill

    R = runs(r)
    sp, sm = city_rain_series(R["prime"], R["init"]), city_rain_series(R["multi"], R["init_m"])
    return {
        "prime": sp.tolist(),
        "multi": sm.tolist(),
        "steps": R["steps"],
        "describe": describe(R["spec"]),
        "lake_prime": [lake_fill(sp, d) for d in range(1, R["steps"] + 1)],
        "lake_multi": [lake_fill(sm, d) for d in range(1, R["steps"] + 1)],
    }


class CityTwin(Run):
    day: int = Field(1, ge=1, le=30)
    factor: float = Field(1.0, ge=1.0, le=8.0)
    hours: float = Field(5.0, ge=1, le=48)


def _flood_view(rain: float, hours: float, fill: float) -> dict:
    from bridge.engines import risk
    from bridge.engines.flood import HOTSPOT_DEPTH_M

    L = city()
    prob, depth = flood_ensemble(round(rain, 1), hours, round(fill, 2), 10)
    ha = L.cell_area_m2 / 1e4
    exp = risk.exposure(depth, L)
    return {
        "rain_mm": num(rain, 1),
        "lake_fill": num(fill, 2),
        "deep_ha": num(np.nansum(depth > HOTSPOT_DEPTH_M) * ha, 0),
        "likely_ha": num(np.nansum(prob >= 0.5) * ha, 0),
        "max_depth": num(np.nanmax(depth), 2),
        "people": exp["people"],
        "buildings": exp["buildings"],
        "n_hotspots": len(risk.hotspot_clusters(prob, L)),
        "prob": raster(prob, L.transform, "flood", 0, 1, hide_below=0.05),
        "depth": raster(depth, L.transform, "flood", 0, 1.0, hide_below=0.05),
    }


@app.post("/api/city/twin")
def city_twin(r: CityTwin):
    """Day `day` of both timelines through the Bengaluru flood and heat engines (bridge/)."""
    from bridge.city import city_heat, city_rain_series, lake_fill

    R = runs(r)
    day = min(r.day, R["steps"])
    out = {}
    for key, roll, init in (("prime", R["prime"], R["init"]), ("multi", R["multi"], R["init_m"])):
        series = city_rain_series(roll, init)
        f = _flood_view(float(series[2 + day]) * r.factor, r.hours, lake_fill(series, day))
        h = city_heat(roll, init, day)
        f["t_cell_c"] = num(h["t_cell_c"], 2)
        f["hot_people"] = h["hottest_10pct_people"]
        f["heat"] = raster(
            h["t_map_c"],
            h["transform"],
            "heat",
            float(np.nanpercentile(h["t_map_c"], 1)),
            float(np.nanpercentile(h["t_map_c"], 99)),
        )
        out[key] = f
    return {"day": day, "factor": r.factor, "describe": describe(R["spec"]), **out}


# ---------------------------------------------------------------- city tools (flood, risk, lab), engine-driven
@app.get("/api/city/vectors")
def city_vectors():
    from bridge.engines import config as EC

    L = city()
    named = L.assets[L.assets["name"].notna()]
    return {
        "bbox": list(EC.BBOX["blr"]),
        "lakes": features(L.lakes, ["id", "name"]),
        "drains": features(L.drains, ["id", "name", "kind", "width_m"]),
        "assets": features(named, ["name", "type"]),
    }


@app.get("/api/city/flood")
def city_flood(rain: float, hours: float):
    from bridge.engines import risk
    from bridge.engines.flood import HOTSPOT_DEPTH_M

    if not (0 <= rain <= 1000 and 1 <= hours <= 240):
        raise ValueError("rain 0-1000 mm, hours 1-240")
    L = city()
    prob, depth = flood_ensemble(rain, hours)
    hot = risk.hotspot_clusters(prob, L)
    ha = L.cell_area_m2 / 1e4
    dmax = max(float(np.nanpercentile(depth[depth > 0], 99)) if (depth > 0).any() else 0.0, 0.3)
    return {
        "prob": raster(prob, L.transform, "flood", 0, 1, hide_below=0.05),
        "depth": raster(depth, L.transform, "flood", 0, dmax, hide_below=0.05),
        "likely_ha": num(np.nansum(prob >= 0.5) * ha, 0),
        "deep_ha": num(np.nansum(depth > HOTSPOT_DEPTH_M) * ha, 0),
        "max_depth": num(np.nanmax(depth), 2),
        "threshold_m": HOTSPOT_DEPTH_M,
        "n_hotspots": len(hot),
        "hotspots": features(hot, ["area_ha", "max_prob", "lon", "lat", "nearest_asset"], 0.0001),
    }


@app.get("/api/city/assets")
def city_assets(rain: float, hours: float):
    from bridge.engines import risk

    L = city()
    prob, depth = flood_ensemble(rain, hours)
    df = risk.assets_at_risk(prob, depth, L)
    pts = L.assets.geometry.representative_point()
    at = {(n, t): (p.x, p.y) for n, t, p in zip(L.assets["name"], L.assets["type"], pts, strict=False)}
    xy = [at.get((n, t), (None, None)) for n, t in zip(df["name"], df["type"], strict=False)]
    df["lon"], df["lat"] = [p[0] for p in xy], [p[1] for p in xy]
    return json.loads(df.to_json(orient="records"))


class Scenario(BaseModel):
    edits: list[dict] = Field(default=[], max_length=200)
    rain_mm: float = Field(150, ge=0, le=1000)
    duration_h: float = Field(24, ge=1, le=240)


@app.post("/api/scenario/run")
def scenario_run(body: Scenario):
    """Lab: edited Bengaluru vs today's, same storm. Flood (10 storm runs each), surface heat and greenness."""
    from shapely.geometry import shape

    from bridge.engines import flood, heat, land, risk

    L = city()
    edits = [{**e, "geom": shape(e["geom"])} if isinstance(e.get("geom"), dict) else e for e in body.edits]
    L2, notes = land.apply_edits(L, edits)
    kw = dict(n=10, hydro=hydro(), rain_mm=body.rain_mm, duration_h=body.duration_h)
    pb, db = risk.ensemble(flood.run, layers=L, **kw)
    pa, da = risk.ensemble(flood.run, layers=L2, **kw)
    ha = L.cell_area_m2 / 1e4
    lst = heat.lst_delta(L, L2, heat.current_coefs())
    green = np.asarray(L2.ndvi, float) - np.asarray(L.ndvi, float)
    hi = max(float(np.nanpercentile(db, 99.5)), 0.5)
    diff = np.nan_to_num(da) - np.nan_to_num(db)
    maps = {
        "flood_before": raster(db, L.transform, "flood", 0, hi, hide_below=0.05),
        "flood_after": raster(da, L.transform, "flood", 0, hi, hide_below=0.05),
    }
    if np.abs(diff).max() > 0.01:
        # a typical change reads strong, not only the lake bed
        lim = max(float(np.median(np.abs(diff[np.abs(diff) > 0.01]))), 0.05)
        maps["flood_change"] = raster(diff, L.transform, "delta", -lim, lim, zero_clear=0.01, how="mean")
    for key, z, ramp in (("surface_temp", lst, "delta"), ("greenness", green, "ndvi")):
        if np.nanmax(np.abs(z)) > 0.005:
            lim = max(float(np.nanmax(np.abs(z))), 0.05)
            maps[key] = raster(z, L.transform, ramp, -lim, lim, zero_clear=0.005, how="mean")
    edited = np.abs(np.nan_to_num(lst)) > 0.005
    table = [
        {
            "metric": "Area flooded deeper than 0.3 m (ha)",
            "before": num(np.nansum(db > flood.HOTSPOT_DEPTH_M) * ha, 0),
            "after": num(np.nansum(da > flood.HOTSPOT_DEPTH_M) * ha, 0),
        },
        {
            "metric": "Area with a flood chance of 50 % or more (ha)",
            "before": num(np.nansum(pb >= 0.5) * ha, 0),
            "after": num(np.nansum(pa >= 0.5) * ha, 0),
        },
        {"metric": "Deepest water (m)", "before": num(np.nanmax(db), 2), "after": num(np.nanmax(da), 2)},
        {
            "metric": "Surface temperature change where land changed (°C)",
            "before": 0.0,
            "after": num(np.nanmean(lst[edited]), 2) if edited.any() else 0.0,
        },
    ]
    for row in table:
        row["delta"] = None if row["before"] is None or row["after"] is None else round(row["after"] - row["before"], 2)
    return {"maps": maps, "table": table, "notes": notes, "change": changed_area(diff, L.transform, ha)}


class LabText(BaseModel):
    text: str = Field(min_length=1, max_length=500)


@app.post("/api/scenario/parse")
def scenario_parse(body: LabText):
    """Lab "Describe in words": offline rules -> edits, rain and duration (bridge.scenario_text). Anything unclear
    comes back in "rejected" with the question to ask; nothing is guessed."""
    from shapely.geometry import box, mapping

    from bridge import scenario_text
    from bridge.engines import land
    from bridge.engines.config import BBOX

    L, inside = city(), box(*BBOX["blr"])

    def named(kind: str, name: str) -> bool:  # same match as land.apply_edits uses for a named lake or drain
        gdf = L.lakes if kind == "lake" else L.drains
        return bool(gdf["name"].astype(str).str.contains(name, case=False, regex=False).any())

    def place(name: str):
        geom, _ = land.resolve_place(name, L)
        return mapping(geom) if geom is not None and geom.intersects(inside) else None  # never a far-away box

    return scenario_text.to_lab(scenario_text.rules(body.text), named, place)


def changed_area(diff, transform, cell_ha, tol=0.01, s=4) -> dict:
    """Where the mean flood depth moved by more than `tol` m: hectares deeper / shallower, plus an outline and a
    bounding box on a 4x coarser grid (~120 m), so the lab can zoom to the change and ring it on every view."""
    from rasterio import features
    from shapely.geometry import mapping, shape
    from shapely.ops import unary_union

    deeper, shallower = diff > tol, diff < -tol
    out = {
        "deeper_ha": num(deeper.sum() * cell_ha, 0),
        "shallower_ha": num(shallower.sum() * cell_ha, 0),
        "outline": None,
        "bbox": None,
    }
    m = deeper | shallower
    if not m.any():
        return out
    H, W = m.shape[0] // s * s, m.shape[1] // s * s
    mc = m[:H, :W].reshape(H // s, s, W // s, s).any((1, 3)).astype("uint8")
    cells = features.shapes(mc, mask=mc.astype(bool), transform=transform * transform.scale(s))
    polys = [shape(g) for g, v in cells if v]
    g = unary_union(polys).buffer(0.0006).simplify(0.0002)
    out["outline"], out["bbox"] = mapping(g), [round(v, 5) for v in g.bounds]
    return out


# ---------------------------------------------------------------- smoke: manual winds or the twin's own winds
class Wind(BaseModel):
    speed: float = Field(3.0, ge=0.1, le=40)
    dir_deg: float = Field(270, ge=0, le=360)


class Fire(BaseModel):
    lon: float
    lat: float
    area_ha: float = Field(gt=0, le=100_000)
    hours: float = Field(6, ge=1, le=48)
    fuel: Literal["rice_straw", "forest"]


class SmokeReq(BaseModel):
    region: Literal["punjab_delhi", "uttarakhand"]
    fires: list[Fire] = Field(min_length=1, max_length=50)
    wind: Wind = Wind(dir_deg=315)
    blh: float = Field(1000, ge=50, le=5000)
    hours: Literal[24, 48] = 48
    twin: Run | None = None  # if set: the twin's own 10 m winds and a day/night mixing height (bridge.city)
    which: Literal["prime", "multi"] = "multi"
    day: int = Field(1, ge=1, le=30)


@app.post("/api/smoke/run")
def smoke_run(body: SmokeReq):
    from bridge.engines import config as EC
    from bridge.engines import smoke

    sources = [
        {
            "lon": f.lon,
            "lat": f.lat,
            "start_h": 0,
            "duration_h": f.hours,
            "pm25_kg": float(smoke.fire_emission_kg(f.area_ha, **smoke.PRESETS[f.fuel])),
        }
        for f in body.fires
    ]
    bbox = EC.BBOX[body.region]
    night = None
    if body.twin is not None:
        import xarray as xr

        from bridge.city import CITY, _hourly_wind

        R = runs(body.twin)
        wind = _hourly_wind(R[body.which], min(body.day, R["steps"]), body.hours)
        hour = (np.arange(1, body.hours + 1) + 5.5) % 24  # IST
        blh = np.where((hour >= 10) & (hour < 17), CITY["smoke_blh_day_m"], CITY["smoke_blh_night_m"])
        blh_da = xr.DataArray(
            np.broadcast_to(blh[:, None, None], (body.hours, 2, 2)),
            dims=("time", "lat", "lon"),
            coords={"time": wind.time.values[1:], "lat": [bbox[1], bbox[3]], "lon": [bbox[0], bbox[2]]},
        )
        pm = smoke.run(sources, wind, blh_da, bbox, hours=body.hours)
        source = f"the twin's own winds ({'Multiverse' if body.which == 'multi' else 'Timeline Prime'}, day {body.day})"
    else:
        wind = body.wind.model_dump()
        pm = smoke.run(sources, wind, body.blh, bbox, hours=body.hours)
        if body.blh > 300:
            night = smoke.run(sources, wind, 300.0, bbox, hours=body.hours)
        source = "the wind set on this page"

    def at(da, ll):
        return num(da.sel(lon=ll[0], lat=ll[1], method="nearest").mean("time"), 1)

    frames = pm.isel(time=slice(1, None, 2))
    day_mean = pm.isel(time=slice(0, 24)).mean("time").values
    return {
        "w": pm.sizes["lon"],
        "h": pm.sizes["lat"],
        "bbox": list(bbox),
        "n_sources": len(sources),
        "source": source,
        "emitted_kg": num(sum(s["pm25_kg"] for s in sources), 0),
        "hours": [int(i) for i in range(2, 2 * frames.sizes["time"] + 1, 2)],
        "frames": b64(np.clip(frames.values[:, ::-1] * 10, 0, 65535), "<u2"),
        "scale": 0.1,
        "peak": num(pm.max(), 0),
        "receptors": [
            {
                "name": n,
                "lon": ll[0],
                "lat": ll[1],
                "mean": at(pm, ll),
                "night": at(night, ll) if night is not None else None,
                "aqi": num(smoke.aqi_pm25(np.array([at(pm.isel(time=slice(0, 24)), ll)]))[0], 0),
                "series": [num(x, 1) for x in pm.sel(lon=ll[0], lat=ll[1], method="nearest").values],
            }
            for n, ll in RECEPTORS[body.region].items()
        ],
        "aqi": b64(np.round(smoke.aqi_pm25(day_mean.ravel()).reshape(day_mean.shape))[::-1], "<u2"),
    }


# ---------------------------------------------------------------- past: the wettest Bengaluru week in the kit
@lru_cache(1)
def _wettest():
    """By rule, never by date: the 7 days with the most rain in Bengaluru's 1-degree cell, 2005-2021."""
    from bridge.city import cell_of

    arr, times, *_ = kit()
    a, b = cell_of(*BLR)
    rain = pd.Series(arr[:, 1, a, b], index=times)
    week = rain.rolling(7).sum()
    end = week.idxmax()
    return rain.loc[end - pd.Timedelta(days=6) : end]


@app.get("/api/past")
def past(factor: float = 1.0, hours: float = 5.0):
    if not 1 <= factor <= 8:
        raise ValueError("factor 1-8")
    from bridge.city import CITY

    rain = _wettest()
    peak = rain.idxmax()
    prev = rain.loc[:peak].iloc[:-1].sum()
    f = _flood_view(float(rain.max()) * factor, hours, float(np.clip(prev / CITY["lakes_full_after_mm"], 0, 1)))
    return {
        "time": [str(t.date()) for t in rain.index],
        "rain": [num(v, 1) for v in rain.values],
        "peak": str(peak.date()),
        "week_mm": num(rain.sum(), 0),
        "factor": factor,
        **f,
    }


def _prewarm():
    """Load what the first visitor would otherwise wait for. Each step is optional: no city data, no city warm-up."""
    for name, step in (
        ("kit", kit),
        ("city", city),
        ("hydro", hydro),
        ("city vectors", city_vectors),
        ("flood 150 mm / 24 h", lambda: flood_ensemble(150.0, 24.0)),
    ):
        try:
            step()
            log.info("prewarm: %s ready", name)
        except Exception as e:  # missing data or engines: the page reports it when asked
            log.info("prewarm: %s skipped (%s)", name, type(e).__name__)
            if name == "city":
                break


@app.get("/api/{rest:path}")
def unknown(rest: str):
    raise HTTPException(404, f"No such endpoint: /api/{rest}")


DIST = Path(__file__).resolve().parent / "web" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
