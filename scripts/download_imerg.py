"""NASA GPM IMERG V07 via earthaccess (needs EARTHDATA_USERNAME/EARTHDATA_PASSWORD in .env,
and the "NASA GESDISC DATA ARCHIVE" app approved in your Earthdata profile).
  - daily Final GPM_3IMERGDF, India bbox, --start/--end (default 2000-01-01..2024-12-31)
  - half-hourly Late GPM_3IMERGHHL for each event in twin.config.EVENTS (event region bbox)
Granules are global; each one is downloaded to a temp folder, subset to the bbox, saved as
<original name>.<region>.nc and the global original deleted. If subsetting fails the original
is kept instead. Run: .venv/bin/python scripts/download_imerg.py [--start 2015-01-01 --end 2024-12-31] [--skip-daily] [--skip-events]"""
import argparse
import shutil
from pathlib import Path

import earthaccess
import xarray as xr

from _common import BBOX, EVENTS, RAW, env, write_source

BATCH = 48  # granules per download batch (= 1 day of half-hourly) to bound temp disk use


def subset(src: Path, dst: Path, bbox) -> None:
    w, s, e, n = bbox
    group = "Grid" if src.suffix.upper() in (".HDF5", ".H5") else None  # HHL is HDF5 with a Grid group
    with xr.open_dataset(src, group=group, decode_timedelta=False) as ds:
        sub = ds.sel(lon=slice(w, e), lat=slice(s, n)).load()
    for v in sub.variables.values():
        v.encoding = {}  # drop global-file chunking that does not fit the subset
    tmp = dst.with_suffix(".part")
    sub.to_netcdf(tmp, encoding={v: {"zlib": True, "complevel": 4} for v in sub.data_vars})
    tmp.rename(dst)


def fetch(short_name: str, start: str, end: str, bbox, region: str, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    grans = earthaccess.search_data(short_name=short_name, version="07",
                                    temporal=(start, end), bounding_box=bbox)
    print(f"{short_name} {start}..{end}: {len(grans)} granules -> {folder}")
    if not grans:
        print("  WARNING: CMR returned 0 granules; check dates/product on https://disc.gsfc.nasa.gov")
    todo = []
    for g in grans:
        name = g.data_links()[0].rsplit("/", 1)[1]
        if not ((folder / f"{name}.{region}.nc").exists() or (folder / name).exists()):
            todo.append(g)
    print(f"  {len(grans) - len(todo)} already done, {len(todo)} to download")
    tmpdir = folder / "_tmp"
    for i in range(0, len(todo), BATCH):
        for src in earthaccess.download(todo[i:i + BATCH], local_path=tmpdir, show_progress=False):
            src = Path(src)
            try:
                subset(src, folder / f"{src.name}.{region}.nc", bbox)
                src.unlink()
            except Exception as ex:  # keep the original rather than lose the download
                print(f"  subset failed for {src.name} ({ex}); keeping global original")
                shutil.move(src, folder / src.name)
        print(f"  {min(i + BATCH, len(todo))}/{len(todo)}")
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2000-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--skip-daily", action="store_true")
    ap.add_argument("--skip-events", action="store_true")
    a = ap.parse_args()
    env("EARTHDATA_USERNAME"), env("EARTHDATA_PASSWORD")  # fail early with the .env hint
    earthaccess.login(strategy="environment")
    if not a.skip_daily:
        folder = RAW / "imerg" / "daily"
        fetch("GPM_3IMERGDF", a.start, a.end, BBOX["india"], "india", folder)
        write_source(folder, "https://disc.gsfc.nasa.gov/datasets/GPM_3IMERGDF_07/summary",
                     "GPM IMERG Final Run daily 0.1 deg, GPM_3IMERGDF V07 (via earthaccess)",
                     f"{a.start}..{a.end}; each file subset to india bbox {BBOX['india']}")
    if not a.skip_events:
        for event, ev in EVENTS.items():
            folder = RAW / "imerg" / "halfhourly" / event
            fetch("GPM_3IMERGHHL", ev["start"], ev["end"], BBOX[ev["region"]], ev["region"], folder)
            write_source(folder, "https://disc.gsfc.nasa.gov/datasets/GPM_3IMERGHHL_07/summary",
                         "GPM IMERG Late Run half-hourly 0.1 deg, GPM_3IMERGHHL V07 (via earthaccess)",
                         f"event {event} {ev['start']}..{ev['end']}; subset to {ev['region']} bbox {BBOX[ev['region']]}")
