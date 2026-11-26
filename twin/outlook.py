"""Forecast -> impact: the national UNet ensemble's rain for the next days drives the Bengaluru flood engine.

Each of the 10 forecast members gives one rain field over the city; the flood engine runs once per member, so the
flood chance comes from the forecast's own uncertainty (not from an arbitrary ±% perturbation).
"""

import numpy as np
import xarray as xr

# rough: a daily total is assumed to fall in a few hours, as Bengaluru's convective storms do
# (Sept 2022: 80 % of the day's rain in 5 h, IMERG half-hourly). Calibrate per season if gauges are available.
STORM_HOURS = 5.0


# rough: lakes count as full after this much rain over the city in the previous 10 days (prior, not fitted; the
# Sept 2022 floods followed ~215 mm in 10 days with 162 lakes reported full)
LAKES_FULL_AFTER_MM = 150.0


def lake_fill_from_antecedent(date: str, layers, days: int = 10) -> float:
    """Share of lake storage already used, from observed IMD rain over the city in the `days` days up to `date`."""
    import pandas as pd

    from twin.national.data import load_period

    end = pd.Timestamp(date)
    rain = load_period(str((end - pd.Timedelta(days=days - 1)).date()), str(end.date()))["rain"]
    x0, y0 = layers.transform.c, layers.transform.f + layers.transform.e * layers.shape[0]
    x1, y1 = layers.transform.c + layers.transform.a * layers.shape[1], layers.transform.f
    city = rain.sel(lat=slice(y0 - 0.125, y1 + 0.125), lon=slice(x0 - 0.125, x1 + 0.125)).mean(["lat", "lon"])
    return float(np.clip(float(city.sum()) / LAKES_FULL_AFTER_MM, 0.0, 1.0))


def rain_on_city(da: xr.DataArray, layers) -> np.ndarray:
    """0.25° rain field (lat, lon) -> city 30 m grid (bilinear, nearest at the edges)."""
    H, W = layers.shape
    lon = layers.transform.c + layers.transform.a * (np.arange(W) + 0.5)
    lat = layers.transform.f + layers.transform.e * (np.arange(H) + 0.5)
    sub = da.sel(lat=slice(lat.min() - 0.5, lat.max() + 0.5), lon=slice(lon.min() - 0.5, lon.max() + 0.5))
    g = sub.interp(lat=lat, lon=lon, method="linear")
    return g.fillna(sub.interp(lat=lat, lon=lon, method="nearest")).values.astype("float32")


def city_flood_outlook(
    date: str, layers, hydro, days: int = 3, lake_fill: float = 0.0, storm_hours: float = STORM_HOURS, forecaster=None
) -> list[dict]:
    """Per forecast day: rain stats over the city, flood chance map, mean depth and exposure.

    Returns [{"lead", "valid", "rain_mean_mm", "rain_max_mm", "prob", "mean_depth", "flooded_ha", "exposure"}].
    """
    from twin import flood, risk
    from twin.national.data import load_state
    from twin.national.forecast import Forecaster

    fc = (forecaster or Forecaster.load()).forecast(load_state(date), days=days, members=10)
    out = []
    for i in range(days):
        rain = fc["rain"].isel(lead=i)
        depths = []
        for m in range(rain.sizes["member"]):
            r = rain_on_city(rain.isel(member=m), layers)
            depths.append(flood.run(layers, hydro, r, storm_hours, lake_fill=lake_fill))
        d = np.stack(depths)
        prob = (d > flood.HOTSPOT_DEPTH_M).mean(0)
        mean = d.mean(0)
        city = np.stack([rain_on_city(rain.isel(member=m), layers) for m in range(rain.sizes["member"])])
        valid = rain["time"].values if "time" in rain.coords else None
        out.append(
            {
                "lead": i + 1,
                "valid": None if valid is None else str(np.datetime_as_string(valid, "D")),
                "rain_mean_mm": float(city.mean()),
                "rain_max_mm": float(city.max()),
                "prob": prob,
                "mean_depth": mean,
                "flooded_ha": float((prob >= 0.5).sum() * layers.cell_area_m2 / 1e4),
                "exposure": risk.exposure(mean, layers, prob=prob),
            }
        )
    return out


def city_flood_nowcast(
    date: str,
    layers,
    hydro,
    source: str = "imerg",
    lake_fill: float = 0.0,
    storm_hours: float = STORM_HOURS,
    n: int = 30,
) -> dict:
    """Observed rain for IMD day `date` -> flood map within hours of the rain.

    source="imerg": NASA IMERG satellite (Late run available ~14 h after the day; Final later);
    source="imd": IMD gridded gauges (next-day release). Ensemble = ±20 % rain / ±25 % duration (risk.ensemble).
    """
    from twin import flood, risk
    from twin.national.data import load_imerg, load_state

    da = load_imerg(date) if source == "imerg" else load_state(date, days=1)["rain"].isel(time=0)
    rain = rain_on_city(da, layers)
    prob, mean = risk.ensemble(
        flood.run, n=n, layers=layers, hydro=hydro, rain_mm=rain, duration_h=storm_hours, lake_fill=lake_fill
    )
    return {
        "date": date,
        "source": da.attrs.get("source", source),
        "rain_mean_mm": float(rain.mean()),
        "rain_max_mm": float(rain.max()),
        "prob": prob,
        "mean_depth": mean,
        "flooded_ha": float((prob >= 0.5).sum() * layers.cell_area_m2 / 1e4),
        "exposure": risk.exposure(mean, layers, prob=prob),
    }
