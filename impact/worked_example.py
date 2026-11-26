"""Worked example for the brief: a shock -> impact numbers, from our own model (not observations).

Usage (from the repo root):
  python -m impact.worked_example [--window monsoon_onset] [--shock weak_arabian_wind] [--steps 10]
Takes a rule-picked validation window (eval.windows), runs the model twice (no shock, shock), and prints the impact
modules' numbers on India's land cells (regions.mask("india_land")) for both runs and the difference.
"""

import argparse

import numpy as np

from eval.windows import event_windows, window_arrays
from monsoon import regions, rollout

from . import crop_water_stress, heat_stress, heavy_rain

SHOCKS = {
    "weak_arabian_wind": {"name": "weak_arabian_wind", "factor": 0.6},
    "warm_bay": {"name": "warm_bay", "dK": 3.0},
}


def summary(roll, init, doy, land, west):
    h, r, c = heat_stress(roll, init, doy), heavy_rain(roll), crop_water_stress(roll, init, doy)
    tp = roll[:, 1]
    return {
        "land rain, 10-day mean (mm/day)": tp[:, land].mean(),
        "west coast rain, 10-day mean (mm/day)": tp[:, west].mean(),
        "land cell-days > 10 mm": int(r["rain_gt10"][:, land].sum()),
        "land cells, 3-day total >= 100 mm (any day)": int(r["acc3_flag"][:, land].any(axis=0).sum()),
        "land cell-days with heatwave flag": int(h["heatwave"][:, land].sum()),
        "max apparent temperature (C)": float(h["apparent_temp_c"][:, land].max()),
        "crop stress, last day, land mean (0-1)": float(np.nanmean(c["stress"][-1][land])),
        "land cells with crop stress > 0.5, last day": int((c["stress"][-1][land] > 0.5).sum()),
        "days to wilting, last day, land median": float(np.nanmedian(c["days_to_wilting"][-1][land])),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", default="monsoon_onset")
    ap.add_argument("--shock", default="weak_arabian_wind", choices=sorted(SHOCKS))
    ap.add_argument("--steps", type=int, default=10)
    a = ap.parse_args()

    w = next(x for x in event_windows("val") if x["type"] == a.window)
    init, doy, _, _ = window_arrays("val", w["index"])
    rollout.load("weights")
    pert = regions.shock(SHOCKS[a.shock], init[-1])
    base = rollout.simulate(init, doy, a.steps, None)
    shocked = rollout.simulate(init, doy, a.steps, pert)

    land, west = regions.mask("india_land"), regions.mask("west_coast")
    sb, ss = summary(base, init, doy, land, west), summary(shocked, init, doy, land, west)
    print(f"model {rollout.MODEL_NAME} | window {w['label']} | shock {SHOCKS[a.shock]} | {a.steps} steps")
    print(f"{'':48s} {'no shock':>10s} {'shock':>10s} {'change':>10s}")
    for k in sb:
        print(f"{k:48s} {sb[k]:10.2f} {ss[k]:10.2f} {ss[k] - sb[k]:+10.2f}")


if __name__ == "__main__":
    main()
