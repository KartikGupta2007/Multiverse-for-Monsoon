"""IMD gridded daily rain (0.25 deg), tmax/tmin (1 deg), 1990-2024 via imdlib (no account).
imdlib native yearwise layout: data/raw/imd/rain/<year>.grd, tmax|tmin/<year>.GRD.
Run: .venv/bin/python scripts/download_imd.py [--start 1990 --end 2024]"""

import argparse

import imdlib
from _common import RAW, write_source

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=1990)
    ap.add_argument("--end", type=int, default=2024)
    a = ap.parse_args()
    folder = RAW / "imd"
    folder.mkdir(parents=True, exist_ok=True)
    for var in ("rain", "tmax", "tmin"):
        for year in range(a.start, a.end + 1):
            out = folder / var / f"{year}.{'grd' if var == 'rain' else 'GRD'}"  # imdlib naming
            if out.exists() and out.stat().st_size >= 1024:  # same "done" test imdlib uses
                continue
            print(f"IMD {var} {year} -> {out}")
            # one year per call: get_data re-opens what it downloaded, so keep that small
            imdlib.get_data(var, year, year, fn_format="yearwise", file_dir=str(folder))
            if not out.exists():
                print(f"  WARNING: {var} {year} not saved (see imdlib message above)")
    write_source(
        folder,
        "https://imdpune.gov.in/cmpg/Griddata/ (rainfall.php, maxtemp.php, mintemp.php) via imdlib",
        "IMD gridded daily: rain 0.25 deg (Pai et al. 2014), tmax/tmin 1 deg (Srivastava et al. 2009)",
        f"years {a.start}-{a.end}; IMD binary .grd, read with imdlib.open_data(var, y0, y1, 'yearwise', file_dir)",
    )
