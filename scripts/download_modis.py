"""Download MODIS LST (MOD11A1, 1 km daily) and NDVI (MOD13Q1, 250 m 16-day) for Bengaluru via NASA AppEEARS.

For the heat engine (LST per land type) and the vegetation engine (NDVI history). DATA_SOURCES.md section 3.
Needs EARTHDATA_USERNAME + EARTHDATA_PASSWORD in .env.
Run:  .venv/bin/python -u scripts/download_modis.py   (from the repo root; safe to re-run)

AppEEARS runs the job on its side (often 10-60 min). The task id is saved, so a re-run resumes, not resubmits.
"""

import base64
import json
import time
import urllib.request

from download_open_data import RAW, credential, source_txt

API = "https://appeears.earthdatacloud.nasa.gov/api"
OUT = RAW / "modis"
BOX = [[77.30, 12.70], [77.90, 12.70], [77.90, 13.25], [77.30, 13.25], [77.30, 12.70]]  # Bengaluru, lon/lat
LAYERS = [
    ("MOD11A1.061", "LST_Day_1km"),
    ("MOD11A1.061", "LST_Night_1km"),
    ("MOD11A1.061", "QC_Day"),
    ("MOD13Q1.061", "_250m_16_days_NDVI"),
    ("MOD13Q1.061", "_250m_16_days_pixel_reliability"),
]


def call(path, token=None, data=None, basic=None):
    body = json.dumps(data).encode() if data is not None else (b"" if basic else None)  # login = empty POST
    req = urllib.request.Request(f"{API}/{path}", data=body, method="GET" if body is None else "POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if basic:
        req.add_header("Authorization", "Basic " + base64.b64encode(":".join(basic).encode()).decode())
    return urllib.request.urlopen(req, timeout=300)


if __name__ == "__main__":
    token = json.load(call("login", basic=(credential("EARTHDATA_USERNAME"), credential("EARTHDATA_PASSWORD"))))[
        "token"
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    task_file = OUT / "appeears_task.json"
    if task_file.exists():
        task_id = json.loads(task_file.read_text())["task_id"]
        print("resuming task", task_id)
    else:
        task = {
            "task_type": "area",
            "task_name": "weather_blr_modis_lst_ndvi_2019_2024",
            "params": {
                "dates": [{"startDate": "01-01-2019", "endDate": "12-31-2024"}],
                "layers": [{"product": p, "layer": layer} for p, layer in LAYERS],
                "output": {"format": {"type": "netcdf4"}, "projection": "geographic"},
                "geo": {
                    "type": "FeatureCollection",
                    "features": [
                        {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [BOX]}}
                    ],
                },
            },
        }
        task_id = json.load(call("task", token, task))["task_id"]
        task_file.write_text(json.dumps({"task_id": task_id}))
        print("submitted task", task_id)
    while (status := json.load(call(f"task/{task_id}", token))["status"]) != "done":
        if status == "error":
            raise SystemExit(f"AppEEARS task {task_id} failed")
        print(time.strftime("%H:%M"), "status", status, flush=True)
        time.sleep(60)
    for f in json.load(call(f"bundle/{task_id}", token))["files"]:
        dest = OUT / f["file_name"]
        if dest.exists():
            print("have", dest)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(call(f"bundle/{task_id}/{f['file_id']}", token).read())
        print("got ", dest, dest.stat().st_size // 1024, "KB", flush=True)
    source_txt(
        OUT,
        f"""
Source: NASA AppEEARS ({API}), task {task_id}
Layers: {", ".join(f"{p}:{layer}" for p, layer in LAYERS)}; 2019-01-01..2024-12-31;
Bengaluru box {BOX[0]}..{BOX[2]}; NetCDF4, geographic
LST is Kelvin (scale applied by AppEEARS check attrs); use QC_Day / pixel_reliability to drop cloudy pixels.
Citation: Wan et al. MOD11A1 v061 doi:10.5067/MODIS/MOD11A1.061; Didan MOD13Q1 v061 doi:10.5067/MODIS/MOD13Q1.061""",
    )
    print("ALL DONE")
