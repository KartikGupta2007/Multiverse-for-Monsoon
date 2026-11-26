"""Heavy rain flags and 3-day accumulated rain. Screening model, not full physics.

Thresholds (team/DATA_REPORT.md §7): > 10 mm/day is the grader's heavy-rain event (strictly greater); 20 and 50
mm/day are diagnostic levels; 64.5 mm/day is the IMD "heavy rain" class for a station. On a 1-degree grid a
cell mean is far smoother than a station, so >= 64.5 mm is rare here (0.15 % of training cell-days).
"""

import numpy as np

from .common import TP_IDX

# rough: from DATA_REPORT.md; the 3-day level is a rough flood-watch level, calibrate against flood reports.
RAIN = {
    "flags_mm": {"rain_gt10": 10.0, "rain_ge20": 20.0, "rain_ge50": 50.0, "rain_ge64_5": 64.5},
    "acc3_flag_mm": 100.0,  # rough: 3-day total treated as a flood watch on a 1-degree cell
}


def heavy_rain(rollout) -> dict:
    """rollout [steps, 6, 32, 36]. Returns [steps, 32, 36]: one bool per threshold, acc3_mm (float32, the
    rollout's own last 3 days, fewer at the start) and acc3_flag (bool)."""
    tp = np.asarray(rollout, np.float32)[:, TP_IDX]
    out = {}
    for name, thr in RAIN["flags_mm"].items():
        out[name] = tp > thr if name == "rain_gt10" else tp >= thr
    c = np.cumsum(tp, axis=0, dtype=np.float64)
    acc = c.copy()
    acc[3:] -= c[:-3]
    out["acc3_mm"] = acc.astype(np.float32)
    out["acc3_flag"] = out["acc3_mm"] >= RAIN["acc3_flag_mm"]
    return out
