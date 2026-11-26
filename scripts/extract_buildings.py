"""OpenStreetMap building footprints for Bengaluru -> one point per building (centroid of its outline).

Reads data/raw/osm/southern-zone-latest.osm.pbf (Geofabrik, ~560 MB) in one pyosmium pass (closed ways tagged
building=*; multipolygon relations are rare for buildings and skipped).
Writes data/raw/osm/osm_blr_buildings.csv.gz with columns lon, lat, building (OSM tag value), osm_id.
Usage: .venv/bin/python scripts/extract_buildings.py
"""

import gzip

import osmium
from _common import BBOX, RAW, write_source

PBF = RAW / "osm" / "southern-zone-latest.osm.pbf"
OUT = RAW / "osm" / "osm_blr_buildings.csv.gz"
X0, Y0, X1, Y1 = BBOX["blr"]


def main():
    if not PBF.exists():
        raise SystemExit(f"Missing {PBF} (download the Geofabrik southern-zone extract first)")
    n = 0
    fp = osmium.FileProcessor(str(PBF)).with_locations().with_filter(osmium.filter.KeyFilter("building"))
    with gzip.open(OUT, "wt") as f:
        f.write("lon,lat,building,osm_id\n")
        for obj in fp:
            if not obj.is_way():
                continue
            nodes = obj.nodes
            if len(nodes) < 4 or not nodes[0].location.valid():
                continue
            x, y = nodes[0].location.lon, nodes[0].location.lat
            if not (X0 <= x <= X1 and Y0 <= y <= Y1):
                continue
            pts = [
                (nodes[i].location.lon, nodes[i].location.lat)
                for i in range(len(nodes) - 1)
                if nodes[i].location.valid()
            ]
            if not pts:
                continue
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            f.write(f"{cx:.6f},{cy:.6f},{obj.tags.get('building', 'yes')},{obj.id}\n")
            n += 1
    write_source(
        RAW / "osm",
        "https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf",
        "OpenStreetMap, ODbL (c) OpenStreetMap contributors",
        f"osm_blr_buildings.csv.gz: {n} building centroids (closed ways, vertex mean) in blr bbox; "
        "lakes/drains/assets in osm_blr.gpkg",
    )
    print(f"{n} buildings -> {OUT}")


if __name__ == "__main__":
    main()
