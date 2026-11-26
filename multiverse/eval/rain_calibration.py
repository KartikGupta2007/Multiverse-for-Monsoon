"""Heavy-rain calibration study (issue #41). Scores on the validation years; fits use the train years only.

  python -m eval.rain_calibration --target monsoon.rollout:simulate

Candidates, applied to the rollout's tp after the run (never fed back into the model):
  identity  no change
  factor    tp * a_k for each lead k; a_k picked on val (grid) to maximise the CSI skill at that lead
  qmap      per lead, the model's tp quantiles on train-year forecasts mapped onto the observed train-year quantiles
Ranked by the grader parts tp touches: 30 * clip(mean SS / 0.12) + 15 * clip(mean CSI skill / 0.10) + anti-blur (10).
"""

import argparse
import json
from pathlib import Path

import numpy as np

from eval import baselines
from eval import metrics as M
from eval import windows as W
from eval.run import load_target
from team.kit.monsoon_r1 import scoring as S
from team.kit.monsoon_r1.contract import lat_weights

LI = M.lead_idx()  # scored leads 1, 4, 8 -> indices 0, 3, 7
GRID = np.round(np.arange(0.8, 2.501, 0.05), 2)
PCTS = np.r_[np.linspace(0, 99, 100), np.linspace(99.1, 100, 10)]
_W = lat_weights()[:, None]


def collect(sim, split: str, stride: int) -> dict:
    """tp of model / truth / persistence / climatology [N, 10, 32, 36], each window's SS on the other 5 channels and
    its day-8 variance ratios [6] (the tp entry is recomputed after calibration)."""
    _, t = W.split_arrays(split)
    out = {k: [] for k in ("pred", "true", "pers", "clim", "ss_other", "var_ratio")}
    for i in np.nonzero(W._valid_last(t))[0][::stride]:
        init, doy, truth, tt = W.window_arrays(split, int(i))
        pred = np.asarray(sim(init, doy, W.N_OUT, None), np.float32)
        pers, clim = np.repeat(init[-1:], W.N_OUT, axis=0), baselines.clim_days(tt)
        ss = S.skill_vs_best_ref(pred[LI], truth[LI], pers[LI], clim[LI])["ss"]
        for k, a in (("pred", pred), ("true", truth), ("pers", pers), ("clim", clim)):
            out[k].append(a[:, 1])
        out["ss_other"].append(np.delete(ss, 1))
        out["var_ratio"].append(S.variance_ratio(pred[7], truth[7]))
    return {k: np.stack(v) for k, v in out.items()}


def _rmse(p, t):
    return float(np.sqrt((((p - t) ** 2) * _W).mean()))


def score(d: dict, tp: np.ndarray) -> dict:
    """Grader-style numbers with the calibrated tp [N, 10, 32, 36]."""
    ss, cs = [], []
    for n in range(len(tp)):
        p, t, pe, cl = tp[n, LI], d["true"][n, LI], d["pers"][n, LI], d["clim"][n, LI]
        best = min(_rmse(pe, t), _rmse(cl, t))
        ss.append(float(np.nanmean(np.r_[d["ss_other"][n], 1 - _rmse(p, t) / best if best > 0 else np.nan])))
        cs.append(S.csi_skill(S.csi(p, t), S.csi(pe, t), S.csi(cl, t)))
    by_lead = [
        S.csi_skill(
            S.csi(tp[:, k], d["true"][:, k]),
            S.csi(d["pers"][:, k], d["true"][:, k]),
            S.csi(d["clim"][:, k], d["true"][:, k]),
        )
        for k in LI
    ]
    fp = S.forecast_points(ss, cs)
    vr = d["var_ratio"].copy()
    vr[:, 1] = tp[:, 7].reshape(len(tp), -1).var(axis=1) / d["true"][:, 7].reshape(len(tp), -1).var(axis=1)
    blur = S.anti_blur_points(vr)
    return {
        "csi_skill_lead": by_lead,
        **{k: fp[k] for k in ("mean_ss", "mean_csi_skill", "rmse_pts", "csi_pts")},
        "tp_var_ratio_d8": float(np.nanmean(vr[:, 1])),
        "blur_pts": blur,
        "points": fp["rmse_pts"] + fp["csi_pts"] + blur,
    }


