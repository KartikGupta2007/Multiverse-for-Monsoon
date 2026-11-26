"""Train the autoregressive CNN on the provided dataset (train years only; validation picks the checkpoint).

Stages: one-step training, then rollout fine-tuning (gradients through K steps) so errors do not drift.
Usage: .venv/bin/python -m monsoon.train [--out weights] [--width 96 --depth 8] [--epochs 12,4,4] [--rollouts 1,4,8]
Writes weights/model.pt (state dict) and weights/model.json (architecture + normalisation, training years only).
"""

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch

from monsoon import data as D
from monsoon.grid import LAT
from monsoon.model import TP, Net, Norm, static_planes

LEADS = (1, 4, 8)


def device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def loss_fn(pred, y, w, norm: Norm, cfg: dict):
    """Lat-weighted MSE in model space, with optional extra weight on rain, on heavy-rain cells, and a spatial-std
    matching term against blur. cfg: tp_weight, heavy_weight, heavy_mm, var_weight (0 = off)."""
    se = (pred - y) ** 2 * w
    cw = torch.ones(pred.shape[-3], device=pred.device)
    cw[1] = cfg["tp_weight"]
    se = se * cw[:, None, None]
    if cfg["heavy_weight"] > 0:
        z_heavy = (math.log1p(cfg["heavy_mm"]) - float(norm.mean[1])) / float(norm.std[1])
        heavy = (y[..., 1, :, :] > z_heavy).float()
        se = torch.cat(
            [
                se[..., :1, :, :],
                se[..., 1:2, :, :] * (1 + cfg["heavy_weight"] * heavy[..., None, :, :]),
                se[..., 2:, :, :],
            ],
            dim=-3,
        )
    loss = se.mean()
    if cfg["var_weight"] > 0:
        ps, ts = pred.std(dim=(-2, -1)), y.std(dim=(-2, -1))
        loss = loss + cfg["var_weight"] * ((ps - ts) ** 2).mean()
    return loss


def lat_w(h: int) -> torch.Tensor:
    lat = LAT[:h]
    w = np.cos(np.deg2rad(lat))
    return torch.tensor(w / w.mean(), dtype=torch.float32)[:, None]


def _to_model_inplace(norm: Norm, x: np.ndarray) -> np.ndarray:
    """Norm.to_model on an array we own: the same float32 operations, no extra copies (Data Claude, #58)."""
    x[..., TP, :, :] = np.log1p(np.maximum(x[..., TP, :, :], 0.0))
    x -= norm.mean[:, None, None]
    x /= norm.std[:, None, None]
    return x


def prepare(norm: Norm, split: str, ds, n_out: int):
    s = D.split(ds, split)
    arr = D.to_array(s)
    x, y, t_last = D.windows(arr, s.time.values, n_in=3, n_out=n_out)  # fresh copies (fancy indexing)
    del arr
    y_phys = torch.from_numpy(y.copy()) if split == "val" else None  # only validation scoring needs it
    return (
        torch.from_numpy(_to_model_inplace(norm, x)),
        torch.from_numpy(_to_model_inplace(norm, y)),
        torch.tensor(D.doy_sincos(t_last)),
        y_phys,
    )


@torch.no_grad()
def val_scores(net, st, xv, yv_phys, dv, norm, dev, bs=256) -> dict:
    """Lat-weighted RMSE per channel at leads 1/4/8 (physical units) for the model and persistence."""
    net.eval()
    preds = []
    for i in range(0, len(xv), bs):
        z = net.rollout(xv[i : i + bs].to(dev), st, dv[i : i + bs].to(dev), max(LEADS))
        preds.append(norm.to_phys_t(z).cpu())
    p = torch.cat(preds)
    last = norm.to_phys_t(xv[:, -1])  # persistence, physical units
    w = lat_w(p.shape[-2])
    out = {}
    for L in LEADS:
        r = ((p[:, L - 1] - yv_phys[:, L - 1]) ** 2 * w).mean(dim=(0, 2, 3)).sqrt()
        rp = ((last - yv_phys[:, L - 1]) ** 2 * w).mean(dim=(0, 2, 3)).sqrt()
        out[L] = {"rmse": r.numpy(), "ss_persist": (1 - r / rp).numpy()}
    out["score"] = float(np.mean([out[L]["ss_persist"].mean() for L in LEADS]))
    return out


