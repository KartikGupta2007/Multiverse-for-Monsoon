import numpy as np
import pytest

from monsoon import regions
from team.kit.monsoon_r1 import scoring


def _state():
    s = np.zeros((6, 32, 36), np.float32)
    s[0], s[1], s[2], s[3], s[4], s[5] = 300.0, 2.0, 4.0, -2.0, 101000.0, 50.0
    return s


def test_mask_counts():
    # kit boxes: lat 8.5..19.5 (12 rows) x lon 82.5..93.5 (12) and x lon 65.5..74.5 (10)
    assert regions.mask("bay_of_bengal").sum() == 12 * 12
    assert regions.mask("arabian_sea").sum() == 12 * 10
    # lat 8.5..20.5 = 13 rows x 2 cells
    assert regions.mask("west_coast").sum() == 26
    counts = {r: int(regions.mask(r).sum()) for r in regions.REGIONS}
    assert counts == {
        "bay_of_bengal": 144,
        "arabian_sea": 120,
        "india_land": 348,
        "west_coast": 26,
        "indo_gangetic_plain": 65,
        "central_india": 76,
        "north_west": 97,
        "south_peninsula": 49,
    }


def test_warm_bay_values():
    d = regions.shock({"name": "warm_bay", "dK": 2.0}, _state())
    m = regions.mask("bay_of_bengal")
    assert np.all(d[0][m] == 2.0) and np.all(d[0][~m] == 0)
    assert np.allclose(d[5][m], 5.0)  # 0.05/K * 2 K * 50 kg/m2
    assert np.all(d[[1, 2, 3, 4]] == 0)


def test_weak_arabian_wind_values():
    d = regions.shock({"name": "weak_arabian_wind", "factor": 0.7}, _state())
    m = regions.mask("arabian_sea")
    assert np.allclose(d[2][m], -1.2) and np.allclose(d[3][m], 0.6)  # (0.7 - 1) * 4, (0.7 - 1) * -2
    assert np.all(d[2][~m] == 0) and np.all(d[[0, 1, 4, 5]] == 0)


def test_defaults_equal_the_grader_shocks():
    s = _state()
    assert np.allclose(regions.shock({"name": "warm_bay"}, s), scoring.make_shock("warm_ocean", s, scoring.STD_DEFAULT))
    assert np.allclose(
        regions.shock({"name": "weak_arabian_wind"}, s), scoring.make_shock("monsoon_stall", s, scoring.STD_DEFAULT)
    )


def test_zero_is_exactly_zero():
    d = regions.shock({"name": "zero"}, _state())
    assert np.array_equal(d, np.zeros((6, 32, 36), np.float32)) and not np.signbit(d).any()


def test_custom_gaussian_edge():
    spec = {"name": "custom", "channel": "u10", "lat": 20.5, "lon": 80.5, "radius_deg": 2.0, "amplitude": -3.0}
    d = regions.shock(spec, _state())
    i, j = 14, 15  # lat 20.5, lon 80.5
    assert d[2, i, j] == pytest.approx(-3.0)
    assert d[2, i + 2, j] == pytest.approx(-3.0)  # on the radius
    assert d[2, i + 3, j] == pytest.approx(-3.0 * np.exp(-0.5))  # one sigma (1 deg) past the radius
    assert np.all(d[[0, 1, 3, 4, 5]] == 0)


def test_custom_rain_never_negative():
    spec = {"name": "custom", "channel": "tp", "lat": 20.5, "lon": 80.5, "radius_deg": 2.0, "amplitude": -10.0}
    s = _state()
    assert (s[1] + regions.shock(spec, s)[1]).min() == 0.0
