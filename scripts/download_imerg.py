"""Download GPM IMERG V07 Final rain, cut to India / Bengaluru on NASA's side (Harmony HOSS subsetter).

Needs EARTHDATA_USERNAME + EARTHDATA_PASSWORD in .env and "NASA GESDISC DATA ARCHIVE" approved in Earthdata.
Setup:  uv pip install --python .venv harmony-py netCDF4
Run:    .venv/bin/python -u scripts/download_imerg.py   (from the repo root; safe to re-run)

Daily files: variables precipitation (mm/day), randomError (use as observation error in assimilation), counts.
Dims are (time, lon, lat). IMERG days are UTC days; IMD days end at 08:30 IST.
ALIGN: IMD[D] ~ IMERG[D-1]. Checked on 2022: corr 0.97 shifted vs 0.81 same-date (central India),
0.87 vs 0.37 (Bengaluru cell). Without the shift, assimilation corrects toward the wrong day.
"""

import datetime as dt
import sys
import traceback
from pathlib import Path

from download_open_data import RAW, credential, source_txt
from harmony import BBox, Client, Collection, Request

INDIA = BBox(66.5, 6.5, 100.0, 38.5)  # DATA_SOURCES.md section 1
BLR = BBox(77.30, 12.70, 77.90, 13.25)
DAILY = "C2723754864-GES_DISC"  # GPM_3IMERGDF V07, Final, daily, 0.1 deg
HALFHOURLY = "C2723754847-GES_DISC"  # GPM_3IMERGHH V07, Final, half-hourly, 0.1 deg

# (folder under raw/imerg, collection, box, start, stop, file-name filter, expected file count)
JOBS = [
    (
        f"daily/{y}",
        DAILY,
        INDIA,
        dt.datetime(y, 1, 1),
        dt.datetime(y, 12, 31, 23, 59, 59),
        f"3IMERG.{y}",
        366 if y % 4 == 0 else 365,
    )
    for y in range(2019, 2025)
]
JOBS.append(
    (
        "halfhourly/blr_20220825_20220910",
        HALFHOURLY,
        BLR,
        dt.datetime(2022, 8, 25),
        dt.datetime(2022, 9, 10, 23, 59, 59),
        "3IMERG.2022",
        17 * 48,
    )
)

if __name__ == "__main__":
    client = Client(auth=(credential("EARTHDATA_USERNAME"), credential("EARTHDATA_PASSWORD")))
    failed = []
    for folder, coll, box, start, stop, pattern, expected in JOBS:
        out = RAW / "imerg" / folder
        have = len(list(out.glob(f"*{pattern}*.nc4"))) if out.exists() else 0
        if have >= expected:
            print(f"have {folder} ({have} files)")
            continue
        print(f"=== {folder}: submitting ({have}/{expected} files present)", flush=True)
        try:
            out.mkdir(parents=True, exist_ok=True)
            # skip_preview: without it Harmony pauses big jobs after a few granules
            job = client.submit(
                Request(
                    collection=Collection(id=coll),
                    spatial=box,
                    skip_preview=True,
                    temporal={"start": start, "stop": stop},
                )
            )
            print("job", job, flush=True)
            client.wait_for_processing(job)
            for f in client.download_all(job, directory=str(out), overwrite=True):
                p = Path(f.result())  # Harmony prefixes a per-job id; drop it so re-runs replace, not duplicate
                p.replace(p.with_name(p.name.split("_", 1)[1]))
            have = len(list(out.glob(f"*{pattern}*.nc4")))
            print(f"{folder}: {have}/{expected} files", flush=True)
            if have < expected:
                failed.append(f"{folder}: only {have}/{expected} files")
        except Exception:
            traceback.print_exc()
            failed.append(folder)
    source_txt(
        RAW / "imerg",
        """
Source: NASA GES DISC GPM IMERG V07 Final, subset by NASA Harmony (sds/HOSS-geographic), https://harmony.earthdata.nasa.gov
daily/<year>/: GPM_3IMERGDF V07, India box 66.5-100E 6.5-38.5N, 2019-2024, mm/day, dims (time, lon, lat)
halfhourly/blr_20220825_20220910/: GPM_3IMERGHH V07, Bengaluru box 77.3-77.9E 12.7-13.25N, Sept 2022 flood event
IMERG day = UTC day (05:30 IST to 05:30 IST). IMD day D ends 08:30 IST on D.
ALIGN: IMD[D] ~ IMERG[D-1] (2022 check: corr 0.97 shifted vs 0.81 same-date, central India box).
Citation: Huffman et al., GPM IMERG Final Precipitation V07, doi:10.5067/GPM/IMERGDF/DAY/07""",
    )
    print("\nFAILED:\n  " + "\n  ".join(failed) if failed else "\nALL DONE")
    sys.exit(1 if failed else 0)
