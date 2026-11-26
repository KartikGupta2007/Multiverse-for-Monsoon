import numpy as np
import torch

from monsoon.model import Net, Norm, static_planes


def _norm():
    return Norm(mean=[300, 1, 0, 0, 100000, 30], std=[10, 1, 5, 5, 1000, 10])


def test_norm_round_trip_and_rain_log():
    n = _norm()
    x = np.zeros((6, 2, 2), np.float32)
    x[0], x[1], x[4], x[5] = 310.0, np.e - 1, 101000.0, 40.0   # log1p(e - 1) = 1 -> (1 - 1) / 1 = 0
    z = n.to_model(x)
    assert np.allclose(z[0], 1.0) and np.allclose(z[1], 0.0) and np.allclose(z[4], 1.0) and np.allclose(z[5], 1.0)
    back = n.to_phys_t(torch.tensor(z)).numpy()
    assert np.allclose(back, x, rtol=1e-5, atol=1e-3)


def test_negative_rain_in_model_space_clips_to_zero():
    n = _norm()
    z = np.zeros((6, 1, 1), np.float32)
    z[1] = -5.0  # log1p(rain) = 1 - 5 = -4 -> expm1(-4) < 0 -> clipped
    assert n.to_phys_t(torch.tensor(z)).numpy()[1, 0, 0] == 0.0


def test_untrained_net_is_persistence():
    net = Net(width=8, depth=4).eval()
    st = torch.tensor(static_planes(np.zeros((32, 36), np.float32), np.zeros((32, 36), np.float32)))
    x = torch.randn(1, 3, 6, 32, 36)
    out = net.rollout(x, st, torch.tensor([[0.4, -0.9]]), 3)
    assert torch.equal(out[0, 0], x[0, -1]) and torch.equal(out[0, 2], x[0, -1])


def test_one_step_reach_is_limited_to_depth_cells():
    torch.manual_seed(0)
    depth = 4
    net = Net(width=8, depth=depth).eval()
    torch.nn.init.normal_(net.out.weight, std=0.1)
    st = torch.zeros(4, 32, 36)
    x = torch.zeros(1, 3, 6, 32, 36)
    d = torch.tensor([[0.0, 1.0]])
    x2 = x.clone()
    x2[0, -1, 0, 16, 18] = 1.0  # a one-cell shock
    with torch.no_grad():
        diff = (net(x2, st, d) - net(x, st, d)).abs().amax(dim=(0, 1))
    ii, jj = np.nonzero(diff.numpy() > 0)
    assert len(ii) > 1  # the shock does spread
    assert max(np.abs(ii - 16).max(), np.abs(jj - 18).max()) <= depth  # but only `depth` cells in one day
