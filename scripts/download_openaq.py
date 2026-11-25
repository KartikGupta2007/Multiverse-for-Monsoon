"""OpenAQ v3 hourly PM2.5 (CPCB stations etc.) for smoke-event cities (needs OPENAQ_API_KEY in .env).
Finds PM2.5 locations in each city bbox (GET /v3/locations?bbox=..&parameters_id=2), then pages
through GET /v3/sensors/{id}/hours for the event window. One CSV per city.
Run: .venv/bin/python scripts/download_openaq.py"""
import time

import pandas as pd
import requests

from _common import RAW, env, write_source

API = "https://api.openaq.org/v3"
PM25 = 2  # OpenAQ parameter id for pm25
LIMIT = 1000
# city -> (bbox lon_min, lat_min, lon_max, lat_max, start, end); windows = EVENTS delhi_smog_2024 / uk_fire_2024
CITIES = {
    "delhi": ((76.84, 28.40, 77.35, 28.88), "2024-10-15", "2024-11-30"),
    "dehradun": ((77.90, 30.20, 78.15, 30.45), "2024-04-01", "2024-05-31"),
    "haldwani": ((79.40, 29.10, 79.60, 29.30), "2024-04-01", "2024-05-31"),
}


def get(session: requests.Session, path: str, **params) -> dict:
    for _ in range(5):
        r = session.get(f"{API}{path}", params=params, timeout=60)
        if r.status_code == 429:  # free tier: 60 req/min, 2000 req/h
            wait = int(float(r.headers.get("x-ratelimit-reset", 60) or 60)) + 1
            print(f"  rate limited, sleeping {wait}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        time.sleep(1.1)
        return r.json()
    raise RuntimeError(f"OpenAQ kept rate-limiting {path}")


def hours(session, sensor_id: int, start: str, end: str) -> list[dict]:
    rows, page = [], 1
    to = (pd.Timestamp(end) + pd.Timedelta(days=1)).date().isoformat()  # end date inclusive
    while True:
        res = get(session, f"/sensors/{sensor_id}/hours", datetime_from=start, datetime_to=to,
                  limit=LIMIT, page=page)["results"]
        rows += res
        if len(res) < LIMIT:
            return rows
        page += 1


if __name__ == "__main__":
    s = requests.Session()
    s.headers["X-API-Key"] = env("OPENAQ_API_KEY")
    for city, (bbox, start, end) in CITIES.items():
        folder = RAW / "aq" / city
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"pm25_{city}_{start.replace('-', '')}_{end.replace('-', '')}.csv"
        if out.exists():
            print(f"exists, skip: {out}")
            continue
        locs = get(s, "/locations", bbox=",".join(map(str, bbox)), parameters_id=PM25, limit=LIMIT)["results"]
        sensors = [(loc, sen) for loc in locs for sen in loc["sensors"] if sen["parameter"]["name"] == "pm25"]
        print(f"OpenAQ {city}: {len(locs)} locations, {len(sensors)} PM2.5 sensors, {start}..{end} -> {out}")
        rows = []
        for loc, sen in sensors:
            res = hours(s, sen["id"], start, end)
            print(f"  {loc['name']} (sensor {sen['id']}): {len(res)} hours")
            rows += [{
                "location_id": loc["id"], "location": loc["name"],
                "provider": (loc.get("provider") or {}).get("name"),
                "lat": loc["coordinates"]["latitude"], "lon": loc["coordinates"]["longitude"],
                "sensor_id": sen["id"],
                "datetime_utc": h["period"]["datetimeFrom"]["utc"],
                "datetime_local": h["period"]["datetimeFrom"]["local"],
                "pm25_ugm3": h["value"],
                "coverage_pct": (h.get("coverage") or {}).get("percentCoverage"),
            } for h in res]
        if not rows:
            print(f"  WARNING: no PM2.5 hours for {city}; nothing written")
            continue
        pd.DataFrame(rows).to_csv(out, index=False)
        write_source(folder, f"{API}/locations?bbox=...&parameters_id={PM25} + {API}/sensors/<id>/hours",
                     "OpenAQ v3 hourly PM2.5 (µg/m³), mostly CPCB CAAQMS stations",
                     f"{city} bbox {bbox}, {start}..{end} (UTC hour starts)")
