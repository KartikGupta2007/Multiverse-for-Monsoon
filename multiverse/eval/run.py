"""Local grader: the team's referee. Choose everything on val; nobody tunes on the test years.

  python -m eval.run --target http://localhost:8000 --split val
  python -m eval.run --target monsoon.rollout:simulate --split val
  python -m eval.run --target eval.baselines:climatology_forecast --split val

Prints a markdown report, writes JSON to eval/out/ and appends one row to team/SCOREBOARD.md.
The grader's own scoring functions (team/kit/monsoon_r1/scoring.py) do the scoring; the points are OUR ESTIMATE.
"""

import argparse
import importlib
import json
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from eval import baselines
from eval import metrics as M
from eval import windows as W
from monsoon import regions
from monsoon.grid import CHANNELS
from team.kit.monsoon_r1 import scoring as S

ROOT = Path(__file__).resolve().parent.parent
CH = CHANNELS
SHOCKS = {"warm_ocean": regions.BOX_BAY_OF_BENGAL, "monsoon_stall": regions.BOX_ARABIAN_SEA}
STEPS = W.N_OUT


def load_target(target: str):
    if target.startswith("http"):
        from eval.client import http_target

        return http_target(target)
    mod, fn = target.split(":")
    m = importlib.import_module(mod)
    if hasattr(m, "load"):
        m.load()
    return getattr(m, fn), getattr(m, "MODEL_NAME", target)


def _set_scores(rows: list[dict], arrs: dict) -> dict:
    """Aggregate one window set (event or random)."""
    li = M.lead_idx()
    pred, true, pers, clim = (np.stack(arrs[k]) for k in ("pred", "true", "pers", "clim"))  # [N, 10, 6, 32, 36]
    r = {
        k: np.stack([S.rmse_lat(a[:, i], true[:, i]) for i in li])
        for k, a in (("model", pred), ("persist", pers), ("clim", clim))
    }  # [3 leads, 6]
    with np.errstate(divide="ignore", invalid="ignore"):
        skill_best = 1 - r["model"] / np.minimum(r["persist"], r["clim"])
        skill_pers = 1 - r["model"] / r["persist"]
    ok = [x for x in rows if not x["invalid"]]
    fp = S.forecast_points(
        [x["ss_mean"] if not x["invalid"] else 0.0 for x in rows],
        [x["csi_skill"] if not x["invalid"] else 0.0 for x in rows],
    )
    ratios = np.array([x["var_ratio"] for x in ok]) if ok else np.full((1, 6), np.nan)
    return {
        "n": len(rows),
        "n_invalid": len(rows) - len(ok),
        "forecast": fp,
        "rmse": {k: v.tolist() for k, v in r.items()},
        "skill_vs_best": skill_best.tolist(),
        "skill_vs_persist": skill_pers.tolist(),
        "d4_vs_persist_mean": float(np.nanmean(skill_pers[1])),
        "blur_points": S.anti_blur_points(ratios),
        "var_ratio": np.nanmean(ratios, axis=0).tolist(),
        "std_ratio": np.nanmean([x["std_ratio"] for x in ok], axis=0).tolist() if ok else None,
        "high_k_ratio": np.nanmean([x["high_k_ratio"] for x in ok], axis=0).tolist() if ok else None,
        "rain": {str(k): v for k, v in M.rain_scores(pred[:, li, 1], true[:, li, 1]).items()},
        "csi_by_lead": [_csi_lead(pred[:, i, 1], pers[:, i, 1], clim[:, i, 1], true[:, i, 1]) for i in li],
    }


def _csi_lead(p, pe, cl, t) -> dict:
    """CSI at the grader's 10 mm for one lead, pooled over the windows, and its skill vs the better reference."""
    c = {"model": S.csi(p, t), "persist": S.csi(pe, t), "clim": S.csi(cl, t)}
    return {**c, "skill": S.csi_skill(c["model"], c["persist"], c["clim"])}


