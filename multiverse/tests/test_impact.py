"""Impact formulas, each against a number worked out by hand (tiny hand-made arrays only)."""
import numpy as np
import pytest

from impact import crop, heat, rain
from impact.common import N_SLOTS, doy_from_sincos, series_doys, slot_of


def sincos(doy):
    a = 2 * np.pi * doy / 365
    return [np.sin(a), np.cos(a)]


# ---- common ----------------------------------------------------------------------------------------------------
def test_doy_roundtrip():
    assert doy_from_sincos(sincos(1)) == pytest.approx(1.0, abs=1e-6)
    assert doy_from_sincos(sincos(200)) == pytest.approx(200.0, abs=1e-6)
    assert doy_from_sincos(sincos(365)) == pytest.approx(365.0, abs=1e-6)


def test_series_doys_wraps_year():
    # last input day = 364, 3 input days, 3 steps -> 362 363 364 | 365 1 2
    assert series_doys(364, 3, 3).tolist() == [362, 363, 364, 365, 1, 2]


def test_slot_of():
    assert slot_of(1) == 0 and slot_of(200) == 6 and slot_of([365]).tolist() == [0]   # 200/365*12 = 6.58


# ---- heat ------------------------------------------------------------------------------------------------------
def test_dewpoint_reitan():
    # tcwv 50 kg/m2 = 5 cm: (ln 5 - 0.1102) / 0.0614 = (1.60944 - 0.1102) / 0.0614 = 24.417 C
    assert heat.dewpoint_c(50.0) == pytest.approx(24.417, abs=1e-3)


def test_apparent_temperature():
    # Ta 35 C, Td 25 C: e = 6.105 exp(17.27*25/262.7) = 6.105 * 5.1730 = 31.581 hPa; AT = 35 + 0.33*31.581 - 4 = 41.42
    tcwv = 10 * np.exp(0.1102 + 0.0614 * 25)
    assert heat.apparent_temp_c(308.15, tcwv) == pytest.approx(41.42, abs=0.01)


def test_apparent_temperature_caps_dewpoint_at_air_temp():
    # Ta 10 C, tcwv 70 -> Td 29.9 C capped to 10: e = 6.105 * exp(0.69721) = 12.259; AT = 10 + 4.045 - 4 = 10.05
    assert heat.apparent_temp_c(283.15, 70.0) == pytest.approx(10.05, abs=0.01)


def test_run_length():
    f = np.array([1, 1, 0, 1], bool)[:, None]
    assert heat.run_length(f)[:, 0].tolist() == [1, 2, 0, 1]


def test_heat_stress_flags_and_run_through_input_days():
    # p95 300 K everywhere, floor 298.15 K. Input t2m 301, 299, 301; rollout 302, 297
    # hot: T F T | T F -> runs 1 0 1 | 2 0
    params = {"t2m_p95": np.full((N_SLOTS, 1, 1), 300.0, np.float32)}
    init = np.zeros((3, 6, 1, 1), np.float32); init[:, 0, 0, 0] = [301, 299, 301]; init[:, 5] = 20
    roll = np.zeros((2, 6, 1, 1), np.float32); roll[:, 0, 0, 0] = [302, 297]; roll[:, 5] = 20
    out = heat.heat_stress(roll, init, sincos(150), params)
    assert out["heatwave"][:, 0, 0].tolist() == [True, False]
    assert out["hot_day_run"][:, 0, 0].tolist() == [2, 0]
    assert out["apparent_temp_c"].shape == (2, 1, 1)


# ---- rain ------------------------------------------------------------------------------------------------------
def test_heavy_rain_flags_and_acc3():
    tp = [10.0, 10.5, 64.5, 0.0, 30.0]
    roll = np.zeros((5, 6, 1, 1), np.float32); roll[:, 1, 0, 0] = tp
    out = rain.heavy_rain(roll)
    assert out["rain_gt10"][:, 0, 0].tolist() == [False, True, True, False, True]   # strictly > 10, as the grader
    assert out["rain_ge64_5"][:, 0, 0].tolist() == [False, False, True, False, False]
    # 10 | 10+10.5 | 10+10.5+64.5 | 10.5+64.5+0 | 64.5+0+30
    assert out["acc3_mm"][:, 0, 0].tolist() == pytest.approx([10, 20.5, 85, 75, 94.5])
    assert out["acc3_flag"][:, 0, 0].tolist() == [False] * 5


# ---- crop ------------------------------------------------------------------------------------------------------
def test_extraterrestrial_radiation_fao56_example8():
    # FAO-56 Example 8: 3 September (J = 246), 20 S -> Ra = 32.2 MJ/m2/day
    assert crop.extraterrestrial_radiation(-20.0, 246) == pytest.approx(32.2, abs=0.1)


def test_et0_hargreaves():
    # Ra 32.2, T 25 C, DTR 10: 0.0023 * 0.408*32.2 * 42.8 * sqrt(10) = 4.0896 mm/day
    assert crop.et0_hargreaves(298.15, 32.2) == pytest.approx(4.0896, abs=1e-3)


def test_bucket_step_stressed_and_full():
    # S 20 + rain 10 = 30; Ks = 30 / 50 = 0.6; AET = 1.05 * 0.6 * 5 = 3.15; S = 26.85
    s, ks = crop.bucket_step(20.0, 10.0, 5.0)
    assert ks == pytest.approx(0.6) and s == pytest.approx(26.85)
    # S 90 + rain 30 -> capped at 100; Ks 1; AET 5.25; S 94.75
    s, ks = crop.bucket_step(90.0, 30.0, 5.0)
    assert ks == pytest.approx(1.0) and s == pytest.approx(94.75)


def test_crop_water_stress_dry_spell_and_sea_nan():
    params = {"lat": np.array([20.0], np.float32), "land": np.array([[True, False]]),
              "soil_clim": np.full((N_SLOTS, 1, 2), 50.0, np.float32)}
    init = np.zeros((3, 6, 1, 2), np.float32); init[:, 0] = 303.15
    roll = np.zeros((5, 6, 1, 2), np.float32); roll[:, 0] = 303.15     # hot, no rain
    out = crop.crop_water_stress(roll, init, sincos(170), params)
    s = out["stress"][:, 0, 0]
    assert np.all((s >= 0) & (s <= 1)) and np.all(np.diff(s) > 0)          # stress rises in a dry spell
    assert np.all(np.diff(out["soil_water_mm"][:, 0, 0]) < 0)
    assert np.isnan(out["stress"][:, 0, 1]).all()                            # sea cell
