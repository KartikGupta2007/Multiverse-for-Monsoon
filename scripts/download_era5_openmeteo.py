"""No-key fallback for ERA5 event winds: Open-Meteo archive API (ERA5 reanalysis) on a 0.5° grid.

Writes data/raw/era5/events/<event>/openmeteo_era5_<event>.nc with u10, v10 (m/s), blh (m), dims (time, lat, lon),
the same shape twin.met.load_era5 returns, so smoke hindcasts run without a CDS key.
Usage: .venv/bin/python scripts/download_era5_openmeteo.py [--event delhi_smog_2024 uk_fire_2024] [--step 0.5]
"""
import argparse
import time

import numpy as np
import pandas as pd
import requests
import xarray as xr

from _common import RAW, write_source
from twin import config

API = "https://archive-api.open-meteo.com/v1/archive"
CHUNK = 50  # points per request


def fetch(lats, lons, start, end):
    r = requests.get(API, params={
        "latitude": ",".join(f"{x:.2f}" for x in lats), "longitude": ",".join(f"{x:.2f}" for x in lons),
        "start_date": start, "end_date": end, "models": "era5", "wind_speed_unit": "ms",
        "hourly": "wind_speed_10m,wind_direction_10m,boundary_layer_height"}, timeout=120)
    r.raise_for_status()
    out = r.json()
    return out if isinstance(out, list) else [out]


def main(event, step):
    ev = config.EVENTS[event]
    x0, y0, x1, y1 = config.BBOX[ev["region"]]
    lat = np.round(np.arange(y0, y1 + 1e-6, step), 2)
    lon = np.round(np.arange(x0, x1 + 1e-6, step), 2)
    pts = [(a, b) for a in lat for b in lon]
    folder = RAW / "era5" / "events" / event
    out = folder / f"openmeteo_era5_{event}.nc"
    if out.exists():
        print(f"exists, skip: {out}")
        return
    folder.mkdir(parents=True, exist_ok=True)
    print(f"Open-Meteo ERA5 {event}: {len(pts)} points, {ev['start']}..{ev['end']} -> {out}")
    res = []
    for i in range(0, len(pts), CHUNK):
        chunk = pts[i:i + CHUNK]
        res += fetch([p[0] for p in chunk], [p[1] for p in chunk], ev["start"], ev["end"])
        time.sleep(1.0)
    t = pd.to_datetime(res[0]["hourly"]["time"])
    ws = np.full((len(t), len(lat), len(lon)), np.nan, "float32")
    wd, blh = ws.copy(), ws.copy()
    for (a, b), r in zip(pts, res):
        i, j = int(np.where(lat == a)[0][0]), int(np.where(lon == b)[0][0])
        h = r["hourly"]
        ws[:, i, j] = np.array(h["wind_speed_10m"], dtype="float32")
        wd[:, i, j] = np.array(h["wind_direction_10m"], dtype="float32")
        blh[:, i, j] = np.array(h["boundary_layer_height"], dtype="float32")
    rad = np.deg2rad(wd)  # meteorological: direction the wind blows FROM
    ds = xr.Dataset({"u10": (("time", "lat", "lon"), -ws * np.sin(rad)),
                     "v10": (("time", "lat", "lon"), -ws * np.cos(rad)),
                     "blh": (("time", "lat", "lon"), blh)},
                    coords={"time": t, "lat": lat, "lon": lon})
    ds.to_netcdf(out)
    write_source(folder, API, "ERA5 reanalysis via Open-Meteo archive API (CC BY 4.0)",
                 f"{event}: u10/v10 from wind_speed_10m + wind_direction_10m, blh; {step}° grid, hourly UTC")
    print(f"  wrote {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", nargs="*", default=["delhi_smog_2024", "uk_fire_2024"])
    ap.add_argument("--step", type=float, default=0.5)
    a = ap.parse_args()
    for e in a.event:
        main(e, a.step)