def evaluate(sim, split: str) -> dict:
    std = np.array(json.loads((ROOT / "data" / "stats.json").read_text())["std"], np.float32)
    tr, _ = W.split_arrays("train")
    lo, hi = tr.min(axis=(0, 2, 3)), tr.max(axis=(0, 2, 3))
    ev, rnd = W.event_windows(split), W.random_windows(split)
    out, cache = {"split": split}, {}
    for name, ws in (("event", ev), ("random", rnd)):
        rows, arrs = [], {"pred": [], "true": [], "pers": [], "clim": []}
        for w in ws:
            init, doy, truth, tt = W.window_arrays(split, w["index"])
            pred = np.asarray(sim(init, doy, STEPS, None), np.float32)
            bad = S.validity(pred, STEPS)
            row = {**w, "invalid": bad}
            pers, clim = np.repeat(init[-1:], STEPS, axis=0), baselines.clim_days(tt)
            if not bad:
                sk = M.window_skill(pred, truth, pers, clim)
                row.update(
                    ss_mean=sk["ss_mean"],
                    ss=sk["ss"].tolist(),
                    ss_persist=sk["ss_persist"].tolist(),
                    csi=sk["csi"],
                    csi_skill=sk["csi_skill"],
                    var_ratio=S.variance_ratio(pred[7], truth[7]).tolist(),
                    std_ratio=M.std_ratio(pred[7], truth[7]).tolist(),
                    high_k_ratio=M.high_k_power_ratio(pred[7], truth[7]).tolist(),
                )
                for k, a in (("pred", pred), ("true", truth), ("pers", pers), ("clim", clim)):
                    arrs[k].append(a)
            rows.append(row)
            cache[(name, w["index"])] = (init, doy, pred)
        out[name] = {
            "windows": rows,
            **(_set_scores(rows, arrs) if arrs["pred"] else {"n": len(rows), "n_invalid": len(rows)}),
        }

    # shocks: the grader's 2 shocks + the null shock, on every event window
    shocks, null_exact, null_ok, n_calls, n_valid = [], [], [], 0, 0
    for w in ev:
        init, doy, base = cache[("event", w["index"])]
        checks = []
        for nm, box in SHOCKS.items():
            o = np.asarray(sim(init, doy, STEPS, S.make_shock(nm, init[-1], std)), np.float32)
            n_calls += 1
            n_valid += not S.validity(o, STEPS)
            c = S.causality_checks(base, o, box, std)
            c.update(M.shock_response(base, o, regions.box(box), std), shock=nm, type=w["type"])
            checks.append(c)
        o0 = np.asarray(sim(init, doy, STEPS, np.zeros((6, 32, 36), np.float32)), np.float32)
        n_calls += 1
        n_valid += not S.validity(o0, STEPS)
        null_exact.append(bool(np.array_equal(base, o0)))
        null_ok.append(S.null_consistent(base, o0, std))
        shocks.append({"type": w["type"], "checks": checks, "points": S.causality_points(checks, null_ok[-1])})
    out["shocks"] = shocks
    out["null"] = {"exact": null_exact, "within_tol": null_ok}

    init, doy, base = cache[("event", ev[0]["index"])]
    out["deterministic"] = bool(np.array_equal(base, np.asarray(sim(init, doy, STEPS, None), np.float32)))
    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        sim(init, doy, STEPS, None)
        times.append(time.perf_counter() - t0)
    out["median_10step_s"] = statistics.median(times)
    out["stress30"] = M.stability(np.asarray(sim(init, doy, 30, None), np.float32), lo, hi)

    e = out["event"]
    out["gate"] = {
        "valid_all": e["n_invalid"] == 0 and n_valid == n_calls,
        "beat_persist_d4": e.get("d4_vs_persist_mean", float("nan")) > 0,
        "shock_localised_windows": sum(any(c["nonzero"] and c["localized"] for c in s["checks"]) for s in shocks),
    }
    out["gate"]["pass"] = (
        out["gate"]["valid_all"]
        and out["gate"]["beat_persist_d4"]
        and out["gate"]["shock_localised_windows"] == len(shocks)
    )
    f = e.get("forecast", {"rmse_pts": 0.0, "csi_pts": 0.0})
    pts = {
        "rmse": f["rmse_pts"],
        "csi": f["csi_pts"],
        "blur": e.get("blur_points", 0.0),
        "shocks": float(np.mean([s["points"] for s in shocks])),
    }
    out["est_points"] = {**pts, "total_of_70": sum(pts.values())}
    return out


