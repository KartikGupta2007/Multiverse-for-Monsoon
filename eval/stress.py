"""Stress test: a much tougher local grader than eval.run. Train or validation years only; the test years stay blind.

  python -m eval.stress --target monsoon.rollout:simulate --split val
  python -m eval.stress --target http://localhost:8000 --split val      # also runs the API checks

Every check prints PASS or FAIL with the numbers behind it; the exit code is the number of FAILs.
  1. Many windows: 5 rule windows per event type + 100 random windows. Bars: every output valid; mean skill
     >= 0.12 (the grader's full-points level) for every event type and every season; heavy-rain CSI skill >= 0.10
     in the monsoon season; day 4 beats "repeat yesterday" in >= 90 % of the windows.
  2. Shocks at scale: the grader's two shocks on every rule window and on 25 random windows. Bars: each check
     (non-zero, local, spreads, stable) passes in >= 90 % of the cases; the zero shock is bit-identical everywhere.
  3. Shock dose: warm_ocean at 0.5x, 1x, 2x and a cold Bay; monsoon_stall at 20, 40, 80 %. Bars: a bigger shock
     gives a bigger response; every grader-sized shock is stable; the cold Bay is local and stable too.
  4. Long runs: 100 steps from 10 windows. Bars: finite and grader-valid; <= 1 % of values outside the training
     range; day-30/60/100 spatial variance 0.4-2.5x of the climatology field's (no blow-up, no washing out).
  5. Year trend (train + validation years): mean skill on random windows per year; the last 5 years must not be
     more than 0.03 below the first 5 (the hidden windows are later still).
  6. API (HTTP target only): steps 1 and 100, base64 == lists, no perturbation == zeros, bad inputs refused (4xx).
"""

import argparse
import base64
import json
import sys

import numpy as np

from eval import baselines
from eval import metrics as M
from eval import windows as W
from eval.run import ROOT, SHOCKS, load_target
from team.kit.monsoon_r1 import scoring as S

STEPS = W.N_OUT
SEASONS = {
    "winter (Dec-Feb)": (12, 1, 2),
    "pre-monsoon (Mar-May)": (3, 4, 5),
    "monsoon (Jun-Sep)": (6, 7, 8, 9),
    "post-monsoon (Oct-Nov)": (10, 11),
}
BARS = {"ss": 0.12, "csi": 0.10, "d4_share": 0.90, "shock_share": 0.90, "out_of_range": 0.01, "trend_drop": 0.03}
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    if not ok:
        FAILS.append(name)


def score_window(sim, split: str, w: dict) -> dict:
    init, doy, truth, tt = W.window_arrays(split, w["index"])
    pred = np.asarray(sim(init, doy, STEPS, None), np.float32)
    bad = S.validity(pred, STEPS)
    r = {
        **w,
        "month": int(tt[0].month),
        "year": int(tt[0].year),
        "invalid": bad,
        "init": init,
        "doy": doy,
        "pred": pred,
    }
    if not bad:
        pers, clim = np.repeat(init[-1:], STEPS, axis=0), baselines.clim_days(tt)
        sk = M.window_skill(pred, truth, pers, clim)
        r.update(
            ss=sk["ss_mean"],
            csi_skill=sk["csi_skill"],
            d4=float(np.mean(1 - S.rmse_lat(pred[3], truth[3]) / S.rmse_lat(pers[3], truth[3]))),
        )
    return r


def mean(xs) -> float:
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return float(np.mean(xs)) if xs else float("nan")


def part1(sim, split: str) -> list[dict]:
    print("\n## 1. Many windows")
    rows = [score_window(sim, split, w) for w in W.event_windows(split, k=5) + W.random_windows(split, n=100)]
    bad = [r for r in rows if r["invalid"]]
    check("valid outputs", not bad, f"{len(rows) - len(bad)}/{len(rows)} windows valid")
    ok = [r for r in rows if not r["invalid"]]
    for typ in W.TYPES:
        rs = [r for r in ok if r["type"] == typ]
        if rs:
            m = mean(r["ss"] for r in rs)
            check(f"skill, {typ}", m >= BARS["ss"], f"mean {m:.3f} over {len(rs)} windows (bar {BARS['ss']})")
    rnd = [r for r in ok if r["type"] == "random"]
    for name, months in SEASONS.items():
        rs = [r for r in rnd if r["month"] in months]
        if rs:
            m = mean(r["ss"] for r in rs)
            check(f"skill, {name}", m >= BARS["ss"], f"mean {m:.3f} over {len(rs)} random windows")
    wet = [r for r in ok if r["month"] in SEASONS["monsoon (Jun-Sep)"]]
    m = mean(r["csi_skill"] for r in wet)
    check("heavy-rain CSI skill, monsoon season", m >= BARS["csi"], f"mean {m:.3f} over {len(wet)} windows")
    share = float(np.mean([r["d4"] > 0 for r in ok]))
    worst = sorted(ok, key=lambda r: r["d4"])[:3]
    check(
        "day 4 beats repeat-yesterday",
        share >= BARS["d4_share"],
        f"in {share:.0%} of {len(ok)} windows; worst: "
        + ", ".join(f"{r['type']} {r['event_day']} {r['d4']:+.3f}" for r in worst),
    )
    return ok


