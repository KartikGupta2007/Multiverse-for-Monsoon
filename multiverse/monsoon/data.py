"""Training and evaluation data (team/CONTRACT.md section 3). Never imported by serve.py or monsoon/rollout.py.

The split years below are the only dates allowed in code (CLAUDE.md rule 7).
"""
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

CHANNELS = ("t2m", "tp", "u10", "v10", "msl", "tcwv")
SPLITS = {"train": (2005, 2017), "val": (2018, 2019), "test": (2020, 2021)}   # inclusive years
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "india_climate_train.nc"


def load(path=None) -> xr.Dataset:
    """dims (time, lat, lon); one float32 variable per channel, physical units, loaded into memory."""
    with xr.open_dataset(path or DEFAULT_PATH) as f:
        ds = f["data"].to_dataset("channel")[list(CHANNELS)].load()
    return ds


def split(ds: xr.Dataset, name: str) -> xr.Dataset:
    a, b = SPLITS[name]
    return ds.sel(time=(ds.time.dt.year >= a) & (ds.time.dt.year <= b))


def to_array(ds: xr.Dataset) -> np.ndarray:
    """float32 [T, 6, 32, 36] in CHANNELS order."""
    return np.stack([ds[c].values for c in CHANNELS], axis=1).astype(np.float32)


def doy_sincos(times) -> np.ndarray:
    """float32 [T, 2] = [sin, cos] of 2*pi*doy/365, doy = 1-based day of year (Jan 1 = 1), as the API sends it."""
    doy = pd.DatetimeIndex(times).day_of_year.to_numpy()
    ang = 2 * np.pi * doy / 365.0
    return np.stack([np.sin(ang), np.cos(ang)], axis=1).astype(np.float32)


def _split_of(times) -> np.ndarray:
    """Split name per day ('' for a year outside every split)."""
    years = pd.DatetimeIndex(times).year.to_numpy()
    out = np.full(len(years), "", dtype=object)
    for name, (a, b) in SPLITS.items():
        out[(years >= a) & (years <= b)] = name
    return out


def windows(arr: np.ndarray, times, n_in: int = 3, n_out: int = 1):
    """All windows of n_in input days + n_out target days that are consecutive and inside one split.

    Returns x [N, n_in, 6, H, W], y [N, n_out, 6, H, W], t_last [N] (datetime64 of the last input day).
    """
    assert n_in >= 1 and n_out >= 1
    t = pd.DatetimeIndex(times).to_numpy()
    n = n_in + n_out
    lab = _split_of(t)
    # link i joins day i and day i+1: no gap, same split
    link = (np.diff(t) == np.timedelta64(1, "D")) & (lab[1:] == lab[:-1]) & (lab[1:] != "")
    # a window starting at s needs links s .. s+n-2
    if len(t) < n:                                                  # np.convolve "valid" swaps its inputs when too short
        starts = np.zeros(0, int)
    else:
        starts = np.nonzero(np.convolve(link.astype(int), np.ones(n - 1, int), mode="valid") == n - 1)[0]
    idx = starts[:, None] + np.arange(n)
    x, y = arr[idx[:, :n_in]], arr[idx[:, n_in:]]
    return x, y, t[starts + n_in - 1]


def static(path=None) -> dict:
    """{"lsm": [32, 36], "orog": [32, 36]} float32 from the dataset (same values as weights/static.npz)."""
    with xr.open_dataset(path or DEFAULT_PATH) as f:
        st = f["static"].values.astype(np.float32)
    return {"lsm": st[0], "orog": st[1]}
