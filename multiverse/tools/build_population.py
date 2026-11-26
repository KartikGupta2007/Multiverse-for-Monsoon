"""Build extras/population_1deg.npz: people per cell of the kit grid (key "people", float32 [32, 36]).

Source: WorldPop, Global 1 km population, UN-adjusted, 2020, India (CC BY 4.0, www.worldpop.org):
  file ind_ppp_2020_1km_Aggregated_UNadj.tif (30 arc-second pixels, people per pixel, nodata -99999)
  URL  https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/IND/ind_ppp_2020_1km_Aggregated_UNadj.tif
The file covers India only, so cells over Pakistan, Nepal, Bangladesh, etc. hold only their Indian share.

Rebuild (from multiverse/; the raw file stays in data/, gitignored):
  mkdir -p data/raw/worldpop
  curl -fL -o data/raw/worldpop/ind_ppp_2020_1km_Aggregated_UNadj.tif <URL above>
  uv run --no-project --with numpy --with pillow python tools/build_population.py

Each pixel goes to the cell that holds its centre. Cell edges are whole degrees: lat 6..38, lon 65..101.
"""
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "worldpop" / "ind_ppp_2020_1km_Aggregated_UNadj.tif"
OUT = ROOT / "extras" / "population_1deg.npz"
LAT0, LON0, NLAT, NLON = 6.0, 65.0, 32, 36             # south-west corner of the grid, cell counts


def aggregate(pop: np.ndarray, x0: float, y0: float, dx: float, dy: float) -> np.ndarray:
    """Sum a north-up raster (upper-left corner x0, y0; pixel size dx, dy degrees) into the [32, 36] grid."""
    rows, cols = pop.shape
    lat = y0 - (np.arange(rows) + 0.5) * dy
    lon = x0 + (np.arange(cols) + 0.5) * dx
    i = np.floor(lat - LAT0).astype(int)[:, None] * np.ones((1, cols), int)
    j = np.floor(lon - LON0).astype(int)[None, :] * np.ones((rows, 1), int)
    ok = (pop > 0) & (i >= 0) & (i < NLAT) & (j >= 0) & (j < NLON)
    out = np.bincount(i[ok] * NLON + j[ok], weights=pop[ok].astype(np.float64), minlength=NLAT * NLON)
    return out.reshape(NLAT, NLON).astype(np.float32)


def main() -> int:
    from PIL import Image                               # build-time only
    im = Image.open(RAW)
    dx, dy, _ = im.tag_v2[33550]                        # ModelPixelScaleTag
    _, _, _, x0, y0, _ = im.tag_v2[33922]               # ModelTiepointTag: pixel (0, 0) corner
    pop = np.asarray(im, dtype=np.float32)
    people = aggregate(pop, x0, y0, dx, dy)
    OUT.parent.mkdir(exist_ok=True)
    np.savez_compressed(OUT, people=people)
    raw_total = float(pop[pop > 0].sum(dtype=np.float64))
    print(f"raster {pop.shape}, total {raw_total:,.0f}; grid total {float(people.sum(dtype=np.float64)):,.0f} "
          f"({int((people > 0).sum())} cells > 0)")
    for k in np.argsort(people.ravel())[::-1][:3]:
        i, j = divmod(int(k), NLON)
        print(f"  {people[i, j]:,.0f} people in the cell centred at {LAT0 + i + 0.5} N, {LON0 + j + 0.5} E")
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