def fit_factor(d: dict) -> list[float]:
    """a_k for leads 1..10: grid-best CSI skill at leads 1, 4, 8; linear in between, constant after lead 8."""
    best = []
    for k in LI:
        sk = [
            S.csi_skill(
                S.csi(a * d["pred"][:, k], d["true"][:, k]),
                S.csi(d["pers"][:, k], d["true"][:, k]),
                S.csi(d["clim"][:, k], d["true"][:, k]),
            )
            for a in GRID
        ]
        best.append(float(GRID[int(np.nanargmax(sk))]))
    return np.interp(np.arange(1, W.N_OUT + 1), [1, 4, 8], best).round(3).tolist()


def apply_factor(tp, a):
    return tp * np.asarray(a, np.float32)[None, :, None, None]


def fit_qmap(d_train: dict) -> list[dict]:
    """Per lead: (model quantiles, observed quantiles) from train-year forecasts and their truth."""
    maps = []
    for k in range(W.N_OUT):
        qm, qo = np.percentile(d_train["pred"][:, k], PCTS), np.percentile(d_train["true"][:, k], PCTS)
        qm, idx = np.unique(qm, return_index=True)  # np.interp needs increasing x
        maps.append({"model": qm.round(4).tolist(), "obs": qo[idx].round(4).tolist()})
    return maps


def apply_qmap(tp, maps):
    return np.stack([np.interp(tp[:, k], maps[k]["model"], maps[k]["obs"]) for k in range(tp.shape[1])], axis=1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True)
    ap.add_argument("--stride", type=int, default=2, help="every n-th val window")
    ap.add_argument("--train-stride", type=int, default=10, help="every n-th train window for the qmap fit")
    a = ap.parse_args(argv)
    sim, model = load_target(a.target)
    val, tr = collect(sim, "val", a.stride), collect(sim, "train", a.train_stride)
    fac, qmap = fit_factor(val), fit_qmap(tr)
    cands = {
        "identity": (val["pred"], None),
        "factor": (apply_factor(val["pred"], fac), fac),
        "qmap": (apply_qmap(val["pred"], qmap), "train-year quantiles per lead"),
    }
    base = score(val, val["pred"])
    print(
        f"## Rain calibration: `{model}`, {len(val['pred'])} val windows (stride {a.stride}), "
        f"qmap fit on {len(tr['pred'])} train windows\n"
    )
    print(
        "| Candidate | CSI skill d1 | d4 | d8 | Mean CSI skill | Mean SS | ΔSS | tp var ratio d8 "
        "| RMSE pts | CSI pts | Blur pts | Total /55 |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    res = {}
    for name, (tp, params) in cands.items():
        s = score(val, tp)
        res[name] = {**s, "params": params}
        print(
            f"| {name} | "
            + " | ".join(f"{x:.3f}" for x in s["csi_skill_lead"])
            + f" | {s['mean_csi_skill']:.3f} | {s['mean_ss']:.4f} | {s['mean_ss'] - base['mean_ss']:+.4f} | "
            f"{s['tp_var_ratio_d8']:.2f} | {s['rmse_pts']:.1f} | {s['csi_pts']:.1f} | {s['blur_pts']:.1f} | "
            f"{s['points']:.1f} |"
        )
    print(f"\nfactor per lead 1..10: {fac}")
    pick = max(res, key=lambda k: res[k]["points"])
    print(
        f"Pick (most grader points on val): **{pick}**"
        + ("" if res[pick]["mean_ss"] >= base["mean_ss"] else " (note: it lowers mean SS)")
    )
    out = Path(__file__).resolve().parent / "out"
    out.mkdir(exist_ok=True)
    (out / "rain_calibration.json").write_text(
        json.dumps({"model": model, "results": res, "pick": pick, "qmap": qmap}, indent=1)
    )
    print("JSON (with the qmap tables): eval/out/rain_calibration.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
