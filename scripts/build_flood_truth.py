"""Ground-truth points for the Bengaluru floods of 4-6 Sept 2022 (validation of the flood model).

Two steps:
  1. gazetteer: one streaming pyosmium pass over the Geofabrik pbf -> every named OSM feature
     (place / landuse / building / amenity / office / highway) in the blr bbox, cached as
     data/raw/flood_events/osm_named_blr.csv.gz.
  2. build: each row of REPORTS (hand-transcribed from news / government sources that were opened
     and read; URL + verbatim quote kept) names one OSM feature (type + id); lat/lon are read from the
     gazetteer and its name is checked. No coordinate is typed by hand. Unknown features abort the run.

Output: data/raw/flood_events/blr_2022_09_affected.csv
Run:    .venv/bin/python scripts/build_flood_truth.py            (re-uses the gazetteer cache)
        .venv/bin/python scripts/build_flood_truth.py --refresh  (re-reads the pbf, ~40 s, ~2 GB RAM)
"""

import csv
import gzip
import sys

import osmium
from _common import BBOX, RAW

PBF = RAW / "osm" / "southern-zone-latest.osm.pbf"
DIR = RAW / "flood_events"
GAZ = DIR / "osm_named_blr.csv.gz"
OUT = DIR / "blr_2022_09_affected.csv"
X0, Y0, X1, Y1 = BBOX["blr"]
KEYS = ("place", "landuse", "building", "amenity", "office", "highway")
GAZ_COLS = ["name", "alt_names", "tag", "osm_type", "osm_id", "lat", "lon"]
OUT_COLS = ["locality", "lat", "lon", "date", "source_url", "source_title", "quote", "geocode_method", "notes"]


def inside(lon, lat) -> bool:
    return X0 <= lon <= X1 and Y0 <= lat <= Y1


def _row(obj, kind, lat, lon):
    t = obj.tags
    key = next(k for k in KEYS if k in t)
    alts = [t.get(k) for k in ("name:en", "alt_name", "old_name", "official_name", "short_name") if t.get(k)]
    return {
        "name": t["name"],
        "alt_names": ";".join(alts),
        "tag": f"{key}={t[key]}",
        "osm_type": kind,
        "osm_id": obj.id,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
    }


