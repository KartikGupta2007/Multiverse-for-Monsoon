"""Live national state for the twin: the last 3 complete days on the kit grid (decision D24).

Source: ECMWF IFS 0.25° via the Open-Meteo forecast API (no key), sampled at each kit cell centre and turned into
the kit's daily definitions (team/kit/monsoon_r1/contract.py): t2m, u10, v10, msl and tcwv are the mean of the 00, 06,
12 and 18 UTC values; tp is the 24-hour total. Units match the kit: K, mm/day, m/s, Pa, kg/m².
Dashboard side only (never reachable from serve.py or a route file, D11). Needs internet; the core model does not.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

from monsoon.grid import CHANNELS, LAT, LON

API_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_MODEL = "ecmwf_ifs025"
SOURCE = "ECMWF IFS 0.25° via Open-Meteo"
HOURLY = (
    "temperature_2m",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
    "pressure_msl",
    "total_column_integrated_water_vapour",
)
SAMPLE_HOURS = (0, 6, 12, 18)  # the kit's daily mean uses these UTC hours
N_DAYS = 3  # input days, fixed by the API
# Open-Meteo's free tier counts every grid point as one call and allows 600 a minute: 1152 cells go in paced chunks.
POINTS_PER_CALL = 200
PAUSE_S = 22  # between chunks: about 545 points a minute
RETRY_WAIT_S = 65  # after a 429 (minute limit reached)
RETRIES = 3
CACHE_SECONDS = 3600
TIMEOUT_S = 60
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "live"  # gitignored
_CACHE: dict = {}


def _fetch(lats: list[float], lons: list[float]) -> list[dict]:
    """Hourly series for each (lat, lon), from N_DAYS + 1 days ago to today, UTC."""
    q = urllib.parse.urlencode(
        {
            "latitude": ",".join(f"{x:.2f}" for x in lats),
            "longitude": ",".join(f"{x:.2f}" for x in lons),
            "hourly": ",".join(HOURLY),
            "past_days": N_DAYS + 1,
            "forecast_days": 1,
            "models": WEATHER_MODEL,
            "timezone": "UTC",
            "wind_speed_unit": "ms",
        }
    )
    for attempt in range(RETRIES + 1):
        try:
            with urllib.request.urlopen(f"{API_URL}?{q}", timeout=TIMEOUT_S) as r:
                data = json.load(r)
            return data if isinstance(data, list) else [data]
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == RETRIES:
                raise
            time.sleep(RETRY_WAIT_S)
    raise RuntimeError("unreachable")


def daily_fields(hourly: dict, days: list[date]) -> np.ndarray:
    """One point's hourly dict -> float32 [len(days), 6] in kit units and daily definitions."""
    t = [datetime.fromisoformat(s) for s in hourly["time"]]
    out = np.full((len(days), len(CHANNELS)), np.nan, np.float32)
    for k, d in enumerate(days):
        day = [i for i, x in enumerate(t) if x.date() == d]
        samp = [i for i in day if t[i].hour in SAMPLE_HOURS]
        if len(day) < 24 or len(samp) < len(SAMPLE_HOURS):
            continue  # incomplete day: left NaN, the caller refuses it

        def mean(key, idx=samp):
            return float(np.mean([hourly[key][i] for i in idx]))

        speed = np.array([hourly["wind_speed_10m"][i] for i in samp], float)
        frm = np.deg2rad([hourly["wind_direction_10m"][i] for i in samp])  # direction the wind blows from
        out[k] = [
            mean("temperature_2m") + 273.15,  # °C -> K
            float(np.sum([hourly["precipitation"][i] for i in day])),  # hourly totals -> mm/day
            float(np.mean(-speed * np.sin(frm))),  # u10, eastward
            float(np.mean(-speed * np.cos(frm))),  # v10, northward
            mean("pressure_msl") * 100.0,  # hPa -> Pa
            mean("total_column_integrated_water_vapour"),
        ]
    return out


def doy_sincos(d: date) -> np.ndarray:
    """[sin, cos] of 2·pi·doy/365 with a 1-based day of year, as the API sends it (team/CONTRACT.md §1)."""
    a = 2 * np.pi * d.timetuple().tm_yday / 365.0
    return np.array([np.sin(a), np.cos(a)], np.float32)


def live_window(today: date | None = None) -> tuple[np.ndarray, np.ndarray, str]:
    """The last N_DAYS complete UTC days as (init_states [3, 6, 32, 36], doy_sincos [2], label). Cached for an hour."""
    today = today or datetime.now(UTC).date()
    hit = _CACHE.get(today)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    disk = CACHE_DIR / f"live_{today.isoformat()}.npz"
    if disk.exists() and time.time() - disk.stat().st_mtime < CACHE_SECONDS:
        z = np.load(disk)
        out = (z["init"], z["doy"], str(z["label"]))
        _CACHE[today] = (disk.stat().st_mtime, out)
        return out
    days = [today - timedelta(days=n) for n in range(N_DAYS, 0, -1)]
    glat, glon = np.meshgrid(LAT, LON, indexing="ij")
    pts = list(zip(glat.ravel().tolist(), glon.ravel().tolist(), strict=True))
    series = []
    for i in range(0, len(pts), POINTS_PER_CALL):
        if i:
            time.sleep(PAUSE_S)
        chunk = pts[i : i + POINTS_PER_CALL]
        series += _fetch([p[0] for p in chunk], [p[1] for p in chunk])
    if len(series) != len(pts):
        raise RuntimeError(f"Live data: expected {len(pts)} grid points, got {len(series)}")
    cells = np.stack([daily_fields(s["hourly"], days) for s in series])  # [cells, days, 6]
    if not np.isfinite(cells).all():
        raise RuntimeError("Live data is incomplete for the last 3 days; try again later")
    init = cells.reshape(len(LAT), len(LON), N_DAYS, len(CHANNELS)).transpose(2, 3, 0, 1).astype(np.float32)
    init[:, CHANNELS.index("tp")] = np.maximum(init[:, CHANNELS.index("tp")], 0.0)
    label = f"{SOURCE}, {days[0].isoformat()} to {days[-1].isoformat()} (UTC days)"
    out = (init, doy_sincos(days[-1]), label)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(disk, init=init, doy=out[1], label=label)
    _CACHE[today] = (time.time(), out)
    return out


if __name__ == "__main__":  # prefetch: python -m bridge.live
    _, _, text = live_window()
    print(text)
