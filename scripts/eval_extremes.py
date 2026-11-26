"""Can the forecast see extremes coming? Day +1 detection skill, with decision thresholds chosen on VALIDATION years.

Events (IMD definitions, per land cell and day):
  heavy rain   rain >= 64.5 mm/day (IMD "heavy")
  heatwave     IMD plains criteria via twin.heat.heatwave; normal = day-of-year climatology of the TRAINING years
A model trained on mean error smooths extremes, so the alarm rule is calibrated:
  heavy rain:  alarm if UNet ensemble-mean rain >= T          (T from a fixed grid), alone / OR / AND persistence
  heatwave:    alarm if IMD criteria hold for ensemble-mean Tmax + d (d grid, °C), alone / OR / AND persistence
  persistence on its own is also a candidate.
T and d are chosen by maximum CSI on the validation years (2019-2020) and then scored ONCE on the test years
(2021-2024), next to persistence. Writes outputs/extremes_skill.csv and outputs/extremes_rules.json.
Usage: .venv/bin/python scripts/eval_extremes.py [--device cpu]
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, heat  # noqa: E402
from twin.national.baselines import Climatology  # noqa: E402
from twin.national.data import load_cube  # noqa: E402
from twin.national.forecast import Forecaster  # noqa: E402

HEAVY = 64.5
RAIN_T = [10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 64.5]
HEAT_D = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]


def add(acc, key, pred, obs):
    ok = np.isfinite(obs)
    p, o = pred[ok].astype(bool), obs[ok].astype(bool)
    c = acc.setdefault(key, np.zeros(3, "int64"))
    c += [(p & o).sum(), (p & ~o).sum(), (~p & o).sum()]


def run(cube, years, clim, fc):
    n_in = fc.cfg["in_days"]
    start = pd.Timestamp(f"{years[0]}-01-01") - pd.Timedelta(days=n_in - 1)
    ds = cube.sel(time=slice(start, f"{years[1]}-12-31")).load()
    acc = {}
    issues = range(n_in - 1, ds.sizes["time"] - 1)
    for k, t in enumerate(issues):
        state, obs = ds.isel(time=slice(t - n_in + 1, t + 1)), ds.isel(time=t + 1)
        ens = fc.forecast(state, days=1, members=10).isel(lead=0)
        normal = clim.forecast(np.array([obs["time"].values]))["tmax"].isel(lead=0).values
        o_rain = np.where(np.isfinite(obs["rain"].values), obs["rain"].values >= HEAVY, np.nan)
        o_hw = np.where(np.isfinite(obs["tmax"].values), heat.heatwave(obs["tmax"].values, normal) >= 1, np.nan)
        r_mean, t_mean = ens["rain"].mean("member").values, ens["tmax"].mean("member").values
        p_rain = state["rain"].isel(time=-1).values >= HEAVY
        p_hw = heat.heatwave(state["tmax"].isel(time=-1).values, normal) >= 1
        for T in RAIN_T:
            u = r_mean >= T
            add(acc, ("heavy rain", f"UNet mean >= {T} mm"), u, o_rain)
            add(acc, ("heavy rain", f"UNet mean >= {T} mm OR persistence"), u | p_rain, o_rain)
            add(acc, ("heavy rain", f"UNet mean >= {T} mm AND persistence"), u & p_rain, o_rain)
        for d in HEAT_D:
            u = heat.heatwave(t_mean + d, normal) >= 1
            add(acc, ("heatwave", f"UNet mean Tmax + {d} C"), u, o_hw)
            add(acc, ("heatwave", f"UNet mean Tmax + {d} C OR persistence"), u | p_hw, o_hw)
            add(acc, ("heatwave", f"UNet mean Tmax + {d} C AND persistence"), u & p_hw, o_hw)
        add(acc, ("heavy rain", "persistence"), p_rain, o_rain)
        add(acc, ("heatwave", "persistence"), p_hw, o_hw)
        if k % 200 == 0:
            print(f"  {years}: {k}/{len(issues)}", flush=True)
    return acc


def table(acc, period):
    rows = []
    for (event, rule), (h, f, m) in acc.items():
        rows.append(
            {
                "period": period,
                "event": event,
                "rule": rule,
                "hits": h,
                "false_alarms": f,
                "misses": m,
                "POD": h / (h + m) if h + m else np.nan,
                "FAR": f / (h + f) if h + f else np.nan,
                "CSI": h / (h + f + m) if h + f + m else np.nan,
            }
        )
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--model", default="unet.pt")
    a = ap.parse_args()
    cube = load_cube()
    clim = Climatology().fit(cube)  # training years only
    fc = Forecaster.load(config.MODELS / a.model, device=a.device)
    val = table(run(cube, config.VAL_YEARS, clim, fc), "validation")
    chosen = {}
    for event in ["heavy rain", "heatwave"]:  # every candidate, persistence included, competes on validation CSI
        v = val[val.event == event]
        chosen[event] = v.sort_values("CSI", ascending=False).iloc[0]["rule"]
    print("chosen on validation:", chosen, flush=True)
    test = table(run(cube, config.TEST_YEARS, clim, fc), "test")
    test["chosen_on_validation"] = test.apply(lambda r: r["rule"] == chosen.get(r["event"]), axis=1)
    out = pd.concat([val, test], ignore_index=True)
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    out.to_csv(config.OUTPUTS / "extremes_skill.csv", index=False)
    (config.OUTPUTS / "extremes_rules.json").write_text(json.dumps(chosen, indent=2))
    show = test[test.chosen_on_validation | (test.rule == "persistence")]
    print(show[["event", "rule", "POD", "FAR", "CSI"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
