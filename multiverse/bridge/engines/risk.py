"""Ensemble flood probability, assets at risk, hotspot clusters, action rules.

Screening tool: probability comes from perturbing rain amount and duration only,
not from a full hydraulic ensemble.
"""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

# Asset type -> suggested action. Keys are lower-case OSM/BBMP asset types.
ACTIONS = {
    "underpass": "Close it, divert traffic",
    "drain": "Clear debris, deploy pumps",
    "naala": "Clear debris, deploy pumps",  # data value: the BBMP asset type for a storm-water drain
    "substation": "Prepare a planned shutdown, sandbags",
    "hospital": "Keep the access route open, backup power",
    "school": "Close school / ready as shelter",
    "residential": "Evacuation alert",  # assets layer lists low-lying residential / basti
    "basti": "Evacuation alert",
    "road": "Traffic advisory",
    "industrial": "Secure chemical storage",
}
DEFAULT_ACTION = "Monitor, alert the local team"


def severity(prob: float) -> str:
    return "high" if prob >= 0.7 else "medium" if prob >= 0.4 else "low"


def ensemble(run_fn, n=30, seed=0, rain_spread=0.2, duration_spread=0.25, **base):
    """Run `run_fn` n times with rain_mm and duration_h scaled by U(1 ± spread).

    Returns (prob, mean_depth): prob = fraction of runs with depth > HOTSPOT_DEPTH_M.
    Cells where every run is NaN stay NaN in both outputs.
    """
    from bridge.engines.flood import HOTSPOT_DEPTH_M

    rain, dur = base.pop("rain_mm"), base.pop("duration_h")
    rng = np.random.default_rng(seed)
    draws = []  # the same random draws, in the same order, as one-at-a-time runs
    for _ in range(n):
        r = rain * rng.uniform(1 - rain_spread, 1 + rain_spread)
        draws.append((r, dur * rng.uniform(1 - duration_spread, 1 + duration_spread)))
    # The runs are independent and numpy releases the GIL, so they run on up to 4 threads; results are summed in
    # draw order, so the output is identical to the sequential loop.
    with ThreadPoolExecutor(max_workers=min(4, max(n, 1))) as ex:
        depths = list(
            ex.map(lambda rd: np.asarray(run_fn(rain_mm=rd[0], duration_h=rd[1], **base), dtype=float), draws)
        )
    hits = total = 0.0
    for depth in depths:
        hits = hits + (depth > HOTSPOT_DEPTH_M)
        total = total + depth
    mean = total / n
    prob = np.where(np.isnan(mean), np.nan, hits / n)
    return prob, mean


def _cells(geom, transform, shape):
    """(rows, cols) of grid cells touched by geom; empty if outside the grid."""
    from affine import Affine
    from rasterio.features import rasterize
    from rasterio.transform import rowcol

    minx, miny, maxx, maxy = geom.bounds
    (ra, rb), (ca, cb) = rowcol(transform, [minx, maxx], [maxy, miny])
    r0, r1 = max(min(ra, rb), 0), min(max(ra, rb), shape[0] - 1)
    c0, c1 = max(min(ca, cb), 0), min(max(ca, cb), shape[1] - 1)
    if r0 > r1 or c0 > c1:
        return np.array([], int), np.array([], int)
    # rasterize only the window around the geometry, not the whole city grid
    sub = rasterize(
        [(geom, 1)],
        out_shape=(r1 - r0 + 1, c1 - c0 + 1),
        transform=transform @ Affine.translation(c0, r0),
        all_touched=True,
        dtype="uint8",
    )
    r, c = np.nonzero(sub)
    return r + r0, c + c0


