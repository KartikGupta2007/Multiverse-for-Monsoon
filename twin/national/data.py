"""IMD gridded rain (0.25°) + tmax/tmin (1°, regridded) -> one national daily cube."""
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from twin.config import NAT_LAT, NAT_LON, PROCESSED, RAW, need

VARS = ("rain", "tmax", "tmin")
RAW_IMD = RAW / "imd"
CUBE = PROCESSED / "imd_national.nc"
HINT_RAW = ("Run `.venv/bin/python scripts/download_imd.py` (imdlib yearwise layout: "
            "data/raw/imd/rain/<year>.grd, data/raw/imd/tmax/<year>.GRD, data/raw/imd/tmin/<year>.GRD).")
HINT_CUBE = "Build it: `.venv/bin/python -c 'from twin.national.data import build_cube; build_cube()'`."


def _raw_file(var: str, year: int) -> Path:
    # same as imdlib.util.get_filename(..., "yearwise", RAW_IMD) once the <var>/ subdir exists
    return RAW_IMD / var / f"{year}.{'grd' if var == 'rain' else 'GRD'}"


def _regrid(da: xr.DataArray) -> xr.DataArray:
    """Linear 1° -> 0.25° interpolation, NaN-aware (normalized), so coastal cells survive."""
    w = da.notnull().astype("float32")
    num = da.fillna(0).interp(lat=NAT_LAT, lon=NAT_LON)
    den = w.interp(lat=NAT_LAT, lon=NAT_LON)
    return (num / den).where(den > 1e-3)


def _year(year: int) -> xr.Dataset:
    import imdlib
    out = {}
    for var in VARS:
        da = imdlib.open_data(var, year, year, "yearwise", str(RAW_IMD)).get_xarray()[var]  # missing -> NaN by imdlib
        if var == "rain":
            out[var] = da.reindex(lat=NAT_LAT, lon=NAT_LON, method="nearest", tolerance=1e-3)
        else:
            out[var] = _regrid(da)
    land = out["rain"].notnull().any("time")
    return xr.Dataset({v: out[v].where(land).astype("float32") for v in VARS})


def build_cube(start: int = 1990, end: int = 2024) -> Path:
    for year in range(start, end + 1):
        for var in VARS:
            need(_raw_file(var, year), HINT_RAW)
    ds = xr.concat([_year(y) for y in range(start, end + 1)], dim="time")
    ds["rain"].attrs["units"] = "mm/day"
    ds["tmax"].attrs["units"] = ds["tmin"].attrs["units"] = "degC"
    ds.attrs["source"] = "IMD gridded daily (imdlib); tmax/tmin linearly regridded 1° -> 0.25°"
    CUBE.parent.mkdir(parents=True, exist_ok=True)
    ds.to_netcdf(CUBE, encoding={v: {"zlib": True, "complevel": 4, "dtype": "float32"} for v in VARS})
    return CUBE


def load_cube() -> xr.Dataset:
    return xr.open_dataset(need(CUBE, HINT_CUBE))


def load_state(date: str, days: int = 7) -> xr.Dataset:
    end = pd.Timestamp(date)
    ds = load_cube().sel(time=slice(end - pd.Timedelta(days=days - 1), end)).load()
    if ds.sizes["time"] != days:
        raise ValueError(f"Need {days} days ending {end.date()}, cube has {ds.sizes['time']}.")
    return ds


def load_imerg(date: str) -> xr.DataArray:
    """NASA IMERG daily rain (mm) on the national 0.25° grid, aligned to the IMD day `date`.

    IMD day D = 24 h ending 08:30 IST on D, which matches the IMERG UTC day D-1 (corr 0.97 vs 0.81 same-date).
    shortcut: 0.1° -> 0.25° by linear interpolation, not area-mean; fine for assimilation at this scale.
    """
    day = (pd.Timestamp(date) - pd.Timedelta(days=1)).strftime("%Y%m%d")
    files = sorted((RAW / "imerg" / "daily" / day[:4]).glob(f"*3IMERG.{day}-*.nc4"))
    if not files:
        need(RAW / "imerg" / "daily" / day[:4] / f"*{day}*.nc4", "IMERG daily (V07 Final) for that day is missing.")
    da = xr.open_dataset(files[0])["precipitation"].squeeze(drop=True)
    da = da.transpose("lat", "lon") if "lat" in da.dims else da
    out = da.interp(lat=NAT_LAT, lon=NAT_LON).where(land_mask())
    return out.rename("rain").assign_attrs(units="mm/day", source="NASA GPM IMERG V07 Final daily")


def land_mask() -> xr.DataArray:
    return load_cube()["rain"].isel(time=slice(0, 366)).notnull().any("time").rename("land")
