"""Download the no-account data sets (DATA_SOURCES.md section 0c) into data/raw/.

Setup:  uv venv --python 3.12 .venv && uv pip install --python .venv imdlib geopandas
Run:    .venv/bin/python -u scripts/download_open_data.py   (from the repo root)

Safe to re-run: files that already exist are skipped. The MVP slice comes first
(IMD rain 2022, Bengaluru DEM, Bengaluru OSM), then the big downloads.
OpenCity (BBMP) files are not here: Cloudflare blocks scripts, so download them in a browser.
"""

import datetime as dt
import shutil
import sys
import traceback
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config  # noqa: E402  paths and credentials only via twin.config (CLAUDE.md)

RAW = config.RAW


def credential(name: str) -> str:
    """A credential from .env via twin.config.env (fails loudly if missing)."""
    return config.env(name).strip()


BLR_BBOX = (77.30, 12.70, 77.90, 13.25)  # lon_min, lat_min, lon_max, lat_max (DATA_SOURCES.md section 1)
YEARS = range(1990, 2025)


def fetch(url, dest):
    """Download url to dest unless it exists. Returns the final URL (after redirects)."""
    dest = Path(dest)
    if dest.exists():
        print("have", dest)
        return url
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    print("get ", url, flush=True)
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
        final, size = r.url, r.headers.get("Content-Length")
    # urllib does not raise on a cut-off body, so check the size before we keep the file
    if size and tmp.stat().st_size != int(size):
        raise OSError(f"{dest}: got {tmp.stat().st_size} bytes, expected {size}")
    tmp.rename(dest)
    return final


def source_txt(folder, text):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SOURCE.txt").write_text(
        f"Downloaded: {dt.date.today()} by scripts/download_open_data.py\n{text.strip()}\n"
    )


def imd(var, years):
    import imdlib

    (RAW / "imd").mkdir(parents=True, exist_ok=True)  # imdlib uses os.mkdir, which needs the parent
    for y in years:
        imdlib.get_data(var, y, y, fn_format="yearwise", file_dir=str(RAW / "imd"))
    # imdlib prints HTTP errors instead of raising, so check the files ourselves
    missing = [y for y in years if not list((RAW / "imd" / var).glob(f"{y}.*"))]
    if missing:
        raise RuntimeError(f"IMD {var}: no file for {missing}")
    source_txt(
        RAW / "imd",
        """
Source: IMD Pune gridded data, https://imdpune.gov.in/cmpg/Griddata/ (via imdlib 0.4.0)
rain/<year>.grd: daily rainfall, 0.25 deg. tmax|tmin/<year>.GRD: daily temperature, 1.0 deg.
Read with: imdlib.open_data('rain', 1990, 2024, 'yearwise', 'data/raw/imd')
Rain day D = 24 h ending 08:30 IST on D, so it matches IMERG/UTC day D-1 (2022 corr 0.97 vs 0.81 same-date).
Missing values are negative (-999): mask with rain >= 0.""",
    )


def dem():
    base = "https://copernicus-dem-30m.s3.amazonaws.com"
    for lat in (12, 13):  # the two 1x1 deg tiles that cover the Bengaluru bbox
        name = f"Copernicus_DSM_COG_10_N{lat}_00_E077_00_DEM"
        fetch(f"{base}/{name}/{name}.tif", RAW / "dem/glo30" / f"{name}.tif")
    source_txt(
        RAW / "dem/glo30",
        f"""
Source: Copernicus DEM GLO-30, AWS open data, {base}
Tiles N12E077 + N13E077, 30 m, EGM2008 heights. Licence: free, attribution to ESA/Copernicus.""",
    )


def osm():
    folder = RAW / "osm"
    pbf = folder / "southern-zone-latest.osm.pbf"
    url = fetch("https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf", pbf)
    out = folder / "osm_blr.gpkg"
    if not out.exists():
        import pyogrio

        tmp = folder / "osm_blr.tmp.gpkg"
        tmp.unlink(missing_ok=True)
        # ponytail: buildings left out to fit in 15 GB RAM; read them from the .pbf in tiles if needed
        for layer, where in (("points", None), ("lines", None), ("multipolygons", "building IS NULL")):
            print("read", layer, flush=True)
            df = pyogrio.read_dataframe(pbf, layer=layer, bbox=BLR_BBOX, where=where)
            pyogrio.write_dataframe(df, tmp, layer=layer, driver="GPKG")
            print(" ", len(df), "features", flush=True)
        tmp.rename(out)
    source_txt(
        folder,
        f"""
Source: Geofabrik India southern-zone extract, {url}
osm_blr.gpkg: Bengaluru bbox {BLR_BBOX}; layers points, lines, multipolygons (no buildings).
Tags not in their own column are in 'other_tags'. Licence: ODbL, (c) OpenStreetMap contributors.""",
    )


def worldcover():
    name = "ESA_WorldCover_10m_2021_v200_N12E075_Map.tif"
    url = f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/{name}"
    fetch(url, RAW / "lulc/worldcover" / name)
    source_txt(
        RAW / "lulc/worldcover",
        f"""
Source: ESA WorldCover 2021 v200, {url}
Tile N12E075 (12-15N, 75-78E), 10 m. Licence: CC BY 4.0.""",
    )


STEPS = [
    ("MVP slice: IMD rain 2022", lambda: imd("rain", [2022])),
    ("MVP slice: Bengaluru DEM (GLO-30)", dem),
    ("MVP slice: Bengaluru OSM", osm),
    ("IMD rain 1990-2024", lambda: imd("rain", YEARS)),
    ("IMD tmax 1990-2024", lambda: imd("tmax", YEARS)),
    ("IMD tmin 1990-2024", lambda: imd("tmin", YEARS)),
    ("ESA WorldCover 2021", worldcover),
]

if __name__ == "__main__":
    failed = []
    for name, step in STEPS:
        print(f"\n=== {name}", flush=True)
        try:
            step()
        except Exception:
            traceback.print_exc()
            failed.append(name)
    print("\nFAILED:\n  " + "\n  ".join(failed) if failed else "\nALL DONE")
    sys.exit(1 if failed else 0)
