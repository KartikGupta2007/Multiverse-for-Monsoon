"""Run the twin once and save the field the Yugma logo is drawn from.

The logo's ripples are not clip art. They are the twin's own rain response five days after the Bay of Bengal warms
by 3 °C, from the validation heatwave window: shocked run minus Timeline Prime.

Usage (from the repo root, with the model's venv and data/ in place):
  .venv/bin/python -m tools.brand.field
Writes assets/brand/field.npz (tp difference, mm/day, days 1-10, on the 32 x 36 grid, plus the dates the days fall
on). draw.py reads it.
"""

from pathlib import Path

import numpy as np

from eval.windows import event_windows, window_arrays
from monsoon import regions, rollout

OUT = Path("assets/brand/field.npz")


def main():
    w = next(x for x in event_windows("val") if x["type"] == "heatwave")
    init, doy, _, times = window_arrays("val", w["index"])
    rollout.load("weights")
    pert = regions.shock({"name": "warm_bay", "dK": 3.0}, init[-1])
    diff = rollout.simulate(init, doy, 10, pert) - rollout.simulate(init, doy, 10, None)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, tp=diff[:, 1].astype(np.float32), dates=[str(t.date()) for t in times],
                        window=w["label"], model=rollout.MODEL_NAME)
    print(f"{OUT}: {rollout.MODEL_NAME}, {w['label']}, day-5 max {np.abs(diff[4, 1]).max():.1f} mm/day")


if __name__ == "__main__":
    main()
