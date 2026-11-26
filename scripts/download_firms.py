"""Download NASA FIRMS VIIRS fire points over India for the two fire events (DATA_SOURCES.md section 4).

Needs FIRMS_MAP_KEY in .env.
Run:  .venv/bin/python -u scripts/download_firms.py   (from the repo root; safe to re-run)
"""
import csv
import datetime as dt
import io
import sys
import urllib.request
from pathlib import Path

from download_open_data import RAW, source_txt

INDIA = "66.5,6.5,100.0,38.5"  # west,south,east,north (DATA_SOURCES.md section 1)
SOURCES = ["VIIRS_SNPP_SP", "VIIRS_NOAA20_SP"]  # SP = standard (archived) processing, covers 2024
PERIODS = {
    "2024_apr_may": (dt.date(2024, 4, 1), dt.date(2024, 5, 31)),     # Uttarakhand forest fires
    "2024_oct_nov": (dt.date(2024, 10, 15), dt.date(2024, 11, 30)),  # Punjab/Haryana stubble burning
}
API = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"


def fetch_period(key, source, first, last):
    """All rows for [first, last], in 5-day requests (the API maximum). Returns (header, rows)."""
    header, rows, day = None, [], first
    while day <= last:
        n = min(5, (last - day).days + 1)
        text = urllib.request.urlopen(f"{API}/{key}/{source}/{INDIA}/{n}/{day}", timeout=120).read().decode()
        if not text.startswith("latitude"):  # the API answers errors as plain text with status 200
            raise RuntimeError(f"{source} {day}: {text[:200]}")
        part = list(csv.reader(io.StringIO(text)))
        header, rows = part[0], rows + part[1:]
        day += dt.timedelta(days=n)
    return header, rows


if __name__ == "__main__":
    env = dict(l.split("=", 1) for l in Path(".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
    key = env["FIRMS_MAP_KEY"].strip()
    for period, (first, last) in PERIODS.items():
        for source in SOURCES:
            out = RAW / "firms" / period / f"firms_{source.lower()}_india_{first:%Y%m%d}_{last:%Y%m%d}.csv"
            if out.exists():
                print("have", out)
                continue
            header, rows = fetch_period(key, source, first, last)
            dates = sorted({r[header.index("acq_date")] for r in rows})
            # check the API really returned our window (DATE is the first day of each request)
            if not rows or dates[0] < str(first) or dates[-1] > str(last):
                sys.exit(f"{out.name}: unexpected dates {dates[:1]}..{dates[-1:]} for {first}..{last}")
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_name(out.name + ".part")
            with open(tmp, "w", newline="") as f:
                csv.writer(f).writerows([header] + rows)
            tmp.rename(out)
            print(f"{out.name}: {len(rows)} fire points, {dates[0]}..{dates[-1]}", flush=True)
    source_txt(RAW / "firms", f"""
Source: NASA FIRMS area API, {API}/<MAP_KEY>/<SOURCE>/{INDIA}/<days>/<date>
Sources: {', '.join(SOURCES)} (VIIRS 375 m active fire points, standard processing)
Periods: {', '.join(f'{p} = {a}..{b}' for p, (a, b) in PERIODS.items())}; area = India bbox {INDIA}
Citation: NASA FIRMS, https://doi.org/10.5067/FIRMS/VIIRS/VNP14IMGT_NRT.002 (and NOAA-20 equivalent)""")
    print("ALL DONE")
