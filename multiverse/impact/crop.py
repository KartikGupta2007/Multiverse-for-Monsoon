"""Kharif crop water stress on land cells: a daily soil-water bucket. Screening model, not full physics.

Bucket (FAO-56 style, one layer): each day
    S' = min(S + P, TAW)                     rain in, the excess runs off
    Ks = min(1, S' / ((1 - p) * TAW))        water stress factor (FAO-56 eq. 84 with depletion fraction p)
    AET = Kc * Ks * ET0                      crop water use
    S  = max(S' - AET, 0)
Outputs: stress = 1 - Ks (0 = no stress, 1 = no water left), days_to_wilting = S / (Kc * ET0), the days until the
store is empty if no rain falls and the crop kept using water at the full rate (a lower bound).

ET0: we only have daily-mean t2m, so we use Hargreaves (FAO-56 eq. 52), a temperature-only method:
    ET0 = 0.0023 * 0.408 Ra * (T + 17.8) * sqrt(DTR)      (mm/day; Ra in MJ/m2/day; T in deg C)
with Ra from latitude and day of year (FAO-56 eq. 21) and a fixed climatological diurnal range DTR, because the
data has no daily max/min. Limits: DTR is really lower on cloudy monsoon days and higher before the monsoon, so ET0
is too high on wet days and too low on dry pre-monsoon days; no soil types, irrigation or crop calendar.
The starting soil water is the cell's training-years mean for that time of year (impact/params.npz, soil_clim).
"""
import numpy as np

from .common import T_IDX, TP_IDX, doy_from_sincos, load_params, series_doys, slot_of

# rough: FAO-56 typical values; calibrate TAW with soil maps, Kc with a crop calendar, DTR with IMD Tmax/Tmin.
CROP = {
    "taw_mm": 100.0,      # rough: total available water, 1 m root zone, loam (FAO-56 Table 19 range 70-170 mm)
    "p": 0.5,             # rough: FAO-56 depletion fraction before stress, most field crops
    "kc": 1.05,           # rough: kharif mid-season crop coefficient (rice/maize/cotton ~1.05-1.2)
    "dtr_k": 10.0,        # rough: climatological diurnal temperature range for Hargreaves
    "max_days": 60.0,     # cap for days_to_wilting
}
GSC = 0.0820              # solar constant, MJ/m2/min (FAO-56)


def extraterrestrial_radiation(lat_deg, doy):
    """Ra in MJ/m2/day (FAO-56 eq. 21-25). lat_deg and doy broadcast together."""
    phi = np.radians(np.asarray(lat_deg, dtype=np.float64))
    j = np.asarray(doy, dtype=np.float64)
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    dec = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    return 24 * 60 / np.pi * GSC * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))


def et0_hargreaves(t2m_k, ra):
    """Reference evapotranspiration, mm/day, from daily-mean t2m (K) and Ra (MJ/m2/day)."""
    t = np.asarray(t2m_k, dtype=np.float64) - 273.15
    return np.maximum(0.0023 * 0.408 * ra * (t + 17.8) * np.sqrt(CROP["dtr_k"]), 0.0)


def bucket_step(s, rain, et0):
    """One day of the bucket. Returns (new S, Ks)."""
    taw = CROP["taw_mm"]
    s1 = np.minimum(s + rain, taw)
    ks = np.minimum(1.0, s1 / ((1 - CROP["p"]) * taw))
    return np.maximum(s1 - CROP["kc"] * ks * et0, 0.0), ks


def crop_water_stress(rollout, init_states, doy_sincos, params=None) -> dict:
    """rollout [steps, 6, 32, 36], init_states [3, 6, 32, 36]. Returns [steps, 32, 36] float32 arrays, NaN on sea:
    stress (0-1), days_to_wilting (days, capped), soil_water_mm."""
    p = params or load_params()
    roll, init = np.asarray(rollout, np.float32), np.asarray(init_states, np.float32)
    steps, n_init = roll.shape[0], init.shape[0]
    series = np.concatenate([init, roll])
    doys = series_doys(doy_from_sincos(doy_sincos), n_init, steps)
    lat = p["lat"][:, None]
    s = p["soil_clim"][slot_of(doys[0])].astype(np.float64)
    out = {k: np.full((steps, *s.shape), np.nan, np.float32) for k in ("stress", "days_to_wilting", "soil_water_mm")}
    land = p["land"].astype(bool)
    for i in range(n_init + steps):
        et0 = et0_hargreaves(series[i, T_IDX], extraterrestrial_radiation(lat, doys[i]))
        s, ks = bucket_step(s, series[i, TP_IDX], et0)
        if i >= n_init:
            k = i - n_init
            dtw = np.minimum(s / np.maximum(CROP["kc"] * et0, 1e-6), CROP["max_days"])
            out["stress"][k][land] = (1 - ks)[land]
            out["days_to_wilting"][k][land] = dtw[land]
            out["soil_water_mm"][k][land] = s[land]
    return out
