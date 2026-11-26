"""National hazard layers from the forecast and the observed season.

- hazard_outlook: heavy-rain and heatwave chance for the next days, from the 10 UNet members (IMD definitions).
- kharif_stress: season-to-date crop water stress (FAO-33 yield-loss proxy) from observed IMD rain/temperature.
Screening products for prioritising attention, not official IMD warnings.
"""
import numpy as np
import pandas as pd
import xarray as xr

from twin import config

HEAVY_MM, VERY_HEAVY_MM = 64.5, 115.6  # IMD rainfall categories (mm/day)


def tmax_normal() -> xr.DataArray:
    """Day-of-year normal Tmax (°C) from the TRAINING years only, cached in data/processed."""
    p = config.PROCESSED / "tmax_normal_doy.nc"
    if not p.exists():
        from twin.national.baselines import Climatology
        from twin.national.data import load_cube
        c = Climatology().fit(load_cube())
        da = xr.DataArray(np.asarray(c.clim["tmax"], "float32"), dims=("doy", "lat", "lon"),
                          coords={"doy": np.arange(1, len(c.clim["tmax"]) + 1), "lat": c.lat, "lon": c.lon})
        da.to_netcdf(p)
    return xr.open_dataarray(p)


def hazard_outlook(date: str, days: int = 3, forecaster=None) -> list[dict]:
    """Per lead day: chance maps (share of the 10 members) of heavy rain, very heavy rain and heatwave."""
    from twin import heat
    from twin.national.data import load_state
    from twin.national.forecast import Forecaster

    fc = (forecaster or Forecaster.load()).forecast(load_state(date), days=days, members=10)
    normal = tmax_normal()
    out = []
    for i in range(days):
        f = fc.isel(lead=i)
        valid = pd.Timestamp(f["time"].values) if "time" in f.coords else pd.Timestamp(date) + pd.Timedelta(days=i + 1)
        n = normal.sel(doy=min(valid.day_of_year, normal.sizes["doy"])).values
        hw = heat.heatwave(f["tmax"].values, n)
        out.append({"lead": i + 1, "valid": str(valid.date()),
                    "heavy_rain": (f["rain"] >= HEAVY_MM).mean("member"),
                    "very_heavy_rain": (f["rain"] >= VERY_HEAVY_MM).mean("member"),
                    "heatwave": xr.DataArray(np.nanmean(hw >= 1, axis=0), coords=f["rain"].isel(member=0).coords)})
    return out


def kharif_stress(end: str, crop: str = "rice", sow: str = "06-15", soil_cap_mm: float = 150.0) -> xr.DataArray:
    """Season-to-date relative yield-loss proxy (0..1) per cell, from observed IMD data sown on <year>-<sow>.

    Water balance: daily soil bucket, ETm = Kc × Hargreaves ET0, loss = Ky (1 - ΣETa / ΣETm) (FAO-33).
    Ignores irrigation, so irrigated areas (Punjab, Haryana, delta rice) show stress they do not feel.
    """
    from twin.national.data import load_period
    from twin.vegetation import crop_season

    e = pd.Timestamp(end)
    s = pd.Timestamp(f"{e.year}-{sow}")
    if e <= s:
        raise ValueError(f"{end} is before sowing ({s.date()})")
    ds = load_period(str(s.date()), str(e.date()))
    lat = ds["lat"].values[:, None]
    # a day IMD has not published (real-time gaps) takes that cell's season mean temperature
    tx, tn = (np.where(np.isnan(a), np.nanmean(a, axis=0), a) for a in (ds["tmax"].values, ds["tmin"].values))
    r = crop_season(ds["rain"].fillna(0).values, tx, tn, lat, s.day_of_year, crop, soil_cap_mm)
    loss = np.where(np.isfinite(ds["rain"].isel(time=0).values), r["yield_loss"], np.nan)
    return xr.DataArray(loss.astype("float32"), coords={"lat": ds["lat"], "lon": ds["lon"]}, dims=("lat", "lon"),
                        name="yield_loss", attrs={"crop": crop, "sown": str(s.date()), "to": str(e.date())})
