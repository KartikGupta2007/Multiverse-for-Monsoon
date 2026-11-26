"""National twin: tiny hand-made arrays only (no real or synthetic datasets)."""

import numpy as np
import pandas as pd
import pytest
import torch
import xarray as xr

from twin.national.assimilate import oi_gridded, oi_points
from twin.national.baselines import Climatology, mae, persistence, rmse, skill
from twin.national.model import UNet, checkpoint


def _ds(values, times, lat, lon):
    dims = ("time", "lat", "lon")
    return xr.Dataset(
        {v: (dims, values[v]) for v in values}, coords={"time": pd.DatetimeIndex(times), "lat": lat, "lon": lon}
    )


def test_persistence_repeats_last_day():
    rain = np.arange(3 * 2 * 2, dtype=float).reshape(3, 2, 2)
    st = _ds({"rain": rain}, pd.date_range("2020-01-01", periods=3), [10.0, 10.25], [70.0, 70.25])
    p = persistence(st, days=3)
    assert p["rain"].dims == ("lead", "lat", "lon")
    assert list(p["lead"].values) == [1, 2, 3]
    np.testing.assert_array_equal(p["rain"].values[2], rain[-1])


def test_climatology_constant_per_day_of_year():
    # Two training years; field = day-of-year, so the 31-day circular mean of doy d is ~d away from the wrap.
    t = pd.date_range("1990-01-01", "1991-12-31")
    doy = t.day_of_year.values.astype(float)
    cube = _ds({"tmax": np.broadcast_to(doy[:, None, None], (len(t), 1, 1)).copy()}, t, [20.0], [80.0])
    c = Climatology().fit(cube)
    f = c.forecast(["2021-07-01", "2021-07-02"])
    assert f["tmax"].dims == ("lead", "lat", "lon")
    assert f["tmax"].values[0, 0, 0] == pytest.approx(182.0)  # 2021-07-01 = doy 182
    assert f["tmax"].values[1, 0, 0] == pytest.approx(183.0)


def test_scores_nan_aware():
    obs = np.array([1.0, 2.0, np.nan, 4.0])
    pred = np.array([2.0, 2.0, 9.0, 2.0])
    assert mae(pred, obs) == pytest.approx(1.0)  # (1 + 0 + 2) / 3
    assert rmse(pred, obs) == pytest.approx(np.sqrt(5 / 3))
    assert skill(0.8, 1.0) == pytest.approx(0.2)


def _grid(val, n=21):
    lat = np.round(np.arange(n) * 0.25 + 20.0, 2)
    lon = np.round(np.arange(n) * 0.25 + 75.0, 2)
    return xr.DataArray(np.full((n, n), val, float), dims=("lat", "lon"), coords={"lat": lat, "lon": lon})


def test_oi_points_single_obs():
    xb = _grid(5.0)
    xa = oi_points(xb, [77.5], [22.5], [60.0], sigma_b=20, sigma_o=10, L_km=100)
    a = xa.sel(lat=22.5, lon=77.5).item()
    assert a == pytest.approx(49.0)  # 5 + 400/500 * 55
    inc = (xa - xb).sel(lat=22.5).values
    i = int(np.argmax(inc))
    assert np.all(np.diff(inc[i:]) < 0) and np.all(np.diff(inc[: i + 1]) > 0)


def test_oi_gridded_single_obs():
    xb = _grid(5.0)
    y = _grid(np.nan)
    y[10, 10] = 60.0
    xa = oi_gridded(xb, y, sigma_b=20, sigma_o=10, L_cells=2)
    assert xa[10, 10].item() == pytest.approx(49.0)
    inc = (xa - xb).values[10, 10:]
    assert np.all(np.diff(inc) <= 0) and inc[-1] < 1.0


def test_unet_shape_on_national_grid():
    m = UNet(in_ch=23, out_ch=9, dropout=0.1, base=8).eval()
    with torch.no_grad():
        out = m(torch.zeros(1, 23, 129, 135))
    assert out.shape == (1, 9, 129, 135)


