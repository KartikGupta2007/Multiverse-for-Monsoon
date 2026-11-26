import sys
import types

import geopandas as gpd
import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import LineString, Point, box

import twin
from twin import risk

T = from_origin(77.0, 13.0, 0.01, 0.01)  # 4x4 grid, cell (r, c) centre = (77.005 + c/100, 12.995 - r/100)


def _centre(r, c):
    return 77.005 + c * 0.01, 12.995 - r * 0.01


@pytest.fixture(autouse=True)
def fake_flood(monkeypatch):
    fake = types.SimpleNamespace(HOTSPOT_DEPTH_M=0.3)
    monkeypatch.setitem(sys.modules, "twin.flood", fake)
    monkeypatch.setattr(twin, "flood", fake, raising=False)


def _layers(assets):
    return types.SimpleNamespace(
        transform=T, cell_area_m2=900.0, assets=gpd.GeoDataFrame(assets, geometry="geometry", crs="EPSG:4326")
    )


def test_severity_thresholds():
    assert [risk.severity(p) for p in (0.7, 0.69, 0.4, 0.39)] == ["high", "medium", "medium", "low"]


def test_ensemble_no_spread_is_threshold():
    base = np.array([[0.2, 0.4], [np.nan, 0.31]])
    prob, mean = risk.ensemble(
        lambda rain_mm, duration_h, k: base * rain_mm / 100 * k,
        n=5,
        rain_spread=0,
        duration_spread=0,
        rain_mm=100,
        duration_h=6,
        k=1.0,
    )
    np.testing.assert_array_equal(prob, [[0, 1], [np.nan, 1]])
    np.testing.assert_allclose(mean, base)


def test_ensemble_prob_matches_hand_count_and_is_deterministic():
    # depth = rain/100 m, rain 30 -> hotspot only when the rain draw factor > 1
    def fn(rain_mm, duration_h):
        return np.full((2, 2), rain_mm / 100)

    prob, mean = risk.ensemble(fn, n=30, seed=3, rain_mm=30, duration_h=10)
    rng = np.random.default_rng(3)
    draws = [(rng.uniform(0.8, 1.2), rng.uniform(0.75, 1.25))[0] for _ in range(30)]
    assert prob[0, 0] == pytest.approx(np.mean(np.array(draws) > 1.0))
    assert mean[0, 0] == pytest.approx(0.3 * np.mean(draws))
    prob2, _ = risk.ensemble(fn, n=30, seed=3, rain_mm=30, duration_h=10)
    np.testing.assert_array_equal(prob, prob2)


def test_assets_at_risk_point_line_polygon():
    prob = np.zeros((4, 4))
    depth = np.zeros((4, 4))
    prob[1, 2], depth[1, 2] = 0.8, 0.5
    prob[3, :] = [0.1, 0.45, 0.2, 0.0]
    depth[3, :] = [0.1, 0.35, 0.2, 0.0]
    prob[0, 0], depth[0, 0] = 0.45, 0.9
    y3 = _centre(3, 0)[1]
    layers = _layers(
        {
            "name": ["Underpass A", "Road B", "Hospital C", "Far school"],
            "type": ["underpass", "road", "hospital", "school"],
            "geometry": [
                Point(*_centre(1, 2)),
                LineString([(77.001, y3), (77.039, y3)]),
                box(77.001, 12.991, 77.009, 12.999),
                Point(80.0, 20.0),
            ],
        }
    )
    df = risk.assets_at_risk(prob, depth, layers)
    assert list(df["name"]) == ["Underpass A", "Hospital C", "Road B"]  # far school outside grid dropped
    assert df.loc[0, "prob"] == 0.8 and df.loc[0, "depth_m"] == 0.5
    assert df.loc[0, "severity"] == "high" and df.loc[0, "action"] == "Close it, divert traffic"
    # tie on prob 0.45 -> deeper first; line takes max over its cells
    assert df.loc[1, "depth_m"] == 0.9 and df.loc[2, "depth_m"] == 0.35
    assert df.loc[2, "severity"] == "medium" and df.loc[2, "action"] == "Traffic advisory"


def test_hotspot_clusters():
    prob = np.zeros((4, 4))
    prob[0, 0:2] = [0.6, 0.9]
    prob[1, 0] = 0.5
    prob[3, 3] = 0.7
    prob[2, 2] = np.nan
    layers = _layers(
        {
            "name": ["Silk Board", None],
            "type": ["underpass", "road"],
            "geometry": [Point(*_centre(3, 3)), Point(*_centre(0, 0))],
        }
    )
    assert len(risk.hotspot_clusters(prob, layers)) == 0  # default drops clusters < 1 ha
    gdf = risk.hotspot_clusters(prob, layers, min_area_ha=0)
    assert len(gdf) == 2
    top = gdf.iloc[0]
    assert top.max_prob == 0.9 and top.area_ha == pytest.approx(3 * 900 / 1e4)
    assert top.nearest_asset == "Silk Board"  # unnamed asset ignored
    small = gdf.iloc[1]
    assert small.area_ha == pytest.approx(0.09) and small.nearest_asset_m == pytest.approx(0, abs=1)
    assert small.lon == pytest.approx(_centre(3, 3)[0]) and small.lat == pytest.approx(_centre(3, 3)[1])


def test_hotspot_clusters_empty():
    gdf = risk.hotspot_clusters(np.zeros((2, 2)), _layers({"name": [], "type": [], "geometry": []}))
    assert gdf.empty and "area_ha" in gdf.columns
