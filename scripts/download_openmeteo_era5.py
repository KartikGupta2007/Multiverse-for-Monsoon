"""Download ERA5 hourly surface fields from the Open-Meteo archive (no account, no queue) on a 0.25 deg grid.

Same numbers as ERA5 from CDS (checked 2026-11-25 on Bengaluru Aug 2022: BLH, t2m, d2m, wind speed
all corr >= 0.998, mean diffs = rounding). We use this because the CDS queue took 4+ hours per request.
Run:  .venv/bin/python -u scripts/download_openmeteo_era5.py   (from the repo root; safe to re-run)
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd
import xarray as xr
from download_open_data import RAW, source_txt

# region: (lat min, lat max, lon min, lon max, first day, last day). 0.25 deg grid points that cover the
# DATA_SOURCES.md section 1 boxes; event dates from the same section.
REGIONS = {
    "blr": (12.75, 13.25, 77.25, 78.0, "2022-08-25", "2022-09-10"),
    "uttarakhand": (28.75, 31.5, 77.5, 81.0, "2024-04-01", "2024-05-31"),
    "punjab-delhi": (28.0, 33.0, 73.5, 78.0, "2024-10-15", "2024-11-30"),
    # same box and season one year earlier: real 2023 blh, a stand-in until the 2024 CDS blh file arrives
    "uttarakhand_2023": (28.75, 31.5, 77.5, 81.0, "2023-04-01", "2023-05-31"),
}
OM_VARS = {
    "boundary_layer_height": "blh",
    "temperature_2m": "t2m",
    "dew_point_2m": "d2m",
    "wind_speed_10m": "ws10",
    "wind_direction_10m": "wd10",
}
API = "https://archive-api.open-meteo.com/v1/archive"
BATCH = 50  # points per request


def grid(a, b):
    return [round(a + 0.25 * k, 2) for k in range(int(round((b - a) / 0.25)) + 1)]


def fetch(points, start, end):
    q = {
        "latitude": ",".join(f"{a}" for a, _ in points),
        "longitude": ",".join(f"{b}" for _, b in points),
        "elevation": ",".join(["nan"] * len(points)),  # nan = no elevation downscaling: raw ERA5 cell values
        "start_date": start,
        "end_date": end,
        "hourly": ",".join(OM_VARS),
        "models": "era5",
        "wind_speed_unit": "ms",
        "timezone": "UTC",
    }
    url = f"{API}?{urllib.parse.urlencode(q)}"
    for _ in range(90):
        try:
            res = json.load(urllib.request.urlopen(url, timeout=120))
            return res if isinstance(res, list) else [res]
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            print("  rate limit, waiting 60 s", flush=True)  # free tier has per-minute and per-hour caps
            time.sleep(60)
    raise RuntimeError("still rate limited after 90 minutes")


if __name__ == "__main__":
    for region, (la0, la1, lo0, lo1, start, end) in REGIONS.items():
        out = RAW / "era5" / f"openmeteo_era5_{region}_{start.replace('-', '')}_{end.replace('-', '')}.nc"
        if out.exists():
            print("have", out.name)
            continue
        lats, lons = grid(la0, la1), grid(lo0, lo1)
        points = [(a, b) for a in lats for b in lons]
        print(f"{region}: {len(points)} points, {start}..{end}", flush=True)
        times, data = None, {}
        for k in range(0, len(points), BATCH):
            batch = points[k : k + BATCH]
            for (a, b), r in zip(batch, fetch(batch, start, end), strict=False):
                h = r["hourly"]
                if times is None:
                    times = pd.to_datetime(h["time"])
                    data = {
                        v: np.full((len(times), len(lats), len(lons)), np.nan, np.float32) for v in OM_VARS.values()
                    }
                for om, v in OM_VARS.items():
                    data[v][:, lats.index(a), lons.index(b)] = np.array(h[om], dtype=float)
            print(f"  {min(k + BATCH, len(points))}/{len(points)} points", flush=True)
        rad = np.deg2rad(data["wd10"])  # direction the wind comes FROM, so u, v point the other way
        data["u10"], data["v10"] = -data["ws10"] * np.sin(rad), -data["ws10"] * np.cos(rad)
        units = {
            "blh": "m",
            "t2m": "degC",
            "d2m": "degC",
            "ws10": "m s-1",
            "wd10": "degree (from)",
            "u10": "m s-1",
            "v10": "m s-1",
        }
        ds = xr.Dataset(
            {v: (("time", "lat", "lon"), a, {"units": units[v]}) for v, a in data.items()},
            coords={"time": times, "lat": lats, "lon": lons},
            attrs={"source": "ERA5 via Open-Meteo archive API (models=era5, elevation=nan)", "time_zone": "UTC"},
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".part")
        ds.to_netcdf(tmp)
        tmp.rename(out)
        print("got ", out.name, out.stat().st_size // 1024, "KB", flush=True)
    source_txt(
        RAW / "era5",
        f"""
openmeteo_era5_*.nc: ERA5 hourly (0.25 deg) from the Open-Meteo archive API ({API}), models=era5,
elevation=nan (no downscaling), UTC. Regions [lat min, lat max, lon min, lon max, first, last]: {REGIONS}
Variables: blh (m), t2m, d2m (degC), ws10 (m/s), wd10 (deg, from), u10/v10 (m/s, derived from ws10/wd10).
Same values as CDS ERA5 (checked on era5_sfc_blr_20220825_20220831.nc: corr >= 0.998).
GAP: Open-Meteo's ERA5 blh is empty for Jan-Jun 2024, so blh in openmeteo_era5_uttarakhand_* is all NaN.
Use era5_blh_uttarakhand_20240401_20240531.nc (BLH only, from CDS, scripts/download_era5.py) for it.
Until that file arrives: openmeteo_era5_uttarakhand_2023_20230401_20230531.nc has real blh for the same box and
season in 2023.
era5_sfc_blr_20220825_20220831.nc: all variables straight from Copernicus CDS; the reference used for the check.
Licence: Open-Meteo data CC BY 4.0; ERA5: Copernicus licence, cite Hersbach et al. (2023), DOI 10.24381/cds.adbb2d47""",
    )
    print("ALL DONE")
