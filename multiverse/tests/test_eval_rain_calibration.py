import numpy as np
import pytest

from eval import rain_calibration as RC


def _fields(values):
    """[1, 10, 32, 36] with the same 1152 values at every lead."""
    return np.tile(values.reshape(1, 1, 32, 36), (1, 10, 1, 1)).astype(np.float32)


def test_factor_finds_the_missing_scale():
    pred = _fields(np.linspace(0, 20, 1152))
    zeros = np.zeros_like(pred)
    d = {"pred": pred, "true": 2 * pred, "pers": zeros, "clim": zeros}
    # truth = 2 x prediction: only a = 2.0 puts every cell on the right side of 10 mm (CSI = 1)
    assert RC.fit_factor(d) == [2.0] * 10


def test_qmap_maps_onto_the_observed_quantiles():
    x = _fields(np.linspace(0, 10, 1152))
    maps = RC.fit_qmap({"pred": x, "true": 2 * x})
    out = RC.apply_qmap(np.full((1, 10, 32, 36), 3.0, np.float32), maps)
    assert np.allclose(out, 6.0, atol=1e-3)


def test_identity_qmap_keeps_values():
    x = _fields(np.linspace(0, 10, 1152))
    out = RC.apply_qmap(x, RC.fit_qmap({"pred": x, "true": x}))
    assert out == pytest.approx(x, abs=1e-3)
