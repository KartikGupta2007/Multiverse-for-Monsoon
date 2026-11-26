"""Fallback for download_osm.py when Overpass is slow/blocked: build osm_blr.gpkg from the Geofabrik extract.

Needs data/raw/osm/southern-zone-latest.osm.pbf
(https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf, ~560 MB, no account).
Uses pyosmium (one streaming pass, a few minutes). Same output layers as download_osm.py:
waterways, lakes, assets, roads, industrial.
Run: .venv/bin/python scripts/osm_from_pbf.py
"""

import geopandas as gpd
import osmium
import shapely.wkb
from _common import BBOX, RAW, write_source

PBF = RAW / "osm" / "southern-zone-latest.osm.pbf"
OUT = RAW / "osm" / "osm_blr.gpkg"
X0, Y0, X1, Y1 = BBOX["blr"]
WATERWAYS = {"drain", "canal", "stream", "river"}
ROADS = {"trunk", "primary", "secondary"}
AMENITY = {"hospital", "school", "clinic"}
KEEP = [
    "name",
    "waterway",
    "width",
    "tunnel",
    "intermittent",
    "natural",
    "water",
    "amenity",
    "power",
    "highway",
    "layer",
    "voltage",
    "beds",
    "ref",
    "lanes",
    "bridge",
    "landuse",
    "industrial",
]


def inside(loc) -> bool:
    return loc.valid() and X0 <= loc.lon <= X1 and Y0 <= loc.lat <= Y1


def row(obj, geom):
    r = {k: obj.tags.get(k) for k in KEEP}
    r["osm_id"] = obj.id
    r["geometry"] = shapely.wkb.loads(geom, hex=True)
    return r


if __name__ == "__main__":
    if not PBF.exists():
        raise SystemExit(
            f"Missing {PBF}. Download: curl -L -o '{PBF}' "
            "https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf"
        )
    wkb = osmium.geom.WKBFactory()
    out = {k: [] for k in ("waterways", "lakes", "assets", "roads", "industrial")}
    fp = (
        osmium.FileProcessor(str(PBF))
        .with_locations()
        .with_areas(osmium.filter.KeyFilter("natural", "landuse", "amenity", "power"))
        .with_filter(osmium.filter.KeyFilter("waterway", "natural", "amenity", "power", "tunnel", "landuse", "highway"))
    )
    for obj in fp:
        t = obj.tags
        try:
            if obj.is_node():
                if (t.get("amenity") in AMENITY or t.get("power") == "substation") and inside(obj.location):
                    out["assets"].append(row(obj, wkb.create_point(obj)))
            elif obj.is_way():
                nodes = obj.nodes
                if len(nodes) < 2 or not (inside(nodes[0].location) or inside(nodes[-1].location)):
                    continue
                if t.get("waterway") in WATERWAYS:
                    out["waterways"].append(row(obj, wkb.create_linestring(obj)))
                hw = t.get("highway")
                if hw in ROADS:
                    out["roads"].append(row(obj, wkb.create_linestring(obj)))
                if t.get("tunnel") == "yes" and hw:
                    out["assets"].append(row(obj, wkb.create_linestring(obj)))
            elif obj.is_area():
                ring = next(iter(obj.outer_rings()), None)
                if ring is None or not len(ring) or not inside(ring[0].location):
                    continue
                if t.get("natural") == "water" and t.get("water") in (None, "lake", "reservoir", "pond"):
                    out["lakes"].append(row(obj, wkb.create_multipolygon(obj)))
                if t.get("landuse") == "industrial":
                    out["industrial"].append(row(obj, wkb.create_multipolygon(obj)))
                if t.get("amenity") in AMENITY or t.get("power") == "substation":
                    out["assets"].append(row(obj, wkb.create_multipolygon(obj)))
        except RuntimeError:  # broken geometry in OSM (missing nodes / invalid rings): skip that feature
            continue

    if OUT.exists():
        OUT.unlink()
    for name, rows in out.items():
        gdf = gpd.GeoDataFrame(rows, columns=KEEP + ["osm_id", "geometry"], geometry="geometry", crs="EPSG:4326")
        gdf = gdf.dropna(axis=1, how="all") if len(gdf) else gdf
        gdf.to_file(OUT, layer=name, driver="GPKG")
        print(f"  {name}: {len(gdf)} features")
    write_source(
        RAW / "osm",
        "https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf",
        "OpenStreetMap, ODbL (c) OpenStreetMap contributors",
        f"Geofabrik extract clipped to blr bbox {BBOX['blr']} with pyosmium",
    )
