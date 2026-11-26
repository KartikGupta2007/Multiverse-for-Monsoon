"""Smoke engine: fire emission -> Lagrangian particles in the wind -> PM2.5 (µg/m³) -> CPCB AQI.

Screening model (puff/particle dispersion with a well-mixed boundary layer), not WRF-Chem.
"""

import numpy as np
import pandas as pd
import xarray as xr

R_EARTH = 6_371_000.0  # m
M_PER_DEG = R_EARTH * np.pi / 180.0
KG_DM_PER_MJ = 0.368  # Wooster et al. 2005: dry matter burned per MJ fire radiative energy

# rough: fuel load, combustion completeness, PM2.5 emission factor (Andreae 2019 / IARI crop-residue burning surveys);
# calibrate against CPCB PM2.5 for Delhi Nov 2024 and Uttarakhand Apr-May 2024.
PRESETS = {
    "rice_straw": {"fuel_t_ha": 6.0, "combustion": 0.8, "ef_g_kg": 10.0},
    "forest": {"fuel_t_ha": 8.0, "combustion": 0.4, "ef_g_kg": 13.0},  # chir-pine litter surface fire
}

# rough: dispersion constants; calibrate K_h / tau against CPCB station time series.
PARAMS = {
    "k_h_m2_s": 2000.0,  # horizontal eddy diffusivity
    "tau_h": 48.0,  # first-order PM2.5 loss (deposition + washout) e-folding time
    "blh_min_m": 50.0,  # floor so very shallow night BLH does not blow up concentration
}
SUBSTEPS = 4  # per hour


def fire_emission_kg(area_ha, fuel_t_ha, combustion, ef_g_kg):
    """PM2.5 kg = area (ha) × fuel (t/ha → kg) × combustion × EF (g/kg → kg/kg)."""
    return area_ha * fuel_t_ha * 1000.0 * combustion * ef_g_kg / 1000.0


def frp_emission_kg(frp_mw, hours=1.0, ef_g_kg=10.0):
    """FRP (MW) × time → FRE (MJ) → dry matter (0.368 kg/MJ) → PM2.5 kg."""
    fre_mj = np.asarray(frp_mw, dtype=float) * hours * 3600.0
    return fre_mj * KG_DM_PER_MJ * ef_g_kg / 1000.0


