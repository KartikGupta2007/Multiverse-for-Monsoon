"""Hindcast over TEST_YEARS: UNet ensemble mean vs persistence vs climatology -> OUTPUTS/metrics.csv"""

import argparse

import numpy as np
import pandas as pd
import torch

from twin.config import MODELS, OUTPUTS, TEST_YEARS, TRAIN_YEARS
from twin.national.baselines import Climatology, persistence, skill
from twin.national.data import load_cube
from twin.national.forecast import Forecaster
from twin.national.model import VARS

METHODS = ("unet", "persistence", "climatology")
# extra references for rain only: rain is skewed, so "no rain" and the day-of-year MEDIAN of the training years are
# the MAE-fair baselines (the mean climatology is not; it is beaten by always forecasting 0 mm)
RAIN_EXTRA = ("zero_rain", "median_climatology")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--members", type=int, default=10)
    p.add_argument("--stride", type=int, default=1, help="evaluate every n-th issue day")
    p.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    p.add_argument("--model", default="unet.pt", help="checkpoint in models/ (choose models on validation first)")
    a = p.parse_args()

    cube = load_cube()
    clim = Climatology().fit(cube)
    tr = cube["rain"].sel(time=slice(f"{TRAIN_YEARS[0]}", f"{TRAIN_YEARS[1]}")).load()
    rain_median = tr.groupby("time.dayofyear").median("time").values  # (366, lat, lon), training years only
    del tr
    fc = Forecaster.load(MODELS / a.model, device=a.device)
    n_in, days = fc.cfg["in_days"], fc.cfg["out_days"]
    start = pd.Timestamp(f"{TEST_YEARS[0]}-01-01") - pd.Timedelta(days=n_in - 1)
    test = cube.sel(time=slice(start, f"{TEST_YEARS[1]}-12-31")).load()

    acc = {}  # (var, lead, method) -> [sum |e|, sum e^2, n]; pooled over days and land cells
    issues = range(n_in - 1, test.sizes["time"] - days, a.stride)
    for k, t in enumerate(issues):
        state = test.isel(time=slice(t - n_in + 1, t + 1))
        obs = test.isel(time=slice(t + 1, t + 1 + days))
        preds = {
            "unet": fc.forecast(state, days, a.members).mean("member"),
            "persistence": persistence(state, days),
            "climatology": clim.forecast(obs["time"].values),
        }
        doy = pd.DatetimeIndex(obs["time"].values).dayofyear.values - 1
        extra = {"zero_rain": np.zeros_like(obs["rain"].values), "median_climatology": rain_median[doy]}
        o = obs["rain"].values
        ok_r = np.isfinite(o) & np.isfinite(preds["unet"]["rain"].values) & np.isfinite(extra["median_climatology"])
        for m, pm in extra.items():
            for li in range(days):
                e = (pm[li] - o[li])[ok_r[li]].astype("float64")
                s = acc.setdefault(("rain", li + 1, m), [0.0, 0.0, 0])
                s[0] += np.abs(e).sum()
                s[1] += (e**2).sum()
                s[2] += e.size
        for v in VARS:
            o = obs[v].values
            p_ = {m: preds[m][v].values for m in METHODS}
            ok = np.isfinite(o) & np.logical_and.reduce([np.isfinite(x) for x in p_.values()])  # same cells for all
            for li in range(days):
                for m in METHODS:
                    e = (p_[m][li] - o[li])[ok[li]].astype("float64")
                    s = acc.setdefault((v, li + 1, m), [0.0, 0.0, 0])
                    s[0] += np.abs(e).sum()
                    s[1] += (e**2).sum()
                    s[2] += e.size
        if k % 100 == 0:
            print(f"{k}/{len(issues)} issue days", flush=True)

    def ref_mae(v, lead, k):
        """MAE of reference k for (variable, lead), or NaN if that reference was not scored."""
        return acc[(v, lead, k)][0] / acc[(v, lead, k)][2] if (v, lead, k) in acc else np.nan

    rows = []
    for (v, lead, m), (sa, ss, n) in acc.items():
        mae_ = sa / n

        def ref(k, v=v, lead=lead):
            return ref_mae(v, lead, k)

        rows.append(
            {
                "var": v,
                "lead": lead,
                "model": m,
                "mae": mae_,
                "rmse": np.sqrt(ss / n),
                "skill_vs_persistence": skill(mae_, ref("persistence")),
                "skill_vs_climatology": skill(mae_, ref("climatology")),
                "skill_vs_zero_rain": skill(mae_, ref("zero_rain")) if v == "rain" else np.nan,
                "skill_vs_median_climatology": skill(mae_, ref("median_climatology")) if v == "rain" else np.nan,
            }
        )
    df = pd.DataFrame(rows).sort_values(["var", "lead", "model"])
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUTS / "metrics.csv", index=False)
    print(df.round(3).to_string(index=False))
    print(f"-> {OUTPUTS / 'metrics.csv'}")


if __name__ == "__main__":
    main()
