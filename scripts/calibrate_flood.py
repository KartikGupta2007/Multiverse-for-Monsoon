"""Choose the flood engine's two free parameters on the CALIBRATION list only.

Calibration data: BBMP flood-prone (70) + flood-vulnerable (200) + low-lying (129) points (OpenCity), i.e. places
known to flood in general, not a record of one event. Storm: 5 Sept 2022 IMD rain, 5 h (IMERG), lakes full (reports).
Grid: CAPACITY_FACTOR x FLOODPLAIN_STAGE_M. Rule fixed in advance: maximum lift = hit rate within 250 m / chance level.
The news-sourced test list (data/raw/flood_events) is NOT read here; run_hindcast_flood.py scores it afterwards.
Writes outputs/flood_calibration.json.  Usage: .venv/bin/python scripts/calibrate_flood.py
"""

import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_hindcast_flood as h  # noqa: E402

from twin import config, flood, hindcast, land, risk  # noqa: E402

GRID = {"capacity_factor": [1.0, 0.5, 0.25], "floodplain_stage_m": [2.0, 1.0]}


def main(n=10):
    L = land.load_city("blr")
    H = flood.prepare(L)
    rain, _ = h.imd_rain_on_city(["2022-09-05"], L)
    obs = h.observed_points()  # BBMP calibration list only
    rows = []
    for cap, stage in itertools.product(*GRID.values()):
        flood.CAPACITY_FACTOR, flood.FLOODPLAIN_STAGE_M = cap, stage
        _, md = risk.ensemble(flood.run, n=n, layers=L, hydro=H, rain_mm=rain, duration_h=5.0, lake_fill=1.0)
        fl = md > flood.HOTSPOT_DEPTH_M
        ch, bb = h.chance_level(fl, L, 250)
        s = hindcast.flood_skill(md, L, obs, radius_m=250)
        rows.append(
            {
                "capacity_factor": cap,
                "floodplain_stage_m": stage,
                "pod": s["pod"],
                "chance": ch,
                "lift": s["pod"] / ch,
                "flooded_ha_bbmp": float((fl & bb).sum() * L.cell_area_m2 / 1e4),
            }
        )
        print(rows[-1], flush=True)
    best = max(rows, key=lambda r: r["lift"])
    out = {
        "rule": "max lift on BBMP flood-prone/vulnerable/low-lying list, 250 m",
        "grid": rows,
        "chosen": best,
        "in_code": {"CAPACITY_FACTOR": 0.5, "FLOODPLAIN_STAGE_M": 1.0},
    }
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    (config.OUTPUTS / "flood_calibration.json").write_text(json.dumps(out, indent=2))
    print("chosen:", best)
    assert (best["capacity_factor"], best["floodplain_stage_m"]) == (0.5, 1.0), "update twin/flood.py constants"


if __name__ == "__main__":
    main()
