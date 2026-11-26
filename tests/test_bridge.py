import numpy as np

from bridge import sim


def test_haversine_one_degree_latitude():
    assert abs(sim.haversine_km(80.0, 10.0, 80.0, 11.0) - 111.19) < 0.05  # 6371 km * pi / 180


def test_oi_single_obs_gain():
    xb = np.zeros((32, 36))
    out = sim.oi_field(xb, [20.5], [80.5], [3.0], sigma_b=1.0, sigma_o=1.0, L_km=300.0)
    i, j = 14, 15  # LAT[14] = 20.5, LON[15] = 80.5
    assert abs(out[i, j] - 1.5) < 1e-9  # gain sb^2 / (sb^2 + so^2) = 0.5 -> 0.5 * 3
    assert abs(out[i, j + 5]) < abs(out[i, j + 1]) < 1.5  # decays with distance
    assert abs(out[0, 0]) < 1e-6


def test_assimilate_changes_only_last_day_and_keeps_rain_positive():
    init = np.ones((3, 6, 32, 36), np.float32)
    obs = [
        {"lat": 20.5, "lon": 80.5, "channel": "tp", "value": -50.0},
        {"lat": 20.5, "lon": 80.5, "channel": "t2m", "value": 5.0},
    ]
    out = sim.assimilate(init, obs)
    assert np.array_equal(out[:2], init[:2])
    assert out[-1, 1].min() >= 0.0 and out[-1, 0, 14, 15] > 1.0
    assert np.array_equal(out[-1, 2:], init[-1, 2:])


def test_ensemble_member0_is_the_plain_run_and_chance_is_a_share():
    calls = []

    def fake(init, doy, steps, pert):  # persistence
        calls.append(pert)
        x = init[-1] + (0 if pert is None else pert)
        return np.repeat(x[None], steps, 0)

    init = np.zeros((3, 6, 32, 36), np.float32)
    init[-1, 1] = 12.0
    r = sim.ensemble(fake, init, [0.0, 1.0], 2, n=4, seed=1)
    assert calls[0] is None and r["members"].shape == (4, 2, 6, 32, 36)
    assert np.array_equal(r["members"][0, 0], init[-1])
    p = r["chance"]["tp>10mm"]
    assert p.shape == (2, 32, 36) and p.min() >= 0.0 and p.max() <= 1.0
    assert (r["members"][:, :, 1] >= 0).all()
    r2 = sim.ensemble(fake, init, [0.0, 1.0], 2, n=4, seed=1)
    assert np.array_equal(r["members"], r2["members"])  # deterministic for a seed


def test_city_cell_and_lake_fill():
    from bridge import city

    assert city.cell_of(12.97, 77.59) == (6, 12)  # LAT[6] = 12.5, LON[12] = 77.5
    series = np.array([30.0, 40.0, 30.0, 90.0, 0.0])  # 3 input days, then forecast days 1-2
    assert abs(city.lake_fill(series, 1) - 100.0 / 150.0) < 1e-9  # before day 1: 30 + 40 + 30 mm
    assert city.lake_fill(series, 2) == 1.0  # 190 mm >= 150 mm -> full


def test_hourly_wind_holds_daily_values():
    from bridge import city

    roll = np.zeros((2, 6, 32, 36), np.float32)
    roll[0, 2], roll[1, 2] = 3.0, -1.0
    w = city._hourly_wind(roll, 1, 30)
    assert w.sizes["time"] == 31 and float(w.u10[23, 0, 0]) == 3.0 and float(w.u10[24, 0, 0]) == -1.0


def test_people_affected_counts_flagged_cells():
    people = np.zeros((32, 36))
    people[0, 0], people[1, 1] = 100.0, 50.0
    flags = np.zeros((2, 32, 36), bool)
    flags[0, 0, 0] = True
    flags[1, 0, 0] = flags[1, 1, 1] = True
    r = sim.people_affected(flags, people)
    assert list(r["per_day"]) == [100.0, 150.0] and r["any_day"] == 150.0


def test_chance_calibration_maps_raw_share_to_observed_frequency():
    assert abs(np.interp(1.0, *sim.CHANCE_CAL["tp>10mm"]) - 0.602) < 1e-9
    assert abs(np.interp(0.0, *sim.CHANCE_CAL["tp>10mm"]) - 0.027) < 1e-9
    assert np.all(np.diff(sim.CHANCE_CAL["tp>10mm"][1]) >= 0)  # monotone


def test_people_expected_is_people_times_chance():
    chance = np.array([[[0.5, 0.0], [1.0, 0.2]]])
    people = np.array([[10.0, 20.0], [30.0, 40.0]])
    assert sim.people_expected(chance, people).tolist() == [43.0]  # 0.5*10 + 0*20 + 1*30 + 0.2*40, by hand
