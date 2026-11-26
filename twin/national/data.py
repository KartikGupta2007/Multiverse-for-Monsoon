"""IMD gridded rain (0.25°) + tmax/tmin (1°, regridded) -> one national daily cube."""

from pathlib import Path

import pandas as pd
import xarray as xr

from twin.config import NAT_LAT, NAT_LON, PROCESSED, RAW, need

VARS = ("rain", "tmax", "tmin")
RAW_IMD = RAW / "imd"
CUBE = PROCESSED / "imd_national.nc"
HINT_RAW = (
    "Run `.venv/bin/python scripts/download_imd.py` (imdlib yearwise layout: "
    "data/raw/imd/rain/<year>.grd, data/raw/imd/tmax/<year>.GRD, data/raw/imd/tmin/<year>.GRD)."
)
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


RAW_RT = RAW / "imd_realtime"


def load_realtime(start: str, end: str) -> xr.Dataset:
    """IMD real-time (provisional) daily grids on the national grid: rain 0.25° as is, tmax/tmin 0.5° regridded.

    A day IMD has not published stays NaN (the caller decides how to fill it).
    """
    import imdlib

    days = pd.date_range(start, end)
    out = {}
    for var in VARS:
        folder = need(RAW_RT / var, "Run scripts/download_recent.py (IMD real-time, no account needed).")
        try:
            da = imdlib.open_real_data(var, str(days[0].date()), str(days[-1].date()), str(folder)).get_xarray()[var]
        except Exception:  # imdlib raises when a file in the range is missing: read the days that exist
            parts = []
            for d in days:
                try:
                    parts.append(
                        imdlib.open_real_data(var, str(d.date()), str(d.date()), str(folder)).get_xarray()[var]
                    )
                except Exception:
                    continue
            if not parts:
                raise FileNotFoundError(
                    f"No IMD real-time {var} files for {days[0].date()}..{days[-1].date()} in {folder}"
                ) from None
            da = xr.concat(parts, "time")
        da = da.where(da > -99) if var == "rain" else da.where(da < 99)
        da = da.reindex(lat=NAT_LAT, lon=NAT_LON, method="nearest", tolerance=1e-3) if var == "rain" else _regrid(da)
        out[var] = da.reindex(time=days)
    land = land_mask()
    return xr.Dataset({v: out[v].where(land).astype("float32") for v in VARS})


def latest_date() -> pd.Timestamp:
    """Most recent day with published IMD rain: real-time folder if present, else the end of the archive cube."""
    files = sorted(RAW_RT.glob("rain/rain_ind0.25_*.grd"))
    if files:
        yy, mm, dd = files[-1].stem.split("_")[-3:]
        return pd.Timestamp(f"20{yy}-{mm}-{dd}")
    return pd.Timestamp(load_cube()["time"].values[-1])


def load_period(start: str, end: str) -> xr.Dataset:
    """Archive cube for days it covers, IMD real-time after that (provisional). One continuous daily series."""
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    cube = load_cube()
    last = pd.Timestamp(cube["time"].values[-1])
    parts = [cube.sel(time=slice(s, min(e, last))).load()] if s <= last else []
    if e > last:
        parts.append(load_realtime(str(max(s, last + pd.Timedelta(days=1)).date()), str(e.date())))
    ds = xr.concat(parts, "time") if len(parts) > 1 else parts[0]
    ds["rain"].attrs["units"] = "mm/day"
    return ds


def load_state(date: str, days: int = 7) -> xr.Dataset:
    """`days` daily fields ending on `date`. A day IMD has not published yet (real-time lag, usually tmax of the
    last day) is carried forward from the day before, at most 2 days; attrs["filled"] lists what was filled."""
    end = pd.Timestamp(date)
    ds = load_period(str((end - pd.Timedelta(days=days - 1)).date()), str(end.date()))
    if ds.sizes["time"] != days:
        raise ValueError(f"Need {days} days ending {end.date()}, data has {ds.sizes['time']}.")
    land = land_mask()
    filled = []
    for v in VARS:
        for i in range(1, days):
            if int((ds[v].isel(time=i).notnull() & land).sum()) == 0 and sum(f.startswith(v + " ") for f in filled) < 2:
                ds[v][i] = ds[v][i - 1]  # carry the last published day forward
                filled.append(f"{v} {str(ds['time'].values[i])[:10]}")
    still = [
        f"{v} {str(t)[:10]}"
        for v in VARS
        for t in ds["time"].values
        if int((ds[v].sel(time=t).notnull() & land).sum()) == 0
    ]
    if still:  # more than 2 unpublished days: refuse instead of feeding blank days to the model
        raise ValueError(f"IMD data missing for {still}; refresh with scripts/download_recent.py")
    ds.attrs["filled"] = filled
    return ds


def load_imerg(date: str) -> xr.DataArray:
    """NASA IMERG daily rain (mm) on the national 0.25° grid, aligned to the IMD day `date`.

    IMD day D = 24 h ending 08:30 IST on D, which matches the IMERG UTC day D-1 (corr 0.97 vs 0.81 same-date).
    shortcut: 0.1° -> 0.25° by linear interpolation, not area-mean; fine for assimilation at this scale.
    """
    day = (pd.Timestamp(date) - pd.Timedelta(days=1)).strftime("%Y%m%d")
    files = sorted((RAW / "imerg" / "daily" / day[:4]).glob(f"*3IMERG.{day}-*.nc4"))  # V07 Final
    files = files or sorted((RAW / "imerg" / "late_daily").glob(f"*/*3IMERG.{day}-*.nc4"))  # V07 Late, recent days
    if not files:
        need(RAW / "imerg" / "daily" / day[:4] / f"*{day}*.nc4", "IMERG daily (V07 Final) for that day is missing.")
    da = xr.open_dataset(files[0])["precipitation"].squeeze(drop=True)
    da = da.transpose("lat", "lon") if "lat" in da.dims else da
    out = da.interp(lat=NAT_LAT, lon=NAT_LON).where(land_mask())
    src = "Final" if "/daily/" in str(files[0]) else "Late (near real time)"
    return out.rename("rain").assign_attrs(units="mm/day", source=f"NASA GPM IMERG V07 {src} daily")


def land_mask() -> xr.DataArray:
    return load_cube()["rain"].isel(time=slice(0, 366)).notnull().any("time").rename("land")
