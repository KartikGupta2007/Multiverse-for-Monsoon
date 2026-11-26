"""Autoregressive residual CNN: 3 days in, the next day out, applied repeatedly (team/CONTRACT.md section 3).

Design choices (each one answers a scoring rule in team/PS.md):
- Residual: predicts the change from the last day, so a do-nothing model is persistence and a warmer climate
  (2023-24) shifts levels without confusing the model.
- Only 3x3 convolutions, no pooling: one step can move information at most `depth` cells (1 cell = 1 degree), so a
  shock stays near its box on day 1 and spreads outward day by day (causality, no teleporting).
- Rain is modelled as log1p(mm/day), normalised; the output is clipped at 0 mm after the inverse transform.
- Everything here is deterministic at inference (no dropout, no noise).
"""

import math

import numpy as np
import torch
from torch import nn

N_CH = 6
TP = 1  # rain channel index
TCWV = 5  # total column water vapour (last channel)


class Norm:
    """Physical units <-> model space. Rain goes through log1p first. Statistics come from the training years only."""

    def __init__(self, mean, std):
        self.mean = np.asarray(mean, np.float32)
        self.std = np.asarray(std, np.float32)

    @staticmethod
    def fit(arr: np.ndarray) -> "Norm":
        a = arr.astype(np.float64).copy()
        a[:, TP] = np.log1p(a[:, TP])
        return Norm(a.mean(axis=(0, 2, 3)), a.std(axis=(0, 2, 3)))

    def to_model(self, x: np.ndarray) -> np.ndarray:  # [..., 6, H, W]
        x = np.array(x, np.float32, copy=True)
        x[..., TP, :, :] = np.log1p(np.maximum(x[..., TP, :, :], 0.0))
        return (x - self.mean[:, None, None]) / self.std[:, None, None]

    def to_phys_t(self, z: torch.Tensor) -> torch.Tensor:  # torch, [..., 6, H, W]
        m = torch.as_tensor(self.mean, device=z.device)[:, None, None]
        s = torch.as_tensor(self.std, device=z.device)[:, None, None]
        x = z * s + m
        tp = torch.expm1(x[..., TP : TP + 1, :, :]).clamp_min(0.0)
        tcwv = x[..., TCWV : TCWV + 1, :, :].clamp_min(0.0)  # water vapour cannot be negative (issue #57)
        return torch.cat([x[..., :TP, :, :], tp, x[..., TP + 1 : TCWV, :, :], tcwv], dim=-3)


def static_planes(lsm: np.ndarray, orog: np.ndarray) -> np.ndarray:
    """[4, H, W]: land-sea mask, orography (km), and lat/lon coordinates scaled to [-1, 1]."""
    h, w = lsm.shape
    yy, xx = np.meshgrid(np.linspace(-1, 1, h), np.linspace(-1, 1, w), indexing="ij")
    return np.stack([lsm, orog / 1000.0, yy, xx]).astype(np.float32)


class Net(nn.Module):
    def __init__(self, n_in: int = 3, width: int = 96, depth: int = 8):
        super().__init__()
        c_in = n_in * N_CH + 4 + 2  # states + static planes + doy sin/cos
        self.inp = nn.Conv2d(c_in, width, 3, padding=1, padding_mode="replicate")
        self.blocks = nn.ModuleList(
            nn.Conv2d(width, width, 3, padding=1, padding_mode="replicate") for _ in range(depth - 2)
        )
        self.out = nn.Conv2d(width, N_CH, 3, padding=1, padding_mode="replicate")
        nn.init.zeros_(self.out.weight)  # start as persistence
        nn.init.zeros_(self.out.bias)
        self.act = nn.GELU()

    def forward(self, states: torch.Tensor, static: torch.Tensor, doy: torch.Tensor) -> torch.Tensor:
        """states [B, n_in, 6, H, W] (model space), static [4, H, W], doy [B, 2] -> next state [B, 6, H, W]."""
        b, n, c, h, w = states.shape
        planes = [states.reshape(b, n * c, h, w), static.expand(b, -1, h, w), doy[:, :, None, None].expand(b, 2, h, w)]
        z = self.act(self.inp(torch.cat(planes, dim=1)))
        for blk in self.blocks:
            z = z + self.act(blk(z))
        return states[:, -1] + self.out(z)

    def rollout(self, states, static, doy, steps: int, bounds=None) -> torch.Tensor:
        """Autoregressive rollout in model space -> [B, steps, 6, H, W]. doy advances by one day per step.
        bounds: optional (lo, hi) [6, 1, 1] in model space; each day is clamped to them before it is fed back."""
        outs, ang = [], torch.atan2(doy[:, 0], doy[:, 1])
        for _ in range(steps):
            ang = ang + 2 * math.pi / 365.0
            nxt = self.forward(states, static, torch.stack([torch.sin(ang), torch.cos(ang)], dim=1))
            if bounds is not None:
                nxt = torch.clamp(nxt, bounds[0], bounds[1])
            outs.append(nxt)
            states = torch.cat([states[:, 1:], nxt[:, None]], dim=1)
        return torch.stack(outs, dim=1)
