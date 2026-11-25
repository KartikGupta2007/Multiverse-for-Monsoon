"""Recent data for the live demo ("today's forecast"). Re-run close to the demo to refresh it.

- IMD archive for last year (rain 0.25 deg, tmax/tmin 1.0 deg) -> data/raw/imd/<var>/<year>.grd|GRD
- IMD real-time, 1 Jan this year .. yesterday (rain 0.25 deg, tmax/tmin 0.5 deg!) -> data/raw/imd_realtime/<var>/
- IMERG V07 Late daily (GPM_3IMERGDL), last 30 days, India -> data/raw/imerg/late_daily/<start>_<end>/
Needs EARTHDATA_USERNAME/PASSWORD in .env for IMERG.
Run:  .venv/bin/python -u scripts/download_recent.py   (from the repo root)
"""
import datetime as dt
import sys
import traceback
from pathlib import Path

import imdlib
from harmony import BBox, Client, Collection, Request

from download_open_data import RAW, imd, source_txt

TODAY = dt.date.today()
LAST_YEAR = TODAY.year - 1
INDIA = BBox(66.5, 6.5, 100.0, 38.5)
IMERG_LATE_DAILY = "C2723754859-GES_DISC"  # GPM_3IMERGDL V07, ~14 h latency


def imd_realtime():
    start, end = dt.date(TODAY.year, 1, 1), TODAY - dt.timedelta(days=1)
    for var in ("rain", "tmax", "tmin"):
        out = RAW / "imd_realtime" / var
        out.mkdir(parents=True, exist_ok=True)
        try:
            imdlib.get_real_data(var, str(start), str(end), file_dir=str(out))
        except imdlib.util.DataNotAvailableError as e:
            # IMD publishes each variable with its own delay; the days before the gap are already saved
            print(f"{var}: stops before the newest day ({e})", flush=True)
    source_txt(RAW / "imd_realtime", f"""
Source: IMD real-time gridded daily data via imdlib.get_real_data, {start}..{end} (or the last day IMD has published)
rain/: 0.25 deg. tmax/, tmin/: 0.5 deg (the archive in data/raw/imd uses 1.0 deg: regrid before joining).
Read with: imdlib.open_real_data(var, '{start}', '{end}', 'data/raw/imd_realtime/<var>')
Provisional data: IMD replaces it with the archive version the next year. Same day rule as the archive (day ends 08:30 IST).""")


def imerg_late():
    env = dict(l.split("=", 1) for l in Path(".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
    start, end = TODAY - dt.timedelta(days=30), TODAY - dt.timedelta(days=1)
    out = RAW / "imerg" / "late_daily" / f"{start:%Y%m%d}_{end:%Y%m%d}"
    if len(list(out.glob("*.nc4"))) >= 29:
        print("have", out)
        return
    out.mkdir(parents=True, exist_ok=True)
    client = Client(auth=(env["EARTHDATA_USERNAME"].strip(), env["EARTHDATA_PASSWORD"].strip()))
    job = client.submit(Request(collection=Collection(id=IMERG_LATE_DAILY), spatial=INDIA, skip_preview=True,
                                temporal={"start": dt.datetime.combine(start, dt.time()),
                                          "stop": dt.datetime.combine(end, dt.time(23, 59, 59))}))
    print("imerg late job", job, flush=True)
    client.wait_for_processing(job)
    for f in client.download_all(job, directory=str(out), overwrite=True):
        p = Path(f.result())
        p.replace(p.with_name(p.name.split("_", 1)[1]))
    print(f"imerg late: {len(list(out.glob('*.nc4')))} files in {out}", flush=True)


STEPS = [(f"IMD archive {LAST_YEAR} {v}", lambda v=v: imd(v, [LAST_YEAR])) for v in ("rain", "tmax", "tmin")]
STEPS += [("IMD real-time this year", imd_realtime), ("IMERG Late daily, last 30 days", imerg_late)]

if __name__ == "__main__":
    failed = []
    for name, step in STEPS:
        print(f"\n=== {name}", flush=True)
        try:
            step()
        except Exception:
            traceback.print_exc()
            failed.append(name)
    print("\nFAILED:\n  " + "\n  ".join(failed) if failed else "\nALL DONE")
    sys.exit(1 if failed else 0)
