"""National hazard layers from the forecast and the observed season.

heatwave uses the IMD plains criteria everywhere (coastal 37 °C and hill 30 °C thresholds not applied yet).

- hazard_outlook: heavy-rain and heatwave chance for the next days, from the 10 UNet members (IMD definitions).
- kharif_stress: season-to-date crop water stress (FAO-33 yield-loss proxy) from observed IMD rain/temperature.
Screening products for prioritising attention, not official IMD warnings.
"""

import numpy as np
import pandas as pd
import xarray as xr

from twin import config

HEAVY_MM, VERY_HEAVY_MM = 64.5, 115.6  # IMD rainfall categories (mm/day)
# rough: kharif crop duration from sowing (FAO-56 Table 11 typical lengths); the season ends there
SEASON_DAYS = {
    "rice": 120,
    "soybean": 100,
    "maize": 110,
    "cotton": 160,
    "groundnut": 110,
    "sugarcane": 365,
    "wheat": 120,
}


def tmax_normal() -> xr.DataArray:
    """Day-of-year normal Tmax (°C) from the TRAINING years only, cached in data/processed."""
    p = config.PROCESSED / "tmax_normal_doy.nc"
    if not p.exists():
        from twin.national.baselines import Climatology
        from twin.national.data import load_cube

        c = Climatology().fit(load_cube())
        da = xr.DataArray(
            np.asarray(c.clim["tmax"], "float32"),
            dims=("doy", "lat", "lon"),
            coords={"doy": np.arange(1, len(c.clim["tmax"]) + 1), "lat": c.lat, "lon": c.lon},
        )
        da.to_netcdf(p)
    return xr.open_dataarray(p)


def alarm_rules() -> dict:
    """Alarm rules chosen on validation years by scripts/eval_extremes.py (outputs/extremes_rules.json), or None."""
    import json

    p = config.OUTPUTS / "extremes_rules.json"
    return json.loads(p.read_text()) if p.exists() else {}


def apply_rule(rule: str, unet_value, persistence_alarm, kind: str):
    """Evaluate a rule string like 'UNet mean >= 20 mm OR persistence' or 'UNet mean Tmax + 1.0 C' to a bool map."""
    import re

    from twin import heat

    if rule == "persistence":
        return persistence_alarm
    if kind == "heavy rain":
        u = unet_value >= float(re.search(r">= ([\d.]+) mm", rule).group(1))
    else:
        tmax, normal = unet_value
        u = heat.heatwave(tmax + float(re.search(r"\+ ([\d.]+) C", rule).group(1)), normal) >= 1
    if rule.endswith("OR persistence"):
        return u | persistence_alarm
    if rule.endswith("AND persistence"):
        return u & persistence_alarm
    return u


def hazard_outlook(date: str, days: int = 3, forecaster=None) -> list[dict]:
    """Per lead day: chance maps (share of the 10 members) of heavy rain, very heavy rain and heatwave, plus
    yes/no alarms from the validation-chosen rules (heavy_rain_alarm, heatwave_alarm) when those rules exist."""
    from twin import heat
    from twin.national.data import load_state
    from twin.national.forecast import Forecaster

    state = load_state(date)
    fc = (forecaster or Forecaster.load()).forecast(state, days=days, members=10)
    rules = alarm_rules()
    normal = tmax_normal()
    land = fc["rain"].isel(member=0, lead=0).notnull()  # ocean / outside India stays NaN, not "0 % chance"
    out = []
    for i in range(days):
        f = fc.isel(lead=i)
        valid = pd.Timestamp(f["time"].values) if "time" in f.coords else pd.Timestamp(date) + pd.Timedelta(days=i + 1)
        n = normal.sel(doy=min(valid.day_of_year, normal.sizes["doy"])).values
        hw = heat.heatwave(f["tmax"].values, n)
        alarms = {}
        if rules:  # rules were validated for day +1; later days use the same rule (stated in the output)
            p_rain = state["rain"].isel(time=-1).values >= HEAVY_MM
            p_hw = heat.heatwave(state["tmax"].isel(time=-1).values, n) >= 1
            r = apply_rule(rules["heavy rain"], f["rain"].mean("member").values, p_rain, "heavy rain")
            h = apply_rule(rules["heatwave"], (f["tmax"].mean("member").values, n), p_hw, "heatwave")
            alarms = {
                "heavy_rain_alarm": xr.DataArray(r.astype("float32"), coords=land.coords).where(land),
                "heatwave_alarm": xr.DataArray(h.astype("float32"), coords=land.coords).where(land),
                "rules": rules,
            }
        out.append(
            {
                "lead": i + 1,
                "valid": str(valid.date()),
                **alarms,
                "heavy_rain": (f["rain"] >= HEAVY_MM).mean("member").where(land),
                "very_heavy_rain": (f["rain"] >= VERY_HEAVY_MM).mean("member").where(land),
                "heatwave": xr.DataArray(np.nanmean(hw >= 1, axis=0), coords=f["rain"].isel(member=0).coords).where(
                    land
                ),
            }
        )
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
    e = min(e, s + pd.Timedelta(days=SEASON_DAYS.get(crop, 120) - 1))  # post-harvest dry months are not crop stress
    ds = load_period(str(s.date()), str(e.date()))
    land = np.isfinite(ds["rain"]).any("time")
    missing = [str(t)[:10] for t in ds["time"].values if int((ds["rain"].sel(time=t).notnull() & land).sum()) == 0]
    if missing:  # an unpublished rain day must not count as a dry day
        raise ValueError(f"IMD rain missing for {missing}; refresh data or end the season earlier")
    lat = ds["lat"].values[:, None]
    # a day IMD has not published (real-time gaps) takes that cell's season mean temperature
    tx, tn = (np.where(np.isnan(a), np.nanmean(a, axis=0), a) for a in (ds["tmax"].values, ds["tmin"].values))
    r = crop_season(ds["rain"].fillna(0).values, tx, tn, lat, s.day_of_year, crop, soil_cap_mm)
    loss = np.where(np.isfinite(ds["rain"].isel(time=0).values), r["yield_loss"], np.nan)
    return xr.DataArray(
        loss.astype("float32"),
        coords={"lat": ds["lat"], "lon": ds["lon"]},
        dims=("lat", "lon"),
        name="yield_loss",
        attrs={"crop": crop, "sown": str(s.date()), "to": str(e.date())},
    )
