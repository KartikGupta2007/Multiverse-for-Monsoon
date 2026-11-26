import numpy as np
import torch

from monsoon.model import Net, Norm, static_planes


def _norm():
    return Norm(mean=[300, 1, 0, 0, 100000, 30], std=[10, 1, 5, 5, 1000, 10])


def test_norm_round_trip_and_rain_log():
    n = _norm()
    x = np.zeros((6, 2, 2), np.float32)
    x[0], x[1], x[4], x[5] = 310.0, np.e - 1, 101000.0, 40.0  # log1p(e - 1) = 1 -> (1 - 1) / 1 = 0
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


def test_loss_fn_weights_and_variance_term():
    from monsoon.train import loss_fn

    n = Norm(mean=[0] * 6, std=[1] * 6)
    w = torch.ones(32, 1)
    y = torch.zeros(1, 1, 6, 32, 36)
    pred = torch.zeros_like(y)
    pred[..., 1, :, :] = 1.0  # error 1 on rain only -> plain MSE = 1/6
    base = {"tp_weight": 1.0, "heavy_weight": 0.0, "heavy_mm": 10.0, "var_weight": 0.0}
    assert abs(loss_fn(pred, y, w, n, base).item() - 1 / 6) < 1e-6
    assert abs(loss_fn(pred, y, w, n, {**base, "tp_weight": 3.0}).item() - 3 / 6) < 1e-6
    y2 = y.clone()
    y2[..., 1, :, :] = 5.0  # log1p(10) = 2.40 < 5 -> every cell is heavy -> rain error weighted (1 + 2)
    pred2 = y2.clone()
    pred2[..., 1, :, :] = 4.0
    assert abs(loss_fn(pred2, y2, w, n, {**base, "heavy_weight": 2.0}).item() - 3 / 6) < 1e-6
    yv = torch.zeros_like(y)
    yv[..., 0, :16, :] = 1.0  # truth has spatial std, prediction is flat
    flat = torch.full_like(y, 0.0)
    flat[..., 0, :, :] = 0.5
    assert loss_fn(flat, yv, w, n, {**base, "var_weight": 1.0}).item() > loss_fn(flat, yv, w, n, base).item()


def test_negative_water_vapour_clips_to_zero():
    n = _norm()
    z = np.zeros((6, 1, 1), np.float32)
    z[5] = -5.0  # 30 + 10 * -5 = -20 kg/m2 -> clipped
    out = n.to_phys_t(torch.tensor(z)).numpy()
    assert out[5, 0, 0] == 0.0 and abs(out[4, 0, 0] - 100000.0) < 1e-3


def test_rollout_bounds_clamp_each_day():
    net = Net(width=8, depth=3).eval()  # untrained net: next day = last day (persistence)
    x = torch.full((1, 3, 6, 4, 5), 5.0)  # a state far above the bound in every channel
    st = torch.zeros(4, 4, 5)
    lo, hi = torch.full((6, 1, 1), -1.0), torch.full((6, 1, 1), 1.0)
    out = net.rollout(x, st, torch.tensor([[0.0, 1.0]]), 3, bounds=(lo, hi))
    assert torch.equal(out, torch.ones_like(out))  # 5 clamped to the top bound, every day
    assert torch.equal(net.rollout(x, st, torch.tensor([[0.0, 1.0]]), 1), x[:, -1:])  # no bounds: unchanged


def test_hundred_day_run_stays_valid():
    from monsoon import rollout as RO
    from team.kit.monsoon_r1.scoring import validity

    day = np.array([300.0, 5.0, 1.0, -1.0, 101000.0, 30.0], np.float32)[:, None, None] * np.ones(
        (6, 32, 36), np.float32
    )
    out = RO.simulate(np.stack([day] * 3), np.array([0.5, -0.87], np.float32), 100)
    assert not validity(out, 100)  # finite, rain >= 0, t2m inside [-40, +60] C
    lo, hi = np.array(RO.BOUNDS["lo"]), np.array(RO.BOUNDS["hi"])
    assert (out.min(axis=(0, 2, 3)) >= lo - 1e-3).all() and (
        out[:, [0, 2, 3, 4]].max(axis=(0, 2, 3)) <= hi[[0, 2, 3, 4]] + 1e-3
    ).all()