def test_forecaster_roundtrip(tmp_path):
    from twin.national.forecast import Forecaster

    h, w = 6, 7
    lat, lon = np.arange(h) * 0.25 + 20.0, np.arange(w) * 0.25 + 75.0
    cfg = {
        "in_ch": 23,
        "out_ch": 9,
        "dropout": 0.2,
        "base": 8,
        "in_days": 7,
        "out_days": 3,
        "vars": ["rain", "tmax", "tmin"],
    }
    clim = np.zeros((366, 3, h, w), "float32")
    clim[:, 1], clim[:, 2] = 30.0, 20.0  # tmax/tmin climatology in transformed space
    land = np.ones((h, w), bool)
    land[0, 0] = False
    torch.manual_seed(0)
    torch.save(
        checkpoint(
            UNet(**{k: cfg[k] for k in ("in_ch", "out_ch", "dropout", "base")}),
            cfg,
            clim,
            np.array([1.0, 2.0, 2.0]),
            land,
            lat,
            lon,
        ),
        tmp_path / "unet.pt",
    )
    fc = Forecaster.load(tmp_path / "unet.pt")
    vals = {"rain": np.full((7, h, w), 3.0), "tmax": np.full((7, h, w), 31.0), "tmin": np.full((7, h, w), 19.0)}
    vals["rain"][:, 0, 0] = np.nan
    st = _ds(vals, pd.date_range("2022-06-01", periods=7), lat, lon)
    f = fc.forecast(st, days=3, members=4)
    assert dict(f.sizes) == {"member": 4, "lead": 3, "lat": h, "lon": w}
    assert set(f.data_vars) == {"rain", "tmax", "tmin"}
    assert np.isnan(f["rain"].values[:, :, 0, 0]).all()  # ocean stays NaN
    r = f["rain"].values[:, :, 1:, 1:]
    assert (r >= 0).all()
    assert (f["tmax"] >= f["tmin"]).where(f["tmax"].notnull(), True).all()
    assert f["member"].size == 4 and not np.allclose(f["tmax"][0], f["tmax"][1])  # MC-dropout spread
    assert pd.Timestamp(f["time"].values[0]) == pd.Timestamp("2022-06-08")


def test_regrid_nan_aware_keeps_coastal_cells():
    from imdlib.util import GRIDS

    from twin.national.data import _regrid

    g = GRIDS["t100"]
    da = xr.DataArray(
        np.full((1, len(g.lat), len(g.lon)), 25.0),
        dims=("time", "lat", "lon"),
        coords={"time": [0], "lat": g.lat, "lon": g.lon},
    )
    da[0, 5, 5] = np.nan  # one missing 1° cell
    out = _regrid(da)
    assert out.shape == (1, 129, 135)
    assert float(out[0].sel(lat=12.75, lon=72.75)) == pytest.approx(25.0)  # next to the hole, not NaN
    assert np.isnan(float(out[0].sel(lat=6.5, lon=66.5)))  # outside the 1° grid


