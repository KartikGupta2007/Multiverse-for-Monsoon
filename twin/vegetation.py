"""Vegetation engine: reference ET, crop water stress -> yield loss, Angström fire danger, NDVI recovery.

Screening model (FAO-33/56 single-Kc bucket), not a crop growth simulator.
"""

import numpy as np

GSC = 0.0820  # MJ m-2 min-1, solar constant (FAO-56)

# rough: FAO-33 seasonal Ky and FAO-56 Table 12 mid-season Kc, used as one Kc for the whole season;
# calibrate with state crop-cut yields (DES) / stage-wise Kc if time permits.
CROPS = {
    "soybean": {"ky": 0.85, "kc": 1.15},
    "rice": {"ky": 1.10, "kc": 1.20},
    "wheat": {"ky": 1.05, "kc": 1.15},
    "maize": {"ky": 1.25, "kc": 1.20},
    "cotton": {"ky": 0.85, "kc": 1.15},
    "groundnut": {"ky": 0.70, "kc": 1.15},
    "sugarcane": {"ky": 1.20, "kc": 1.25},
}


def ra_mj(lat_deg, doy):
    """FAO-56 eq. 21 extraterrestrial radiation, MJ m-2 day-1."""
    phi = np.deg2rad(lat_deg)
    j = np.asarray(doy, float)
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    dec = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    return 24 * 60 / np.pi * GSC * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))


def et0_hargreaves(tmax, tmin, lat_deg, doy):
    """Hargreaves ET0 (mm/day) = 0.0023 (Tmean + 17.8) sqrt(Tmax - Tmin) × 0.408 Ra."""
    tmax, tmin = np.asarray(tmax, float), np.asarray(tmin, float)
    return 0.0023 * ((tmax + tmin) / 2 + 17.8) * np.sqrt(np.clip(tmax - tmin, 0, None)) * 0.408 * ra_mj(lat_deg, doy)


def yield_loss(ky, eta_sum, etm_sum):
    """FAO-33: relative yield loss = Ky (1 - ETa/ETm), clipped to 0..1."""
    return np.clip(ky * (1 - np.asarray(eta_sum, float) / etm_sum), 0.0, 1.0)


def crop_season(rain, tmax, tmin, lat_deg, doy0, crop, soil_cap_mm=150):
    """Daily soil bucket over the season (axis 0 = day). Starts full (sowing after soaking rain)."""
    rain, tmax, tmin = (np.asarray(a, float) for a in (rain, tmax, tmin))
    c = CROPS[crop]
    sm = np.full(rain.shape[1:], float(soil_cap_mm))
    eta, etm = np.zeros_like(rain), np.zeros_like(rain)
    for d in range(rain.shape[0]):
        etm[d] = c["kc"] * et0_hargreaves(tmax[d], tmin[d], lat_deg, (doy0 + d - 1) % 365 + 1)
        sm = np.minimum(sm + rain[d], soil_cap_mm)  # excess above capacity drains / runs off
        eta[d] = np.minimum(etm[d] * np.minimum(1.0, sm / (0.5 * soil_cap_mm)), sm)
        sm = sm - eta[d]
    return {"eta": eta, "etm": etm, "yield_loss": yield_loss(c["ky"], eta.sum(0), etm.sum(0))}


def angstrom_index(rh, t_c):
    """Angström fire danger index I = RH/20 + (27 - T)/10; < 2.0 = very high fire risk."""
    return np.asarray(rh, float) / 20 + (27 - np.asarray(t_c, float)) / 10


def ndvi_recovery(ndvi_pre, ndvi_burned, days, tau_days=365):
    """Exponential return of NDVI from the burned value towards the pre-fire value."""
    pre = np.asarray(ndvi_pre, float)
    return pre - (pre - np.asarray(ndvi_burned, float)) * np.exp(-np.asarray(days, float) / tau_days)
