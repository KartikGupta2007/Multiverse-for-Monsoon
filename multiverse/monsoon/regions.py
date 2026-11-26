"""Region masks and shocks on the 32 x 36 grid. numpy only, runtime-safe (team/CONTRACT.md section 3).

Grid: cell centres lat 6.5..37.5 (south to north), lon 65.5..100.5 (west to east), 1 degree.
Boxes are (lat_min, lat_max, lon_min, lon_max) on cell centres, inclusive, as in the kit's contract.box_mask.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np

CHANNELS = ("t2m", "tp", "u10", "v10", "msl", "tcwv")
LAT = np.arange(6.5, 37.5 + 1e-9, 1.0)
LON = np.arange(65.5, 100.5 + 1e-9, 1.0)

# The two grader shock boxes, copied from the kit (monsoon_r1/contract.py). Every cell, land included.
BOX_BAY_OF_BENGAL = (8.0, 20.0, 82.0, 94.0)
BOX_ARABIAN_SEA = (8.0, 20.0, 65.0, 75.0)

_STATIC = Path(__file__).resolve().parent.parent / "weights" / "static.npz"


def box(b) -> np.ndarray:
    la0, la1, lo0, lo1 = b
    return ((LAT >= la0) & (LAT <= la1))[:, None] & ((LON >= lo0) & (LON <= lo1))[None, :]


@lru_cache(maxsize=1)
def _static():
    z = np.load(_STATIC)
    return z["lsm"], z["orog"]


def mask(name: str) -> np.ndarray:
    """bool [32, 36]. Land = lsm > 0.5. Plateau cells (orog > 3000 m) are left out of land regions: their msl and t2m
    are not comparable with the plains."""
    lsm, orog = _static()
    land = (lsm > 0.5) & (orog < 3000)
    if name == "bay_of_bengal":
        return box(BOX_BAY_OF_BENGAL)
    if name == "arabian_sea":
        return box(BOX_ARABIAN_SEA)
    if name == "india_land":            # approximate: also covers parts of Pakistan, Nepal, Bangladesh, Myanmar
        return land & box((6, 30, 68, 98))
    if name == "west_coast":            # per row in lat 8..21: the first 2 cells from the west that touch land (lsm > 0.1)
        m = np.zeros(lsm.shape, bool)
        for i in np.where((LAT >= 8) & (LAT <= 21))[0]:
            j = int(np.argmax(lsm[i] > 0.1))
            m[i, j:j + 2] = True
        return m
    if name == "indo_gangetic_plain":
        return land & (orog < 500) & box((24, 31, 74, 89))
    if name == "central_india":
        return land & box((18, 25, 74, 85))
    if name == "north_west":
        return land & box((24, 34, 68, 78))
    if name == "south_peninsula":
        return land & box((8, 18, 74, 81))
    raise ValueError(f"unknown region {name!r}")


REGIONS = ("bay_of_bengal", "arabian_sea", "india_land", "west_coast", "indo_gangetic_plain", "central_india",
           "north_west", "south_peninsula")

# Moisture rise per kelvin of warming. Clausius-Clapeyron gives about 7 %/K at fixed relative humidity; the grader's
# warm_ocean shock uses +15 % at +3 K (5 %/K), and we match the grader.
TCWV_PER_K = 0.05


def shock(spec: dict, state: np.ndarray) -> np.ndarray:
    """float32 [6, 32, 36] physical delta for one state [6, 32, 36] (the last input day).

    {"name": "warm_bay", "dK": 3.0}          t2m + dK and tcwv * (1 + 0.05 * dK) over the Bay of Bengal box
    {"name": "weak_arabian_wind", "factor": 0.6}   (u10, v10) * factor over the Arabian Sea box
    {"name": "zero"}                          all zeros
    {"name": "custom", "channel": "t2m", "lat": 20.0, "lon": 88.0, "radius_deg": 3.0, "amplitude": 2.0}
        amplitude (physical units) inside radius_deg, Gaussian edge outside it (sigma = radius_deg / 2)
    The defaults (dK 3.0, factor 0.6) are exactly the grader's warm_ocean and monsoon_stall shocks.
    """
    state = np.asarray(state, np.float32)
    d = np.zeros((len(CHANNELS),) + state.shape[1:], np.float32)
    name = spec["name"]
    if name == "zero":
        return d                                    # exactly zero, no clipping (avoids -0.0)
    if name == "warm_bay":
        dk = float(spec.get("dK", 3.0))
        m = mask("bay_of_bengal")
        d[0][m] = dk
        d[5][m] = TCWV_PER_K * dk * state[5][m]
    elif name == "weak_arabian_wind":
        f = float(spec.get("factor", 0.6))
        m = mask("arabian_sea")
        d[2][m] = (f - 1.0) * state[2][m]
        d[3][m] = (f - 1.0) * state[3][m]
    elif name == "custom":
        c = CHANNELS.index(spec["channel"])
        r0 = float(spec["radius_deg"])
        dist = np.hypot(LAT[:, None] - float(spec["lat"]), LON[None, :] - float(spec["lon"]))
        w = np.exp(-0.5 * (np.maximum(dist - r0, 0.0) / (r0 / 2.0)) ** 2)
        d[c] = float(spec["amplitude"]) * w
    else:
        raise ValueError(f"unknown shock {name!r}")
    # rain and moisture never go below zero after the shock
    for c in (1, 5):
        d[c] = np.maximum(d[c], -state[c])
    return d
