import numpy as np
import pytest

from twin import vegetation as veg


def test_ra_fao56_example8():
    # FAO-56 Example 8: 20°S, 3 September (J=246) -> Ra = 32.2 MJ m-2 day-1
    assert veg.ra_mj(-20, 246) == pytest.approx(32.2, abs=0.05)


def test_ra_13n_mid_june():
    # FAO-56 Table 2.6 (15th of month): June ~37.6 at 12°N, ~38.0 at 14°N
    assert veg.ra_mj(13, 166) == pytest.approx(37.8, abs=0.4)


def test_et0_sanity():
    # Bengaluru-ish June: Tmax 35, Tmin 25 -> 0.0023 × 47.8 × √10 × 0.408 × 37.8 ≈ 5.36 mm/day
    e = veg.et0_hargreaves(35, 25, 13, 167)
    assert e == pytest.approx(5.36, abs=0.05) and 3 < e < 8
    assert veg.et0_hargreaves(20, 20, 13, 167) == 0.0


def test_yield_loss_soybean():
    assert veg.yield_loss(0.85, 60, 100) == pytest.approx(0.34)
    assert veg.yield_loss(1.25, 0, 100) == 1.0  # clipped


def test_crop_season_bucket():
    n = 60
    wet = veg.crop_season(np.full(n, 20.0), np.full(n, 32.0), np.full(n, 22.0), 13, 170, "soybean")
    assert wet["yield_loss"] == pytest.approx(0.0)
    np.testing.assert_allclose(wet["eta"], wet["etm"])
    dry = veg.crop_season(np.zeros(n), np.full(n, 32.0), np.full(n, 22.0), 13, 170, "soybean")
    assert dry["eta"].sum() <= 150 + 1e-9  # cannot use more than the starting bucket
    assert 0.3 < dry["yield_loss"] <= 0.85
    # first day: full bucket -> no stress
    assert dry["eta"][0] == pytest.approx(dry["etm"][0])
    # gridded input works (time, lat, lon)
    g = veg.crop_season(np.zeros((5, 2, 3)), np.full((5, 2, 3), 32.0), np.full((5, 2, 3), 22.0), 13, 170, "rice")
    assert g["yield_loss"].shape == (2, 3)


def test_angstrom():
    assert veg.angstrom_index(40, 27) == pytest.approx(2.0)   # threshold
    assert veg.angstrom_index(20, 32) == pytest.approx(0.5) and veg.angstrom_index(20, 32) < 2.0
    assert veg.angstrom_index(80, 20) > 4


def test_ndvi_recovery():
    assert veg.ndvi_recovery(0.7, 0.2, 0) == pytest.approx(0.2)
    assert veg.ndvi_recovery(0.7, 0.2, 1e6) == pytest.approx(0.7)
    assert veg.ndvi_recovery(0.7, 0.2, 365) == pytest.approx(0.7 - 0.5 / np.e)