def firms_to_sources(df):
    """NASA FIRMS rows (latitude, longitude, acq_date, acq_time HHMM UTC, frp, confidence) -> source dicts."""
    hhmm = df["acq_time"].astype(int)
    t = pd.to_datetime(df["acq_date"]) + pd.to_timedelta(hhmm // 100, "h") + pd.to_timedelta(hhmm % 100, "min")
    start_h = (t - t.min()).dt.total_seconds() / 3600.0
    kg = frp_emission_kg(df["frp"].to_numpy(float), 1.0)
    return [
        {
            "lon": float(lon),
            "lat": float(lat),
            "pm25_kg": float(m),
            "start_h": float(s),
            "duration_h": 1.0,
            "confidence": c,
        }
        for lon, lat, m, s, c in zip(df["longitude"], df["latitude"], kg, start_h, df["confidence"], strict=False)
    ]


def _wind_fn(wind):
    """Return f(t_h, lon, lat) -> (u, v) m/s, with t_h hours since run start."""
    if isinstance(wind, dict):
        d = np.deg2rad(wind["dir_deg"])  # direction wind blows FROM
        u, v = -wind["speed"] * np.sin(d), -wind["speed"] * np.cos(d)
        return lambda t, lon, lat: (np.full_like(lon, u), np.full_like(lon, v))

    w = wind[["u10", "v10"]].sortby("lat").sortby("lon")
    lons, lats = w["lon"].values, w["lat"].values
    th = (w["time"].values - w["time"].values[0]) / np.timedelta64(1, "h")
    U, V = w["u10"].values, w["v10"].values

    def bilinear(F, k, fx, fy):
        x0 = np.clip(np.floor(fx).astype(int), 0, len(lons) - 2) if len(lons) > 1 else np.zeros_like(fx, int)
        y0 = np.clip(np.floor(fy).astype(int), 0, len(lats) - 2) if len(lats) > 1 else np.zeros_like(fy, int)
        x1, y1 = np.minimum(x0 + 1, len(lons) - 1), np.minimum(y0 + 1, len(lats) - 1)
        ax, ay = fx - x0, fy - y0
        return (1 - ay) * ((1 - ax) * F[k, y0, x0] + ax * F[k, y0, x1]) + ay * (
            (1 - ax) * F[k, y1, x0] + ax * F[k, y1, x1]
        )

    def f(t, lon, lat):
        ft = np.interp(t, th, np.arange(len(th)))
        k0 = int(np.floor(ft))
        k1 = min(k0 + 1, len(th) - 1)
        a = ft - k0
        fx, fy = np.interp(lon, lons, np.arange(len(lons))), np.interp(lat, lats, np.arange(len(lats)))
        u = (1 - a) * bilinear(U, k0, fx, fy) + a * bilinear(U, k1, fx, fy)
        v = (1 - a) * bilinear(V, k0, fx, fy) + a * bilinear(V, k1, fx, fy)
        return u, v

    return f


def run(sources, wind, blh, bbox, hours=48, res_deg=0.05, n_per_source=100, seed=0):
    """Release particles from each source, advect + diffuse + decay hourly, bin to PM2.5 µg/m³ (time, lat, lon)."""
    rng = np.random.default_rng(seed)
    lon_min, lat_min, lon_max, lat_max = bbox
    nx, ny = round((lon_max - lon_min) / res_deg), round((lat_max - lat_min) / res_deg)
    lon_edges, lat_edges = lon_min + res_deg * np.arange(nx + 1), lat_min + res_deg * np.arange(ny + 1)
    lon_c, lat_c = (lon_edges[:-1] + lon_edges[1:]) / 2, (lat_edges[:-1] + lat_edges[1:]) / 2
    cell_m2 = (M_PER_DEG * res_deg) ** 2 * np.cos(np.deg2rad(lat_c))[:, None] * np.ones(nx)

    # Particles: position, mass (kg), release time (h). Released evenly across each source's duration.
    n = n_per_source
    plon, plat, mass, t_rel = [], [], [], []
    for s in sources:
        start = s.get("start_h", 0.0)
        if "pm25_kg" in s:
            dur = s.get("duration_h", 1.0)
            total = s["pm25_kg"]
        else:  # rate source (e.g. factory): continuous for the rest of the run unless duration given
            dur = s.get("duration_h", hours - start)
            total = s["pm25_kg_h"] * dur
        plon.append(np.full(n, s["lon"], float))
        plat.append(np.full(n, s["lat"], float))
        mass.append(np.full(n, total / n))
        t_rel.append(start + dur * (np.arange(n) + 0.5) / n)
    plon, plat, mass, t_rel = (np.concatenate(a) if a else np.zeros(0) for a in (plon, plat, mass, t_rel))

    wind_at = _wind_fn(wind)
    if isinstance(wind, xr.Dataset):
        times = wind["time"].values[0] + np.arange(1, hours + 1) * np.timedelta64(1, "h")
    elif isinstance(blh, xr.DataArray):
        times = blh["time"].values[0] + np.arange(1, hours + 1) * np.timedelta64(1, "h")
    else:
        times = np.arange(1, hours + 1)  # hours since run start

    if isinstance(blh, xr.DataArray):
        b = blh.sortby("lat").sortby("lon").sel(time=times, method="nearest")
        b = b.interp(lat=lat_c, lon=lon_c, kwargs={"fill_value": None}).values
    else:
        b = np.full((hours, ny, nx), float(blh))
    b = np.maximum(b, PARAMS["blh_min_m"])

    dt = 3600.0 / SUBSTEPS
    sig = np.sqrt(2 * PARAMS["k_h_m2_s"] * dt)
    decay = np.exp(-dt / (PARAMS["tau_h"] * 3600.0))
    out = np.zeros((hours, ny, nx))
    for h in range(hours):
        for k in range(SUBSTEPS):
            t = h + k / SUBSTEPS
            # shortcut: a particle released mid-substep moves the full substep; fine at 15-min steps.
            act = t_rel < t + 1.0 / SUBSTEPS
            if not act.any():
                continue
            u, v = wind_at(t, plon[act], plat[act])
            m_per_deg_lon = M_PER_DEG * np.cos(np.deg2rad(plat[act]))
            plon[act] += (u * dt + sig * rng.standard_normal(u.size)) / m_per_deg_lon
            plat[act] += (v * dt + sig * rng.standard_normal(u.size)) / M_PER_DEG
            mass[act] *= decay
        act = t_rel <= h + 1
        kg, _, _ = np.histogram2d(plat[act], plon[act], bins=(lat_edges, lon_edges), weights=mass[act])
        out[h] = kg * 1e9 / (cell_m2 * b[h])  # kg -> µg, ÷ well-mixed volume

    return xr.DataArray(
        out,
        dims=("time", "lat", "lon"),
        coords={"time": times, "lat": lat_c, "lon": lon_c},
        name="pm25",
        attrs={"units": "µg/m³"},
    )


# CPCB 24-h PM2.5 bands: (C_lo, C_hi, I_lo, I_hi). Severe upper conc 380 as in the CPCB AQI calculator sheet.
# CPCB 24-h PM2.5 bands, edges made continuous (the published table's 30/31 gaps made AQI jump downwards)
_CPCB = np.array(
    [
        (0, 30, 0, 50),
        (30, 60, 50, 100),
        (60, 90, 100, 200),
        (90, 120, 200, 300),
        (120, 250, 300, 400),
        (250, 380, 400, 500),
    ],
    float,
)


def aqi_pm25(pm25):
    """PM2.5 (µg/m³, 24-h) -> CPCB AQI, capped at 500. NaN stays NaN."""
    c = np.maximum(np.asarray(pm25, dtype=float), 0.0)
    i = np.clip(np.searchsorted(_CPCB[:, 1], c, side="left"), 0, len(_CPCB) - 1)
    clo, chi, ilo, ihi = np.moveaxis(_CPCB[i], -1, 0)  # works for any input shape
    return np.minimum(ilo + (ihi - ilo) / (chi - clo) * (c - clo), 500.0)