def _f(x, n=3):
    return "–" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{n}f}"


def report(res: dict, model: str, commit: str) -> str:
    g, p, e, r = res["gate"], res["est_points"], res["event"], res["random"]

    def yes(b):
        return "PASS" if b else "FAIL"

    L = [
        f"## eval: `{model}` on {res['split']} (commit {commit})",
        "",
        f"**Qualification gate (our reading): {yes(g['pass'])}**: valid outputs {yes(g['valid_all'])} · "
        f"beat persistence at day 4 {yes(g['beat_persist_d4'])} (mean skill {_f(e.get('d4_vs_persist_mean'))}) · "
        f"shock localised in {g['shock_localised_windows']}/{len(res['shocks'])} windows",
        "",
        f"**Estimated Stage 1 points (OUR ESTIMATE, forecast + dynamics only): {p['total_of_70']:.1f} / 70** = "
        f"RMSE {p['rmse']:.1f}/30 + CSI {p['csi']:.1f}/15 + blur {p['blur']:.1f}/10 + shocks {p['shocks']:.1f}/15. "
        "Repo (15) and brief (15) are not measured here.",
        "",
        "| Set | Windows | Invalid | Mean SS (grader) | CSI skill | Day-4 skill vs persistence | Blur pts |",
        "|---|---|---|---|---|---|---|",
    ]
    for nm, s in (("event (5 rule windows)", e), ("random (20)", r)):
        fc = s.get("forecast", {})
        L.append(
            f"| {nm} | {s['n']} | {s['n_invalid']} | {_f(fc.get('mean_ss'))} | {_f(fc.get('mean_csi_skill'))} | "
            f"{_f(s.get('d4_vs_persist_mean'))} | {_f(s.get('blur_points'), 1)} |"
        )
    L += [
        "",
        "Per event window: "
        + ", ".join(
            f"{w['type']} {w['event_day']} SS {_f(w.get('ss_mean'))}"
            + (f" INVALID {w['invalid']}" if w["invalid"] else "")
            for w in e["windows"]
        ),
    ]
    for nm, s in (("event", e), ("random", r)):
        if "rmse" not in s:
            continue
        L += [
            "",
            f"**{nm}: lat-weighted RMSE (model / persistence / climatology) and skill vs the better reference**",
            "",
            "| Channel | d1 | d4 | d8 | skill d1 | skill d4 | skill d8 | day-8 var ratio | std ratio | high-k ratio |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for c, ch in enumerate(CH):
            cells = [
                f"{s['rmse']['model'][k][c]:.4g} / {s['rmse']['persist'][k][c]:.4g} / {s['rmse']['clim'][k][c]:.4g}"
                for k in range(3)
            ]
            L.append(
                f"| {ch} | "
                + " | ".join(cells)
                + " | "
                + " | ".join(_f(s["skill_vs_best"][k][c]) for k in range(3))
                + f" | {_f(s['var_ratio'][c], 2)} | {_f(s['std_ratio'][c], 2)} | {_f(s['high_k_ratio'][c], 2)} |"
            )
        L += ["", "| Rain > thr (d1, d4, d8 pooled) | POD | FAR | CSI |", "|---|---|---|---|"]
        L += [f"| {t} mm | {_f(v['pod'])} | {_f(v['far'])} | {_f(v['csi'])} |" for t, v in s["rain"].items()]
        L += [
            "",
            "| Rain > 10 mm by lead | CSI model | CSI persistence | CSI climatology | CSI skill |",
            "|---|---|---|---|---|",
        ]
        L += [
            f"| day {d} | {_f(c['model'])} | {_f(c['persist'])} | {_f(c['clim'])} | {_f(c['skill'])} |"
            for d, c in zip(M.LEADS, s["csi_by_lead"], strict=False)
        ]
    L += [
        "",
        "**Shocks** (grader checks; share of day-1 response energy inside the box grown by k cells; "
        "energy-weighted distance from the box in cells, day 1 → 4 → 8)",
        "",
        "| Window | Shock | Non-zero | Localised (≥ 0.6) | Propagates | Stable | Share k0 / k2 / k4 "
        "| Distance d1 → d4 → d8 | Max \\|Δ\\|/std | Pts |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in res["shocks"]:
        for c in s["checks"]:
            sh = " / ".join(_f(c[f"share_k{k}"][0], 2) for k in (0, 2, 4))
            d = " → ".join(_f(c["mean_dist"][k], 1) for k in (0, 3, 7))
            L.append(
                f"| {s['type']} | {c['shock']} | {yes(c['nonzero'])} | {yes(c['localized'])} "
                f"| {yes(c['propagates'])} | "
                f"{yes(c['stable'])} | {sh} | {d} | {_f(c['max_abs_std'], 2)} | {_f(s['points'], 1)} |"
            )
    n = res["null"]
    st = res["stress30"]
    L += [
        "",
        f"Null shock: identical {sum(n['exact'])}/{len(n['exact'])}, within grader tolerance "
        f"{sum(n['within_tol'])}/{len(n['within_tol'])}. Deterministic: {yes(res['deterministic'])}. "
        f"Median 10-step time: {res['median_10step_s']:.3f} s (limit 5 s). "
        f"30-step stress: finite {yes(st['finite'])}, rain ≥ 0 {yes(not st['neg_rain'])}, grader validity "
        f"{yes(not st['grader_validity'])}, share outside train min/max "
        + ", ".join(f"{ch} {v:.3f}" for ch, v in zip(CH, st["out_of_range"], strict=False)),
    ]
    return "\n".join(L)


def _commit() -> str:
    try:
        c = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", ".", ":!team/SCOREBOARD.md"],
            capture_output=True,
            text=True,
            cwd=ROOT,
        ).stdout.strip()
        return c + ("-dirty" if dirty else "")
    except OSError:
        return "unknown"


def append_scoreboard(res: dict, model: str, commit: str, now: str) -> None:
    path = ROOT / "team" / "SCOREBOARD.md"
    if not path.exists():
        path.write_text(
            "# Scoreboard (written by `python -m eval.run`; points are OUR ESTIMATE)\n\n"
            "| Time (UTC) | Commit | Model | Split | Gate | Est. pts /70 | SS event | SS random | "
            "d4 vs persist | CSI skill | Blur pts | Shock pts | 10-step s |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|\n"
        )
    e, r, p = res["event"], res["random"], res["est_points"]
    row = [
        now,
        commit,
        model,
        res["split"],
        "PASS" if res["gate"]["pass"] else "FAIL",
        f"{p['total_of_70']:.1f}",
        _f(e.get("forecast", {}).get("mean_ss")),
        _f(r.get("forecast", {}).get("mean_ss")),
        _f(e.get("d4_vs_persist_mean")),
        _f(e.get("forecast", {}).get("mean_csi_skill")),
        f"{p['blur']:.1f}",
        f"{p['shocks']:.1f}",
        f"{res['median_10step_s']:.3f}",
    ]
    with path.open("a") as f:
        f.write("| " + " | ".join(row) + " |\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="http://host:port or module:function")
    ap.add_argument("--split", default="val", choices=("train", "val", "test"))
    ap.add_argument("--i-know-this-is-test", action="store_true", help="required for --split test (Claude Max, once)")
    ap.add_argument("--no-scoreboard", action="store_true")
    a = ap.parse_args(argv)
    if a.split == "test" and not a.i_know_this_is_test:
        ap.error("--split test is scored once, at the freeze, by Claude Max: add --i-know-this-is-test")
    sim, model = load_target(a.target)
    res = evaluate(sim, a.split)
    commit, now = _commit(), datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
    print(report(res, model, commit))
    out = ROOT / "eval" / "out"
    out.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch if ch.isalnum() else "_" for ch in model)
    path = out / f"{now.replace(' ', 'T').replace(':', '')}_{safe}_{a.split}.json"
    path.write_text(
        json.dumps(
            {"model": model, "commit": commit, "time_utc": now, **res},
            indent=1,
            default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o),
        )
    )
    print(f"\nJSON: {path.relative_to(ROOT)}")
    if not a.no_scoreboard:
        append_scoreboard(res, model, commit, now)
        print("Scoreboard row appended: team/SCOREBOARD.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