def run_stage(net, opt, st, xt, yt, dt, k, epochs, lr, dev, bs, val, log, lcfg):
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=epochs * math.ceil(len(xt) / bs))
    w = lat_w(xt.shape[-2]).to(dev)
    v0 = val_scores(net, st, *val, dev)  # a stage keeps the incoming weights unless it beats them on validation
    best = (v0["score"], {k2: v2.detach().cpu().clone() for k2, v2 in net.state_dict().items()})
    log(f"K={k} start: val mean ss_persist {v0['score']:.3f}")
    for ep in range(epochs):
        net.train()
        perm = torch.randperm(len(xt))
        tot, t0 = 0.0, time.time()
        for i in range(0, len(xt), bs):
            idx = perm[i : i + bs]
            x, y, d = xt[idx].to(dev), yt[idx, :k].to(dev), dt[idx].to(dev)
            pred = net.rollout(x, st, d, k)
            loss = loss_fn(pred, y, w, val[3], lcfg)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            tot += loss.item() * len(idx)
        v = val_scores(net, st, *val, dev)
        log(
            f"K={k} ep {ep + 1}/{epochs} loss {tot / len(xt):.4f} val ss_persist d1 {v[1]['ss_persist'].mean():.3f} "
            f"d4 {v[4]['ss_persist'].mean():.3f} d8 {v[8]['ss_persist'].mean():.3f} ({time.time() - t0:.0f}s)"
        )
        if v["score"] > best[0]:
            best = (v["score"], {k2: v2.detach().cpu().clone() for k2, v2 in net.state_dict().items()})
    net.load_state_dict(best[1])
    return best[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="weights")
    ap.add_argument("--width", type=int, default=96)
    ap.add_argument("--depth", type=int, default=8)
    ap.add_argument("--epochs", default="12,4,4")
    ap.add_argument("--rollouts", default="1,4,8")
    ap.add_argument("--lr", default="2e-3,5e-4,3e-4")
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tp-weight", type=float, default=1.0, help="loss weight of the rain channel")
    ap.add_argument("--heavy-weight", type=float, default=0.0, help="extra rain loss weight where truth > --heavy-mm")
    ap.add_argument("--heavy-mm", type=float, default=10.0)
    ap.add_argument("--var-weight", type=float, default=0.0, help="spatial-std matching (anti-blur) loss weight")
    ap.add_argument("--name", default="monsoon-cnn")
    a = ap.parse_args()
    lcfg = {
        "tp_weight": a.tp_weight,
        "heavy_weight": a.heavy_weight,
        "heavy_mm": a.heavy_mm,
        "var_weight": a.var_weight,
    }
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    dev = device()
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    log_path = out / "train_log.txt"
    log_path.write_text("")

    def log(msg):
        print(msg, flush=True)
        with log_path.open("a") as f:
            f.write(msg + "\n")

    ds = D.load()
    norm = Norm.fit(D.to_array(D.split(ds, "train")))
    sp = D.static()
    st = torch.tensor(static_planes(sp["lsm"], sp["orog"])).to(dev)
    xv, yv, dv, yv_phys = prepare(norm, "val", ds, max(LEADS))
    val = (xv, yv_phys, dv, norm)
    net = Net(width=a.width, depth=a.depth).to(dev)
    log(f"device {dev}; params {sum(p.numel() for p in net.parameters()) / 1e6:.2f} M; val windows {len(xv)}")
    epochs, ks, lrs = (
        [int(e) for e in a.epochs.split(",")],
        [int(k) for k in a.rollouts.split(",")],
        [float(x) for x in a.lr.split(",")],
    )
    xt = yt = dt = None
    for k, ep, lr in zip(ks, epochs, lrs, strict=True):  # one value per stage
        del xt, yt, dt  # free the previous stage's windows before building the next ones
        xt, yt, dt, _ = prepare(norm, "train", ds, k)
        opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
        score = run_stage(net, opt, st, xt, yt, dt, k, ep, lr, dev, a.bs, val, log, lcfg)
        log(f"stage K={k} done; best val mean ss_persist {score:.3f}")
    torch.save({k: v.cpu() for k, v in net.state_dict().items()}, out / "model.pt")
    cfg = {
        "width": a.width,
        "depth": a.depth,
        "n_in": 3,
        "mean": norm.mean.tolist(),
        "std": norm.std.tolist(),
        "trained_on": "train split (see monsoon/data.py SPLITS)",
        "stages": {"rollouts": ks, "epochs": epochs, "lr": lrs},
        "seed": a.seed,
        "loss": lcfg,
        "name": a.name,
    }
    (out / "model.json").write_text(json.dumps(cfg, indent=1))
    log(f"saved {out / 'model.pt'}")


if __name__ == "__main__":
    main()
