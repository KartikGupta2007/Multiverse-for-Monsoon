from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from affine import Affine
from shapely.geometry import Point

from twin import hindcast

D = 1 / 3600
TR = Affine(D, 0, 77.5, 0, -D, 13.0)


def test_flood_skill_pod():
    depth = np.zeros((50, 50))
    depth[20:25, 20:25] = 1.0
    layers = SimpleNamespace(transform=TR, cell_area_m2=900.0)

    def pt(r, c):
        return Point(77.5 + (c + 0.5) * D, 13.0 - (r + 0.5) * D)

    obs = gpd.GeoDataFrame(geometry=[pt(22, 22), pt(22, 30), pt(45, 45)], crs="EPSG:4326")
    s = hindcast.flood_skill(depth, layers, obs, radius_m=250)  # ~8 cells radius
    assert s["hit"] == [True, True, False]
    assert s["pod"] == pytest.approx(2 / 3)
    assert s["flooded_ha"] == pytest.approx(25 * 900 / 1e4)


def test_series_skill():
    t = pd.date_range("2024-11-01", periods=6, freq="h")
    m = pd.Series([10, 20, 30, 80, 40, 20], index=t)
    o = pd.Series([12, 18, 30, 60, 90, 30], index=t)
    s = hindcast.series_skill(m, o)
    assert s["peak_lag_h"] == -1.0
    assert s["mae"] == pytest.approx((2 + 2 + 0 + 20 + 50 + 10) / 6)
