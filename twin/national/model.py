"""Compact UNet + the normalized-anomaly transform shared by train / forecast."""

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

VARS = ("rain", "tmax", "tmin")
IN_DAYS, OUT_DAYS = 7, 3
IN_CH = IN_DAYS * len(VARS) + 2  # + sin/cos day-of-year
OUT_CH = OUT_DAYS * len(VARS)


def block(cin, cout, dropout=0.0):
    layers = [
        nn.Conv2d(cin, cout, 3, padding=1),
        nn.GroupNorm(8, cout),
        nn.SiLU(),
        nn.Conv2d(cout, cout, 3, padding=1),
        nn.GroupNorm(8, cout),
        nn.SiLU(),
    ]
    if dropout:
        layers.append(nn.Dropout2d(dropout))
    return nn.Sequential(*layers)


class UNet(nn.Module):
    """4 encoder levels (base, 2b, 4b, 8b) + bottleneck; input padded to a multiple of 16."""

    def __init__(self, in_ch=IN_CH, out_ch=OUT_CH, dropout=0.1, base=32):
        super().__init__()
        ch = [base, 2 * base, 4 * base, 8 * base]
        self.down = nn.ModuleList()
        c = in_ch
        for k in ch:
            self.down.append(block(c, k))
            c = k
        self.mid = block(c, c, dropout)
        self.up = nn.ModuleList(nn.ConvTranspose2d(k, k, 2, stride=2) for k in reversed(ch))
        self.dec = nn.ModuleList()
        for i, k in enumerate(reversed(ch)):
            nxt = ch[::-1][i + 1] if i + 1 < len(ch) else base
            self.dec.append(block(2 * k, nxt, dropout))
        self.head = nn.Conv2d(base, out_ch, 1)

    def forward(self, x):
        h, w = x.shape[-2:]
        ph, pw = -h % 16, -w % 16
        x = F.pad(x, (pw // 2, pw - pw // 2, ph // 2, ph - ph // 2))
        skips = []
        for d in self.down:
            x = d(x)
            skips.append(x)
            x = F.max_pool2d(x, 2)
        x = self.mid(x)
        for up, dec, s in zip(self.up, self.dec, reversed(skips), strict=False):
            x = dec(torch.cat([up(x), s], 1))
        x = self.head(x)
        return x[..., ph // 2 : ph // 2 + h, pw // 2 : pw // 2 + w]


def transform(x: np.ndarray) -> np.ndarray:
    """(..., 3, H, W) physical -> transformed (rain log1p)."""
    x = np.array(x, dtype="float32")
    x[..., 0, :, :] = np.log1p(np.maximum(x[..., 0, :, :], 0))
    return x


def to_anom(x, doy, clim, std):
    """Physical (T, 3, H, W) at day-of-year doy (T,) -> normalized anomaly (NaN kept)."""
    return (transform(x) - clim[np.asarray(doy) - 1]) / std[:, None, None]


def from_anom(z, doy, clim, std):
    """Normalized anomaly (..., 3, H, W) at doy -> physical; rain >= 0."""
    t = z * std[:, None, None] + clim[np.asarray(doy) - 1]
    t[..., 0, :, :] = np.maximum(np.expm1(t[..., 0, :, :]), 0)
    return t


def make_input(z_window: np.ndarray, doy_last: int) -> np.ndarray:
    """(7, 3, H, W) anomalies -> (IN_CH, H, W) with NaN -> 0 and sin/cos doy of the last input day."""
    h, w = z_window.shape[-2:]
    a = 2 * np.pi * doy_last / 365.25
    season = np.broadcast_to(np.array([np.sin(a), np.cos(a)], "float32")[:, None, None], (2, h, w))
    return np.concatenate([np.nan_to_num(z_window.reshape(-1, h, w)), season]).astype("float32")


def checkpoint(model: UNet, cfg: dict, clim, std, land, lat, lon, **extra) -> dict:
    """Self-contained checkpoint (tensors + primitives only, loads with weights_only=True)."""
    return {
        "state_dict": model.state_dict(),
        "cfg": cfg,
        "clim": torch.tensor(np.asarray(clim, "float32")),
        "std": torch.tensor(np.asarray(std, "float32")),
        "land": torch.tensor(np.asarray(land, bool)),
        "lat": torch.tensor(np.asarray(lat, "float64")),
        "lon": torch.tensor(np.asarray(lon, "float64")),
        **extra,
    }
