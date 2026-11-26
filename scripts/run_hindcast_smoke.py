"""Smoke hindcasts: FIRMS fires + ERA5 wind/BLH -> PM2.5 at CPCB/OpenAQ stations vs observed.

Writes outputs/hindcast_<event>.csv (time, observed, model, fire_increment, background) for the app's Hindcasts tab.
model = background + fire increment; background = 10th percentile of observed PM2.5 in the 30 days BEFORE the
event (local traffic, dust, industry), so no observation from the scored period enters the model.
Judge it on correlation and peak timing.

Usage: .venv/bin/python scripts/run_hindcast_smoke.py [--event delhi_smog_2024|uk_fire_2024]
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, hindcast, met, smoke  # noqa: E402

# CPCB CAAQMS station files data/raw/aq/cpcb/<prefix>_*.csv, compared at the city centre (rough: model grid is ~5 km)
STATIONS = {
    "delhi_smog_2024": {"delhi": (77.21, 28.61)},
    "uk_fire_2024": {"dehradun": (78.03, 30.32), "rishikesh": (78.27, 30.09), "kashipur": (78.96, 29.21)},
}
MET = {
    "delhi_smog_2024": "openmeteo_era5_punjab-delhi_20241015_20241130.nc",
    "uk_fire_2024": "openmeteo_era5_uttarakhand_20240401_20240531.nc",
}
# Open-Meteo has no BLH for Jan-Jun 2024: real ERA5 BLH from CDS (scripts/download_cds_blh.py) fills it;
# without that file, borrow ERA5 BLH from the same season one year earlier (same grid)
BLH_CDS = {"uk_fire_2024": "cds/era5_blh_uttarakhand_20240401_20240531.nc"}
BLH_PROXY = {"uk_fire_2024": "openmeteo_era5_uttarakhand_2023_20230401_20230531.nc"}
BIN_DEG = 0.1  # shortcut: fires aggregated to 0.1° × 1 h to keep particle count small


def fire_sources(event: str, t0: pd.Timestamp, t1: pd.Timestamp) -> list[dict]:
    files = sorted((config.RAW / "firms" / event).glob("firms_viirs_*.csv"))
    if not files:
        config.need(config.RAW / "firms" / event, "Run scripts/download_firms.py (needs FIRMS_MAP_KEY).")
    df = pd.concat(pd.read_csv(f) for f in files)
    df["t"] = (
        pd.to_datetime(df["acq_date"])
        + pd.to_timedelta(df["acq_time"] // 100, "h")
        + pd.to_timedelta(df["acq_time"] % 100, "min")
    )
    df = df[(df["t"] >= t0) & (df["t"] <= t1)].copy()
    df["kg"] = smoke.frp_emission_kg(df["frp"].to_numpy(), hours=1.0)
    df["h"] = ((df["t"] - t0) / pd.Timedelta("1h")).astype(int)
    df["lon_b"] = (df["longitude"] / BIN_DEG).round() * BIN_DEG
    df["lat_b"] = (df["latitude"] / BIN_DEG).round() * BIN_DEG
    g = df.groupby(["h", "lon_b", "lat_b"], as_index=False)["kg"].sum()
    return [
        {"lon": x, "lat": y, "pm25_kg": kg, "start_h": float(h), "duration_h": 1.0}
        for h, x, y, kg in g.itertuples(index=False)
    ]


def station_files(city: str) -> list:
    return sorted((config.RAW / "aq" / "cpcb").glob(f"{city}_*.csv"))


def station_coords(city: str, centre) -> list:
    """(lon, lat) per CPCB station from stations.csv; city centre if the list is missing."""
    p = config.RAW / "aq" / "cpcb" / "stations.csv"
    if not p.exists():
        return [centre]
    st = pd.read_csv(p).set_index("file")
    return [
        (float(st.loc[f.name, "lon"]), float(st.loc[f.name, "lat"])) if f.name in st.index else centre
        for f in station_files(city)
    ]


def observed(city: str) -> pd.Series:
    """Hourly PM2.5 (µg/m³) averaged over the city's CPCB stations, UTC index. Empty if no files."""
    files = station_files(city)
    if not files:
        return pd.Series(dtype=float)
    series = []
    for f in files:
        df = pd.read_csv(f, usecols=[0, 1])
        # CPCB stamps the start of an IST hour; IST - 5:30 + 30 min = UTC centre of that hour, on the model's grid
        t = pd.to_datetime(df.iloc[:, 0]) - pd.Timedelta(hours=5)
        series.append(pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values, index=t))
    return pd.concat(series, axis=1).mean(axis=1).dropna()


