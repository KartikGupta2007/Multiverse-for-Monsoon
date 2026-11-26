"""India -> street: the twin's own rollout drives the India Climate Twin engines (same hackathon, decision D4-D6).

- city_flood: rain in the twin's Bengaluru cell -> 30 m flood depth, flood chance, people and buildings exposed.
- city_heat:  the twin's air temperature at the city cell + the city's land-cover heat pattern -> 30 m map.
- smoke:      fires (lat, lon, hectares, fuel) carried by the twin's own 10 m winds -> PM2.5 and CPCB AQI.
Dashboard side only. Never reachable from serve.py or any file that contains the simulate route (D11).
The engines are vendored in bridge/engines (D12). Static city layers (DEM, drains, buildings, population) come
from data/city/processed/blr_layers (shipped in git, D26) or MONSOON_CITY_DATA.
"""

import threading
from functools import lru_cache

import numpy as np
import pandas as pd
import xarray as xr

from monsoon.grid import CHANNELS, LAT, LON

T2M, TP, U10, V10 = (CHANNELS.index(c) for c in ("t2m", "tp", "u10", "v10"))
CITIES = {"blr": (12.97, 77.59)}  # city centre (lat, lon)
# rough: the twin's cell is a 1-degree average; storm rain at a point is higher. local_factor scales cell rain to a
# city storm (1 = no scaling). Calibrate against the Sept 2022 hindcast (cell rain vs the 119 mm gauge day).
CITY = {
    "storm_hours": 5.0,
    "lakes_full_after_mm": 150.0,
    "antecedent_days": 10,
    "heat_coupling": 0.3,
    "smoke_blh_day_m": 1200.0,
    "smoke_blh_night_m": 250.0,
}


def cell_of(lat: float, lon: float) -> tuple[int, int]:
    return int(np.abs(LAT - lat).argmin()), int(np.abs(LON - lon).argmin())


def city_rain_series(rollout, init_states, city="blr") -> np.ndarray:
    """mm/day at the city cell: the 3 input days, then every rollout day."""
    i, j = cell_of(*CITIES[city])
    return np.concatenate([np.asarray(init_states)[:, TP, i, j], np.asarray(rollout)[:, TP, i, j]]).astype(float)


def lake_fill(rain_series: np.ndarray, day: int, n_in: int = 3) -> float:
    """Share of lake storage used before forecast day `day` (1-based): rain of the previous days / lakes-full rain."""
    k = n_in + day - 1  # index of that day in the series
    prev = rain_series[max(0, k - CITY["antecedent_days"]) : k]
    return float(np.clip(prev.sum() / CITY["lakes_full_after_mm"], 0.0, 1.0))


_CITY_LOCK = threading.Lock()


def _city(city: str):
    """(layers, hydrology) for a city, built once. One build at a time: pysheds runs numba parallel code, and two
    threads in it at once abort the whole process (seen on a clean clone: the pre-warm thread and the first request)."""
    with _CITY_LOCK:
        return _city_build(city)


@lru_cache(maxsize=2)
def _city_build(city: str):
    from bridge.engines import flood, land

    L = land.load_city(city)
    return L, flood.prepare(L)


def city_flood(rollout, init_states, day: int, city: str = "blr", local_factor: float = 1.0, n: int = 10) -> dict:
    """Flood on forecast day `day` (1-based) from the twin's rain at the city cell."""
    from bridge.engines import flood, risk

    L, H = _city(city)
    series = city_rain_series(rollout, init_states, city)
    rain = float(series[3 + day - 1]) * local_factor
    fill = lake_fill(series, day)
    depth = flood.run(L, H, rain, CITY["storm_hours"], lake_fill=fill)
    prob, mean = risk.ensemble(
        flood.run, n=n, layers=L, hydro=H, rain_mm=rain, duration_h=CITY["storm_hours"], lake_fill=fill
    )
    exp = risk.exposure(depth, L)
    return {
        "rain_mm": rain,
        "lake_fill": fill,
        "depth": depth,
        "prob": prob,
        "mean_depth": mean,
        "flooded_ha": float(np.nansum(depth > flood.HOTSPOT_DEPTH_M)) * L.cell_area_m2 / 1e4,
        "people": exp["people"],
        "buildings": exp["buildings"],
        "hotspots": risk.hotspot_clusters(prob, L),
        "transform": L.transform,
    }


