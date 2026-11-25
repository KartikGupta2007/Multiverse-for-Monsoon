"""Can the forecast see extremes coming? Day +1 detection skill on the test years (2021-2024, never trained on).

Events (IMD definitions, per land cell and day):
  heavy rain   rain >= 64.5 mm/day  (IMD "heavy"; 115.6 "very heavy" also reported)
  heatwave     IMD plains criteria via twin.heat.heatwave (Tmax >= 40 °C and >= 4.5 °C above normal, or >= 45 °C);
               normal = day-of-year climatology of the TRAINING years only
Forecasts: UNet ensemble mean, UNet ensemble probability (>= 30 % of members exceed), persistence.
Scores: POD (hit rate), FAR (false alarm ratio), CSI (critical success index), pooled over cells and days.
Writes outputs/extremes_skill.csv.  Usage: .venv/bin/python scripts/eval_extremes.py [--device cpu] [--stride 1]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, heat  # noqa: E402
from twin.national.baselines import Climatology  # noqa: E402
from twin.national.data import load_cube  # noqa: E402
from twin.national.forecast import Forecaster  # noqa: E402

PROB_THRESHOLD = 0.3  # fixed before scoring; not tuned


def contingency(pred, obs, acc, key):
    ok = np.isfinite(obs) & np.isfinite(pred)
    p, o = pred[ok].astype(bool), obs[ok].astype(bool)
    c = acc.setdefault(key, [0, 0, 0])
    c[0] += int((p & o).sum())     # hits
    c[1] += int((p & ~o).sum())    # false alarms
    c[2] += int((~p & o).sum())    # misses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--stride", type=int, default=1)
    a = ap.parse_args()
    cube = load_cube()
    clim = Climatology().fit(cube)  # training years only
    fc = Forecaster.load(device=a.device)
    n_in = fc.cfg["in_days"]
    start = pd.Timestamp(f"{config.TEST_YEARS[0]}-01-01") - pd.Timedelta(days=n_in - 1)
    test = cube.sel(time=slice(start, f"{config.TEST_YEARS[1]}-12-31")).load()
    acc = {}
    issues = range(n_in - 1, test.sizes["time"] - 1, a.stride)
    for k, t in enumerate(issues):
        state = test.isel(time=slice(t - n_in + 1, t + 1))
        obs = test.isel(time=t + 1)
        ens = fc.forecast(state, days=1, members=10).isel(lead=0)
        normal = clim.forecast(np.array([obs["time"].values]))["tmax"].isel(lead=0).values
        o_rain, o_tmax = obs["rain"].values, obs["tmax"].values
        land = np.isfinite(o_rain)
        for thr, name in [(64.5, "heavy rain >=64.5"), (115.6, "very heavy rain >=115.6")]:
            o = np.where(land, o_rain >= thr, np.nan)
            contingency(ens["rain"].mean("member").values >= thr, o, acc, (name, "UNet ensemble mean"))
            contingency((ens["rain"].values >= thr).mean(0) >= PROB_THRESHOLD, o, acc, (name, "UNet ensemble prob>=30%"))
            contingency(state["rain"].isel(time=-1).values >= thr, o, acc, (name, "persistence"))
        o_hw = np.where(np.isfinite(o_tmax), heat.heatwave(o_tmax, normal) >= 1, np.nan)
        hw_p = (heat.heatwave(ens["tmax"].values, normal) >= 1).mean(0)
        contingency(heat.heatwave(ens["tmax"].mean("member").values, normal) >= 1, o_hw, acc, ("heatwave", "UNet ensemble mean"))
        contingency(hw_p >= PROB_THRESHOLD, o_hw, acc, ("heatwave", "UNet ensemble prob>=30%"))
        contingency(heat.heatwave(state["tmax"].isel(time=-1).values, normal) >= 1, o_hw, acc, ("heatwave", "persistence"))
        if k % 100 == 0:
            print(f"{k}/{len(issues)}", flush=True)
    rows = []
    for (event, method), (h, f, m) in acc.items():
        rows.append({"event": event, "method": method, "hits": h, "false_alarms": f, "misses": m,
                     "POD": h / (h + m) if h + m else np.nan, "FAR": f / (h + f) if h + f else np.nan,
                     "CSI": h / (h + f + m) if h + f + m else np.nan})
    df = pd.DataFrame(rows).sort_values(["event", "method"])
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.OUTPUTS / "extremes_skill.csv", index=False)
    print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
