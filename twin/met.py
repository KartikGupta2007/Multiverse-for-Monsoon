"""ERA5 meteorology loader -> (time, lat, lon) Dataset with u10, v10 (m/s), blh (m), t2m/d2m (°C), rh (%)."""
from pathlib import Path

import numpy as np
import xarray as xr

from twin import config


def load_era5(folder: Path) -> xr.Dataset:
    files = sorted(Path(folder).glob("*.nc"))
    if not files:
        config.need(Path(folder) / "*.nc", "Run scripts/download_era5.py (needs CDSAPI_KEY in .env).")
    ds = xr.open_mfdataset(files, combine="by_coords")
    ds = ds.rename({k: v for k, v in {"valid_time": "time", "latitude": "lat", "longitude": "lon"}.items() if k in ds.dims or k in ds.coords})
    ds = ds.drop_vars([v for v in ("number", "expver") if v in ds.variables], errors="ignore")
    out = ds[[v for v in ("u10", "v10", "blh") if v in ds]].sortby("lat").sortby("time")
    if "t2m" in ds and "d2m" in ds:
        t, d = ds["t2m"] - 273.15, ds["d2m"] - 273.15
        out["t2m"], out["d2m"] = t, d
        # Magnus formula
        out["rh"] = (100 * np.exp(17.625 * d / (243.04 + d)) / np.exp(17.625 * t / (243.04 + t))).clip(0, 100)
    return out.load()
