"""Paths and regions for the vendored India Climate Twin engines (offline only; no credentials, no downloaders).

City layers (DEM, drains, lakes, buildings, population, land cover) are static, non-weather data. The processed
Bengaluru layers ship in git (data/city/processed/blr_layers, D26) so the dashboard works offline on a clean clone;
caches and raw/ stay gitignored. Override the folder with MONSOON_CITY_DATA.
Rebuild: python -c "from bridge.engines.land import build_city; build_city('blr')".
"""

import os
from pathlib import Path

_HERE = Path(__file__).resolve()
DATA = Path(os.environ.get("MONSOON_CITY_DATA", _HERE.parents[2] / "data" / "city"))  # data/city (gitignored)
RAW = DATA / "raw"
PROCESSED = DATA / "processed"

# (lon_min, lat_min, lon_max, lat_max)
BBOX = {
    "india": (66.5, 6.5, 100.0, 38.5),
    "blr": (77.30, 12.70, 77.90, 13.25),
    "punjab_delhi": (73.5, 28.0, 78.0, 33.0),
    "uttarakhand": (77.5, 28.7, 81.1, 31.5),
}


def need(path: Path, hint: str) -> Path:
    """Return path if it exists, else raise with instructions. Never fall back to fake data."""
    if not Path(path).exists():
        raise FileNotFoundError(f"Missing {path}. {hint}")
    return Path(path)
