import calendar

import numpy as np
import pandas as pd
import pytest

from eval import baselines, metrics as M
from monsoon import data
from team.kit.monsoon_r1 import stats as kstats

LEAP = next(y for y in range(*data.SPLITS["train"]) if calendar.isleap(y))


def test_slot_hand_checked():
    t = [pd.Timestamp(year=LEAP, month=m, day=d) for m, d in ((1, 1), (2, 29), (3, 1), (12, 31))]
    assert baselines.slot(t).tolist() == [0, 59, 60, 365]
    assert baselines.slot([pd.Timestamp(year=LEAP + 1, month=3, day=1)]).tolist() == [60]   # non-leap Mar 1


def test_climatology_matches_the_kit():
    t = pd.date_range(pd.Timestamp(year=LEAP, month=2, day=20), periods=40, freq="D")
    arr = np.random.default_rng(0).normal(size=(40, 6, 2, 2)).astype(np.float32)
    ours = baselines.build_climatology(arr, t)
    kit = kstats.climatology(arr, np.array([int(d.strftime("%Y%m%d")) for d in t]))
    assert np.allclose(ours, kit, atol=1e-6)


def test_climatology_forecast_uses_the_next_days(monkeypatch):
    fake = np.arange(366, dtype=np.float32)[:, None, None, None] * np.ones((1, 6, 2, 2), np.float32)
    monkeypatch.setattr(baselines, "climatology", lambda: fake)
    feb28 = data.doy_sincos([pd.Timestamp(year=LEAP + 1, month=2, day=28)])[0]       # doy 59 of a non-leap year
    out = baselines.climatology_forecast(np.zeros((3, 6, 2, 2)), feb28, 2)
    assert out[:, 0, 0, 0].tolist() == [60, 61]                                    # Mar 1, Mar 2 (slot 59 = Feb 29 skipped)


def test_rain_scores_hand_checked():
    pred = np.array([12.0, 0.0, 15.0, 30.0]); true = np.array([11.0, 12.0, 0.0, 25.0])
    r = M.rain_scores(pred, true, (10.0, 20.0))
    assert r[10.0] == pytest.approx({"pod": 2 / 3, "far": 1 / 3, "csi": 0.5})
    assert r[20.0] == pytest.approx({"pod": 1.0, "far": 0.0, "csi": 1.0})


def test_dilate_diamond():
    m = np.zeros((32, 36), bool); m[10, 10] = True
    assert M.dilate(m, 1).sum() == 5 and M.dilate(m, 2).sum() == 13


def test_shock_response_hand_checked():
    base = np.zeros((2, 6, 32, 36)); pert = base.copy()
    pert[0, 0, 10, 10] = 1.0                      # inside the mask on day 1
    pert[1, 0, 10, 13] = 2.0                      # 3 cells east on day 2
    m = np.zeros((32, 36), bool); m[10, 10] = True
    r = M.shock_response(base, pert, m, std=np.ones(6))
    assert r["share_k0"] == [1.0, 0.0] and r["share_k2"] == [1.0, 0.0] and r["share_k4"] == [1.0, 1.0]
    assert r["mean_dist"] == [0.0, 3.0] and r["energy"] == [1.0, 4.0] and r["max_abs_std"] == 2.0


def test_high_k_ratio():
    x = np.random.default_rng(1).normal(size=(6, 32, 36))
    assert np.allclose(M.high_k_power_ratio(x, x), 1.0)
    assert np.allclose(M.high_k_power_ratio(np.ones_like(x), x), 0.0)


def test_persistence_has_zero_skill_against_itself():
    rng = np.random.default_rng(2)
    true, pers, clim = (rng.normal(size=(10, 6, 32, 36)) for _ in range(3))
    assert np.allclose(M.window_skill(pers, true, pers, clim)["ss_persist"], 0.0)


def test_test_split_needs_the_flag():
    from eval import run
    with pytest.raises(SystemExit):
        run.main(["--target", "nowhere:nothing", "--split", "test"])


@pytest.mark.skipif(not data.DEFAULT_PATH.exists(), reason="kit data not downloaded")
def test_grader_on_persistence():
    from eval import run, windows as W
    assert [w["type"] for w in W.event_windows("val")] == list(W.TYPES)
    res = run.evaluate(baselines.persistence, "val")
    assert res["event"]["d4_vs_persist_mean"] == 0.0 and not res["gate"]["beat_persist_d4"]
    assert all(res["null"]["exact"]) and res["deterministic"] and res["stress30"]["finite"]
