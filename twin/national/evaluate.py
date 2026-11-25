"""Hindcast over TEST_YEARS: UNet ensemble mean vs persistence vs climatology -> OUTPUTS/metrics.csv"""
import argparse

import numpy as np
import pandas as pd
import torch

from twin.config import OUTPUTS, TEST_YEARS
from twin.national.baselines import Climatology, persistence, skill
from twin.national.data import load_cube
from twin.national.forecast import Forecaster
from twin.national.model import VARS

METHODS = ("unet", "persistence", "climatology")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--members", type=int, default=10)
    p.add_argument("--stride", type=int, default=1, help="evaluate every n-th issue day")
    p.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    a = p.parse_args()

    cube = load_cube()
    clim = Climatology().fit(cube)
    fc = Forecaster.load(device=a.device)
    n_in, days = fc.cfg["in_days"], fc.cfg["out_days"]
    start = pd.Timestamp(f"{TEST_YEARS[0]}-01-01") - pd.Timedelta(days=n_in - 1)
    test = cube.sel(time=slice(start, f"{TEST_YEARS[1]}-12-31")).load()

    acc = {}  # (var, lead, method) -> [sum |e|, sum e^2, n]; pooled over days and land cells
    issues = range(n_in - 1, test.sizes["time"] - days, a.stride)
    for k, t in enumerate(issues):
        state = test.isel(time=slice(t - n_in + 1, t + 1))
        obs = test.isel(time=slice(t + 1, t + 1 + days))
        preds = {"unet": fc.forecast(state, days, a.members).mean("member"),
                 "persistence": persistence(state, days),
                 "climatology": clim.forecast(obs["time"].values)}
        for v in VARS:
            o = obs[v].values
            p_ = {m: preds[m][v].values for m in METHODS}
            ok = np.isfinite(o) & np.logical_and.reduce([np.isfinite(x) for x in p_.values()])  # same cells for all
            for li in range(days):
                for m in METHODS:
                    e = (p_[m][li] - o[li])[ok[li]].astype("float64")
                    s = acc.setdefault((v, li + 1, m), [0.0, 0.0, 0])
                    s[0] += np.abs(e).sum()
                    s[1] += (e ** 2).sum()
                    s[2] += e.size
        if k % 100 == 0:
            print(f"{k}/{len(issues)} issue days", flush=True)

    rows = []
    for (v, lead, m), (sa, ss, n) in acc.items():
        mae_ = sa / n
        rows.append({"var": v, "lead": lead, "model": m, "mae": mae_, "rmse": np.sqrt(ss / n),
                     "skill_vs_persistence": skill(mae_, acc[(v, lead, "persistence")][0] / n),
                     "skill_vs_climatology": skill(mae_, acc[(v, lead, "climatology")][0] / n)})
    df = pd.DataFrame(rows).sort_values(["var", "lead", "model"])
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUTS / "metrics.csv", index=False)
    print(df.round(3).to_string(index=False))
    print(f"-> {OUTPUTS / 'metrics.csv'}")


if __name__ == "__main__":
    main()
