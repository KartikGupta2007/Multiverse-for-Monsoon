"""Shared bits for download scripts: project import path, SOURCE.txt, COG clip."""

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `import twin` works from scripts/

from twin.config import BBOX, EVENTS, RAW, env  # noqa: E402,F401  (re-exported; also loads .env)


def write_source(folder: Path, url: str, product: str, notes: str = "") -> None:
    """Write SOURCE.txt (provenance) in the target folder; overwrite with latest run date."""
    folder.mkdir(parents=True, exist_ok=True)
    text = f"URL: {url}\nProduct: {product}\nDownloaded: {dt.date.today().isoformat()}\n"
    (folder / "SOURCE.txt").write_text(text + (f"Notes: {notes}\n" if notes else ""))


def clip_cogs(urls: list[str], bbox: tuple, out: Path) -> None:
    """Mosaic remote COG tiles and clip to bbox (lon_min, lat_min, lon_max, lat_max).
    Reads only the needed windows over HTTP via GDAL /vsicurl/."""
    import rasterio
    from rasterio.merge import merge

    srcs = [rasterio.open(f"/vsicurl/{u}") for u in urls]
    try:
        arr, transform = merge(srcs, bounds=bbox)
        profile = srcs[0].profile | {
            "driver": "GTiff",
            "height": arr.shape[1],
            "width": arr.shape[2],
            "transform": transform,
            "compress": "deflate",
            "tiled": True,
            "blockxsize": 512,
            "blockysize": 512,
        }
        profile.pop("interleave", None)
    finally:
        for s in srcs:
            s.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(arr)
    tmp.rename(out)  # atomic: a half-written file never looks finished
