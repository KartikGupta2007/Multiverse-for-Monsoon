"""Download hourly PM2.5 (CPCB stations via OpenAQ v3) for the two smoke events (DATA_SOURCES.md section 4).

Needs OPENAQ_API_KEY in .env.

KNOWN GAP (checked 2026-11-25): OpenAQ has no CPCB data for 2024. Station sensors stop in 2018 and restart
in Feb 2025 (e.g. R K Puram: sensor 35 ends 2018-02-21, sensor 12234787 starts 2025-02-18). So this script
returns ~nothing for the 2024 events; get those from CPCB CCR instead. It still works for 2025+ / live data.
Run:  .venv/bin/python -u scripts/download_openaq.py   (from the repo root; safe to re-run)
"""

import csv
import datetime as dt
import json
import time
import urllib.parse
import urllib.request

from download_open_data import RAW, credential, source_txt

PM25 = 2  # OpenAQ parameter id for pm25 (ug/m3)
# region: (location query, first day, last day). No station within 25 km of Haldwani, so Uttarakhand uses its whole box.
REGIONS = {
    "delhi": ({"coordinates": "28.6139,77.2090", "radius": 25000}, dt.date(2024, 10, 15), dt.date(2024, 11, 30)),
    "uttarakhand": ({"bbox": "77.5,28.7,81.1,31.5"}, dt.date(2024, 4, 1), dt.date(2024, 5, 31)),
}
COLS = ["location_id", "location_name", "provider", "sensor_id", "lat", "lon", "datetime_from_utc", "pm25_ugm3"]


def get(key, path, **query):
    time.sleep(1.1)  # free tier: 60 requests per minute
    url = f"https://api.openaq.org/v3/{path}?{urllib.parse.urlencode(query)}"
    req = urllib.request.Request(url, headers={"X-API-Key": key})
    return json.load(urllib.request.urlopen(req, timeout=120))["results"]


def active(loc, first, last):
    """True if the station reported anything between first and last."""
    a, b = (loc.get("datetimeFirst") or {}).get("utc"), (loc.get("datetimeLast") or {}).get("utc")
    return bool(a and b) and a[:10] <= str(last) and b[:10] >= str(first)


if __name__ == "__main__":
    key = credential("OPENAQ_API_KEY")
    for region, (where, first, last) in REGIONS.items():
        out = RAW / "aq" / region / f"openaq_pm25_{region}_{first:%Y%m%d}_{last:%Y%m%d}.csv"
        if out.exists():
            print("have", out)
            continue
        locs = [
            loc for loc in get(key, "locations", parameters_id=PM25, limit=1000, **where) if active(loc, first, last)
        ]
        print(f"{region}: {len(locs)} stations active in {first}..{last}", flush=True)
        rows = []
        for loc in locs:
            for sensor in (s for s in loc["sensors"] if s["parameter"]["id"] == PM25):
                page = 1
                while True:
                    hours = get(
                        key,
                        f"sensors/{sensor['id']}/hours",
                        limit=1000,
                        page=page,
                        datetime_from=f"{first}T00:00:00Z",
                        datetime_to=f"{last}T23:59:59Z",
                    )
                    rows += [
                        [
                            loc["id"],
                            loc["name"],
                            (loc.get("provider") or {}).get("name"),
                            sensor["id"],
                            loc["coordinates"]["latitude"],
                            loc["coordinates"]["longitude"],
                            h["period"]["datetimeFrom"]["utc"],
                            h["value"],
                        ]
                        for h in hours
                    ]
                    if len(hours) < 1000:
                        break
                    page += 1
            print(f"  {loc['name'][:45]:45} total rows so far {len(rows)}", flush=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".part")
        with open(tmp, "w", newline="") as f:
            csv.writer(f).writerows([COLS] + rows)
        tmp.rename(out)
        print(f"{out.name}: {len(rows)} hourly values", flush=True)
    source_txt(
        RAW / "aq",
        f"""
Source: OpenAQ API v3 (https://api.openaq.org/v3), sensors/<id>/hours, parameter pm25 (ug/m3); data provider mostly CPCB
Regions: {", ".join(f"{r} = {w} for {a}..{b}" for r, (w, a, b) in REGIONS.items())}
Only stations that reported inside the window. Times are UTC (IST = UTC + 5:30). Licence: per provider, see OpenAQ.""",
    )
    print("ALL DONE")
