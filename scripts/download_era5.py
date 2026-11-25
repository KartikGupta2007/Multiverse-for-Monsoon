"""ERA5 single levels via cdsapi (needs CDSAPI_URL/CDSAPI_KEY in .env and the ERA5 licence
accepted on the dataset page). Variables: u10, v10, blh, t2m, d2m. India bbox.
  - national: one request per month, --start/--end YYYY-MM (default 2015-01..2024-12),
    every --step hours (default 1 = hourly; --step 6 cuts size 6x)
  - events: each twin.config.EVENTS window, hourly, one request per calendar month in the window
Run: .venv/bin/python scripts/download_era5.py [--start 2015-01 --end 2024-12 --step 1] [--skip-national] [--skip-events]"""
import argparse
import calendar
import datetime as dt

import cdsapi
import pandas as pd

from _common import BBOX, EVENTS, RAW, env, write_source

DATASET = "reanalysis-era5-single-levels"
VARIABLES = ["10m_u_component_of_wind", "10m_v_component_of_wind", "boundary_layer_height",
             "2m_temperature", "2m_dewpoint_temperature"]
W, S, E, N = BBOX["india"]


def request(year: int, month: int, days: list[int], hours: list[int]) -> dict:
    return {
        "product_type": ["reanalysis"],
        "variable": VARIABLES,
        "year": [f"{year}"],
        "month": [f"{month:02d}"],
        "day": [f"{d:02d}" for d in days],
        "time": [f"{h:02d}:00" for h in hours],
        "area": [N, W, S, E],  # CDS order: North, West, South, East
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


def get(client, req: dict, out) -> None:
    if out.exists():
        print(f"exists, skip: {out.name}")
        return
    print(f"ERA5 {req['year'][0]}-{req['month'][0]} days {req['day'][0]}..{req['day'][-1]} "
          f"{len(req['time'])} times/day -> {out}")
    tmp = out.with_suffix(".part")
    client.retrieve(DATASET, req).download(str(tmp))
    tmp.rename(out)


def event_months(start: str, end: str):
    """Yield (year, month, [days]) for each calendar month inside [start, end]."""
    for p in pd.period_range(start, end, freq="M"):
        days = pd.date_range(max(pd.Timestamp(start), p.start_time), min(pd.Timestamp(end), p.end_time))
        yield p.year, p.month, list(days.day)


assert list(event_months("2022-08-25", "2022-09-10")) == [
    (2022, 8, list(range(25, 32))), (2022, 9, list(range(1, 11)))]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2015-01")
    ap.add_argument("--end", default="2024-12")
    ap.add_argument("--step", type=int, default=1, help="hours between national time steps")
    ap.add_argument("--skip-national", action="store_true")
    ap.add_argument("--skip-events", action="store_true")
    a = ap.parse_args()
    env("CDSAPI_URL"), env("CDSAPI_KEY")  # .env loaded by twin.config; cdsapi reads these env vars
    client = cdsapi.Client()
    folder = RAW / "era5"
    folder.mkdir(parents=True, exist_ok=True)
    if not a.skip_national:
        for p in pd.period_range(a.start, a.end, freq="M"):
            days = list(range(1, calendar.monthrange(p.year, p.month)[1] + 1))
            out = folder / f"era5_met_india_{p.year}{p.month:02d}.nc"
            get(client, request(p.year, p.month, days, list(range(0, 24, a.step))), out)
    if not a.skip_events:
        for event, ev in EVENTS.items():
            sub = folder / "events" / event
            sub.mkdir(parents=True, exist_ok=True)
            for y, m, days in event_months(ev["start"], ev["end"]):
                out = sub / f"era5_met_india_{y}{m:02d}{days[0]:02d}_{y}{m:02d}{days[-1]:02d}.nc"
                get(client, request(y, m, days, list(range(24))), out)
    write_source(folder, f"https://cds.climate.copernicus.eu/datasets/{DATASET}",
                 f"ERA5 hourly single levels ({DATASET}), 0.25 deg: " + ", ".join(VARIABLES),
                 f"india bbox {BBOX['india']}; national {a.start}..{a.end} every {a.step} h "
                 f"(era5_met_india_YYYYMM.nc); events hourly in events/<event>/; run {dt.date.today()}")