def city_heat(rollout, init_states, day: int, city: str = "blr") -> dict:
    """30 m air-temperature map (deg C): the twin's daily-mean t2m at the city cell + the land-cover heat pattern."""
    from bridge.engines import heat

    L, _ = _city(city)
    i, j = cell_of(*CITIES[city])
    t_cell = float(np.asarray(rollout)[day - 1, T2M, i, j]) - 273.15
    anom = heat._lst_anom(L, heat.current_coefs())
    pattern = heat.air_delta(anom - np.nanmean(anom), np.sqrt(L.cell_area_m2), coupling=CITY["heat_coupling"])
    t_map = t_cell + pattern
    hot = t_map >= np.nanpercentile(t_map, 90)
    people = None if L.population is None else float(np.nansum(np.asarray(L.population, float)[hot]))
    return {"t_cell_c": t_cell, "t_map_c": t_map, "hottest_10pct_people": people, "transform": L.transform}


def _hourly_wind(rollout, day: int, hours: int) -> xr.Dataset:
    """The twin's daily-mean u10/v10, held constant within each day, as an hourly (time, lat, lon) Dataset."""
    r = np.asarray(rollout)
    days = [min(day - 1 + h // 24, len(r) - 1) for h in range(hours + 1)]
    t = pd.Timestamp(0) + pd.to_timedelta(np.arange(hours + 1), "h")  # relative clock; no calendar dates
    return xr.Dataset(
        {"u10": (("time", "lat", "lon"), r[days, U10]), "v10": (("time", "lat", "lon"), r[days, V10])},
        coords={"time": t, "lat": LAT, "lon": LON},
    )


def smoke(rollout, fires: list[dict], day: int, hours: int = 48, bbox=None, n_per_source: int = 200) -> dict:
    """fires = [{"lat", "lon", "hectares", "fuel": "rice_straw" | "forest"}] lit at the start of forecast day `day`."""
    from bridge.engines import smoke as sm

    srcs = [
        {
            "lon": f["lon"],
            "lat": f["lat"],
            "start_h": 0.0,
            "duration_h": 6.0,
            "pm25_kg": sm.fire_emission_kg(f["hectares"], **sm.PRESETS[f.get("fuel", "rice_straw")]),
        }
        for f in fires
    ]
    if bbox is None:
        lo, la = [f["lon"] for f in fires], [f["lat"] for f in fires]
        bbox = (min(lo) - 4, min(la) - 4, max(lo) + 4, max(la) + 4)
    wind = _hourly_wind(rollout, day, hours)
    hour_ist = (np.arange(1, hours + 1) + 5.5) % 24
    blh = np.where((hour_ist >= 10) & (hour_ist < 17), CITY["smoke_blh_day_m"], CITY["smoke_blh_night_m"])
    blh_da = xr.DataArray(
        np.broadcast_to(blh[:, None, None], (hours, 2, 2)),
        dims=("time", "lat", "lon"),
        coords={"time": wind.time.values[1:], "lat": [bbox[1], bbox[3]], "lon": [bbox[0], bbox[2]]},
    )
    pm = sm.run(srcs, wind, blh_da, bbox, hours=hours, n_per_source=n_per_source)
    daily = pm.coarsen(time=24, boundary="trim").mean()
    return {"pm25_hourly": pm, "pm25_daily": daily, "aqi_daily": sm.aqi_pm25(daily.values), "bbox": bbox}
