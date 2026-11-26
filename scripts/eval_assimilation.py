"""Calibrate and score rain assimilation: UNet day+1 forecast corrected with NASA IMERG, scored against IMD gauges.

Calibration set: 2023 (IMERG V07 Final), 2 days per month + every 5th monsoon day.
Test set: the most recent days with IMERG V07 Late (near real time), never used for calibration.
Writes outputs/assimilation_skill.csv (every setting) and outputs/assimilation_best.json (chosen setting + scores).
Usage: .venv/bin/python scripts/eval_assimilation.py
"""

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config  # noqa: E402
from twin.national.assimilate import oi_gridded  # noqa: E402
from twin.national.data import latest_date, load_imerg, load_state  # noqa: E402
from twin.national.forecast import Forecaster  # noqa: E402

GRID = {"sigma_b": [5.0, 10.0, 20.0], "sigma_o": [2.5, 5.0, 10.0, 20.0], "L_cells": [1.0, 2.0, 3.0]}


def calib_days():
    days = [pd.Timestamp(f"2023-{m:02d}-{d:02d}") for m in range(1, 13) for d in (5, 20)]
    days += list(pd.date_range("2023-06-03", "2023-09-28", freq="5D"))
    return sorted(set(days))


def test_days():
    end = latest_date()
    return [d for d in pd.date_range(end - pd.Timedelta(days=29), end) if _has_imerg(d)]


def _has_imerg(d):
    try:
        load_imerg(str(d.date()))
        return True
    except FileNotFoundError:
        return False


def cases(model, days):
    """Per day: (background forecast, IMERG, IMD truth) as numpy arrays on the national grid."""
    out = []
    for d in days:
        try:
            prev = load_state(str((d - pd.Timedelta(days=1)).date()))
            truth = load_state(str(d.date()), days=1)["rain"].isel(time=0)
            y = load_imerg(str(d.date()))
        except (FileNotFoundError, ValueError) as e:
            print(f"  skip {d.date()}: {e}")
            continue
        xb = model.forecast(prev, days=1, members=10)["rain"].isel(lead=0).mean("member")
        xb = xb.drop_vars(["lead", "time"], errors="ignore").assign_coords(lat=truth["lat"], lon=truth["lon"])
        out.append((d, xb, y.assign_coords(lat=truth["lat"], lon=truth["lon"]), truth))
    return out


def score(cs, sb, so, L):
    before, after = [], []
    for _, xb, y, truth in cs:
        xa = oi_gridded(xb, y, sb, so, L, floor=0.0)  # rain cannot be negative
        m = np.isfinite(truth.values) & np.isfinite(xb.values)
        before.append(np.abs(xb.values - truth.values)[m].mean())
        after.append(np.abs(xa.values - truth.values)[m].mean())
    b, a = float(np.mean(before)), float(np.mean(after))
    return b, a, float(np.mean(np.array(after) < np.array(before)))


def main():
    model = Forecaster.load()
    sets = {"calibration_2023_final": cases(model, calib_days()), "test_recent_late": cases(model, test_days())}
    rows = []
    for (name, cs), (sb, so, L) in itertools.product(sets.items(), itertools.product(*GRID.values())):
        b, a, frac = score(cs, sb, so, L)
        rows.append(
            {
                "set": name,
                "days": len(cs),
                "sigma_b": sb,
                "sigma_o": so,
                "L_cells": L,
                "mae_before": b,
                "mae_after": a,
                "improvement": 1 - a / b,
                "days_improved": frac,
            }
        )
    df = pd.DataFrame(rows)
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.OUTPUTS / "assimilation_skill.csv", index=False)
    cal = df[df["set"] == "calibration_2023_final"].sort_values("improvement", ascending=False).iloc[0]
    key = ["sigma_b", "sigma_o", "L_cells"]
    test = df[(df["set"] == "test_recent_late") & (df[key] == cal[key]).all(axis=1)].iloc[0]
    best = {
        "sigma_b": cal["sigma_b"],
        "sigma_o": cal["sigma_o"],
        "L_cells": cal["L_cells"],
        "calibration": {k: cal[k] for k in ["days", "mae_before", "mae_after", "improvement", "days_improved"]},
        "test_recent": {k: test[k] for k in ["days", "mae_before", "mae_after", "improvement", "days_improved"]},
        "test_period": [str(sets["test_recent_late"][0][0].date()), str(sets["test_recent_late"][-1][0].date())],
    }
    best = json.loads(json.dumps(best, default=float))
    (config.OUTPUTS / "assimilation_best.json").write_text(json.dumps(best, indent=2))
    print(json.dumps(best, indent=2))


if __name__ == "__main__":
    main()
