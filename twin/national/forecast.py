"""MC-dropout ensemble forecast from the trained UNet."""

from pathlib import Path

import numpy as np
import pandas as pd
import torch
import xarray as xr

from twin.config import MODELS, need
from twin.national.model import VARS, UNet, from_anom, make_input, to_anom


class Forecaster:
    def __init__(self, ckpt: dict, device: str = "cpu"):
        c = ckpt["cfg"]
        self.cfg, self.device = c, device
        self.model = UNet(c["in_ch"], c["out_ch"], c["dropout"], c["base"]).to(device)
        self.model.load_state_dict(ckpt["state_dict"])
        self.clim, self.std = ckpt["clim"].numpy(), ckpt["std"].numpy()
        self.land = ckpt["land"].numpy()
        self.lat, self.lon = ckpt["lat"].numpy(), ckpt["lon"].numpy()

    @classmethod
    def load(cls, path=MODELS / "unet.pt", device: str = "cpu") -> "Forecaster":
        hint = "Train it: `.venv/bin/python -m twin.national.train --epochs 10 --device mps`."
        return cls(torch.load(need(Path(path), hint), map_location="cpu", weights_only=True), device)

    def _mc_dropout(self):
        self.model.eval()
        for m in self.model.modules():
            if isinstance(m, torch.nn.Dropout2d):
                m.train()

    def forecast(self, state: xr.Dataset, days: int = 3, members: int = 10) -> xr.Dataset:
        n_in, n_out = self.cfg["in_days"], self.cfg["out_days"]
        if days > n_out:
            raise ValueError(f"Model forecasts at most {n_out} days.")
        state = state.isel(time=slice(-n_in, None))
        if state.sizes["time"] != n_in:
            raise ValueError(f"State needs the last {n_in} days.")
        x = np.stack([state[v].values for v in VARS], axis=1)
        z = to_anom(x, state["time"].dt.dayofyear.values, self.clim, self.std)
        issue = pd.Timestamp(state["time"].values[-1])
        inp = torch.from_numpy(make_input(z, issue.day_of_year)).to(self.device)
        self._mc_dropout()
        with torch.no_grad():
            out = self.model(inp[None].expand(members, -1, -1, -1)).cpu().numpy()
        out = out.reshape(members, n_out, len(VARS), *out.shape[-2:])[:, :days]
        dates = pd.date_range(issue + pd.Timedelta(days=1), periods=days)
        phys = from_anom(out, dates.day_of_year.values, self.clim, self.std)
        tmax, tmin = phys[:, :, 1], phys[:, :, 2]
        phys[:, :, 1], phys[:, :, 2] = np.maximum(tmax, tmin), np.minimum(tmax, tmin)
        phys = np.where(self.land, phys, np.nan).astype("float32")
        dims = ("member", "lead", "lat", "lon")
        return xr.Dataset(
            {v: (dims, phys[:, :, i]) for i, v in enumerate(VARS)},
            coords={
                "member": np.arange(members),
                "lead": np.arange(1, days + 1),
                "time": ("lead", dates),
                "lat": self.lat,
                "lon": self.lon,
            },
        )
