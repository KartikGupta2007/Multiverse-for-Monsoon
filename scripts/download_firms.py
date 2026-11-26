"""NASA FIRMS VIIRS active-fire points via the area API (needs FIRMS_MAP_KEY in .env).
Sources VIIRS_SNPP_SP + VIIRS_NOAA20_SP (standard processing archive).
API allows DAY_RANGE 1..5, so each window is fetched in 5-day chunks, then merged per event.
Run: .venv/bin/python scripts/download_firms.py"""
import time

import pandas as pd
import requests

from _common import BBOX, RAW, env, write_source

API = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
SOURCES = ["VIIRS_SNPP_SP", "VIIRS_NOAA20_SP"]
MAX_DAYS = 5  # API limit for DAY_RANGE
# event key (twin.config.EVENTS) -> (region, start, end); full fire-season months
WINDOWS = {
    "delhi_smog_2024": ("punjab_delhi", "2024-10-01", "2024-11-30"),
    "uk_fire_2024": ("uttarakhand", "2024-04-01", "2024-05-31"),
}


def chunks(start: str, end: str):
    """Yield (chunk_start, n_days) covering [start, end] with n_days <= MAX_DAYS."""
    for d in pd.date_range(start, end, freq=f"{MAX_DAYS}D"):
        yield d.date(), min(MAX_DAYS, (pd.Timestamp(end) - d).days + 1)


assert list(chunks("2024-04-01", "2024-04-12"))[-1][1] == 2  # 1-5, 6-10, 11-12

if __name__ == "__main__":
    key = env("FIRMS_MAP_KEY")
    for event, (region, start, end) in WINDOWS.items():
        folder = RAW / "firms" / event
        (folder / "chunks").mkdir(parents=True, exist_ok=True)
        w, s, e, n = BBOX[region]
        merged = folder / f"firms_viirs_{region}_{start.replace('-', '')}_{end.replace('-', '')}.csv"
        parts = []
        for src in SOURCES:
            for day, ndays in chunks(start, end):
                out = folder / "chunks" / f"firms_{src.lower()}_{region}_{day:%Y%m%d}_{ndays}d.csv"
                parts.append((src, out))
                if out.exists():
                    continue
                print(f"FIRMS {src} {region} {day} +{ndays}d -> {out.name}")
                r = requests.get(f"{API}/{key}/{src}/{w},{s},{e},{n}/{ndays}/{day}", timeout=120)
                r.raise_for_status()
                if not r.text.startswith("latitude"):  # API returns plain-text errors with HTTP 200
                    raise RuntimeError(f"FIRMS error for {src} {day}: {r.text[:200]}")
                out.write_text(r.text)
                time.sleep(1)  # stay well under 5000 transactions / 10 min
        df = pd.concat([pd.read_csv(p).assign(source=src) for src, p in parts], ignore_index=True).drop_duplicates()
        df.to_csv(merged, index=False)
        print(f"merged {len(df)} fire points -> {merged}")
        write_source(folder, f"{API}/<MAP_KEY>/<SOURCE>/{w},{s},{e},{n}/<DAY_RANGE>/<DATE>",
                     "NASA FIRMS VIIRS 375 m active fires: " + ", ".join(SOURCES),
                     f"{event}: {region} bbox {BBOX[region]}, {start}..{end}; 5-day chunks in chunks/, merged file "
                     f"{merged.name} has a 'source' column")
