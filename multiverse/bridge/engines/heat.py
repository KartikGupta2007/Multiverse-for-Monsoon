"""Heat engine: land-use change -> LST change -> near-surface air temperature change; heat index; IMD heatwave.

Screening model: linear LST response to surface layers, not an urban canopy / energy-balance model.
"""

import numpy as np
from scipy.ndimage import gaussian_filter

WATER = 80  # ESA WorldCover permanent water

# rough: hot-season daytime LST sensitivities (urban heat island literature); replace with fit_coefs()
# on MODIS/INSAT LST vs the city layers. "water" = water cell vs a fully built cell (imperv 1, ndvi 0, albedo 0).
DEFAULT_COEFS = {
    "ndvi": -10.0,  # °C per unit NDVI
    "imperv": 6.0,  # °C for imperv 0 -> 1
    "albedo": -15.0,  # °C per unit albedo (+0.1 -> -1.5 °C)
    "water": -12.0,  # °C water vs built
    "fitted": False,
}


def current_coefs() -> dict:
    """City heat coefficients fitted on NASA MODIS land-surface temperature (bridge/engines/heat_coefs.json, from
    scripts/calibrate_heat.py; allowed for extensions under D24), else the rough literature DEFAULT_COEFS."""
    import json
    from pathlib import Path

    p = Path(__file__).with_name("heat_coefs.json")
    return json.loads(p.read_text()) if p.exists() else dict(DEFAULT_COEFS)


def _lst_anom(L, c):
    """LST anomaly per cell. Water cells ignore NDVI/imperv/albedo (their temperature is set by evaporation)."""
    water = (L.lulc == WATER) | (np.asarray(getattr(L, "lake_id", 0)) > 0)  # same definition as calibrate_heat.py
    land = c["ndvi"] * L.ndvi + c["imperv"] * L.imperv + c["albedo"] * L.albedo
    return np.where(water, c["imperv"] + c["water"], land)


def fit_coefs(lst, layers):
    """Least squares: LST = b0 + land·(a·ndvi + b·imperv + c·albedo) + w·water. Returns coefs in DEFAULT_COEFS form."""
    water = (layers.lulc == WATER).astype(float)
    land = 1.0 - water
    X = np.stack([np.ones_like(water), land * layers.ndvi, land * layers.imperv, land * layers.albedo, water], -1)
    y = np.asarray(lst, float)
    ok = np.isfinite(y) & np.isfinite(X).all(-1)
    has_water = water[ok].sum() > 0
    X = X[ok] if has_water else X[ok][:, :4]
    beta, *_ = np.linalg.lstsq(X, y[ok], rcond=None)
    # water LST = b0 + w; built reference = b0 + imperv coef -> "water vs built" = w - imperv coef
    return {
        "ndvi": beta[1],
        "imperv": beta[2],
        "albedo": beta[3],
        "water": beta[4] - beta[2] if has_water else DEFAULT_COEFS["water"],
        "fitted": True,
        "n": int(ok.sum()),
    }


def lst_delta(before, after, coefs=DEFAULT_COEFS):
    """LST change (°C) from before -> after Layers."""
    return _lst_anom(after, coefs) - _lst_anom(before, coefs)


def air_delta(lst_delta, cell_m, coupling=0.3, smooth_m=300):
    """Air temperature change (°C) = coupling × Gaussian-smoothed LST change (NaN-aware, zero outside map)."""
    d = np.asarray(lst_delta, float)
    ok = np.isfinite(d)
    s = smooth_m / cell_m
    num = gaussian_filter(np.where(ok, d, 0.0), s, mode="constant")
    den = gaussian_filter(ok.astype(float), s, mode="constant")
    with np.errstate(invalid="ignore", divide="ignore"):
        out = coupling * num / den
    return np.where(ok, out, np.nan)


def heat_index(t_c, rh):
    """NWS heat index (Rothfusz regression + simple low-HI formula + adjustments). In/out °C, rh in %."""
    T = np.asarray(t_c, float) * 1.8 + 32
    RH = np.asarray(rh, float)
    simple = 0.5 * (T + 61.0 + (T - 68.0) * 1.2 + RH * 0.094)
    full = (
        -42.379
        + 2.04901523 * T
        + 10.14333127 * RH
        - 0.22475541 * T * RH
        - 0.00683783 * T**2
        - 0.05481717 * RH**2
        + 0.00122874 * T**2 * RH
        + 0.00085282 * T * RH**2
        - 0.00000199 * T**2 * RH**2
    )
    with np.errstate(invalid="ignore"):
        dry = (RH < 13) & (T >= 80) & (T <= 112)
        full = full - np.where(dry, (13 - RH) / 4 * np.sqrt(np.clip(17 - np.abs(T - 95), 0, None) / 17), 0)
        wet = (RH > 85) & (T >= 80) & (T <= 87)
        full = full + np.where(wet, (RH - 85) / 10 * (87 - T) / 5, 0)
    hi = np.where((simple + T) / 2 >= 80, full, simple)
    return (hi - 32) / 1.8


def heatwave(tmax, tmax_normal):
    """IMD plains criteria: 0 none, 1 heatwave, 2 severe. NaN where tmax is missing."""
    tmax = np.asarray(tmax, float)
    dep = tmax - np.asarray(tmax_normal, float)
    with np.errstate(invalid="ignore"):
        by_dep = np.where(tmax >= 40, np.where(dep >= 6.5, 2, np.where(dep >= 4.5, 1, 0)), 0)
        by_abs = np.where(tmax >= 47, 2, np.where(tmax >= 45, 1, 0))
    return np.where(np.isnan(tmax), np.nan, np.maximum(by_dep, by_abs).astype(float))
