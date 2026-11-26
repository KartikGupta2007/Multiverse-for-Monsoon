import numpy as np

from bridge import sim


def test_haversine_one_degree_latitude():
    assert abs(sim.haversine_km(80.0, 10.0, 80.0, 11.0) - 111.19) < 0.05  # 6371 km * pi / 180


def test_oi_single_obs_gain():
    xb = np.zeros((32, 36))
    out = sim.oi_field(xb, [20.5], [80.5], [3.0], sigma_b=1.0, sigma_o=1.0, L_km=300.0)
    i, j = 14, 15                        # LAT[14] = 20.5, LON[15] = 80.5
    assert abs(out[i, j] - 1.5) < 1e-9   # gain sb^2 / (sb^2 + so^2) = 0.5 -> 0.5 * 3
    assert abs(out[i, j + 5]) < abs(out[i, j + 1]) < 1.5  # decays with distance
    assert abs(out[0, 0]) < 1e-6


def test_assimilate_changes_only_last_day_and_keeps_rain_positive():
    init = np.ones((3, 6, 32, 36), np.float32)
    obs = [{"lat": 20.5, "lon": 80.5, "channel": "tp", "value": -50.0}, {"lat": 20.5, "lon": 80.5, "channel": "t2m", "value": 5.0}]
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
    assert p.shape == (2, 32, 36) and 0.0 <= p.min() and p.max() <= 1.0
    assert (r["members"][:, :, 1] >= 0).all()
    r2 = sim.ensemble(fake, init, [0.0, 1.0], 2, n=4, seed=1)
    assert np.array_equal(r["members"], r2["members"])  # deterministic for a seed
