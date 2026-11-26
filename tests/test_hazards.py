import numpy as np
import pandas as pd
import pytest
import xarray as xr

from twin import hazards


def _season(rain_mm):
    t = pd.date_range("2023-06-15", "2023-07-14")
    lat, lon = [20.0, 20.25], [75.0, 75.25]
    shape = (len(t), 2, 2)
    return xr.Dataset(
        {
            "rain": (("time", "lat", "lon"), np.full(shape, rain_mm)),
            "tmax": (("time", "lat", "lon"), np.full(shape, 34.0)),
            "tmin": (("time", "lat", "lon"), np.full(shape, 24.0)),
        },
        coords={"time": t, "lat": lat, "lon": lon},
    )


def test_kharif_stress_dry_season_hurts_more(monkeypatch):
    from twin.national import data

    monkeypatch.setattr(data, "load_period", lambda s, e: _season(0.0))
    dry = hazards.kharif_stress("2023-07-14", crop="rice")
    monkeypatch.setattr(data, "load_period", lambda s, e: _season(20.0))
    wet = hazards.kharif_stress("2023-07-14", crop="rice")
    assert float(dry.mean()) > 0.3 and float(wet.mean()) == pytest.approx(0.0)
    with pytest.raises(ValueError):
        hazards.kharif_stress("2023-05-01")


def test_apply_rule_strings():
    u, p = np.array([10.0, 25.0, 70.0]), np.array([False, False, True])
    assert hazards.apply_rule("UNet mean >= 20 mm", u, p, "heavy rain").tolist() == [False, True, True]
    assert hazards.apply_rule("UNet mean >= 20 mm AND persistence", u, p, "heavy rain").tolist() == [False, False, True]
    assert hazards.apply_rule("persistence", u, p, "heavy rain").tolist() == [False, False, True]
    tmax, normal = np.array([39.5, 38.0, 30.0]), np.array([34.0, 34.0, 30.0])
    hw = hazards.apply_rule("UNet mean Tmax + 1.0 C OR persistence", (tmax, normal), p, "heatwave")
    assert hw.tolist() == [True, False, True]  # 40.5 °C and 6.5 above normal -> heatwave; 39 °C is below 40
