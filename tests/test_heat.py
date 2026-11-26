from types import SimpleNamespace

import numpy as np
import pytest

from twin import heat


def layers(lulc, ndvi, imperv, albedo):
    # stand-in for twin.land.Layers: only the attributes the heat engine reads
    return SimpleNamespace(
        lulc=np.asarray(lulc, np.uint8),
        ndvi=np.asarray(ndvi, float),
        imperv=np.asarray(imperv, float),
        albedo=np.asarray(albedo, float),
    )


def test_lake_to_built_plus_12():
    before = layers([[80, 50]], [[-0.1, 0.1]], [[0, 1]], [[0.06, 0.15]])
    after = layers([[50, 50]], [[0.0, 0.1]], [[1, 1]], [[0.0, 0.15]])
    np.testing.assert_allclose(heat.lst_delta(before, after), [[12.0, 0.0]])


def test_land_coefs():
    before = layers([[40, 50]], [[0.2, 0.1]], [[0, 0.5]], [[0.2, 0.15]])
    after = layers([[40, 50]], [[0.5, 0.1]], [[0.5, 0.5]], [[0.2, 0.25]])
    # +0.3 NDVI -> -3; +0.5 imperv -> +3 (net 0); +0.1 albedo -> -1.5
    np.testing.assert_allclose(heat.lst_delta(before, after), [[0.0, -1.5]])


def test_fit_coefs_recovers_truth():
    rng = np.random.default_rng(0)
    n = 400
    lulc = np.where(rng.random(n) < 0.2, 80, 50)
    ndvi, imp, alb = rng.random(n), rng.random(n), rng.random(n) * 0.4
    L = layers(lulc, ndvi, imp, alb)
    lst = 30 + np.where(lulc == 80, -3.0, -8 * ndvi + 5 * imp - 20 * alb)
    c = heat.fit_coefs(lst, L)
    assert (c["ndvi"], c["imperv"], c["albedo"]) == pytest.approx((-8, 5, -20))
    assert c["water"] == pytest.approx(-3 - 5) and c["fitted"]


def test_air_delta():
    d = np.zeros((41, 41))
    d[20, 20] = 10.0
    a = heat.air_delta(d, cell_m=30, coupling=0.3, smooth_m=300)
    assert a.max() == pytest.approx(a[20, 20]) and 0 < a[20, 20] < 3.0
    np.testing.assert_allclose(heat.air_delta(np.full((5, 5), 10.0), 30), 3.0)  # uniform -> coupling × delta
    nan = np.full((5, 5), 10.0)
    nan[0, 0] = np.nan
    assert np.isnan(heat.air_delta(nan, 30)[0, 0])


def test_heat_index():
    # Rothfusz at 95 °F / 60 % = 113.1 °F = 45.05 °C (hand-computed term by term)
    assert heat.heat_index(35, 60) == pytest.approx(45.05, abs=0.02)
    # low HI: 25 °C (77 °F) / 50 %: simple = 0.5(77 + 61 + 10.8 + 4.7) = 76.75 °F = 24.86 °C
    assert heat.heat_index(25, 50) == pytest.approx(24.861, abs=0.01)
    # dry adjustment: 104 °F / 10 %: Rothfusz 98.48 °F − 0.75·√(8/17) = 97.97 °F = 36.7 °C
    assert heat.heat_index(40, 10) == pytest.approx(36.7, abs=0.05)
    # humid adjustment: 84 °F / 90 %: + (5/10)(3/5) = +0.3 °F over plain Rothfusz
    T, RH = 84.0, 90.0
    roth = (
        -42.379
        + 2.04901523 * T
        + 10.14333127 * RH
        - 0.22475541 * T * RH
        - 0.00683783 * T**2
        - 0.05481717 * RH**2
        + 0.00122874 * T**2 * RH
        + 0.00085282 * T * RH**2
        - 0.00000199 * T**2 * RH**2
    )
    assert heat.heat_index((T - 32) / 1.8, RH) == pytest.approx((roth + 0.3 - 32) / 1.8)


def test_heatwave_imd():
    tmax = np.array([39, 41, 41, 41, 45, 46, 47, np.nan])
    norm = np.array([30, 37, 36, 34, 44, 44, 44, 30])
    out = heat.heatwave(tmax, norm)
    np.testing.assert_array_equal(out[:7], [0, 0, 1, 2, 1, 1, 2])
    assert np.isnan(out[7])