def shock_set(sim, rows, std) -> list[dict]:
    out = []
    for r in rows:
        for nm, box in SHOCKS.items():
            o = np.asarray(sim(r["init"], r["doy"], STEPS, S.make_shock(nm, r["init"][-1], std)), np.float32)
            c = S.causality_checks(r["pred"], o, box, std)
            c.update(
                shock=nm,
                where=f"{r['type']} {r['event_day']}",
                max_std=float(np.abs((o - r["pred"]) / std[:, None, None]).max()),
            )
            out.append(c)
    return out


def part2(sim, rows, std) -> None:
    print("\n## 2. Shocks at scale")
    cases = [r for r in rows if r["type"] != "random"] + [r for r in rows if r["type"] == "random"][:25]
    res = shock_set(sim, cases, std)
    for nm in SHOCKS:
        rs = [c for c in res if c["shock"] == nm]
        for key in ("nonzero", "localized", "propagates", "stable"):
            share = float(np.mean([c[key] for c in rs]))
            fails = [c["where"] for c in rs if not c[key]][:4]
            check(
                f"{nm} {key}",
                share >= BARS["shock_share"],
                f"{share:.0%} of {len(rs)} cases" + (f"; fails e.g. {', '.join(fails)}" if fails else ""),
            )
        worst = max(rs, key=lambda c: c["max_std"])
        print(
            f"      {nm}: largest response {worst['max_std']:.2f} std ({worst['where']}); "
            f"day-1 share near the box min {min(c['near_frac_day1'] for c in rs):.2f}"
        )
    same = [
        np.array_equal(
            r["pred"], np.asarray(sim(r["init"], r["doy"], STEPS, np.zeros((6, 32, 36), np.float32)), np.float32)
        )
        for r in cases
    ]
    check("zero shock bit-identical", all(same), f"{sum(same)}/{len(same)} windows")


def part3(sim, rows, std) -> None:
    print("\n## 3. Shock dose")
    sample = [r for r in rows if r["type"] != "random"][::5][:5]
    for nm, box, scales in (
        ("warm_ocean", SHOCKS["warm_ocean"], (0.5, 1.0, 2.0, -1.0)),
        ("monsoon_stall", SHOCKS["monsoon_stall"], (0.5, 1.0, 2.0)),
    ):
        mono, stable1, cold_ok = [], [], []
        for r in sample:
            base = S.make_shock(nm, r["init"][-1], std)
            resp = {}
            for s in scales:
                o = np.asarray(sim(r["init"], r["doy"], STEPS, base * s), np.float32)
                c = S.causality_checks(r["pred"], o, box, std)
                resp[s] = float(np.abs(o - r["pred"]).mean())
                if s == 1.0:
                    stable1.append(c["stable"])
                if s == -1.0:
                    cold_ok.append(c["localized"] and c["stable"])
            pos = [resp[s] for s in scales if s > 0]
            mono.append(all(a < b for a, b in zip(pos, pos[1:], strict=False)))
        check(
            f"{nm} bigger dose, bigger response",
            all(mono),
            f"{sum(mono)}/{len(mono)} windows (x{'/'.join(str(s) for s in scales if s > 0)})",
        )
        check(f"{nm} grader-size shock stable", all(stable1), f"{sum(stable1)}/{len(stable1)} windows")
        if cold_ok:
            check("cold Bay (-3 K) local and stable", all(cold_ok), f"{sum(cold_ok)}/{len(cold_ok)} windows")


