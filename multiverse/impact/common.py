"""Shared helpers for the impact modules (numpy only). Inputs are /simulate outputs in physical units.

Day of year convention (team/DATA_REPORT.md §9): doy is 1-based, doy_sincos = [sin, cos] of 2*pi*doy/365,
for the last input day. Rollout step s (0-based) is day doy + s + 1.
"""
from pathlib import Path

import numpy as np

PARAMS_PATH = Path(__file__).resolve().parent / "params.npz"
N_SLOTS = 12          # day-of-year windows for the per-cell thresholds (about one month each)
SLOT_HALF_WIDTH = 15  # days on each side of a slot centre pooled when building the thresholds
T_IDX, TP_IDX, U_IDX, V_IDX, MSL_IDX, TCWV_IDX = range(6)

_cache: dict = {}


def load_params(path=None) -> dict:
    """Per-cell arrays from impact/build_params.py (training years only). Cached after the first call."""
    p = Path(path or PARAMS_PATH)
    if p not in _cache:
        if not p.exists():
            raise FileNotFoundError(f"{p} missing: run `python -m impact.build_params` first")
        with np.load(p) as f:
            _cache[p] = {k: f[k] for k in f.files}
    return _cache[p]


def doy_from_sincos(doy_sincos) -> float:
    """Continuous day of year in (0, 365] from [sin, cos]."""
    s, c = float(doy_sincos[0]), float(doy_sincos[1])
    d = np.arctan2(s, c) * 365.0 / (2 * np.pi) % 365.0
    return 365.0 if d < 1e-6 else d


def slot_of(doy) -> np.ndarray:
    """Slot index 0..N_SLOTS-1 for a day of year (scalar or array). Slot centres sit at (j + 0.5) * 365 / N_SLOTS."""
    return (np.floor(np.asarray(doy, dtype=float) / 365.0 * N_SLOTS) % N_SLOTS).astype(int)


def slot_days_mask(doy: np.ndarray) -> np.ndarray:
    """bool [N_SLOTS, len(doy)]: which days fall within SLOT_HALF_WIDTH of each slot centre (circular year)."""
    centres = (np.arange(N_SLOTS) + 0.5) * 365.0 / N_SLOTS
    d = np.abs(np.asarray(doy, float)[None, :] - centres[:, None])
    return np.minimum(d, 365.0 - d) <= SLOT_HALF_WIDTH


def series_doys(doy_last: float, n_init: int, steps: int) -> np.ndarray:
    """Day of year for the init days (oldest first) followed by every rollout step."""
    k = np.arange(-(n_init - 1), steps + 1)
    return (doy_last + k - 1) % 365.0 + 1.0
