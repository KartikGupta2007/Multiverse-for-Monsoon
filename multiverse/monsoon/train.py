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
from monsoon.model import Net, Norm, static_planes

LEADS = (1, 4, 8)


def device() -> str:
    return "mps" if torch.backends.mps.is_available() else "cpu"


def lat_w(h: int) -> torch.Tensor:
    lat = np.arange(6.5, 6.5 + h)
    w = np.cos(np.deg2rad(lat))
    return torch.tensor(w / w.mean(), dtype=torch.float32)[:, None]


def prepare(norm: Norm, split: str, ds, n_out: int):
    s = D.split(ds, split)
    arr = D.to_array(s)
    x, y, t_last = D.windows(arr, s.time.values, n_in=3, n_out=n_out)
    return (torch.tensor(norm.to_model(x)), torch.tensor(norm.to_model(y)),
            torch.tensor(D.doy_sincos(t_last)), torch.tensor(y))


@torch.no_grad()
def val_scores(net, st, xv, yv_phys, dv, norm, dev, bs=256) -> dict:
    """Lat-weighted RMSE per channel at leads 1/4/8 (physical units) for the model and persistence."""
    net.eval()
    preds = []
    for i in range(0, len(xv), bs):
        z = net.rollout(xv[i:i + bs].to(dev), st, dv[i:i + bs].to(dev), max(LEADS))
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


def run_stage(net, opt, st, xt, yt, dt, k, epochs, lr, dev, bs, val, log):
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
            idx = perm[i:i + bs]
            x, y, d = xt[idx].to(dev), yt[idx, :k].to(dev), dt[idx].to(dev)
            pred = net.rollout(x, st, d, k)
            loss = (((pred - y) ** 2) * w).mean()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            tot += loss.item() * len(idx)
        v = val_scores(net, st, *val, dev)
        log(f"K={k} ep {ep + 1}/{epochs} loss {tot / len(xt):.4f} val ss_persist d1 {v[1]['ss_persist'].mean():.3f} "
            f"d4 {v[4]['ss_persist'].mean():.3f} d8 {v[8]['ss_persist'].mean():.3f} ({time.time() - t0:.0f}s)")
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
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    dev = device()
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    logf = open(out / "train_log.txt", "w")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n")
        logf.flush()

    ds = D.load()
    norm = Norm.fit(D.to_array(D.split(ds, "train")))
    sp = D.static()
    st = torch.tensor(static_planes(sp["lsm"], sp["orog"])).to(dev)
    xv, yv, dv, yv_phys = prepare(norm, "val", ds, max(LEADS))
    val = (xv, yv_phys, dv, norm)
    net = Net(width=a.width, depth=a.depth).to(dev)
    log(f"device {dev}; params {sum(p.numel() for p in net.parameters()) / 1e6:.2f} M; val windows {len(xv)}")
    epochs, ks, lrs = [int(e) for e in a.epochs.split(",")], [int(k) for k in a.rollouts.split(",")], \
        [float(x) for x in a.lr.split(",")]
    for k, ep, lr in zip(ks, epochs, lrs):
        xt, yt, dt, _ = prepare(norm, "train", ds, k)
        opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
        score = run_stage(net, opt, st, xt, yt, dt, k, ep, lr, dev, a.bs, val, log)
        log(f"stage K={k} done; best val mean ss_persist {score:.3f}")
    torch.save({k: v.cpu() for k, v in net.state_dict().items()}, out / "model.pt")
    cfg = {"width": a.width, "depth": a.depth, "n_in": 3, "mean": norm.mean.tolist(), "std": norm.std.tolist(),
           "trained_on": "train split (see monsoon/data.py SPLITS)", "stages": {"rollouts": ks, "epochs": epochs, "lr": lrs},
           "seed": a.seed}
    (out / "model.json").write_text(json.dumps(cfg, indent=1))
    log(f"saved {out / 'model.pt'}")


if __name__ == "__main__":
    main()
