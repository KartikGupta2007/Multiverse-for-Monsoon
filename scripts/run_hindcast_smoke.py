"""Smoke hindcasts: FIRMS fires + ERA5 wind/BLH -> PM2.5 at CPCB/OpenAQ stations vs observed.

Writes outputs/hindcast_<event>.csv (time, observed, model, fire_increment, background) for the app's Hindcasts tab.
model = background + fire increment; background = 10th percentile of observed PM2.5 over the event
(the part not explained by fires: traffic, dust, industry). Judge it on correlation and peak timing.

Usage: .venv/bin/python scripts/run_hindcast_smoke.py [--event delhi_smog_2024|uk_fire_2024]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, hindcast, met, smoke  # noqa: E402

STATIONS = {"delhi_smog_2024": ["delhi"], "uk_fire_2024": ["haldwani", "dehradun"]}
BIN_DEG = 0.1  # shortcut: fires aggregated to 0.1° × 1 h to keep particle count small


def fire_sources(event: str, t0: pd.Timestamp, t1: pd.Timestamp) -> list[dict]:
    files = sorted((config.RAW / "firms" / event).glob("firms_viirs_*.csv"))
    if not files:
        config.need(config.RAW / "firms" / event, "Run scripts/download_firms.py (needs FIRMS_MAP_KEY).")
    df = pd.concat(pd.read_csv(f) for f in files)
    df["t"] = pd.to_datetime(df["acq_date"]) + pd.to_timedelta(df["acq_time"] // 100, "h") + pd.to_timedelta(df["acq_time"] % 100, "min")
    df = df[(df["t"] >= t0) & (df["t"] <= t1)].copy()
    df["kg"] = smoke.frp_emission_kg(df["frp"].to_numpy(), hours=1.0)
    df["h"] = ((df["t"] - t0) / pd.Timedelta("1h")).astype(int)
    df["lon_b"] = (df["longitude"] / BIN_DEG).round() * BIN_DEG
    df["lat_b"] = (df["latitude"] / BIN_DEG).round() * BIN_DEG
    g = df.groupby(["h", "lon_b", "lat_b"], as_index=False)["kg"].sum()
    return [{"lon": x, "lat": y, "pm25_kg": kg, "start_h": float(h), "duration_h": 1.0}
            for h, x, y, kg in g.itertuples(index=False)]


def observed(city: str) -> pd.DataFrame:
    files = sorted((config.RAW / "aq" / city).glob("pm25_*.csv"))
    if not files:
        return pd.DataFrame()
    df = pd.concat(pd.read_csv(f) for f in files)
    df["time"] = pd.to_datetime(df["datetime_utc"]).dt.tz_localize(None)
    return df


def main(event: str):
    ev = config.EVENTS[event]
    t0, t1 = pd.Timestamp(ev["start"]), pd.Timestamp(ev["end"]) + pd.Timedelta("23h")
    wind = met.load_era5(config.RAW / "era5" / "events" / event).sel(time=slice(t0, t1))
    sources = fire_sources(event, pd.Timestamp(wind.time.values[0]), t1)
    hours = len(wind.time) - 1
    print(f"{event}: {len(sources)} fire sources (0.1°×1h bins), {hours} h")
    pm = smoke.run(sources, wind, wind["blh"], config.BBOX[ev["region"]], hours=hours, n_per_source=20)
    for city in STATIONS[event]:
        obs = observed(city)
        if obs.empty:
            print(f"  no observed PM2.5 for {city} (run scripts/download_openaq.py)")
            continue
        lon, lat = obs["lon"].mean(), obs["lat"].mean()
        inc = pm.sel(lon=lon, lat=lat, method="nearest").to_series()
        o = obs.groupby("time")["pm25_ugm3"].mean()
        bg = float(o.quantile(0.10))
        df = pd.DataFrame({"observed": o}).join(inc.rename("fire_increment"), how="inner")
        df["background"] = bg
        df["model"] = bg + df["fire_increment"]
        out = config.OUTPUTS / f"hindcast_{event}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.rename_axis("time").reset_index().to_csv(out, index=False)
        print(f"  {city}: {hindcast.series_skill(df['model'], df['observed'])} -> {out}")
        return
    print("  no station data for any city; nothing written")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", choices=list(STATIONS), nargs="*", default=list(STATIONS))
    for e in ap.parse_args().event:
        main(e)
