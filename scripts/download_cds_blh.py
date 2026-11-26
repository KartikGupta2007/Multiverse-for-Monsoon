"""ERA5 boundary-layer height from Copernicus CDS (Open-Meteo has none over Uttarakhand for Jan-Jun 2024).

Needs ~/.cdsapirc (CDS personal access token) and the ERA5 single-levels licence accepted.
Writes data/raw/era5/cds/era5_blh_uttarakhand_20240401_20240531.nc (hourly, 0.25 deg).
Usage: .venv/bin/python scripts/download_cds_blh.py
"""

import sys
from pathlib import Path

import cdsapi

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config  # noqa: E402

W, S, E, N = config.BBOX["uttarakhand"]
OUT = config.RAW / "era5" / "cds" / "era5_blh_uttarakhand_20240401_20240531.nc"


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cdsapi.Client().retrieve(
        "reanalysis-era5-single-levels",
        {
            "product_type": ["reanalysis"],
            "variable": ["boundary_layer_height"],
            "year": ["2024"],
            "month": ["04", "05"],
            "day": [f"{d:02d}" for d in range(1, 32)],
            "time": [f"{h:02d}:00" for h in range(24)],
            "area": [N, W, S, E],
            "data_format": "netcdf",
        },
        str(OUT),
    )
    print("wrote", OUT)


if __name__ == "__main__":
    main()
