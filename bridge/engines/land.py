"""City land layers (Bengaluru pilot) and decision edits.

Every decision (build, remove lake, narrow drain, plant trees, burn, cool roofs) is an edit on
these layers; impact engines (flood, heat, vegetation, smoke) then re-run on the edited copy.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from affine import Affine
from rasterio import features
from rasterio.enums import Resampling
from rasterio.warp import reproject
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from bridge.engines import config

# ESA WorldCover codes
TREE, SHRUB, GRASS, CROP, BUILT, BARE, SNOW, WATER, WETLAND, MANGROVE, MOSS = (
    10,
    20,
    30,
    40,
    50,
    60,
    70,
    80,
    90,
    95,
    100,
)

# rough: SCS curve numbers for pervious cover, hydrologic soil group C (Bengaluru red soils ~B/C).
# Calibrate against the Sept 2022 hindcast.
CN_PERVIOUS = {
    TREE: 70,
    SHRUB: 72,
    GRASS: 74,
    CROP: 85,
    BUILT: 74,
    BARE: 88,
    SNOW: 85,
    WATER: 100,
    WETLAND: 85,
    MANGROVE: 80,
    MOSS: 74,
}
CN_IMPERV = 98
BURN_CN_ADD = 18  # rough: burned soil sheds more water (forest 70 -> ~88)

# rough: class defaults used only where no measured layer exists (layers.meta says which)
CLASS_DEFAULTS = {  # imperv, ndvi, albedo
    TREE: (0.0, 0.75, 0.13),
    SHRUB: (0.0, 0.5, 0.17),
    GRASS: (0.0, 0.45, 0.20),
    CROP: (0.0, 0.55, 0.20),
    BUILT: (0.85, 0.12, 0.15),
    BARE: (0.0, 0.10, 0.25),
    SNOW: (0.0, 0.0, 0.6),
    WATER: (0.0, -0.1, 0.06),
    WETLAND: (0.0, 0.5, 0.12),
    MANGROVE: (0.0, 0.7, 0.12),
    MOSS: (0.0, 0.3, 0.2),
}
BUILD_KIND = {  # imperv, ndvi, albedo
    "residential": (0.90, 0.10, 0.15),
    "factory": (0.95, 0.05, 0.12),
    "road": (1.00, 0.00, 0.08),
}
# rough: drain section when OSM has no width tag: width m, depth m, velocity m/s
DRAIN_DEFAULT = {
    "river": (15, 3.0, 1.5),
    "canal": (8, 2.5, 1.5),
    "drain": (6, 2.0, 1.5),
    "stream": (4, 1.5, 1.2),
    "ditch": (2, 1.0, 1.0),
    # BBMP storm-water drain classes (rough: typical rajakaluve sections, no widths in the KSRSAC map)
    "primary": (10, 3.0, 1.5),
    "secondary": (5, 2.0, 1.5),
    "tertiary": (2.5, 1.2, 1.2),
}
SWD_KML = "opencity_storm_drains_blr_2022.kml"
WARDS_KML = "opencity_wards_blr_2022.kml"  # BBMP ward map, 243 wards (OpenCity, public domain); ships in git (D26)
LAKE_STORAGE_DEPTH_M = 1.5  # rough: free storage above normal water level
ENCROACH_DRAIN_FRAC = 0.5  # rough: a building across a drain blocks half its width

ASSET_RULES = [  # (column, values, asset type)
    ("tunnel", {"yes", "building_passage", "culvert"}, "underpass"),
    ("amenity", {"hospital", "clinic"}, "hospital"),
    ("amenity", {"school", "college", "university"}, "school"),
    ("power", {"substation"}, "substation"),
    ("landuse", {"industrial"}, "industrial"),
]


@dataclass
class Layers:
    dem: np.ndarray
    lulc: np.ndarray
    imperv: np.ndarray
    ndvi: np.ndarray
    albedo: np.ndarray
    burned: np.ndarray
    lake_id: np.ndarray
    transform: Affine
    cell_area_m2: float
    lakes: gpd.GeoDataFrame
    drains: gpd.GeoDataFrame
    assets: gpd.GeoDataFrame
    sources: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    drain_cuts: list = field(default_factory=list)  # {"id", "geom", "factor"}: capacity cut only under a footprint
    buildings: np.ndarray | None = None  # OSM buildings per cell (count), None if not built
    population: np.ndarray | None = None  # WorldPop 2020 people per cell, None if not built

    @property
    def shape(self):
        return self.dem.shape

    def cn(self) -> np.ndarray:
        lut = np.full(256, 80.0)
        for k, v in CN_PERVIOUS.items():
            lut[k] = v
        cn_p = lut[self.lulc]
        cn_p = np.where(self.burned, np.minimum(cn_p + BURN_CN_ADD, 95), cn_p)
        cn = self.imperv * CN_IMPERV + (1 - self.imperv) * cn_p
        return np.where(self.lake_id > 0, 100.0, cn)

    def lake_storage_depth(self) -> np.ndarray:
        """Free storage depth (m) per cell; 0 outside lakes."""
        lut = np.zeros(int(self.lake_id.max()) + 1)
        for lid, d in zip(self.lakes["id"], self.lakes["storage_depth_m"], strict=False):
            if lid < len(lut):
                lut[int(lid)] = d
        return lut[self.lake_id]


def drain_capacity(drains: gpd.GeoDataFrame) -> pd.Series:
    """Bankfull capacity m³/s = width × depth × velocity, indexed by drain id."""
    return pd.Series((drains["width_m"] * drains["depth_m"] * drains["velocity_ms"]).values, index=drains["id"].values)


def cell_area_m2(transform: Affine, lat_center: float) -> float:
    # shortcut: one area for the whole city (lat varies < 0.6° over Bengaluru); use per-row areas for big regions
    return abs(transform.a) * 111_320 * np.cos(np.radians(lat_center)) * abs(transform.e) * 110_574


# ---------------------------------------------------------------- build from raw data


def _read_dem(city):
    for sub, name in [("cartodem", f"dem_cartodem_{city}.tif"), ("glo30", f"dem_glo30_{city}.tif")]:
        p = config.RAW / "dem" / sub / name
        if p.exists():
            with rasterio.open(p) as src:
                return src.read(1).astype("float32"), src.transform, src.crs, sub
    config.need(
        config.RAW / "dem" / "glo30" / f"dem_glo30_{city}.tif", "Run scripts/download_dem.py (DATA_SOURCES.md §3)."
    )


def _to_grid(path, dst_shape, dst_transform, dst_crs, resampling, src_band=None):
    with rasterio.open(path) as src:
        data = src.read(1) if src_band is None else src_band(src.read(1))
        out = np.zeros(dst_shape, dtype="float32")
        reproject(
            data.astype("float32"),
            out,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            resampling=resampling,
        )
    return out


def _drain_kind(row) -> str:
    kind = str(row.get("waterway") or "drain")
    return kind if kind in DRAIN_DEFAULT else "drain"


def _parse_width(v):
    try:
        return float(str(v).replace("m", "").strip())
    except (TypeError, ValueError):
        return np.nan


def _assets_from_osm(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    rows = []
    for _, r in gdf.iterrows():
        for col, values, typ in ASSET_RULES:
            if col in gdf.columns and str(r.get(col)) in values:
                rows.append(
                    {
                        "name": r.get("name") if isinstance(r.get("name"), str) else typ.title(),
                        "type": typ,
                        "geometry": r.geometry,
                    }
                )
                break
    return gpd.GeoDataFrame(rows, columns=["name", "type", "geometry"], geometry="geometry", crs="EPSG:4326")


def build_city(city: str = "blr"):
    """Raw DEM + LULC + OSM (+ OpenCity lakes if present) -> PROCESSED/<city>_layers/."""
    dem, transform, crs, dem_src = _read_dem(city)
    shp = dem.shape
    lulc_path = config.need(
        config.RAW / "lulc" / "worldcover" / f"lulc_worldcover_{city}_2021.tif",
        "Run scripts/download_worldcover.py (DATA_SOURCES.md §3).",
    )
    lulc = _to_grid(lulc_path, shp, transform, crs, Resampling.mode).astype("uint8")
    imperv = _to_grid(
        lulc_path, shp, transform, crs, Resampling.average, src_band=lambda a: (a == BUILT).astype("float32")
    )
    imperv = np.clip(imperv * 0.95, 0, 1)  # rough: built 10 m pixel ≈ 95% sealed

    defaults = np.zeros((256, 3), dtype="float32")
    for k, v in CLASS_DEFAULTS.items():
        defaults[k] = v
    ndvi, albedo = defaults[lulc, 1].copy(), defaults[lulc, 2].copy()
    meta = {
        "dem_source": dem_src,
        "lulc_source": "worldcover_2021",
        "ndvi_source": "class_default",
        "albedo_source": "class_default",
    }
    # D14: the earlier twin's MODIS NDVI file is a 2023-24 median (inside the hidden test window), so it is never
    # read here; NDVI comes from the land-cover class defaults instead.

    osm = config.need(config.RAW / "osm" / f"osm_{city}.gpkg", "Run scripts/download_osm.py (DATA_SOURCES.md §3).")
    lakes = gpd.read_file(osm, layer="lakes").to_crs("EPSG:4326")
    lakes = lakes[lakes.geometry.type.isin(["Polygon", "MultiPolygon"])].reset_index(drop=True)
    lakes = gpd.GeoDataFrame(
        {
            "id": np.arange(1, len(lakes) + 1),
            "name": lakes.get("name", pd.Series([None] * len(lakes))).fillna("Unnamed lake").values,
            "storage_depth_m": LAKE_STORAGE_DEPTH_M,
        },
        geometry=lakes.geometry.values,
        crs="EPSG:4326",
    )
    lake_id = (
        features.rasterize(
            ((g, i) for g, i in zip(lakes.geometry, lakes["id"], strict=False)),
            out_shape=shp,
            transform=transform,
            fill=0,
            dtype="int32",
        )
        if len(lakes)
        else np.zeros(shp, "int32")
    )

    ww = gpd.read_file(osm, layer="waterways").to_crs("EPSG:4326")
    ww = ww[ww.geometry.type.isin(["LineString", "MultiLineString"])].reset_index(drop=True)
    kinds = [_drain_kind(r) for _, r in ww.iterrows()]
    widths = [_parse_width(r.get("width")) for _, r in ww.iterrows()]
    drains = gpd.GeoDataFrame(
        {
            "id": np.arange(1, len(ww) + 1),
            "name": ww.get("name", pd.Series([None] * len(ww))).fillna("").values,
            "kind": kinds,
            "width_m": [w if np.isfinite(w) else DRAIN_DEFAULT[k][0] for w, k in zip(widths, kinds, strict=False)],
            "depth_m": [DRAIN_DEFAULT[k][1] for k in kinds],
            "velocity_ms": [DRAIN_DEFAULT[k][2] for k in kinds],
            "width_source": ["osm" if np.isfinite(w) else "default" for w in widths],
        },
        geometry=ww.geometry.values,
        crs="EPSG:4326",
    )
    swd_path = config.RAW / "opencity" / SWD_KML
    if swd_path.exists():  # BBMP storm-water drains (rajakaluve): the real city drain network
        swd = gpd.read_file(swd_path).to_crs("EPSG:4326")
        swd = swd[swd.geometry.type.isin(["LineString", "MultiLineString"])]
        k = swd["Type"].astype(str).str.strip().str.lower()
        k = k.where(k.isin(["primary", "secondary", "tertiary"]), "tertiary")
        drains = pd.concat(
            [
                drains,
                gpd.GeoDataFrame(
                    {
                        "id": np.arange(len(drains) + 1, len(drains) + len(swd) + 1),
                        "name": ("BBMP " + k.str.title() + " SWD").values,
                        "kind": k.values,
                        "width_m": [DRAIN_DEFAULT[x][0] for x in k],
                        "depth_m": [DRAIN_DEFAULT[x][1] for x in k],
                        "velocity_ms": [DRAIN_DEFAULT[x][2] for x in k],
                        "width_source": "bbmp_class_default",
                    },
                    geometry=shapely.force_2d(swd.geometry.values),
                    crs="EPSG:4326",
                ),
            ],
            ignore_index=True,
        )
        meta["drains_source"] = "osm_waterways + bbmp_swd_2022"

    assets = _assets_from_osm(gpd.read_file(osm, layer="assets").to_crs("EPSG:4326"))

    lat_c = transform.f + transform.e * shp[0] / 2
    area = cell_area_m2(transform, lat_c)
    extra = {}
    bfile = config.RAW / "osm" / f"osm_{city}_buildings.csv.gz"  # scripts/extract_buildings.py
    if bfile.exists():
        b = pd.read_csv(bfile, usecols=["lon", "lat"])
        cols, rows = ~transform * (b["lon"].to_numpy(), b["lat"].to_numpy())
        r, c = np.floor(rows).astype(int), np.floor(cols).astype(int)
        ok = (r >= 0) & (r < shp[0]) & (c >= 0) & (c < shp[1])
        extra["buildings"] = (
            np.bincount(r[ok] * shp[1] + c[ok], minlength=shp[0] * shp[1]).reshape(shp).astype("uint16")
        )
        meta["buildings_source"] = f"osm building centroids ({int(ok.sum())})"
    pfile = config.RAW / "worldpop" / f"worldpop_ppp_2020_constrained_{city}.tif"
    if pfile.exists():  # people per 100 m pixel -> density -> people per 30 m cell (nearest keeps totals close)
        with rasterio.open(pfile) as src:
            pop = src.read(1).astype("float32")
            pop = np.where(pop > 0, pop, 0.0)
            src_area = cell_area_m2(src.transform, lat_c)
            dens = np.zeros(shp, "float32")
            reproject(
                pop / src_area,
                dens,
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=transform,
                dst_crs=crs,
                resampling=Resampling.nearest,
            )
        extra["population"] = (dens * area).astype("float32")
        meta["population_source"] = f"WorldPop 2020 constrained 100 m ({float(pop.sum()):.0f} people in box)"
    out = config.PROCESSED / f"{city}_layers"
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out / "arrays.npz",
        dem=dem,
        lulc=lulc,
        imperv=imperv.astype("float32"),
        ndvi=ndvi,
        albedo=albedo,
        lake_id=lake_id,
        **extra,
    )
    (out / "meta.json").write_text(json.dumps({"transform": list(transform)[:6], "cell_area_m2": area, **meta}))
    for name, gdf in [("lakes", lakes), ("drains", drains), ("assets", assets)]:
        gdf.to_file(out / "vectors.gpkg", layer=name, driver="GPKG")
    return out


def load_city(city: str = "blr") -> Layers:
    d = config.need(
        config.PROCESSED / f"{city}_layers",
        f"Run: .venv/bin/python -c \"from bridge.engines.land import build_city; build_city('{city}')\"",
    )
    a = np.load(d / "arrays.npz")
    meta = json.loads((d / "meta.json").read_text())
    gp = d / "vectors.gpkg"
    return Layers(
        dem=a["dem"],
        lulc=a["lulc"],
        imperv=a["imperv"],
        ndvi=a["ndvi"],
        albedo=a["albedo"],
        burned=np.zeros(a["dem"].shape, bool),
        lake_id=a["lake_id"],
        transform=Affine(*meta.pop("transform")),
        cell_area_m2=meta.pop("cell_area_m2"),
        lakes=gpd.read_file(gp, layer="lakes"),
        drains=gpd.read_file(gp, layer="drains"),
        assets=gpd.read_file(gp, layer="assets"),
        meta=meta,
        buildings=a["buildings"] if "buildings" in a.files else None,
        population=a["population"] if "population" in a.files else None,
    )


# ---------------------------------------------------------------- place names -> geometry

REGION_ALIASES = {  # shortcut: region bbox when no official boundary file matches the name
    "blr": ("bengaluru", "bangalore", "blr"),
    "punjab_delhi": ("punjab", "haryana", "delhi", "ncr"),
    "uttarakhand": ("uttarakhand", "nainital", "dehradun", "haldwani"),
    "india": ("india", "bharat"),
}
_BOUNDARIES = None


def _boundaries():
    """All polygons from data/raw/boundaries (any gpkg/geojson/shp), with their string columns. Cached."""
    global _BOUNDARIES
    if _BOUNDARIES is None:
        frames = []
        for p in sorted((config.RAW / "boundaries").glob("*")):
            if p.suffix.lower() in {".gpkg", ".geojson", ".json", ".shp"}:
                try:
                    frames.append(gpd.read_file(p).to_crs("EPSG:4326"))
                except Exception:  # unreadable file: skip, other sources still resolve
                    continue
        wards = config.RAW / "opencity" / WARDS_KML
        if wards.exists():
            w = gpd.read_file(wards).to_crs("EPSG:4326")
            frames.append(
                gpd.GeoDataFrame(
                    {"name": w["name_en" if "name_en" in w else "WardName"].astype(str).str.strip()},  # 2023 / 2022 map
                    geometry=w.geometry.values,
                    crs="EPSG:4326",
                )
            )
        _BOUNDARIES = pd.concat(frames, ignore_index=True) if frames else gpd.GeoDataFrame(geometry=[])
    return _BOUNDARIES


def resolve_place(name: str, layers: Layers | None = None, kind: str | None = None):
    """Place name -> (shapely geometry, source text) or (None, None).

    Order: exact ward/boundary name -> city lakes / assets / drains (substring) -> region bbox aliases.
    Area edits (build, plant trees, burn) want the ward polygon, not a hospital that shares its name.
    kind="lake": look in the city lakes first (exact "<name> lake", else the largest lake whose name contains it).
    """
    q = str(name).strip().lower()
    if not q:
        return None, None
    if kind == "lake" and layers is not None and len(layers.lakes):
        names = layers.lakes["name"].astype(str).str.lower()
        hit = layers.lakes[names.isin([q, f"{q} lake", f"{q} kere"])]
        if hit.empty:
            hit = layers.lakes[names.str.contains(q, regex=False)]
            hit = hit.loc[[hit.to_crs(32643).area.idxmax()]] if len(hit) else hit
        if len(hit):
            return hit.geometry.union_all(), f"lake '{hit['name'].iloc[0]}'"
    b = _boundaries()
    if len(b):
        cols = [c for c in b.columns if c != "geometry" and not pd.api.types.is_numeric_dtype(b[c])]
        for c in cols:
            hit = b[b[c].astype(str).str.strip().str.lower() == q]
            if len(hit):
                return hit.geometry.union_all(), f"boundary '{hit[c].iloc[0]}'"
    if layers is not None:
        for gdf, what, buf in [
            (layers.lakes, "lake", 0),
            (layers.assets, "asset", 0.001),
            (layers.drains, "drain", 0.0002),
        ]:
            if len(gdf) and "name" in gdf:
                hit = gdf[gdf["name"].astype(str).str.lower().str.contains(q, regex=False)]
                if len(hit):
                    geom = hit.geometry.buffer(buf).union_all() if buf else hit.geometry.union_all()
                    return geom, f"{what} '{hit['name'].iloc[0]}'"
    for key, names in REGION_ALIASES.items():
        if any(n in q for n in names):
            from shapely.geometry import box

            return box(*config.BBOX[key]), f"region bbox '{key}' (rough; an official boundary file would be better)"
    return None, None


# ---------------------------------------------------------------- edits


def _geom(g) -> BaseGeometry:
    return g if isinstance(g, BaseGeometry) else shape(g)


def _mask(layers: Layers, geom) -> np.ndarray:
    if geom is None:
        return np.ones(layers.shape, bool)
    return features.geometry_mask(
        [_geom(geom)], out_shape=layers.shape, transform=layers.transform, invert=True, all_touched=True
    )


def _ha(layers, m):
    return m.sum() * layers.cell_area_m2 / 1e4


def _find(gdf, edit, what):
    if "id" in edit and edit["id"] is not None:
        sel = gdf[gdf["id"] == edit["id"]]
    elif edit.get("name"):
        sel = gdf[gdf["name"].astype(str).str.contains(str(edit["name"]), case=False, regex=False)]
    elif edit.get("geom") is not None:
        sel = gdf[gdf.intersects(_geom(edit["geom"]))]
    else:
        raise ValueError(f"{what}: needs an id, a name or a geometry")
    if sel.empty:
        raise ValueError(f"{what} not found: {edit.get('id') or edit.get('name') or 'polygon'}")
    return sel.index


def _set_cover(L: Layers, m, lulc, imperv, ndvi, albedo):
    L.lulc[m], L.imperv[m], L.ndvi[m], L.albedo[m], L.burned[m] = lulc, imperv, ndvi, albedo, False


def _scale_drains(L: Layers, idx, factor) -> list[str]:
    notes = []
    cap0 = drain_capacity(L.drains.loc[idx])
    w0 = L.drains.loc[idx, "width_m"].copy()
    L.drains.loc[idx, "width_m"] = w0 * factor
    for i, (did, c0) in zip(idx, cap0.items(), strict=False):
        name = L.drains.loc[i, "name"] or f"Drain #{did}"
        notes.append(f"{name}: width {w0[i]:.1f} → {w0[i] * factor:.1f} m, capacity {c0:.0f} → {c0 * factor:.0f} m³/s")
    return notes


def _build(L: Layers, e) -> list[str]:
    kind = e.get("kind", "residential")
    m = _mask(L, e["geom"])
    notes = [f"{kind.title()} construction: {_ha(L, m):.1f} ha"]
    for lid in np.unique(L.lake_id[m]):
        if lid == 0:
            continue
        covered = m & (L.lake_id == lid)
        row = L.lakes[L.lakes["id"] == lid].iloc[0]
        lost = covered.sum() * L.cell_area_m2 * row["storage_depth_m"]
        L.lake_id[covered] = 0
        notes.append(
            f"Built over lake '{row['name']}': {_ha(L, covered):.1f} ha filled, storage −{lost:,.0f} m³ "
            f"(this water now spreads to the surroundings)"
        )
    hit = L.drains[L.drains.intersects(_geom(e["geom"]))]
    for did, name in zip(hit["id"], hit["name"], strict=False):  # only the stretch under the footprint loses capacity
        L.drain_cuts.append({"id": int(did), "geom": _geom(e["geom"]), "factor": 1 - ENCROACH_DRAIN_FRAC})
        notes.append(
            f"Construction over a drain: {name or f'Drain #{did}'} — capacity under the footprint "
            f"{100 * (1 - ENCROACH_DRAIN_FRAC):.0f}%"
        )
    veg = m & (L.ndvi > 0.4)
    if veg.any():
        notes.append(
            f"Greenery removed: {_ha(L, veg):.1f} ha, NDVI {L.ndvi[veg].mean():.2f} → {BUILD_KIND[kind][1]:.2f}"
        )
    if len(notes) == 1:
        notes.append("Open land: only its own runoff and heat increase")
    _set_cover(L, m, BUILT, *BUILD_KIND[kind])
    if kind == "factory":
        c = _geom(e["geom"]).centroid
        L.sources.append(
            {"lon": c.x, "lat": c.y, "pm25_kg_h": float(e.get("pm25_kg_h", 5.0)), "start_h": 0, "label": "factory"}
        )  # no duration_h: smoke.run emits it for the whole run
        notes.append(f"Factory emission source: {e.get('pm25_kg_h', 5.0)} kg PM2.5/hour (smoke engine)")
    return notes


def _remove_lake(L: Layers, e) -> list[str]:
    notes = []
    for i in _find(L.lakes, e, "Lake"):
        row = L.lakes.loc[i]
        m = L.lake_id == row["id"]
        lost = m.sum() * L.cell_area_m2 * row["storage_depth_m"]
        L.lake_id[m] = 0
        _set_cover(L, m, BUILT, *BUILD_KIND["residential"])
        notes.append(
            f"Lake '{row['name']}' removed ({_ha(L, m):.1f} ha): storage −{lost:,.0f} m³, "
            f"the ground is now concrete (CN ~98)"
        )
    return notes


def _plant_trees(L: Layers, e) -> list[str]:
    m = _mask(L, e.get("geom"))
    add = float(e.get("ndvi_add", 0.3))
    dry = (L.lulc != WATER) & (L.lake_id == 0)
    open_land = m & dry & (L.lulc != BUILT)
    L.lulc[open_land] = TREE
    L.ndvi[m & dry] = np.clip(L.ndvi[m & dry] + add, -1, 0.9)  # street trees on built cells, nothing on water
    return [
        f"Trees planted: {_ha(L, m):.1f} ha, NDVI +{add:.2f} (open land {_ha(L, open_land):.1f} ha → woodland, CN ~70)"
    ]


def _burn(L: Layers, e) -> list[str]:
    m = _mask(L, e["geom"])
    L.burned[m] = True
    L.ndvi[m] = np.minimum(L.ndvi[m], 0.1)
    return [f"Fire: {_ha(L, m):.1f} ha burned — NDVI ~0.1, CN +{BURN_CN_ADD} (more runoff in the monsoon)"]


def apply_edits(layers: Layers, edits: list[dict]) -> tuple[Layers, list[str]]:
    """Return an edited deep copy + English notes. Never mutates the input."""
    L = copy.deepcopy(layers)
    notes: list[str] = []
    for e in edits:
        t = e["type"]
        if t == "add_impervious":
            m = _mask(L, e.get("geom"))
            L.imperv[m] = L.imperv[m] + e["pct"] / 100 * (1 - L.imperv[m])
            notes.append(f"More concrete: {e['pct']}% of remaining open ground ({_ha(L, m):.0f} ha area)")
        elif t == "build":
            notes += _build(L, e)
        elif t == "remove_lake":
            notes += _remove_lake(L, e)
        elif t in ("narrow_drain", "widen_drain"):
            sign = -1 if t == "narrow_drain" else 1
            notes += _scale_drains(L, _find(L.drains, e, "Drain"), 1 + sign * e["pct"] / 100)
        elif t == "plant_trees":
            notes += _plant_trees(L, e)
        elif t == "burn":
            notes += _burn(L, e)
        elif t == "cool_roof":
            m = _mask(L, e.get("geom")) & (L.lulc == BUILT)
            L.albedo[m] = np.clip(L.albedo[m] + e["albedo_add"], 0, 0.9)
            notes.append(f"Cool roofs: {_ha(L, m):.0f} ha, albedo +{e['albedo_add']:.2f}")
        else:
            raise ValueError(f"Unknown land edit type: {t}")
    return L, notes
