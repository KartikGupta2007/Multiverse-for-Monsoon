"""Train the national UNet: python -m twin.national.train --epochs 10 --device mps --batch 16"""

import argparse
import time

import numpy as np
import torch
import xarray as xr

from twin.config import MODELS, TEST_YEARS, TRAIN_YEARS, VAL_YEARS
from twin.national.baselines import smooth_doy_mean
from twin.national.data import load_cube
from twin.national.model import IN_DAYS, OUT_DAYS, VARS, UNet, checkpoint, make_input, transform


def _years(cube, yrs):
    ds = cube.sel(time=slice(f"{yrs[0]}", f"{yrs[1]}")).load()
    arr = np.stack([ds[v].values for v in VARS], axis=1).astype("float32")  # (T, 3, H, W)
    return transform(arr), ds["time"].dt.dayofyear.values


def _normalize(t, doy, clim, std=None):
    """In place: transformed -> anomaly (/std). Returns std (computed if None) and the valid mask."""
    for i in range(0, len(t), 365):
        t[i : i + 365] -= clim[doy[i : i + 365] - 1]
    if std is None:
        std = np.array([np.nanstd(t[:, v]) for v in range(t.shape[1])], "float32")
    t /= std[:, None, None]
    valid = np.isfinite(t)
    np.nan_to_num(t, copy=False)
    return std, valid


def _batch(z, valid, doy, idx, device):
    x = np.stack([make_input(z[t - IN_DAYS + 1 : t + 1], doy[t]) for t in idx])
    y = np.stack([z[t + 1 : t + 1 + OUT_DAYS].reshape(-1, *z.shape[-2:]) for t in idx])
    m = np.stack([valid[t + 1 : t + 1 + OUT_DAYS].reshape(-1, *z.shape[-2:]) for t in idx])
    return (torch.from_numpy(a).to(device) for a in (x, y, m.astype("float32")))


def masked_mse(pred, y, m):
    return ((pred - y) ** 2 * m).sum() / m.sum().clamp(min=1)


def _issue_days(n):
    return np.arange(IN_DAYS - 1, n - OUT_DAYS)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--base", type=int, default=16, help="M3 MPS: 16 ~3 min/epoch, 32 ~8 min/epoch")
    p.add_argument("--dropout", type=float, default=0.1)
    p.add_argument(
        "--out", default="unet.pt", help="checkpoint file name in models/ (compare candidates on validation)"
    )
    p.add_argument(
        "--resume",
        action="store_true",
        help="continue from models/unet.pt; it is overwritten only if validation beats its saved val_loss",
    )
    a = p.parse_args()
    torch.manual_seed(0)
    rng = np.random.default_rng(0)

    cube = load_cube()
    tr, tr_doy = _years(cube, TRAIN_YEARS)
    land = np.isfinite(tr[:, 0]).any(axis=0)
    clim = smooth_doy_mean(
        xr.DataArray(
            tr,
            dims=("time", "var", "lat", "lon"),
            coords={"time": cube["time"].sel(time=slice(f"{TRAIN_YEARS[0]}", f"{TRAIN_YEARS[1]}"))},
        )
    )
    std, tr_valid = _normalize(tr, tr_doy, clim)
    va, va_doy = _years(cube, VAL_YEARS)
    _, va_valid = _normalize(va, va_doy, clim, std)
    print(f"train days {len(tr)}, val days {len(va)}, std {dict(zip(VARS, std.round(3), strict=False))}")

    cfg = {
        "in_ch": IN_DAYS * len(VARS) + 2,
        "out_ch": OUT_DAYS * len(VARS),
        "dropout": a.dropout,
        "base": a.base,
        "in_days": IN_DAYS,
        "out_days": OUT_DAYS,
        "vars": list(VARS),
        "train_years": list(TRAIN_YEARS),
        "val_years": list(VAL_YEARS),
        "test_years": list(TEST_YEARS),
    }
    model = UNet(cfg["in_ch"], cfg["out_ch"], a.dropout, a.base)
    best = float("inf")
    if a.resume:
        ckpt = torch.load(MODELS / a.out, map_location="cpu", weights_only=True)
        model = UNet(cfg["in_ch"], cfg["out_ch"], ckpt["cfg"]["dropout"], ckpt["cfg"]["base"])
        model.load_state_dict(ckpt["state_dict"])
        cfg["base"], cfg["dropout"] = ckpt["cfg"]["base"], ckpt["cfg"]["dropout"]
        best = float(ckpt["val_loss"])
        print(f"resuming from epoch {int(ckpt['epoch'])}, val {best:.4f}")
    model = model.to(a.device)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    tr_idx, va_idx = _issue_days(len(tr)), _issue_days(len(va))
    steps = a.epochs * (len(tr_idx) // a.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=max(steps, 1))
    MODELS.mkdir(parents=True, exist_ok=True)
    for ep in range(1, a.epochs + 1):
        t0, tot = time.time(), 0.0
        model.train()
        perm = rng.permutation(tr_idx)
        nb = len(perm) // a.batch
        for b in range(nb):
            x, y, m = _batch(tr, tr_valid, tr_doy, perm[b * a.batch : (b + 1) * a.batch], a.device)
            loss = masked_mse(model(x), y, m)
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tot += loss.item()
        model.eval()
        with torch.no_grad():
            vl = [
                masked_mse(model(x), y, m).item()
                for x, y, m in (
                    _batch(va, va_valid, va_doy, va_idx[i : i + a.batch], a.device)
                    for i in range(0, len(va_idx), a.batch)
                )
            ]
        val = float(np.mean(vl))
        print(f"epoch {ep:3d}  train {tot / max(nb, 1):.4f}  val {val:.4f}  ({time.time() - t0:.0f}s)", flush=True)
        if val < best:
            best = val
            torch.save(
                checkpoint(
                    model.cpu(), cfg, clim, std, land, cube["lat"].values, cube["lon"].values, epoch=ep, val_loss=val
                ),
                MODELS / a.out,
            )
            model.to(a.device)
    print(f"best val {best:.4f} -> {MODELS / a.out}")


if __name__ == "__main__":
    main()
