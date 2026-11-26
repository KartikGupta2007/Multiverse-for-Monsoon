"""OpenStreetMap features for Bengaluru via osmnx (Overpass, no account).
One GeoPackage, layers: waterways, lakes, assets, roads, industrial.
Run: .venv/bin/python scripts/download_osm.py"""

import geopandas as gpd
import osmnx as ox
from _common import BBOX, RAW, write_source

# layer -> (osm tags query, columns to keep besides geometry/element/id)
LAYERS = {
    "waterways": (
        {"waterway": ["drain", "canal", "stream", "river"]},
        ["name", "waterway", "width", "tunnel", "intermittent"],
    ),
    "lakes": (
        {"natural": "water", "water": ["lake", "reservoir", "pond"]},
        ["name", "natural", "water", "intermittent"],
    ),
    "assets": (
        {"tunnel": "yes", "amenity": ["hospital", "school", "clinic"], "power": "substation"},
        ["name", "amenity", "power", "highway", "tunnel", "layer", "voltage", "beds"],
    ),
    "roads": (
        {"highway": ["trunk", "primary", "secondary"]},
        ["name", "highway", "ref", "lanes", "width", "bridge", "tunnel", "layer"],
    ),
    "industrial": ({"landuse": "industrial"}, ["name", "landuse", "industrial"]),
}


def tidy(gdf: gpd.GeoDataFrame, layer: str, keep: list[str]) -> gpd.GeoDataFrame:
    gdf = gdf.reset_index()  # osmnx index is (element, id); GPKG needs plain columns
    for c in ("tunnel", "highway", "water"):
        if c not in gdf:
            gdf[c] = None
    if layer == "assets":  # tunnel=yes also hits waterway/rail tunnels; keep road tunnels only
        gdf = gdf[(gdf["tunnel"] != "yes") | gdf["highway"].notna()]
    if layer == "lakes":  # natural=water also matches rivers/canals; keep lakes + untyped water
        gdf = gdf[gdf["water"].isin(["lake", "reservoir", "pond"]) | gdf["water"].isna()]
    if layer == "roads":
        gdf = gdf[gdf.geom_type.isin(["LineString", "MultiLineString"])]
    cols = ["element", "id"] + [c for c in keep if c in gdf.columns]
    return gdf[cols + ["geometry"]].astype({c: "string" for c in cols if c != "id"})


if __name__ == "__main__":
    folder = RAW / "osm"
    out = folder / "osm_blr.gpkg"
    folder.mkdir(parents=True, exist_ok=True)
    ox.settings.cache_folder = folder / "_overpass_cache"  # not ./cache in whatever cwd; reruns reuse it
    ox.settings.requests_timeout = 600  # Overpass is slow for city-size queries
    done = set(gpd.list_layers(out)["name"]) if out.exists() else set()
    for layer, (tags, keep) in LAYERS.items():
        if layer in done:
            print(f"exists, skip layer: {layer}")
            continue
        print(f"OSM {layer} {tags} bbox={BBOX['blr']} -> {out}:{layer}")
        gdf = tidy(ox.features_from_bbox(BBOX["blr"], tags), layer, keep)
        gdf.to_file(out, layer=layer, driver="GPKG")
        print(f"  {len(gdf)} features")
    write_source(
        folder,
        "https://overpass-api.de (via osmnx.features_from_bbox)",
        "OpenStreetMap, ODbL (c) OpenStreetMap contributors",
        f"blr bbox {BBOX['blr']}; layers: " + "; ".join(f"{k}={v[0]}" for k, v in LAYERS.items()),
    )
