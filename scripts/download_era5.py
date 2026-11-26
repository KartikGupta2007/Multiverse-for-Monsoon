"""Download ERA5 hourly surface fields for the three hindcast events (DATA_SOURCES.md sections 1 and 2).

Needs ~/.cdsapirc (url + key lines) and the ERA5 licence accepted on the CDS website.
Setup:  uv pip install --python .venv cdsapi
Run:    .venv/bin/python -u scripts/download_era5.py   (from the repo root; safe to re-run)

CDS allows only ONE queued request per dataset per user (since Oct 2026; more are "rejected"), and the
queue can take hours. So: few, larger requests, strictly one at a time. Request ids are saved in
data/raw/era5/era5_jobs.json, so a re-run (e.g. after the laptop slept) re-attaches instead of re-queueing.
"""

import json
import sys
import time

import cdsapi
from download_open_data import RAW

DATASET = "reanalysis-era5-single-levels"
VARS = [
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
    "boundary_layer_height",
    "2m_temperature",
    "2m_dewpoint_temperature",
]
ALL_DAYS = [f"{d:02d}" for d in range(1, 32)]  # CDS skips dates that do not exist (e.g. 31 April)
# Most event fields now come from Open-Meteo (scripts/download_openmeteo_era5.py). CDS fills only what
# Open-Meteo lacks: its ERA5 boundary_layer_height is empty for Jan-Jun 2024 (checked 2026-11-25).
# file name: (area [N, W, S, E], year, months, days, variables). Boxes and dates from DATA_SOURCES.md section 1.
REQUESTS = {
    # first CDS test file (Bengaluru flood week); kept, it is the reference the Open-Meteo data was checked against
    "era5_sfc_blr_20220825_20220831.nc": (
        [13.25, 77.30, 12.70, 77.90],
        2022,
        ["08"],
        [f"{d}" for d in range(25, 32)],
        VARS,
    ),
    # Uttarakhand forest fires: BLH only (the Open-Meteo gap)
    "era5_blh_uttarakhand_20240401_20240531.nc": (
        [31.5, 77.5, 28.7, 81.1],
        2024,
        ["04", "05"],
        ALL_DAYS,
        ["boundary_layer_height"],
    ),
}
DONE, BAD = "successful", ("failed", "rejected", "dismissed", "deleted")

if __name__ == "__main__":
    folder = RAW / "era5"
    folder.mkdir(parents=True, exist_ok=True)
    jobs_file = folder / "era5_jobs.json"
    jobs = json.loads(jobs_file.read_text()) if jobs_file.exists() else {}  # file name -> CDS request id
    client = cdsapi.Client().client  # ecmwf.datastores.Client
    for name, (area, year, months, days, variables) in REQUESTS.items():
        out = folder / name
        if out.exists():
            print("have", name)
            continue
        remote = client.get_remote(jobs[name]) if name in jobs else None
        if remote is None or remote.status in BAD:
            remote = client.submit(
                DATASET,
                {
                    "product_type": ["reanalysis"],
                    "variable": variables,
                    "year": [str(year)],
                    "month": months,
                    "day": days,
                    "time": [f"{h:02d}:00" for h in range(24)],
                    "data_format": "netcdf",
                    "download_format": "unarchived",
                    "area": area,
                },
            )
            jobs[name] = remote.request_id
            jobs_file.write_text(json.dumps(jobs, indent=1))
        print("waiting for", name, jobs[name], flush=True)
        while (status := client.get_remote(jobs[name]).status) != DONE:
            if status in BAD:
                sys.exit(f"FAILED {name} {jobs[name]} {status}")
            print(time.strftime("%H:%M"), name, status, flush=True)
            time.sleep(120)
        tmp = out.with_name(name + ".part")
        client.get_remote(jobs[name]).download(str(tmp))
        tmp.rename(out)
        print("got ", name, out.stat().st_size // 1024, "KB", flush=True)

    # data/raw/era5/SOURCE.txt is written by scripts/download_openmeteo_era5.py and covers these CDS files too
    print("ALL DONE")
