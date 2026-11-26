import numpy as np
import pandas as pd
import pytest
import xarray as xr

from twin import smoke

BBOX = (76.0, 29.0, 78.0, 31.0)
SRC = [{"lon": 77.0, "lat": 30.0, "pm25_kg": 1000.0, "start_h": 0, "duration_h": 1}]


def test_fire_emission_parali():
    # 10,000 ha × 6 t/ha × 0.8 × 10 g/kg = 480 t
    assert smoke.fire_emission_kg(10_000, 6, 0.8, 10) == pytest.approx(480_000)


def test_frp_emission():
    # 100 MW × 3600 s = 360,000 MJ × 0.368 = 132,480 kg DM × 10 g/kg = 1324.8 kg
    assert smoke.frp_emission_kg(100, 1.0, 10.0) == pytest.approx(1324.8)


def test_firms_to_sources():
    df = pd.DataFrame(
        {
            "latitude": [30.1, 30.2],
            "longitude": [75.5, 75.6],
            "acq_date": ["2024-11-01", "2024-11-01"],
            "acq_time": [805, 2030],
            "frp": [10.0, 20.0],
            "confidence": ["n", "h"],
        }
    )
    s = smoke.firms_to_sources(df)
    assert [x["start_h"] for x in s] == pytest.approx([0.0, 12.0 + 25 / 60])
    assert s[1]["pm25_kg"] == pytest.approx(2 * s[0]["pm25_kg"]) and s[0]["duration_h"] == 1.0
    assert s[0]["lon"] == 75.5 and s[0]["lat"] == 30.1


def _mass_kg(c, blh):
    m = smoke.M_PER_DEG * 0.05
    area = m * m * np.cos(np.deg2rad(c.lat.values))[:, None]
    return float((c.values * area * blh).sum() * 1e-9)


def test_mass_conservation(monkeypatch):
    monkeypatch.setitem(smoke.PARAMS, "tau_h", np.inf)
    c = smoke.run(SRC, {"speed": 0.0, "dir_deg": 0.0}, 500.0, BBOX, hours=3, n_per_source=2000)
    assert c.dims == ("time", "lat", "lon") and c.shape == (3, 40, 40)
    for t in range(3):
        assert _mass_kg(c.isel(time=t), 500.0) == pytest.approx(1000.0, rel=1e-9)


def test_decay_and_determinism():
    a = smoke.run(SRC, {"speed": 0.0, "dir_deg": 0.0}, 500.0, BBOX, hours=48, n_per_source=500)
    b = smoke.run(SRC, {"speed": 0.0, "dir_deg": 0.0}, 500.0, BBOX, hours=48, n_per_source=500)
    np.testing.assert_array_equal(a.values, b.values)
    # 48 h with tau 48 h: ~1/e left (plume ~ 26 km sigma, still inside the 2° box)
    assert _mass_kg(a.isel(time=-1), 500.0) == pytest.approx(1000 * np.exp(-47.5 / 48), rel=0.02)


def test_plume_moves_downwind():
    # west wind (from 270°) 5 m/s for 6 h -> 108 km east ≈ 1.12° at 30°N
    c = smoke.run(
        SRC, {"speed": 5.0, "dir_deg": 270.0}, 500.0, (76.0, 29.0, 79.0, 31.0), hours=6, n_per_source=1000
    ).isel(time=-1)
    w = c.sum("lat")
    lon_c = float((w * c.lon).sum() / w.sum())
    shift_deg = 5.0 * 5.5 * 3600 / (smoke.M_PER_DEG * np.cos(np.deg2rad(30)))  # mean particle age 5.5 h
    assert lon_c - 77.0 == pytest.approx(shift_deg, rel=0.05)
    hh = c.sum("lon")
    assert float((hh * c.lat).sum() / hh.sum()) == pytest.approx(30.0, abs=0.05)


def test_dataset_wind_matches_dict():
    t = pd.date_range("2024-11-01", periods=8, freq="h")
    ds = xr.Dataset(
        {
            "u10": (("time", "lat", "lon"), np.full((8, 3, 4), 5.0)),
            "v10": (("time", "lat", "lon"), np.zeros((8, 3, 4))),
        },
        coords={"time": t, "lat": [31.0, 30.0, 29.0], "lon": [76.0, 77.0, 78.0, 79.0]},
    )
    a = smoke.run(SRC, ds, 500.0, BBOX, hours=4)
    b = smoke.run(SRC, {"speed": 5.0, "dir_deg": 270.0}, 500.0, BBOX, hours=4)
    np.testing.assert_allclose(a.values, b.values, atol=1e-9)
    assert a.time.values[0] == np.datetime64("2024-11-01T01:00")


def test_blh_ratio():
    w = {"speed": 3.0, "dir_deg": 315.0}
    lo = smoke.run(SRC, w, 300.0, BBOX, hours=6).sum().item()
    hi = smoke.run(SRC, w, 1000.0, BBOX, hours=6).sum().item()
    assert lo / hi == pytest.approx(1000 / 300)


def test_blh_dataarray():
    t = pd.date_range("2024-11-01", periods=8, freq="h")
    blh = xr.DataArray(
        np.full((8, 2, 2), 300.0),
        dims=("time", "lat", "lon"),
        coords={"time": t, "lat": [29.0, 31.0], "lon": [76.0, 78.0]},
    )
    a = smoke.run(SRC, {"speed": 0.0, "dir_deg": 0.0}, blh, BBOX, hours=3)
    b = smoke.run(SRC, {"speed": 0.0, "dir_deg": 0.0}, 300.0, BBOX, hours=3)
    np.testing.assert_allclose(a.values, b.values)


def test_rate_source_continuous():
    s = [{"lon": 77.0, "lat": 30.0, "pm25_kg_h": 10.0}]
    c = smoke.run(s, {"speed": 0.0, "dir_deg": 0.0}, 500.0, BBOX, hours=4)
    # 10 kg/h for 4 h = 40 kg, minus a little first-order loss
    assert _mass_kg(c.isel(time=-1), 500.0) == pytest.approx(40.0, rel=0.05)


def test_aqi_breakpoints():
    c = np.array([0, 30, 31, 60, 90, 120, 250, 380, 1000, 45, np.nan])
    a = smoke.aqi_pm25(c)
    np.testing.assert_allclose(a[:9], [0, 50, 50 + 50 / 30, 100, 200, 300, 400, 500, 500])
    assert a[9] == pytest.approx(75.0)  # 45 is half way through the 30-60 band -> AQI 75
    assert np.all(np.diff(smoke.aqi_pm25(np.linspace(0, 400, 801))) >= 0)  # never jumps down
    assert np.isnan(a[10])


def test_aqi_2d_keeps_shape():
    import numpy as np

    from twin import smoke

    x = np.array([[15.0, 45.0, 75.0], [105.0, 185.0, 300.0]])
    np.testing.assert_allclose(smoke.aqi_pm25(x).ravel(), smoke.aqi_pm25(x.ravel()))
