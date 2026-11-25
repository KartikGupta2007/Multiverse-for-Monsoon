"""Hindcast scoring: does the twin catch what really happened?"""
from __future__ import annotations

import math

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import ndimage


def flood_skill(depth: np.ndarray, layers, observed: gpd.GeoDataFrame, radius_m: float = 250,
                threshold_m: float = 0.3) -> dict:
    """Probability of detection for reported flood spots.

    A reported spot counts as a hit if any modelled flooded cell (depth > threshold) lies within radius_m.
    """
    flooded = depth > threshold_m
    r_cells = max(1, int(round(radius_m / np.sqrt(layers.cell_area_m2))))
    yy, xx = np.ogrid[-r_cells:r_cells + 1, -r_cells:r_cells + 1]
    near = ndimage.binary_dilation(flooded, structure=(xx**2 + yy**2) <= r_cells**2)
    inv = ~layers.transform
    hits = []
    for g in observed.to_crs("EPSG:4326").geometry:
        c, r = inv * (g.centroid.x, g.centroid.y)
        r, c = math.floor(r), math.floor(c)
        inside = 0 <= r < near.shape[0] and 0 <= c < near.shape[1]
        hits.append(bool(inside and near[r, c]))
    n_hit = int(np.sum(hits))
    return {
        "n_observed": len(hits),
        "n_hit": n_hit,
        "pod": n_hit / len(hits) if hits else float("nan"),
        "flooded_ha": float(flooded.sum() * layers.cell_area_m2 / 1e4),
        "flooded_frac": float(flooded.mean()),
        "hit": hits,
    }


def series_skill(model: pd.Series, obs: pd.Series) -> dict:
    """Station time-series agreement (e.g. PM2.5): MAE, bias, correlation, peak timing error (h)."""
    df = pd.concat({"m": model, "o": obs}, axis=1).dropna()
    if len(df) < 3:
        return {"n": len(df), "mae": float("nan"), "bias": float("nan"), "r": float("nan"), "peak_lag_h": float("nan")}
    lag = (df["m"].idxmax() - df["o"].idxmax())
    return {
        "n": len(df),
        "mae": float((df["m"] - df["o"]).abs().mean()),
        "bias": float((df["m"] - df["o"]).mean()),
        "r": float(df["m"].corr(df["o"])),
        "peak_lag_h": float(lag / pd.Timedelta("1h")) if isinstance(lag, pd.Timedelta) else float(lag),
    }
