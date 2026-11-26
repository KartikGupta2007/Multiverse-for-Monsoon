"""ESA WorldCover 10 m 2021 v200 for Bengaluru (no account). Clip public COG tile(s).
Run: .venv/bin/python scripts/download_worldcover.py"""

import math

from _common import BBOX, RAW, clip_cogs, write_source

BASE = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"


def tile_url(lat: int, lon: int) -> str:
    return (
        f"{BASE}/ESA_WorldCover_10m_2021_v200_"
        f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}_Map.tif"
    )


def tiles(bbox) -> list[str]:
    """3x3 degree tiles named by lower-left corner on a 3-degree grid."""
    w, s, e, n = bbox
    return [
        tile_url(lat, lon)
        for lat in range(math.floor(s / 3) * 3, math.ceil(n / 3) * 3, 3)
        for lon in range(math.floor(w / 3) * 3, math.ceil(e / 3) * 3, 3)
    ]


assert tiles(BBOX["blr"]) == [f"{BASE}/ESA_WorldCover_10m_2021_v200_N12E075_Map.tif"]

if __name__ == "__main__":
    folder = RAW / "lulc" / "worldcover"
    out = folder / "lulc_worldcover_blr_2021.tif"
    if out.exists():
        print(f"exists, skip: {out}")
    else:
        urls = tiles(BBOX["blr"])
        print("WorldCover tiles:\n  " + "\n  ".join(urls) + f"\n-> {out}")
        clip_cogs(urls, BBOX["blr"], out)
        print(f"wrote {out}")
    write_source(
        folder,
        BASE + "/",
        "ESA WorldCover 10 m 2021 v200 (Map), CC-BY 4.0",
        f"clipped to blr bbox {BBOX['blr']}; classes 10 tree,20 shrub,30 grass,40 crop,"
        "50 built,60 bare,70 snow,80 water,90 wetland,95 mangrove,100 moss",
    )
