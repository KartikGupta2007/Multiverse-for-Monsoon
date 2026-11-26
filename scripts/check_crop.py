"""Plausibility check of the crop water-stress product on a known event (no yield data used).

2023 had a deficient monsoon in Karnataka (most taluks declared drought, Sept 2023); 2022 was wet.
Rice sown 15 June, season to 30 Sept, observed IMD data. Writes outputs/crop_check.json.
Usage: .venv/bin/python scripts/check_crop.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, hazards  # noqa: E402

KARNATAKA_BOX = {"lat": slice(12.0, 18.0), "lon": slice(74.5, 78.5)}  # rough box around the state

if __name__ == "__main__":
    out = {}
    for y in (2022, 2023):
        loss = hazards.kharif_stress(f"{y}-09-30", crop="rice")
        out[str(y)] = {"india_mean": float(loss.mean()), "karnataka_box_mean": float(loss.sel(**KARNATAKA_BOX).mean())}
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    (config.OUTPUTS / "crop_check.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