def test_train_and_evaluate_pipeline_tiny(tmp_path, monkeypatch):
    """Code-path check only: a 4x4 hand-made cube through train.main and evaluate.main."""
    import sys

    from twin.national import evaluate, forecast, train

    t = pd.date_range("1990-01-01", "2024-12-31")
    rng = np.random.default_rng(0)
    season = 5 * np.sin(2 * np.pi * t.day_of_year.values / 365.25)[:, None, None]
    tmax = 30 + season + rng.normal(0, 1, (len(t), 4, 4))
    rain = rng.gamma(0.5, 4.0, (len(t), 4, 4))
    rain[:, 0, 0] = np.nan  # ocean cell
    cube = _ds({"rain": rain, "tmax": tmax, "tmin": tmax - 10}, t, 20 + 0.25 * np.arange(4), 75 + 0.25 * np.arange(4))
    for mod in (train, evaluate):
        monkeypatch.setattr(mod, "load_cube", lambda: cube)
    monkeypatch.setattr(train, "MODELS", tmp_path)
    monkeypatch.setattr(evaluate, "OUTPUTS", tmp_path)
    monkeypatch.setattr(
        evaluate.Forecaster,
        "load",
        classmethod(
            lambda cls, path=None, device="cpu": forecast.Forecaster(
                torch.load(tmp_path / "unet.pt", weights_only=True), device
            )
        ),
    )
    monkeypatch.setattr(sys, "argv", ["train", "--epochs", "1", "--device", "cpu", "--batch", "512", "--base", "8"])
    train.main()
    monkeypatch.setattr(sys, "argv", ["evaluate", "--members", "2", "--stride", "60", "--device", "cpu"])
    evaluate.main()
    df = pd.read_csv(tmp_path / "metrics.csv")
    assert list(df.columns) == [
        "var",
        "lead",
        "model",
        "mae",
        "rmse",
        "skill_vs_persistence",
        "skill_vs_climatology",
        "skill_vs_zero_rain",
        "skill_vs_median_climatology",
    ]
    assert {"zero_rain", "median_climatology"} <= set(df[df["var"] == "rain"]["model"])
    assert (
        len(df) == 3 * 3 * 3 + 2 * 3
    )  # + zero_rain and median_climatology for rain, 3 leads and df["mae"].notna().all()
    assert np.allclose(df.loc[df.model == "persistence", "skill_vs_persistence"], 0)


def test_load_imerg_uses_previous_utc_day(tmp_path, monkeypatch):
    import numpy as np
    import xarray as xr

    from twin import config
    from twin.national import data

    lat, lon = config.NAT_LAT, config.NAT_LON
    folder = tmp_path / "imerg" / "daily" / "2022"
    folder.mkdir(parents=True)
    for day, val in [("20220904", 69.0), ("20220905", 26.7)]:
        xr.Dataset(
            {"precipitation": (("time", "lon", "lat"), np.full((1, len(lon), len(lat)), val))},
            coords={"time": [0], "lon": lon, "lat": lat},
        ).to_netcdf(folder / f"3B-DAY.MS.MRG.3IMERG.{day}-S000000-E235959.V07B.nc4")
    monkeypatch.setattr(data, "RAW", tmp_path)
    monkeypatch.setattr(
        data,
        "land_mask",
        lambda: xr.DataArray(np.ones((len(lat), len(lon)), bool), coords={"lat": lat, "lon": lon}, dims=("lat", "lon")),
    )
    out = data.load_imerg("2022-09-05")  # IMD day 5 Sept = IMERG UTC day 4 Sept
    assert out.dims == ("lat", "lon") and float(out.mean()) == 69.0


def test_load_period_joins_archive_and_realtime_and_fills_lag(monkeypatch):
    import numpy as np
    import pandas as pd
    import xarray as xr

    from twin.national import data

    lat, lon = [10.0, 10.25], [70.0, 70.25]

    def cube_for(times, val):
        return xr.Dataset(
            {v: (("time", "lat", "lon"), np.full((len(times), 2, 2), val, "float32")) for v in data.VARS},
            coords={"time": times, "lat": lat, "lon": lon},
        )

    archive = cube_for(pd.date_range("2025-12-25", "2025-12-31"), 1.0)
    rt = cube_for(pd.date_range("2026-01-01", "2026-01-03"), 2.0)
    rt["tmax"][-1] = np.nan  # IMD has not published the last day's tmax yet
    monkeypatch.setattr(data, "load_cube", lambda: archive)
    monkeypatch.setattr(data, "load_realtime", lambda s, e: rt.sel(time=slice(s, e)))
    monkeypatch.setattr(
        data,
        "land_mask",
        lambda: xr.DataArray(np.ones((2, 2), bool), coords={"lat": lat, "lon": lon}, dims=("lat", "lon")),
    )
    st = data.load_state("2026-01-03", days=7)
    assert [str(t)[:10] for t in st.time.values][0] == "2025-12-28"
    assert float(st["rain"].isel(time=-1).mean()) == 2.0 and float(st["rain"].isel(time=0).mean()) == 1.0
    assert st.attrs["filled"] == ["tmax 2026-01-03"] and float(st["tmax"].isel(time=-1).mean()) == 2.0