def part4(sim, rows, lo, hi) -> None:
    print("\n## 4. Long runs (100 steps)")
    sample = rows[:: max(1, len(rows) // 10)][:10]
    valid, outside, ratios = [], [], []
    for r in sample:
        o = np.asarray(sim(r["init"], r["doy"], 100, None), np.float32)
        valid.append(not S.validity(o, 100))
        outside.append(float(((o < lo[None, :, None, None]) | (o > hi[None, :, None, None])).mean()))
        s, c = r["doy"]
        doy0 = int(round(np.arctan2(s, c) * 365 / (2 * np.pi))) % 365 or 365
        clim = baselines.climatology()
        for d in (30, 60, 100):
            day = (doy0 + d - 1) % 365 + 1
            ratios.append(S.variance_ratio(o[d - 1], clim[day - 1 if day <= 59 else day]))
    ratios = np.array(ratios)
    check("100-step runs finite and grader-valid", all(valid), f"{sum(valid)}/{len(valid)} runs")
    check("inside the training range", max(outside) <= BARS["out_of_range"], f"worst run {max(outside):.2%} outside")
    rr = np.nanmean(ratios, axis=0)
    check(
        "no blow-up or washing out by day 100",
        bool(((rr >= 0.4) & (rr <= 2.5)).all()),
        "variance vs climatology per channel " + " ".join(f"{x:.2f}" for x in rr),
    )


def part5(sim) -> None:
    print("\n## 5. Year trend (train + validation years, 8 random windows per year)")
    by_year = {}
    for split in ("train", "val"):
        _, t = W.split_arrays(split)
        ok = np.nonzero(W._valid_last(t))[0]
        rng = np.random.default_rng(1)
        for y in sorted(set(t[ok].year)):
            idx = rng.choice(ok[t[ok].year == y], 8, replace=False)
            rs = [
                score_window(sim, split, {"type": "random", "index": int(i), "event_day": "", "label": ""}) for i in idx
            ]
            by_year[int(y)] = mean(r.get("ss") for r in rs)
    years = sorted(by_year)
    print("      " + "  ".join(f"{y}: {by_year[y]:.3f}" for y in years))
    first, last = mean(by_year[y] for y in years[:5]), mean(by_year[y] for y in years[-5:])
    check("later years not worse", last >= first - BARS["trend_drop"], f"first 5 years {first:.3f}, last 5 {last:.3f}")


def part6(url: str, rows) -> None:
    from eval.client import post_raw

    print("\n## 6. API")
    r = rows[0]
    body = {"init_states": r["init"].tolist(), "doy_sincos": r["doy"].tolist(), "steps": 10}

    def post(b):
        return post_raw(url, b)

    def arr(resp):
        return np.asarray(resp.json()["rollout"], np.float32)

    lists = arr(post(body))
    b64 = {
        **body,
        "init_states": {
            "b64": base64.b64encode(r["init"].astype("<f4").tobytes()).decode(),
            "shape": list(r["init"].shape),
        },
    }
    check("base64 == nested lists", np.array_equal(lists, arr(post(b64))), "same rollout")
    zero = {**body, "perturbation": np.zeros((6, 32, 36)).tolist()}
    check("no perturbation == zeros", np.array_equal(lists, arr(post(zero))), "same rollout")
    one, hundred = post({**body, "steps": 1}), post({**body, "steps": 100})
    check(
        "steps 1 and 100",
        one.ok and hundred.ok and len(arr(hundred)) == 100,
        f"{one.status_code} / {hundred.status_code}",
    )
    nan_init = r["init"].copy()
    nan_init[0, 0, 0, 0] = np.nan
    bad = {
        "steps 0": {**body, "steps": 0},
        "steps 101": {**body, "steps": 101},
        "wrong shape": {**body, "init_states": r["init"][:2].tolist()},
        "NaN input": {**body, "init_states": json.loads(json.dumps(nan_init.tolist()).replace("NaN", "null"))},
        "missing field": {"steps": 10},
    }
    codes = {k: post(b).status_code for k, b in bad.items()}
    check(
        "bad inputs refused",
        all(400 <= c < 500 for c in codes.values()),
        ", ".join(f"{k} {c}" for k, c in codes.items()),
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--split", choices=["train", "val"], default="val")
    a = ap.parse_args(argv)
    sim, name = load_target(a.target)
    std = np.array(json.loads((ROOT / "data" / "stats.json").read_text())["std"], np.float32)
    tr, _ = W.split_arrays("train")
    lo, hi = tr.min(axis=(0, 2, 3)), tr.max(axis=(0, 2, 3))
    print(f"# Stress test: {name} on {a.split}")
    rows = part1(sim, a.split)
    part2(sim, rows, std)
    part3(sim, rows, std)
    part4(sim, rows, lo, hi)
    part5(sim)
    if a.target.startswith("http"):
        part6(a.target.rstrip("/"), rows)
    print(f"\n{len(FAILS)} FAIL(s)" + (": " + "; ".join(FAILS) if FAILS else ""))
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
