"""Reference forecasts (persistence, climatology) and NaN-aware scores."""

import numpy as np
import pandas as pd
import xarray as xr
from scipy.ndimage import uniform_filter1d

from twin.config import TRAIN_YEARS

WINDOW_DAYS = 31


def smooth_doy_mean(da: xr.DataArray, window: int = WINDOW_DAYS) -> np.ndarray:
    """Day-of-year mean (index 0 = doy 1, 366 rows) smoothed by a circular moving window; NaN-aware."""
    doy = da["time"].dt.dayofyear.values - 1
    x = np.asarray(da.values)
    s = np.zeros((366,) + x.shape[1:])
    n = np.zeros_like(s)
    for d in np.unique(doy):
        xd = x[doy == d]
        s[d] = np.nansum(xd, axis=0, dtype="float64")
        n[d] = np.isfinite(xd).sum(axis=0)
    s = uniform_filter1d(s, window, axis=0, mode="wrap")
    n = uniform_filter1d(n, window, axis=0, mode="wrap")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan).astype("float32")


def persistence(state: xr.Dataset, days: int = 3) -> xr.Dataset:
    last = state.isel(time=-1, drop=True)
    return xr.concat([last] * days, dim=pd.Index(np.arange(1, days + 1), name="lead"))


class Climatology:
    def fit(self, cube: xr.Dataset) -> "Climatology":
        train = cube.sel(time=slice(f"{TRAIN_YEARS[0]}", f"{TRAIN_YEARS[1]}"))
        self.lat, self.lon = cube["lat"].values, cube["lon"].values
        self.clim = {v: smooth_doy_mean(train[v]) for v in cube.data_vars}
        return self

    def forecast(self, dates) -> xr.Dataset:
        dates = pd.DatetimeIndex(np.atleast_1d(pd.to_datetime(dates)))
        idx = dates.day_of_year.values - 1
        coords = {"lead": np.arange(1, len(dates) + 1), "lat": self.lat, "lon": self.lon}
        ds = xr.Dataset({v: (("lead", "lat", "lon"), c[idx]) for v, c in self.clim.items()}, coords=coords)
        return ds.assign_coords(time=("lead", dates))


def _err(pred, obs) -> np.ndarray:
    e = np.asarray(pred, dtype="float64") - np.asarray(obs, dtype="float64")
    return e[np.isfinite(e)]  # ocean / missing are NaN in obs or pred -> dropped


def mae(pred, obs) -> float:
    return float(np.mean(np.abs(_err(pred, obs))))


def rmse(pred, obs) -> float:
    return float(np.sqrt(np.mean(_err(pred, obs) ** 2)))


def skill(mae_model: float, mae_ref: float) -> float:
    return 1.0 - mae_model / mae_ref