def main(event: str):
    ev = config.EVENTS[event]
    t0, t1 = pd.Timestamp(ev["start"]), pd.Timestamp(ev["end"]) + pd.Timedelta("23h")
    met_file = config.RAW / "era5" / MET[event]
    wind = met.load_era5(met_file if met_file.exists() else config.RAW / "era5" / "events" / event).sel(
        time=slice(t0, t1)
    )
    blh = wind["blh"]
    real = config.RAW / "era5" / BLH_CDS.get(event, "-")
    if blh.isnull().any() and real.is_file():
        blh = blh.fillna(met.load_era5(real)["blh"].reindex_like(blh, method="nearest"))
        print(f"  BLH from {real.name} (ERA5, Copernicus CDS)")
    proxy = config.RAW / "era5" / BLH_PROXY.get(event, "-")
    if blh.isnull().any() and proxy.is_file():
        p = met.load_era5(proxy)["blh"]
        p = p.assign_coords(time=p["time"].to_index() + pd.DateOffset(years=1))  # 2023 season -> 2024 dates
        blh = blh.fillna(p.reindex_like(blh, method="nearest"))
        print(f"  BLH from {proxy.name} (same season, 2023)")
    if blh.isnull().any():
        # rough: Open-Meteo has no BLH over the hills; IST day (10–17 h) 1200 m, night 250 m until real ERA5 arrives
        ist_hour = (blh["time"].dt.hour + 5.5) % 24
        default = xr.where((ist_hour >= 10) & (ist_hour < 17), 1200.0, 250.0)
        print(f"  BLH missing in {float(blh.isnull().mean()):.0%} of values -> diurnal default (rough)")
        blh = blh.fillna(default)
    sources = fire_sources(event, pd.Timestamp(wind.time.values[0]), t1)
    hours = len(wind.time) - 1
    print(f"{event}: {len(sources)} fire sources (0.1°×1h bins), {hours} h")
    pm = smoke.run(sources, wind, blh, config.BBOX[ev["region"]], hours=hours, n_per_source=20)
    rows = []
    for city, (lon, lat) in STATIONS[event].items():
        o = observed(city)
        if o.empty:
            print(f"  no CPCB PM2.5 for {city} (data/raw/aq/cpcb/{city}_*.csv)")
            continue
        pts = station_coords(city, (lon, lat))  # model sampled at each station, averaged like the observations
        inc = pd.concat([pm.sel(lon=x, lat=y, method="nearest").to_series() for x, y in pts], axis=1).mean(axis=1)
        df = pd.DataFrame({"observed": o}).join(inc.rename("fire_increment"), how="inner")
        pre = o[(o.index >= t0 - pd.Timedelta(days=30)) & (o.index < t0)]  # before the event: no leakage
        if pre.empty:
            print(f"  {city}: no CPCB data in the 30 days before the event; skipped")
            continue
        df["background"] = float(pre.quantile(0.10))
        df["model"] = df["background"] + df["fire_increment"]
        df["city"] = city
        print(f"  {city}: {hindcast.series_skill(df['model'], df['observed'])}")
        daily = df[["model", "observed"]].resample("1D").mean()
        print(f"  {city} daily: r={daily['model'].corr(daily['observed']):.2f}, n={len(daily.dropna())}")
        rows.append(df)
    if not rows:
        print("  no station data for any city; nothing written")
        return
    out = config.OUTPUTS / f"hindcast_{event}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(rows).rename_axis("time").reset_index().to_csv(out, index=False)
    print(f"  -> {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", choices=list(STATIONS), nargs="*", default=list(STATIONS))
    for e in ap.parse_args().event:
        main(e)
