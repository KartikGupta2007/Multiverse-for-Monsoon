"""One command before the demo: refresh live data, then precompute the live outputs the app can show instantly.

Steps (each step reports and continues if it fails, so a missing network never blocks the demo):
  1. scripts/download_recent.py  - IMD real-time grids + IMERG Late (needs network; Earthdata login for IMERG)
  2. live 3-day Bengaluru flood outlook from the UNet forecast  -> outputs/live_outlook.npz + live_outlook.json
  3. satellite flood nowcast for the latest day (IMERG Late)     -> outputs/live_nowcast.npz + live_nowcast.json
  4. national hazard outlook (heavy rain, heatwave chance)       -> outputs/live_hazards.npz + .json
  5. kharif rice water stress, season to date                     -> outputs/kharif_stress.npz + .json
Usage: .venv/bin/python -u scripts/prepare_demo.py [--skip-download]
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin import config, flood, hazards, land, outlook  # noqa: E402
from twin.national.data import latest_date  # noqa: E402


def step(name, fn):
    print(f"== {name}", flush=True)
    try:
        return fn()
    except Exception as e:  # keep going: the demo can run on whatever succeeded
        print(f"   FAILED: {type(e).__name__}: {e}", flush=True)


def save(name, arrays, meta):
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(config.OUTPUTS / f"{name}.npz", **arrays)
    (config.OUTPUTS / f"{name}.json").write_text(json.dumps(meta, indent=2, default=float))
    print(f"   -> outputs/{name}.npz/.json: {meta}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-download", action="store_true")
    a = ap.parse_args()
    if not a.skip_download:
        step(
            "refresh IMD real-time + IMERG Late",
            lambda: subprocess.run(
                [sys.executable, "-u", str(ROOT / "scripts" / "download_recent.py")], check=True, cwd=ROOT
            ),
        )
    date = str(latest_date().date())
    print(f"latest IMD day: {date}", flush=True)
    L = land.load_city("blr")
    H = flood.prepare(L)

    fill = (
        step("lake state from the last 10 days of IMD rain", lambda: outlook.lake_fill_from_antecedent(date, L)) or 0.0
    )
    print(f"   lake_fill = {fill:.2f}", flush=True)

    def do_outlook():
        o = outlook.city_flood_outlook(date, L, H, lake_fill=fill)
        save(
            "live_outlook",
            {f"prob_d{x['lead']}": x["prob"].astype("float32") for x in o},
            {
                "issued": date,
                "lake_fill": fill,
                "days": [
                    {k: x[k] for k in ("lead", "valid", "rain_mean_mm", "rain_max_mm", "flooded_ha", "exposure")}
                    for x in o
                ],
            },
        )

    def do_nowcast():
        n = outlook.city_flood_nowcast(date, L, H, source="imerg", lake_fill=fill)
        save(
            "live_nowcast",
            {"prob": n["prob"].astype("float32"), "mean_depth": n["mean_depth"].astype("float32")},
            {
                **{k: n[k] for k in ("date", "source", "rain_mean_mm", "rain_max_mm", "flooded_ha", "exposure")},
                "lake_fill": fill,
            },
        )

    def do_hazards():
        o = hazards.hazard_outlook(date)
        keys = ("heavy_rain", "very_heavy_rain", "heatwave", "heavy_rain_alarm", "heatwave_alarm")
        save(
            "live_hazards",
            {f"{k}_d{x['lead']}": x[k].values.astype("float32") for x in o for k in keys if k in x},
            {
                "issued": date,
                "rules": o[0].get("rules"),
                "days": [
                    {
                        "lead": x["lead"],
                        "valid": x["valid"],
                        "cells_heavy_rain_chance_ge_30pct": int((x["heavy_rain"] >= 0.3).sum()),
                        "cells_heatwave_chance_ge_30pct": int((x["heatwave"] >= 0.3).sum()),
                        "cells_heavy_rain_alarm": int((x["heavy_rain_alarm"] > 0).sum())
                        if "heavy_rain_alarm" in x
                        else None,
                        "cells_heatwave_alarm": int((x["heatwave_alarm"] > 0).sum()) if "heatwave_alarm" in x else None,
                    }
                    for x in o
                ],
            },
        )

    def do_kharif():
        k = hazards.kharif_stress(date, crop="rice")
        save("kharif_stress", {"yield_loss": k.values}, {**k.attrs, "india_mean": float(k.mean())})

    step("national hazard outlook (heavy rain, heatwave)", do_hazards)
    step("kharif rice water stress, season to date", do_kharif)
    step("3-day flood outlook from the forecast", do_outlook)
    step("satellite flood nowcast (IMERG)", do_nowcast)


if __name__ == "__main__":
    main()
