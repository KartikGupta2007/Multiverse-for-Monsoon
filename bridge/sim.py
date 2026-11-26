"""Extensions that work on the twin's own grid: self-correction (OI) and chance maps (initial-condition ensemble).

Dashboard side only (team/CONTRACT.md 'bridge/'). Never imported by serve.py or monsoon/.
The OI formula mirrors twin.national.assimilate.oi_points from our India Climate Twin (same hackathon).
"""

from pathlib import Path

import numpy as np

from monsoon.grid import CHANNELS, HEAVY_RAIN_MM, LAT, LON

EARTH_R_KM = 6371.0

# rough: background / observation error std per channel (physical units) and correlation length; calibrate by
# holding out cells on validation days (background = day-1 forecast, obs = analysis value).
OI = {
    "sigma_b": {"t2m": 1.5, "tp": 6.0, "u10": 1.5, "v10": 1.5, "msl": 150.0, "tcwv": 4.0},
    "sigma_o": {"t2m": 0.7, "tp": 4.0, "u10": 1.0, "v10": 1.0, "msl": 80.0, "tcwv": 2.0},
    "L_km": 300.0,
}
# rough: initial-condition perturbation size = this fraction of each channel's typical day-to-day change,
# smoothed over ~3 cells; calibrate so ensemble spread at day 1 matches day-1 RMSE on validation.
# Chance calibration (reliability mapping), fitted on validation year 2018 and checked on 2019: the raw 10-member
# share overstates high chances (raw 0.95 came true 54 %). On 2019 it raised the Brier skill for tp > 10 mm from 0.08
# to 0.31. levels = raw share, observed = observed frequency (monotone).
CHANCE_CAL = {
    "tp>10mm": (
        [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        [0.027, 0.184, 0.232, 0.258, 0.277, 0.307, 0.333, 0.357, 0.372, 0.422, 0.602],
    )
}
ENS = {"amp": {"t2m": 0.5, "tp": 1.5, "u10": 0.8, "v10": 0.8, "msl": 60.0, "tcwv": 1.5}, "smooth_cells": 3}


def haversine_km(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_R_KM * np.arcsin(np.sqrt(h))


def oi_field(xb: np.ndarray, obs_lat, obs_lon, obs_val, sigma_b: float, sigma_o: float, L_km: float) -> np.ndarray:
    """xa = xb + B_go (B_oo + R)^-1 (y - H xb) on the 32x36 grid; B Gaussian in distance, H = nearest cell."""
    la, lo, y = (np.atleast_1d(np.asarray(v, np.float64)) for v in (obs_lat, obs_lon, obs_val))
    i = np.abs(LAT[None] - la[:, None]).argmin(1)
    j = np.abs(LON[None] - lo[:, None]).argmin(1)
    d = y - xb[i, j]
    cov = lambda dist: sigma_b**2 * np.exp(-0.5 * (dist / L_km) ** 2)  # noqa: E731
    b_oo = cov(haversine_km(lo[:, None], la[:, None], lo[None], la[None]))
    w = np.linalg.solve(b_oo + sigma_o**2 * np.eye(len(d)), d)
    glon, glat = np.meshgrid(LON, LAT)
    b_go = cov(haversine_km(glon.ravel()[:, None], glat.ravel()[:, None], lo[None], la[None]))
    return xb + (b_go @ w).reshape(xb.shape)


def assimilate(init_states: np.ndarray, obs: list[dict], params: dict = OI) -> np.ndarray:
    """Blend point observations of the last input day into init_states. obs = [{"lat", "lon", "channel", "value"}].

    Returns a new float32 [3, 6, 32, 36]; only the last day changes; rain stays >= 0.
    """
    out = np.array(init_states, np.float32, copy=True)
    for c, name in enumerate(CHANNELS):
        o = [ob for ob in obs if ob["channel"] == name]
        if not o:
            continue
        out[-1, c] = oi_field(
            out[-1, c].astype(np.float64),
            [ob["lat"] for ob in o],
            [ob["lon"] for ob in o],
            [ob["value"] for ob in o],
            params["sigma_b"][name],
            params["sigma_o"][name],
            params["L_km"],
        )
    out[-1, 1] = np.maximum(out[-1, 1], 0.0)
    return out


def _smooth_noise(rng: np.random.Generator, cells: int) -> np.ndarray:
    """Unit-variance random field on the grid, correlated over about `cells` cells (separable box blur)."""
    z = rng.standard_normal((len(LAT) + 2 * cells, len(LON) + 2 * cells))
    k = np.ones(2 * cells + 1) / (2 * cells + 1)
    z = np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 1, z)
    z = np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 0, z)[cells:-cells, cells:-cells]
    return z / z.std()


def ensemble(
    simulate,
    init_states,
    doy_sincos,
    steps: int,
    n: int = 10,
    seed: int = 0,
    thresholds: dict | None = None,
    params: dict = ENS,
) -> dict:
    """Initial-condition ensemble through the twin.

    `simulate` is the dashboard's HTTP client function (dashboard/client.py).

    Member 0 is the unperturbed run. Returns {"members": [n, steps, 6, 32, 36], "mean", "spread",
    "chance": {name: [steps, 32, 36] calibrated chance (CHANCE_CAL; raw share where no calibration)},
    "chance_raw": the raw share of members}. Deterministic for a given seed.
    """
    thresholds = thresholds or {"tp>10mm": (1, HEAVY_RAIN_MM), "tp>50mm": (1, 50.0)}
    rng = np.random.default_rng(seed)
    base = np.asarray(init_states, np.float32)
    runs = []
    for m in range(n):
        pert = np.zeros(base.shape[1:], np.float32)
        if m:
            for c, name in enumerate(CHANNELS):
                pert[c] = params["amp"][name] * _smooth_noise(rng, params["smooth_cells"])
            pert[1] = np.maximum(base[-1, 1] + pert[1], 0.0) - base[-1, 1]  # keep rain >= 0
        runs.append(np.asarray(simulate(base, doy_sincos, steps, pert if m else None), np.float32))
    mem = np.stack(runs)
    raw = {k: (mem[:, :, c] > thr).mean(axis=0) for k, (c, thr) in thresholds.items()}
    chance = {k: np.interp(v, *CHANCE_CAL[k]) if k in CHANCE_CAL else v for k, v in raw.items()}
    return {"members": mem, "mean": mem.mean(0), "spread": mem.std(0), "chance": chance, "chance_raw": raw}


POPULATION = Path(__file__).resolve().parent.parent / "extras" / "population_1deg.npz"  # Data Claude, issue #40


def people_expected(chance: np.ndarray, people: np.ndarray | None = None) -> np.ndarray:
    """chance [steps, 32, 36] (0-1) -> expected people under the event per day: the sum of each cell's people times
    its chance. Matches the chance map beside it (one run alone would not)."""
    if people is None:
        people = np.load(POPULATION)["people"]
    return (np.asarray(chance, float) * np.asarray(people, float)[None]).sum(axis=(1, 2))


def people_affected(flags: np.ndarray, people: np.ndarray | None = None) -> dict:
    """flags [steps, 32, 36] (bool, e.g. heatwave or heavy rain per cell and day) -> people under the flag.

    Returns {"per_day": [steps], "any_day": people in cells flagged on at least one day}.
    """
    if people is None:
        people = np.load(POPULATION)["people"]
    f = np.asarray(flags, bool)
    return {"per_day": (f * people[None]).sum(axis=(1, 2)), "any_day": float(people[f.any(axis=0)].sum())}
