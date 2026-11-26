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


def _pick(score: np.ndarray, allowed: np.ndarray, how: str, k: int = 1, gap: int = 0) -> list[int]:
    """Up to k event day indices, best score first, at least `gap` days apart (event day = last input day + 1)."""
    s = np.where(allowed, score, np.nan).astype(float)
    out = []
    while len(out) < k and not np.isnan(s).all():
        i = int(np.nanargmax(s) if how == "max" else np.nanargmin(s))
        out.append(i)
        s[max(0, i - gap + 1) : i + gap] = np.nan  # gap 0: an empty slice
        s[i] = np.nan
    return out


def event_candidates(split: str) -> dict:
    """{type: (score [T], allowed [T], "max" | "min", rule)}: the rule that defines each of the 5 event types."""
    arr, t = split_arrays(split)
    month = t.month.to_numpy()
    last_ok = _valid_last(t)
    ev_ok = np.r_[False, last_ok[:-1]]  # event day e is allowed if e - 1 is a valid last input day
    anom = arr - clim_days(t)
    land = regions.mask("india_land")
    sea = data.static()["lsm"] <= 0.5
    wc = arr[:, 1][:, regions.mask("west_coast")].mean(axis=1) >= ONSET_MM
    run3 = wc & np.r_[wc[1:], False] & np.r_[wc[2:], False, False]
    jjas = np.isin(month, [6, 7, 8, 9])
    return {
        # the earliest qualifying day ("max" of minus the day index)
        "monsoon_onset": (
            -np.arange(len(t), dtype=float),
            run3 & np.isin(month, [5, 6]) & ev_ok,
            "max",
            "west_coast rain >= 10 mm/day for 3 days",
        ),
        "heavy_rain": (
            (arr[:, 1] > HEAVY_MM).sum(axis=(1, 2)).astype(float),
            jjas & ev_ok,
            "max",
            "most cells > 10 mm/day, Jun-Sep",
        ),
        "heatwave": (
            anom[:, 0][:, land].mean(axis=1),
            np.isin(month, [3, 4, 5, 6]) & ev_ok,
            "max",
            "largest india_land t2m anomaly, Mar-Jun",
        ),
        "cyclone": (arr[:, 4][:, sea].min(axis=1), ~jjas & ev_ok, "min", "lowest sea-cell msl outside Jun-Sep"),
        "winter_disturbance": (
            anom[:, 4][:, regions.mask("north_west")].mean(axis=1),
            np.isin(month, [12, 1, 2]) & ev_ok,
            "min",
            "lowest north_west msl anomaly, Dec-Feb",
        ),
    }


GAPS = {"monsoon_onset": 120}  # one onset per year; other types: separate events at least `gap` days apart


def event_windows(split: str, k: int = 1, gap: int = 15) -> list[dict]:
    """The rule windows: k per type (k=1: the 5 the grader mirrors). [{"type", "index" (last input day in the
    split), "event_day", "label"}]."""
    _, t = split_arrays(split)
    res = []
    for typ, (score, allowed, how, rule) in event_candidates(split).items():
        for e in _pick(score, allowed, how, k, GAPS.get(typ, gap)):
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
