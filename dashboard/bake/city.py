"""Bake the Bengaluru block for the landing page: DEM, land cover colours and flood-engine depth for five storms.

Needs the city layers (bridge/engines, MONSOON_CITY_DATA).
Usage, from the repo root:  .venv/bin/python -m dashboard.bake.city
"""

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from bridge.engines import config, flood
from bridge.engines.land import load_city

OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "geo"
N = 1024
RAIN = [50, 100, 150, 200, 250]
HOURS = 24
COLORS = {
    10: "#4f7f4a",
    20: "#869860",
    30: "#a3ad78",
    40: "#c4b98a",
    50: "#ece3d6",
    60: "#d6c09c",
    80: "#2a9fa4",
    90: "#6f9c88",
    95: "#4f7f4a",
    100: "#a3ad78",
}


def to(a, n=N, how=Image.BOX):
    return np.asarray(Image.fromarray(np.asarray(a, "float32"), "F").resize((n, n), how))


def main():
    L = load_city("blr")
    H = flood.prepare(L)
    dem = ndimage.gaussian_filter(L.dem, 2)
    lo, hi = float(np.percentile(dem, 0.1)), float(dem.max())
    Image.fromarray((np.clip((to(dem, 512) - lo) / (hi - lo), 0, 1) * 255).astype("uint8")).save(
        OUT / "blr_height.webp", quality=92
    )

    lut = np.full((256, 3), 0.8)
    for k, c in COLORS.items():
        lut[k] = [int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = lut[L.lulc]
    rgb[L.lake_id > 0] = lut[80]
    gy, gx = np.gradient(ndimage.gaussian_filter(L.dem, 1.0))
    shade = np.clip(1 + (gx + gy) * -0.09, 0.62, 1.32)[..., None]
    img = np.stack([to(np.clip(rgb[..., k] * shade[..., 0], 0, 1)) for k in range(3)], -1)
    Image.fromarray((img * 255).astype("uint8")).save(OUT / "blr_color.webp", quality=84, method=6)

    ha, depths, meta = L.cell_area_m2 / 1e4, [], []
    for mm in RAIN:
        d = flood.run(L, H, mm, HOURS)
        meta.append({"rain": mm, "deep_ha": round(float((d > flood.HOTSPOT_DEPTH_M).sum() * ha))})
        depths.append(to(ndimage.grey_dilation(np.clip(d, 0, 1.0), size=3)))  # thin channels stay visible at 1024 px
    lake = to((L.lake_id > 0).astype("float32"))
    q = lambda a: (np.clip(a, 0, 1) * 255).astype("uint8")  # noqa: E731
    Image.fromarray(np.dstack([q(depths[0]), q(depths[1]), q(depths[2])])).save(
        OUT / "blr_flood_a.webp", quality=80, method=6
    )
    Image.fromarray(np.dstack([q(depths[3]), q(depths[4]), q(lake)])).save(
        OUT / "blr_flood_b.webp", quality=80, method=6
    )
    (OUT / "blr.json").write_text(
        json.dumps(
            {
                "bbox": config.BBOX["blr"],
                "elev": [lo, hi],
                "hours": HOURS,
                "storms": meta,
                "threshold_m": flood.HOTSPOT_DEPTH_M,
            }
        )
    )
    print(meta, [f"{p.name} {p.stat().st_size // 1024} KB" for p in sorted(OUT.glob("blr*"))])


if __name__ == "__main__":
    main()
