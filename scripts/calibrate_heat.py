"""Calibrate the heat engine on NASA MODIS land surface temperature over Bengaluru (2023-2024, hot season Mar-May).

Fit at the MODIS 1 km scale:  LST = b0 + (1-fw)·(a·NDVI + b·imperv) + fw·k,   water vs built  w = k - b
  NDVI   MODIS MOD13Q1 250 m, good pixels (pixel_reliability <= 1), 2023-2024 median, averaged to 1 km
  imperv / fw   city layers (WorldCover-derived imperviousness, water = WorldCover water or a mapped lake),
              averaged to 1 km
  LST    MODIS MOD11A1 daytime, QC bits 0-1 == 00 (good), Mar-May mean
Albedo has no measured layer, so its coefficient stays the literature value (marked in the output).
Result used by the engine (see outputs/heat_calibration.json): NDVI cooling and water-vs-built are fitted; the
imperviousness term is set to 0 because every MODIS daytime fit (whole box / BBMP, hot / cool season) gives -4.4..-0.1,
never the +6 °C urban-heat-island literature value: once NDVI is in the model, concrete's daytime effect is the
vegetation it removes. Night-time LST (not available yet) is where the literature warming would show.
Spatial check: fit on the west half, score R² on the east half (and the reverse).

Writes data/processed/heat_coefs.json (used by the app/scenario) and outputs/heat_calibration.json (report).
Also writes data/processed/blr_ndvi_modis.npy: MODIS NDVI on the city 30 m grid (used by twin.land.build_city).
"""

import json
import sys
from pathlib import Path

import numpy as np
import xarray as xr
from affine import Affine
from rasterio.enums import Resampling
from rasterio.warp import reproject

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, heat, land  # noqa: E402

LST_NC = config.RAW / "modis" / "lst" / "MOD11A1.061_1km_aid0001.nc"
NDVI_NC = config.RAW / "modis" / "ndvi" / "MOD13Q1.061_250m_aid0001.nc"


def grid_transform(da):
    lat, lon = da["lat"].values, da["lon"].values
    dx, dy = float(lon[1] - lon[0]), float(lat[1] - lat[0])
    north_up = dy < 0
    top = lat[0] - dy / 2 if north_up else lat[-1] + abs(dy) / 2
    return Affine(dx, 0, lon[0] - dx / 2, 0, -abs(dy), top), north_up


def to_grid(arr, src_tr, dst_shape, dst_tr, how):
    out = np.full(dst_shape, np.nan, "float32")
    reproject(
        np.asarray(arr, "float32"),
        out,
        src_transform=src_tr,
        src_crs="EPSG:4326",
        dst_transform=dst_tr,
        dst_crs="EPSG:4326",
        resampling=how,
        src_nodata=np.nan,
        dst_nodata=np.nan,
    )
    return out


def north_up(da, flag):
    return da.values if flag else da.values[::-1]


def fit(X, y):
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def r2(X, y, beta):
    res = y - X @ beta
    return float(1 - (res**2).sum() / ((y - y.mean()) ** 2).sum())