def assets_at_risk(prob, depth, layers) -> pd.DataFrame:
    """Max prob/depth over the cells each asset touches; sorted by prob, then depth."""
    rows = []
    for a in layers.assets.itertuples():
        r, c = _cells(a.geometry, layers.transform, prob.shape)
        if r.size == 0 or np.all(np.isnan(prob[r, c])):
            continue
        p = float(np.nanmax(prob[r, c]))
        d = float(np.nanmax(depth[r, c])) if not np.all(np.isnan(depth[r, c])) else np.nan
        rows.append(
            {
                "name": a.name,
                "type": a.type,
                "prob": p,
                "depth_m": d,
                "severity": severity(p),
                "action": ACTIONS.get(str(a.type).lower(), DEFAULT_ACTION),
            }
        )
    cols = ["name", "type", "prob", "depth_m", "severity", "action"]
    df = pd.DataFrame(rows, columns=cols)
    return df.sort_values(["prob", "depth_m"], ascending=False, ignore_index=True)


def hotspot_clusters(prob, layers, min_prob=0.5, min_area_ha=1.0):
    """Connected cells with prob >= min_prob and area >= min_area_ha -> polygons, biggest first.

    Columns: area, max prob, centroid, nearest named asset.
    """
    import geopandas as gpd
    from rasterio.features import shapes
    from scipy import ndimage
    from shapely.geometry import shape
    from shapely.ops import unary_union

    cols = ["cluster", "area_ha", "max_prob", "lon", "lat", "nearest_asset", "nearest_asset_m", "geometry"]
    mask = np.nan_to_num(prob, nan=0.0) >= min_prob
    lab, n = ndimage.label(mask)
    if n:  # drop specks smaller than min_area_ha (single DSM pits are noise, not hotspots)
        big = np.flatnonzero(ndimage.sum(mask, lab, np.arange(1, n + 1)) * layers.cell_area_m2 / 1e4 >= min_area_ha) + 1
        mask = np.isin(lab, big)
        lab, n = ndimage.label(mask)
    if n == 0:
        return gpd.GeoDataFrame(columns=cols, geometry="geometry", crs="EPSG:4326")
    ids = np.arange(1, n + 1)
    cells = ndimage.sum(mask, lab, ids)
    pmax = ndimage.maximum(np.nan_to_num(prob, nan=0.0), lab, ids)
    polys = {}
    for g, v in shapes(lab.astype("int32"), mask=mask, transform=layers.transform):
        polys.setdefault(int(v), []).append(shape(g))
    geoms = [unary_union(polys[i]) for i in ids]
    gdf = gpd.GeoDataFrame(
        {
            "cluster": ids,
            "area_ha": cells * layers.cell_area_m2 / 1e4,
            "max_prob": pmax,
            "lon": [g.centroid.x for g in geoms],
            "lat": [g.centroid.y for g in geoms],
        },
        geometry=geoms,
        crs="EPSG:4326",
    )
    gdf["nearest_asset"], gdf["nearest_asset_m"] = None, np.nan
    named = layers.assets[layers.assets["name"].notna()] if len(layers.assets) else layers.assets
    if len(named):
        utm = gdf.estimate_utm_crs()
        near = gpd.sjoin_nearest(
            gdf.to_crs(utm), named[["name", "geometry"]].to_crs(utm), how="left", distance_col="dist"
        )
        near = near[~near.index.duplicated()]
        gdf["nearest_asset"], gdf["nearest_asset_m"] = near["name"].values, near["dist"].values
    return gdf.sort_values(["area_ha", "max_prob"], ascending=False, ignore_index=True)[cols]


def exposure(depth, layers, threshold_m=None, prob=None, min_prob=0.5) -> dict:
    """People (WorldPop) and buildings (OSM) in cells flooded deeper than threshold_m (or with flood chance >= min_prob
    when `prob` is given). Values are None when that layer is not built."""
    from bridge.engines.flood import HOTSPOT_DEPTH_M

    wet = (
        (np.nan_to_num(prob) >= min_prob)
        if prob is not None
        else (np.nan_to_num(depth) > (HOTSPOT_DEPTH_M if threshold_m is None else threshold_m))
    )
    out = {"flooded_cells": int(wet.sum())}
    for key, layer in [
        ("people", getattr(layers, "population", None)),
        ("buildings", getattr(layers, "buildings", None)),
    ]:
        out[key] = None if layer is None else float(np.asarray(layer, "float64")[wet].sum())
    return out
