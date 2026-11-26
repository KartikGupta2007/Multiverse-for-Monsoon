"""Copernicus DEM GLO-30 for Bengaluru (no account). Mosaic + clip public COG tiles.
Run: .venv/bin/python scripts/download_dem.py"""

import math

from _common import BBOX, RAW, clip_cogs, write_source

BASE = "https://copernicus-dem-30m.s3.amazonaws.com"


def tile_url(lat: int, lon: int) -> str:
    name = (
        f"Copernicus_DSM_COG_10_{'N' if lat >= 0 else 'S'}{abs(lat):02d}_00_"
        f"{'E' if lon >= 0 else 'W'}{abs(lon):03d}_00_DEM"
    )
    return f"{BASE}/{name}/{name}.tif"


def tiles(bbox) -> list[str]:
    """1x1 degree tiles named by their lower-left corner."""
    w, s, e, n = bbox
    return [
        tile_url(lat, lon) for lat in range(math.floor(s), math.ceil(n)) for lon in range(math.floor(w), math.ceil(e))
    ]


assert tiles(BBOX["blr"]) == [tile_url(12, 77), tile_url(13, 77)]
assert tile_url(12, 77).endswith(
    "Copernicus_DSM_COG_10_N12_00_E077_00_DEM/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif"
)

if __name__ == "__main__":
    folder = RAW / "dem" / "glo30"
    out = folder / "dem_glo30_blr.tif"
    if out.exists():
        print(f"exists, skip: {out}")
    else:
        urls = tiles(BBOX["blr"])
        print("Copernicus GLO-30 tiles:\n  " + "\n  ".join(urls) + f"\n-> {out}")
        clip_cogs(urls, BBOX["blr"], out)
        print(f"wrote {out}")
    write_source(
        folder,
        f"{BASE}/ (registry.opendata.aws/copernicus-dem)",
        "Copernicus DEM GLO-30 (DSM, 1 arcsec COG), tiles N12/N13 E077",
        f"mosaicked + clipped to blr bbox {BBOX['blr']}",
    )
