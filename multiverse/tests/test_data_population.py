from pathlib import Path

import numpy as np

from tools import build_population as P


def test_aggregate_hand_checked():
    # 1-degree pixels, upper-left corner at lon 64, lat 8: centres lon 64.5 (off the grid), 65.5, 66.5; lat 7.5, 6.5
    pop = np.array([[1.0, 2.0, 3.0], [4.0, -99999.0, 6.0]], np.float32)
    out = P.aggregate(pop, 64.0, 8.0, 1.0, 1.0)
    assert out.shape == (32, 36) and out.dtype == np.float32
    assert out[1, 0] == 2 and out[1, 1] == 3 and out[0, 0] == 0 and out[0, 1] == 6 and out.sum() == 11


def test_shipped_layer():
    z = np.load(Path(P.OUT))
    people = z["people"]
    assert people.shape == (32, 36) and people.dtype == np.float32 and people.min() >= 0
    assert abs(people.sum(dtype=np.float64) / 1.38e9 - 1) < 0.05        # India 2020, UN-adjusted
