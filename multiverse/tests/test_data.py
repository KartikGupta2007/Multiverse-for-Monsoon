import numpy as np
import pandas as pd
import pytest

from monsoon import data

TRAIN_END = data.SPLITS["train"][1]


def _days(start: pd.Timestamp, n: int) -> pd.DatetimeIndex:
    return pd.date_range(start, periods=n, freq="D")


def test_doy_sincos_first_day_of_year():
    jan1 = pd.Timestamp(year=TRAIN_END, month=1, day=1)
    s, c = data.doy_sincos([jan1])[0]
    # doy = 1: sin(2*pi/365) = 0.017213, cos(2*pi/365) = 0.999852 (hand-checked)
    assert s == pytest.approx(0.017213, abs=1e-6)
    assert c == pytest.approx(0.999852, abs=1e-6)


def test_windows_skip_a_gap():
    t0 = pd.Timestamp(year=TRAIN_END - 1, month=3, day=1)
    times = _days(t0, 5).append(_days(t0 + pd.Timedelta(days=6), 4))     # 5 days, 1 missing day, 4 days
    arr = np.arange(len(times), dtype=np.float32)[:, None, None, None] * np.ones((1, 6, 2, 2), np.float32)
    x, y, t_last = data.windows(arr, times, n_in=3, n_out=1)
    # run of 5 -> 2 windows, run of 4 -> 1 window; none spans the gap
    assert x.shape == (3, 3, 6, 2, 2) and y.shape == (3, 1, 6, 2, 2)
    assert x[:, :, 0, 0, 0].tolist() == [[0, 1, 2], [1, 2, 3], [5, 6, 7]]
    assert y[:, 0, 0, 0, 0].tolist() == [3, 4, 8]
    assert list(t_last) == [times[2], times[3], times[7]]


def test_windows_never_cross_the_split_edge():
    times = _days(pd.Timestamp(year=TRAIN_END, month=12, day=29), 6)     # 3 train days, then 3 val days
    arr = np.zeros((6, 6, 2, 2), np.float32)
    x, _, _ = data.windows(arr, times, n_in=2, n_out=1)
    assert len(x) == 2                                                    # one window per side, none across


def test_windows_too_short():
    x, y, t = data.windows(np.zeros((2, 6, 2, 2), np.float32), _days(pd.Timestamp(year=TRAIN_END, month=6, day=1), 2))
    assert len(x) == len(y) == len(t) == 0


@pytest.mark.skipif(not data.DEFAULT_PATH.exists(), reason="kit data not downloaded")
def test_real_file():
    ds = data.load()
    assert list(ds.data_vars) == list(data.CHANNELS) and dict(ds.sizes) == {"time": 6209, "lat": 32, "lon": 36}
    # 13 train years incl. 3 leap years = 4748 days; val 730; test 731
    assert [ds.sizes["time"] for ds in (data.split(ds, s) for s in ("train", "val", "test"))] == [4748, 730, 731]
    v = data.split(ds, "val")
    x, y, t = data.windows(data.to_array(v), v.time.values)
    assert x.shape == (727, 3, 6, 32, 36) and y.shape == (727, 1, 6, 32, 36) and x.dtype == np.float32
    st = data.static()
    assert st["lsm"].shape == st["orog"].shape == (32, 36)