def gazetteer():
    """Named OSM features in the blr bbox. Nodes: own location. Ways: mean of nodes (closed) or middle
    node (open). Multipolygon relations: centroid of the outer ring nodes."""
    if not PBF.exists():
        raise SystemExit(f"Missing {PBF}. Download it with scripts/download_osm.py / see data/raw/osm/SOURCE.txt")
    rows = []
    fp = (
        osmium.FileProcessor(str(PBF))
        .with_locations()
        .with_areas(osmium.filter.KeyFilter("name"))
        .with_filter(osmium.filter.KeyFilter("name"))
    )
    for obj in fp:
        if not any(k in obj.tags for k in KEYS):
            continue
        try:
            if obj.is_node():
                loc = obj.location
                if loc.valid() and inside(loc.lon, loc.lat):
                    rows.append(_row(obj, "node", loc.lat, loc.lon))
            elif obj.is_way():
                locs = [n.location for n in obj.nodes if n.location.valid()]
                if not locs:
                    continue
                if obj.is_closed() and len(locs) > 3:
                    pts = locs[:-1]
                    lat, lon = sum(p.lat for p in pts) / len(pts), sum(p.lon for p in pts) / len(pts)
                else:
                    mid = locs[len(locs) // 2]
                    lat, lon = mid.lat, mid.lon
                if inside(lon, lat):
                    rows.append(_row(obj, "way", lat, lon))
            elif obj.is_area() and not obj.from_way():
                ring = next(iter(obj.outer_rings()), None)
                pts = [n.location for n in ring] if ring is not None else []
                pts = [p for p in pts if p.valid()][:-1]
                if pts:
                    lat, lon = sum(p.lat for p in pts) / len(pts), sum(p.lon for p in pts) / len(pts)
                    if inside(lon, lat):
                        rows.append(_row(obj, "relation", lat, lon) | {"osm_id": obj.orig_id()})
        except RuntimeError:  # broken geometry in OSM: skip that feature
            continue
    DIR.mkdir(parents=True, exist_ok=True)
    with gzip.open(GAZ, "wt", newline="") as f:
        w = csv.DictWriter(f, GAZ_COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"gazetteer: {len(rows)} named features -> {GAZ}")


# Sources actually opened and read (web, Nov 2026). key -> (url, page title)
SRC = {
    "hindu_live": (
        "https://www.thehindu.com/news/national/karnataka/bengaluru-rains-live-updates-flooded-roads-homes-orr-techies-given-work-from-home-to-avoid-traffic/article65853050.ece",
        "Bengaluru rains live | Flooded roads and homes leave citizens adrift, techies on ORR asked to work from home - The Hindu",
    ),
    "hindu_knees": (
        "https://www.thehindu.com/news/national/karnataka/heavy-rain-brings-bengaluru-to-its-knees/article65854264.ece",
        "Heavy rain brings Bengaluru to its knees - The Hindu",
    ),
    "hindu_kadu": (
        "https://www.thehindu.com/news/national/karnataka/bengaluru-rains-power-station-waterlogged-in-kadubeesanahalli/article65852757.ece",
        "Bengaluru rains | Power station waterlogged in Kadubeesanahalli - The Hindu",
    ),
    "tnm_535": (
        "https://www.thenewsminute.com/article/bengaluru-flooded-again-after-rains-marathahalli-orr-under-water-167535",
        "Bengaluru flooded again after rains: Marathahalli, ORR under water - The News Minute",
    ),
    "tnm_536": (
        "https://www.thenewsminute.com/article/bengaluru-flooded-after-rains-traffic-advisory-issued-people-asked-stay-home-167536",
        "Bengaluru flooded after rains: Traffic advisory issued, people asked to stay home - The News Minute",
    ),
    "toi_75": (
        "https://timesofindia.indiatimes.com/city/bengaluru/75-areas-hit-third-heaviest-rainfall-in-september-in-bengaluru-in-75-years/articleshow/94013558.cms",
        "75 areas hit; third heaviest rainfall in September in Bengaluru in 75 years - Times of India",
    ),
    "toi_elite": (
        "https://timesofindia.indiatimes.com/city/bengaluru/bengaluru-rains-elite-gated-communities-not-spared-either/articleshow/94016044.cms",
        "Bengaluru rains: Elite gated communities not spared either - Times of India",
    ),
    "ie_gated": (
        "https://indianexpress.com/article/cities/bangalore/bengalurus-coveted-gated-communities-worst-hit-flooding-8134941/",
        "Two of Bengaluru's most-coveted gated communities among worst-hit by flooding - The Indian Express",
    ),
    "ie_yemalur": (
        "https://indianexpress.com/article/cities/bangalore/bengaluru-floods-yemalur-gates-community-severely-affected-8138128/",
        "Bengaluru floods: Yemalur's plush gated community remains marooned - The Indian Express",
    ),
    "ie_halt": (
        "https://indianexpress.com/article/cities/bangalore/bengaluru-rain-halt-floods-waterlogging-sarjapur-koramangala-madiwala-8137227/",
        "How 131.6 mm of rain brought Bengaluru to a halt - The Indian Express",
    ),
    "timesnow": (
        "https://www.timesnownews.com/mirror-now/watch-cars-parked-in-basement-submerge-as-heavy-rains-trigger-flood-in-bengaluru-article-94029712",
        "[Watch]: Cars parked in basement submerge as heavy rains trigger flood in Bengaluru - Times Now",
    ),
    "bbc": (
        "https://www.bbc.com/news/world-asia-india-62849937",
        "Bengaluru floods: How families struggled to find help as India's IT capital drowned - BBC News",
    ),
}

Q_TOI75 = (
    "Several prominent localities, including Bellandur, Yemalur, Koramangala, HSR Layout, HAL II Stage, "
    "Indiranagar, HBR Layout and Manyata Tech Park turned into a chain of islands."
)
Q_TOIELITE_Y = (
    "Communities like DivyaSree77, Sobha Palladian, Epsilon Residential Villas, Rohan Jharoka and Sai Gardens "
    "in and around Yemalur, ... were all affected."
)
Q_TOIELITE_S = "Adarsh Palm Retreat, Bellandur and Samarkhand Sunny Brooks in Kaikondrahalli in the tech corridor were all affected."
Q_TNM535 = (
    "Mahadevpura area has been worst affected with Sarjapur road, Silk Board, HSR Layout, Varthur, Eco Space, "
    "Bellandur, Sarjapur Road, and Doddakanneli also getting flooded"
)
Q_IEHALT = (
    "While the worst-affected areas were Rainbow Drive Layout in Sarjapur, Outer Ring Road, Koramangala, "
    "Varthur, K R Puram"
)
Q_KNEES = "Even tech parks located in various parts of the city were flooded, including"
Q_UNDERBRIDGE = (
    "Rainwater was more than three feet deep in the railway underbridges at Majestic, Okalipuram and Kasturinagar."
)
NIGHT = "flooding from the night of 4-5 Sept 2022 (Sunday night rain, 131.6 mm IMD)"
ORR = "ORR stretch Marathahalli-Bellandur-Sarjapur Rd: one of 2 points along it (Ecospace, Marathahalli bridge)"

# (locality, osm_type, osm_id, osm_name, date, source key, verbatim quote <=25 words, notes)
REPORTS = [
    (
        "Rainbow Drive Layout, Sarjapur Road",
        "way",
        101573097,
        "Rainbow Drive Layout",
        "2022-09-05",
        "hindu_live",
        "Fire personnel evacuate residents of flooded Rainbow Drive Layout, due to Halanayakanahalli Lake breach after heavy rains on Sarjapura road",
        "photo caption dated 5 Sept; ~20-25 houses flooded (also Indian Express 8135041, Deccan Herald 1143507)",
    ),
    (
        "Sunny Brooks (Samarkhand), Kaikondrahalli",
        "way",
        469401559,
        "Sunny Brooks",
        "2022-09-05",
        "toi_elite",
        Q_TOIELITE_S,
        NIGHT + "; OSM place=neighbourhood polygon centroid",
    ),
    (
        "Adarsh Palm Retreat, Bellandur",
        "relation",
        14015120,
        "Adarsh Palm Retreat",
        "2022-09-05",
        "toi_elite",
        Q_TOIELITE_S,
        NIGHT + "; source does not say which tower/villa block",
    ),
    (
        "Epsilon Residential Villas, Yemalur",
        "way",
        450601454,
        "Epsilon",
        "2022-09-05",
        "ie_yemalur",
        "the plush Epsilon Residential Villas at Yemalur — one of the worst flood-affected residential locations in Bengaluru following heavy rain since September 4",
        "flooded 4-7 Sept, water over 8 ft; also Moneycontrol 9149311, Deccan Herald 1143507",
    ),
    (
        "DivyaSree 77 East, Yemalur",
        "way",
        636490556,
        "DivyaSree 77 East",
        "2022-09-05",
        "ie_gated",
        "Epsilon and Divyasree 77 degree East – have been the worst hit by the flooding in south-east Bengaluru",
        "residents evacuated by tractor 5-6 Sept (also NDTV 3320825)",
    ),
    ("Sobha Palladian, Yemalur", "way", 790387444, "Sobha Palladian", "2022-09-05", "toi_elite", Q_TOIELITE_Y, NIGHT),
    (
        "Rohan Jharoka, Yemalur",
        "way",
        1429653284,
        "Rohan Jharoka 2",
        "2022-09-05",
        "toi_elite",
        Q_TOIELITE_Y,
        NIGHT + "; only 'Rohan Jharoka 2' is mapped as a polygon in OSM, source does not name the phase",
    ),
    ("Sai Gardens, Yemalur", "way", 627954661, "Sai Gardens Yemlur", "2022-09-05", "toi_elite", Q_TOIELITE_Y, NIGHT),
    (
        "Wipro campus, Sarjapur Road",
        "way",
        370327479,
        "Wipro Corporate Office",
        "2022-09-05",
        "hindu_live",
        "The Wipro campus on Sarjapur road was submerged after a breach at Halanayakanahalli Lake following heavy rains in Bengaluru on September 05, 2022.",
        "photo caption; OSM polygon of the Wipro Sarjapur Rd (Doddakannelli) campus",
    ),
    (
        "RMZ Ecospace tech park, Bellandur",
        "way",
        361528993,
        "RMZ Ecospace",
        "2022-09-05",
        "hindu_knees",
        Q_KNEES + " ... Eco Space in Bellandur",
        NIGHT,
    ),
    (
        "Prestige Tech Park, Marathahalli (ORR)",
        "way",
        233001388,
        "Prestige Tech Park",
        "2022-09-05",
        "hindu_knees",
        Q_KNEES + " ... Prestige Tech Park in Marathahalli",
        NIGHT,
    ),
    (
        "Manyata Tech Park, Hebbal",
        "way",
        34121900,
        "Manyata Tech Park",
        "2022-09-05",
        "hindu_knees",
        Q_KNEES + " Manyata Tech Park in Hebbal",
        NIGHT + "; also Times of India 94013558",
    ),
    (
        "Outer Ring Road at Ecospace, Bellandur",
        "node",
        3170452368,
        "Ecospace",
        "2022-09-05",
        "hindu_live",
        "The Outer Ring Road in Bellandur was severely flooded once again after the Halanayakanahalli Lake overflowed following heavy downpour",
        ORR + "; OSM bus stop on ORR; also Moneycontrol 9131701 (HSR Layout traffic police: one lane near Eco space)",
    ),
    (
        "Outer Ring Road at Marathahalli flyover",
        "node",
        2477336840,
        "Marathahalli Bridge",
        "2022-09-05",
        "tnm_535",
        "On Monday morning, September 5, the roads to the Marathahalli flyover were under water, completely cutting the flyover to vehicles.",
        ORR + "; OSM bus stop at the bridge",
    ),
    (
        "Kadubeesanahalli (BESCOM power station)",
        "node",
        1615766957,
        "Kaadubeesanahalli",
        "2022-09-05",
        "hindu_kadu",
        "a power station at Kadubeesanahalli has been shut down due to waterlogging after a BWSSB sewage plant next to it overflowed",
        "substation not named in OSM; point is the locality node",
    ),
    (
        "Panathur railway underpass",
        "way",
        137321743,
        "Panathur Main Road",
        "2022-09-06",
        "timesnow",
        "There is huge waterlogging near the Panatture railway bridge.",
        "HAL Airport traffic police advisory 6 Sept; OSM way tagged alt name 'Panathur Railway Underpass'",
    ),
    (
        "Balagere (road opposite Disha apartment)",
        "node",
        833667966,
        "Balagere",
        "2022-09-04",
        "tnm_535",
        "The road opposite Disha apartment in Balagere Panathur was also inundated with vehicles trying to traverse through waterlogged roads that had thigh-deep rainwater.",
        "night of 4 Sept; apartment ambiguous in OSM, point is the Balagere locality node",
    ),
    (
        "Varthur",
        "node",
        833667967,
        "Varthur",
        "2022-09-05",
        "ie_halt",
        Q_IEHALT,
        "boats deployed in Varthur (Times of India 94013558)",
    ),
    ("K R Puram", "node", 442134548, "KR Puram", "2022-09-05", "ie_halt", Q_IEHALT, "suburb-level point"),
    (
        "Silk Board junction",
        "way",
        245806441,
        "Central Silk Board",
        "2022-09-05",
        "tnm_535",
        Q_TNM535,
        "junction is named after this campus; point is its centroid (~300 m from the junction)",
    ),
    (
        "Doddakannelli",
        "node",
        1872804083,
        "Doddakannalli",
        "2022-09-05",
        "tnm_535",
        Q_TNM535,
        "spelling variant Doddakanneli/Doddakannalli",
    ),
    (
        "Spice Garden, Marathahalli (Old Airport Road)",
        "node",
        2477336839,
        "Spice Garden",
        "2022-09-05",
        "tnm_536",
        "Localities like Rainbow Drive and surrounding areas, Spice Garden in Old Airport Road, Borewell Road, ... have been impacted by rains and are flooded.",
        "OSM bus stop 'Spice Garden'; traffic police tweet: heavy water logging in spice garden towards kundanahalli",
    ),
    (
        "Thubarahalli Extension",
        "node",
        1459472864,
        "Thubarahalli",
        "2022-09-05",
        "tnm_536",
        "Thubrahalli Extension, Munnekolala (PR layout, Shanthinikethan Colony), as well as Balagere Main Road and the surrounding areas have been impacted by rains and are flooded.",
        "OSM has Thubarahalli neighbourhood, not 'Extension'",
    ),
    (
        "Munnekolala",
        "node",
        4674414991,
        "Munekolala",
        "2022-09-05",
        "hindu_live",
        "Bengaluru rains also wreaked havoc on the slums near Munekolalu and Bellandur, affecting over 1,500 families.",
        "also The News Minute 167536 (PR layout, Shanthinikethan Colony)",
    ),
    (
        "T-Zed housing complex, Whitefield",
        "way",
        1395900204,
        "TZED Homes",
        "2022-09-05",
        "bbc",
        "their housing complex in Whitefield, an upscale neighbourhood, was getting inundated due to heavy rains ... a housing complex called T-Zed",
        "evening of 5 Sept to morning of 6 Sept, NDRF boat evacuation",
    ),
    (
        "Whitefield",
        "node",
        377219489,
        "Whitefield",
        "2022-09-05",
        "hindu_live",
        "The most affected areas are said to be Bellandur, Sarjapura Road, Whitefield, Outer Ring Road, and BEML Layout.",
        "suburb-level point",
    ),
    (
        "Indiranagar",
        "node",
        448991617,
        "Indiranagar",
        "2022-09-05",
        "tnm_535",
        "Indiranagar, too, saw major inundation, with water levels of the rainwater submerging cars upto the wheels.",
        "suburb-level point",
    ),
    ("HAL II Stage", "node", 1857028749, "HAL 2nd Stage", "2022-09-05", "toi_75", Q_TOI75, NIGHT),
    ("HBR Layout", "node", 4531677090, "HBR Layout", "2022-09-05", "toi_75", Q_TOI75, NIGHT + "; suburb-level point"),
    (
        "Koramangala",
        "node",
        429918282,
        "Koramangala",
        "2022-09-05",
        "toi_75",
        Q_TOI75,
        NIGHT + "; suburb-level point; also Indian Express 8137227",
    ),
    (
        "Yemalur",
        "node",
        2041858605,
        "Yemaluru",
        "2022-09-05",
        "toi_75",
        Q_TOI75,
        NIGHT + "; spelling variant Yemalur/Yemaluru",
    ),
    ("Bellandur", "node", 456016705, "Bellanduru", "2022-09-05", "toi_75", Q_TOI75, NIGHT + "; suburb-level point"),
    ("HSR Layout", "node", 456016994, "HSR Layout", "2022-09-05", "toi_75", Q_TOI75, NIGHT + "; suburb-level point"),
    (
        "Okalipuram railway underbridge",
        "node",
        456112031,
        "Okalipuram",
        "2022-09-05",
        "hindu_live",
        Q_UNDERBRIDGE,
        "point is the Okalipuram locality node, not the underbridge itself",
    ),
    (
        "Kasturinagar railway underbridge",
        "node",
        442438418,
        "Kasturi Nagar",
        "2022-09-05",
        "hindu_live",
        Q_UNDERBRIDGE,
        "point is the Kasturi Nagar locality node, not the underbridge itself",
    ),
    (
        "Channasandra road, Whitefield",
        "node",
        574874181,
        "Channasandra",
        "2022-09-06",
        "timesnow",
        '"This is due to high waterlogging at the Chanasandara road," said the Whitefield Traffic Police.',
        "Whitefield traffic police advisory 6 Sept; point is the Channasandra village node in Whitefield limits",
    ),
]


def build():
    with gzip.open(GAZ, "rt") as f:
        gaz = {(r["osm_type"], int(r["osm_id"])): r for r in csv.DictReader(f)}
    out, seen = [], set()
    for loc, typ, oid, name, date, src, quote, notes in REPORTS:
        g = gaz.get((typ, oid))
        if g is None or name.lower() not in [g["name"].lower()] + g["alt_names"].lower().split(";"):
            raise SystemExit(f"OSM {typ} {oid} '{name}' not in gazetteer (got {g and g['name']}); re-check {loc}")
        assert len(quote.split()) <= 25, f"quote too long for {loc}"
        lat, lon = float(g["lat"]), float(g["lon"])
        assert inside(lon, lat) and (loc, lat, lon) not in seen, loc
        seen.add((loc, lat, lon))
        url, title = SRC[src]
        out.append(
            {
                "locality": loc,
                "lat": lat,
                "lon": lon,
                "date": date,
                "source_url": url,
                "source_title": title,
                "quote": quote,
                "geocode_method": f"osm {g['tag']} '{g['name']}' {typ} {oid}",
                "notes": notes,
            }
        )
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, OUT_COLS)
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} rows, {len({r['source_url'] for r in out})} sources -> {OUT}")


if __name__ == "__main__":
    if "--refresh" in sys.argv or not GAZ.exists():
        gazetteer()
    build()