def main():
    L = land.load_city("blr")
    ndvi = xr.open_dataset(config.need(NDVI_NC, "MODIS NDVI: scripts/download_modis.py"))
    good = ndvi["_250m_16_days_pixel_reliability"] <= 1
    nd = ndvi["_250m_16_days_NDVI"].where(good).sel(time=slice("2023-01-01", "2024-12-31")).median("time")
    nd_tr, nd_up = grid_transform(nd)
    lst = xr.open_dataset(config.need(LST_NC, "MODIS LST: scripts/download_modis.py"))
    qc_ok = (lst["QC_Day"].fillna(255).astype("int64") & 0b11) == 0
    hot = lst["time"].dt.month.isin([3, 4, 5])
    lst_mean = (lst["LST_Day_1km"].where(qc_ok) - 273.15).sel(time=hot).mean("time")
    n_obs = int(lst["LST_Day_1km"].where(qc_ok).sel(time=hot).notnull().sum("time").median())
    l_tr, l_up = grid_transform(lst_mean)
    lshape = lst_mean.shape

    # MODIS NDVI on the city grid (layer for the twin) and on the LST grid (for the fit)
    ndvi_city = to_grid(north_up(nd, nd_up), nd_tr, L.shape, L.transform, Resampling.bilinear)
    np.save(config.PROCESSED / "blr_ndvi_modis.npy", ndvi_city)
    ndvi_1k = to_grid(north_up(nd, nd_up), nd_tr, lshape, l_tr, Resampling.average)
    water_city = ((L.lulc == land.WATER) | (L.lake_id > 0)).astype("float32")
    fw = to_grid(water_city, L.transform, lshape, l_tr, Resampling.average)
    land_imperv = np.where(water_city > 0, np.nan, L.imperv).astype("float32")
    imp = to_grid(land_imperv, L.transform, lshape, l_tr, Resampling.average)
    imp = np.where(np.isfinite(imp), imp, 0.0)
    y = north_up(lst_mean, l_up)

    X = np.stack([np.ones(lshape), (1 - fw) * ndvi_1k, (1 - fw) * imp, fw], -1)
    ok = np.isfinite(y) & np.isfinite(X).all(-1)
    beta = fit(X[ok], y[ok])
    r2_all = r2(X[ok], y[ok], beta)
    cols = np.broadcast_to(np.arange(lshape[1]), lshape)
    west, east = ok & (cols < lshape[1] // 2), ok & (cols >= lshape[1] // 2)
    r2_we = r2(X[east], y[east], fit(X[west], y[west]))
    r2_ew = r2(X[west], y[west], fit(X[east], y[east]))

    coefs = {
        "ndvi": float(beta[1]),
        "imperv": 0.0,
        "albedo": heat.DEFAULT_COEFS["albedo"],
        "water": float(beta[3] - beta[2]),
        "fitted": True,
        "n": int(ok.sum()),
        "imperv_fit": float(beta[2]),
        "imperv_source": "set to 0: MODIS daytime fits give -4.4..-0.1, never positive, once NDVI is included",
        "albedo_source": "literature (no measured albedo layer)",
    }
    (config.PROCESSED / "heat_coefs.json").write_text(json.dumps(coefs, indent=2))
    # robustness: same fit for the BBMP wards only and for the cool season (the imperviousness sign decision)
    import geopandas as gpd
    from rasterio import features

    wards = gpd.read_file(config.RAW / "opencity" / land.WARDS_KML).to_crs("EPSG:4326")
    bbmp = features.geometry_mask(wards.geometry, lshape, l_tr, invert=True)
    robust = []
    for season, months in [("Mar-May", [3, 4, 5]), ("Oct-Jan", [10, 11, 12, 1])]:
        lm = (lst["LST_Day_1km"].where(qc_ok) - 273.15).sel(time=lst["time"].dt.month.isin(months)).mean("time")
        yy = north_up(lm, l_up)
        for area, mask in [("whole box", np.ones(lshape, bool)), ("BBMP only", bbmp)]:
            m = np.isfinite(yy) & np.isfinite(X).all(-1) & mask
            b = fit(X[m], yy[m])
            robust.append(
                {
                    "season": season,
                    "area": area,
                    "cells": int(m.sum()),
                    "ndvi": float(b[1]),
                    "imperv": float(b[2]),
                    "water_vs_built": float(b[3] - b[2]),
                    "r2": r2(X[m], yy[m], b),
                }
            )
    report = {
        "coefs": coefs,
        "intercept_c": float(beta[0]),
        "r2": r2_all,
        "r2_west_fit_east_test": r2_we,
        "robustness": robust,
        "r2_east_fit_west_test": r2_ew,
        "cells_1km": int(ok.sum()),
        "median_clear_days_per_cell": n_obs,
        "lst_season": "Mar-May 2023-2024 daytime (MODIS Terra ~10:30 local)",
        "defaults_before": {k: v for k, v in heat.DEFAULT_COEFS.items() if k != "fitted"},
    }
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    (config.OUTPUTS / "heat_calibration.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
