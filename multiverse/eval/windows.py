"""Evaluation windows chosen by rule (never by date): 5 event windows per split, mirroring the grader's 5 types, plus
20 random windows (fixed seed). Each window = 3 input days + 10 target days; the event day is the first forecast day.
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from eval.baselines import clim_days
from monsoon import data, regions
from monsoon.grid import HEAVY_RAIN_MM

N_IN, N_OUT, N_RANDOM, SEED = 3, 10, 20, 0
ONSET_MM = 10.0  # west_coast mean rain, 3 days in a row (train years: onset late May to mid June)
HEAVY_MM = HEAVY_RAIN_MM  # the grader's CSI threshold (monsoon/grid.py)
TYPES = ("monsoon_onset", "heavy_rain", "heatwave", "cyclone", "winter_disturbance")


@lru_cache(maxsize=1)
def _ds():
    return data.load()


@lru_cache(maxsize=4)
def split_arrays(split: str):
    """(arr float32 [T, 6, 32, 36], times DatetimeIndex) for one split."""
    s = data.split(_ds(), split)
    return data.to_array(s), pd.DatetimeIndex(s.time.values)


def _valid_last(times) -> np.ndarray:
    """bool [T]: day i can be the last input day (3 days before it and 10 after it, all consecutive)."""
    t = pd.DatetimeIndex(times)
    ok = np.zeros(len(t), bool)
    _, _, t_last = data.windows(np.zeros((len(t), 1), np.float32), t, N_IN, N_OUT)
    ok[np.searchsorted(t.values, t_last)] = True
    return ok


def _pick(score: np.ndarray, allowed: np.ndarray, how: str) -> int | None:
    """Event day index with the best score among allowed days (event day = last input day + 1)."""
    s = np.where(allowed, score, np.nan)
    if np.isnan(s).all():
        return None
    return int(np.nanargmax(s) if how == "max" else np.nanargmin(s))


def event_windows(split: str) -> list[dict]:
    """The 5 rule windows: [{"type", "index" (last input day in the split), "event_day", "label"}]."""
    arr, t = split_arrays(split)
    month = t.month.to_numpy()
    last_ok = _valid_last(t)
    ev_ok = np.r_[False, last_ok[:-1]]  # event day e is allowed if e - 1 is a valid last input day
    anom = arr - clim_days(t)
    land = regions.mask("india_land")
    sea = data.static()["lsm"] <= 0.5
    out = {}

    wc = arr[:, 1][:, regions.mask("west_coast")].mean(axis=1) >= ONSET_MM
    run3 = wc & np.r_[wc[1:], False] & np.r_[wc[2:], False, False]
    cand = np.nonzero(run3 & np.isin(month, [5, 6]) & ev_ok)[0]
    out["monsoon_onset"] = (int(cand[0]) if len(cand) else None, "west_coast rain >= 10 mm/day for 3 days")

    n_heavy = (arr[:, 1] > HEAVY_MM).sum(axis=(1, 2)).astype(float)
    out["heavy_rain"] = (_pick(n_heavy, np.isin(month, [6, 7, 8, 9]) & ev_ok, "max"), "most cells > 10 mm/day, Jun-Sep")

    heat = anom[:, 0][:, land].mean(axis=1)
    out["heatwave"] = (
        _pick(heat, np.isin(month, [3, 4, 5, 6]) & ev_ok, "max"),
        "largest india_land t2m anomaly, Mar-Jun",
    )

    low = arr[:, 4][:, sea].min(axis=1)
    out["cyclone"] = (_pick(low, ~np.isin(month, [6, 7, 8, 9]) & ev_ok, "min"), "lowest sea-cell msl outside Jun-Sep")

    nw = anom[:, 4][:, regions.mask("north_west")].mean(axis=1)
    out["winter_disturbance"] = (
        _pick(nw, np.isin(month, [12, 1, 2]) & ev_ok, "min"),
        "lowest north_west msl anomaly, Dec-Feb",
    )
    res = []
    for typ in TYPES:
        e, rule = out[typ]
        if e is not None:
            res.append({"type": typ, "index": e - 1, "event_day": str(t[e].date()), "label": f"{typ}: {rule}"})
    return res


def random_windows(split: str, n: int = N_RANDOM, seed: int = SEED) -> list[dict]:
    _, t = split_arrays(split)
    idx = np.sort(np.random.default_rng(seed).choice(np.nonzero(_valid_last(t))[0], n, replace=False))
    return [{"type": "random", "index": int(i), "event_day": str(t[i + 1].date()), "label": "random"} for i in idx]


def interesting_days(split: str) -> list[dict]:
    """For the dashboard: the 5 rule windows. "index" is the last input day inside data.split(ds, split);
    init_states = arr[index - 2 : index + 1]."""
    return event_windows(split)


def window_arrays(split: str, index: int):
    """(init_states [3, 6, 32, 36], doy_sincos [2], truth [10, 6, 32, 36], target times) for a window."""
    arr, t = split_arrays(split)
    return (
        arr[index - N_IN + 1 : index + 1],
        data.doy_sincos(t[index : index + 1])[0],
        arr[index + 1 : index + 1 + N_OUT],
        t[index + 1 : index + 1 + N_OUT],
    )
