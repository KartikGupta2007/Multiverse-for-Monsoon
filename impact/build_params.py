"""Build impact/params.npz from the TRAINING years only: small per-cell arrays, never time series.

Usage (from the repo root):  python -m impact.build_params
Keys: lat [32], land [32, 36] bool (regions.mask("india_land")), t2m_p95 [12, 32, 36] K, soil_clim [12, 32, 36] mm.
"""

import numpy as np
import pandas as pd

from monsoon import data as D
from monsoon import regions

from .common import N_SLOTS, PARAMS_PATH, slot_days_mask, slot_of
from .crop import CROP, bucket_step, et0_hargreaves, extraterrestrial_radiation


def build(path=None):
    ds = D.split(D.load(path), "train")
    t2m, tp = ds["t2m"].values.astype(np.float64), ds["tp"].values.astype(np.float64)
    doy = pd.DatetimeIndex(ds["time"].values).day_of_year.to_numpy().astype(float)
    lat = ds["lat"].values.astype(np.float32)
    land = regions.mask("india_land")  # land, orography < 3000 m, India box (no Tibetan plateau)

    # per-cell p95 of daily-mean t2m, pooled over +-15 days around each slot centre, all training years
    win = slot_days_mask(doy)
    t2m_p95 = np.stack([np.percentile(t2m[win[j]], 95, axis=0) for j in range(N_SLOTS)]).astype(np.float32)

    # run the bucket through the training years (one year of spin-up), then average soil water per slot
    s = np.full(t2m.shape[1:], CROP["taw_mm"] / 2)
    soil = np.empty_like(t2m)
    for i in range(len(doy)):
        et0 = et0_hargreaves(t2m[i], extraterrestrial_radiation(lat[:, None], doy[i]))
        s, _ = bucket_step(s, tp[i], et0)
        soil[i] = s
    keep = np.arange(len(doy)) >= 365
    sl = slot_of(doy)
    soil_clim = np.stack([soil[keep & (sl == j)].mean(axis=0) for j in range(N_SLOTS)]).astype(np.float32)

    np.savez(PARAMS_PATH, lat=lat, land=land, t2m_p95=t2m_p95, soil_clim=soil_clim)
    print(f"wrote {PARAMS_PATH}: t2m_p95 {t2m_p95.shape}, soil_clim {soil_clim.shape}, land cells {int(land.sum())}")


if __name__ == "__main__":
    build()
