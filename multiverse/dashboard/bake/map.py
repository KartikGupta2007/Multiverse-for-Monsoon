"""Bake the 3D map textures for dashboard/web from public sources (no account). Cache: multiverse/data/web/.

Terrain: AWS terrarium tiles (SRTM, GMTED2010, ETOPO1). Colour: NASA Blue Marble tinted by MODIS NDVI for May and
September of the kit's last year. Clouds: VIIRS true colour on the test years' rule-picked cyclone day. Boundary:
Survey of India outline via DataMeet (CC BY 4.0). Weather fields: the kit file only (2005-2021, D14), days by rule.
Usage, from multiverse/:  .venv/bin/python -m dashboard.bake.map
"""

import io  # noqa: F401
import json
import math
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from PIL import Image
from scipy import ndimage

from dashboard import config
from eval.windows import interesting_days, split_arrays
from monsoon import regions

BBOX = (64.0, 4.0, 102.0, 40.0)  # lon0, lat0, lon1, lat1 of the 3D map; keep equal to dashboard/web/src/lib/geo.ts
CACHE = config.ROOT / "data" / "web"
OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "geo"
GIBS = (
    "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0"
    "&CRS=EPSG:4326&STYLES=&FORMAT={fmt}&LAYERS={layer}{time}&BBOX={b}&WIDTH={w}&HEIGHT={h}"
)
DATAMEET = "https://raw.githubusercontent.com/datameet/maps/master/"


def fetch(url: str, name: str) -> Path:
    p = CACHE / name
    if not p.exists() or p.stat().st_size < 100:
        p.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(url, timeout=180)
        r.raise_for_status()
        p.write_bytes(r.content)
    return p


def gibs(layer, name, w, h, time="", fmt="image/jpeg", bbox=BBOX):
    b = f"{bbox[1]},{bbox[0]},{bbox[3]},{bbox[2]}"
    url = GIBS.format(fmt=fmt, layer=layer, time=f"&TIME={time}" if time else "", b=b, w=w, h=h)
    return np.asarray(Image.open(fetch(url, name)).convert("RGBA" if "png" in fmt else "RGB")).astype("float32") / 255


def terrain(z, w, h, bbox=BBOX):
    """Terrarium tiles -> elevation (m) on a w×h lon/lat grid, row 0 = north."""
    n = 2**z

    def xy(lon, lat):
        s = math.radians(lat)
        return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(s)) / math.pi) / 2 * n

    x0, y1 = xy(bbox[0], bbox[1])
    x1, y0 = xy(bbox[2], bbox[3])
    tx, ty = range(int(x0), int(x1) + 1), range(int(y0), int(y1) + 1)
    mosaic = np.zeros((len(ty) * 256, len(tx) * 256), "float32")

    def one(ij):
        i, j = ij
        p = fetch(
            f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx[i]}/{ty[j]}.png",
            f"terrarium/{z}_{tx[i]}_{ty[j]}.png",
        )
        a = np.asarray(Image.open(p).convert("RGB")).astype("float32")
        mosaic[j * 256 : j * 256 + 256, i * 256 : i * 256 + 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

    with ThreadPoolExecutor(12) as ex:
        list(ex.map(one, [(i, j) for i in range(len(tx)) for j in range(len(ty))]))
    lon = bbox[0] + (np.arange(w) + 0.5) / w * (bbox[2] - bbox[0])
    lat = bbox[3] - (np.arange(h) + 0.5) / h * (bbox[3] - bbox[1])
    cx = ((lon + 180) / 360 * n - tx[0]) * 256 - 0.5
    cy = ((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n - ty[0]) * 256 - 0.5
    yy, xx = np.meshgrid(cy, cx, indexing="ij")
    return ndimage.map_coordinates(mosaic, [yy, xx], order=1, mode="nearest")


def save(a, name, **kw):
    if name in ("height.webp", "normal.webp", "mask.webp") and (OUT / name).exists():
        return  # kept from an earlier, higher-resolution bake
    a = np.clip(a * 255 + 0.5, 0, 255).astype("uint8")
    Image.fromarray(a).save(OUT / name, **kw)
    print(f"  {name}: {(OUT / name).stat().st_size // 1024} KB")


def greenness(rgba):
    """GIBS NDVI palette -> 0..1 greenness; transparent (water, no data) -> NaN."""
    r, g, b, a = np.moveaxis(rgba, -1, 0)
    green = np.clip(0.35 + 0.65 * (1 - r / 0.8), 0, 1)
    bare = 0.3 * np.clip((1 - (r + g + b) / 3) / 0.55, 0, 1)
    v = np.where(g > r * 1.03, green, bare)
    return np.where((a > 0.5) & (r + g + b > 0.02), v, np.nan)


def blur_nan(v, s):
    w = np.isfinite(v).astype("float32")
    return ndimage.gaussian_filter(np.nan_to_num(v), s) / np.maximum(ndimage.gaussian_filter(w, s), 1e-3)


def lerp(a, b, t):
    return a + (b - a) * t[..., None]


def ramp(t, stops):
    xs = [s[0] for s in stops]
    cs = np.array([[int(s[1][i : i + 2], 16) / 255 for i in (1, 3, 5)] for s in stops])
    return np.stack([np.interp(t, xs, cs[:, k]) for k in range(3)], -1)


W, H = 1024, 1024  # shortcut: half the old resolution to fit in laptop RAM; textures already baked are kept
STAGES = ("terrain", "colour", "boundary", "clouds", "kit")


def CYCLONE() -> str:
    return next(p for p in interesting_days("test") if p["type"] == "cyclone")["event_day"]  # rule-picked, test years


@lru_cache(1)
def elevation():
    e = terrain(7, W, H)
    return e, e > 0


def bake_terrain():
    print("terrain")
    e, land = elevation()
    small = ndimage.zoom(ndimage.gaussian_filter(e, 1.0), 0.5, order=1)
    save(np.sqrt(np.clip(small, 0, 8000) / 8000), "height.webp", quality=92, method=6)
    # normals on the fine grid (metres per pixel at 22 N), packed as RG
    mx = (BBOX[2] - BBOX[0]) / W * 111_320 * math.cos(math.radians(22))
    my = (BBOX[3] - BBOX[1]) / H * 110_574
    f = ndimage.gaussian_filter(np.maximum(e, 0), 0.7)
    gy, gx = np.gradient(f, my, mx)
    k = 14.0  # vertical exaggeration baked into the shading
    nx, nz, ny = -gx * k, -gy * k, np.ones_like(gx)
    ln = np.sqrt(nx**2 + ny**2 + nz**2)
    save(np.stack([nx / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5, ny / ln], -1), "normal.webp", quality=84, method=6)


def bake_colour():
    print("colour")
    if (OUT / "color_sep_s.webp").exists():
        print("  kept the baked colour textures")
    else:
        e, land = elevation()
        bm = gibs("BlueMarble_NextGeneration", "bm.jpg", W, H)
        lum = bm @ np.array([0.3, 0.59, 0.11])
        detail = lum / np.maximum(ndimage.gaussian_filter(lum, 24), 0.05)
        snow = np.clip((lum - 0.62) / 0.2, 0, 1) * np.clip((e - 2800) / 1200, 0, 1)
        sea = ramp(
            np.clip(-e, 0, 4500),
            [
                (0, "#7fd3c6"),
                (40, "#4fbdb6"),
                (200, "#2a9fa4"),
                (1200, "#15808c"),
                (3000, "#0c6675"),
                (4500, "#085566"),
            ],
        )
        year = int(split_arrays("test")[1][-1].year)  # the kit's last year, never a typed date
        for month, tag in ((f"{year}-05-01", "may"), (f"{year}-09-01", "sep")):
            nd = gibs("MODIS_Terra_L3_NDVI_Monthly", f"ndvi_{month}.png", W, H, month, "image/png")
            g = greenness(nd)
            g = np.where(np.isfinite(g), g, blur_nan(g, 10))
            g = ndimage.gaussian_filter(g, 0.8)
            col = ramp(
                g,
                [
                    (0.0, "#ead9b5"),
                    (0.16, "#d9b982"),
                    (0.30, "#c39a5e"),
                    (0.42, "#a9a552"),
                    (0.58, "#6f9a45"),
                    (0.78, "#3f8143"),
                    (1.0, "#1f6439"),
                ],
            )
            base = np.clip(bm * 1.55, 0, 1) ** 0.82
            col = col * 0.74 + base * 0.26
            col = np.clip(col * (0.45 + 0.55 * np.clip(detail, 0.4, 1.7))[..., None], 0, 1)
            col = lerp(col, np.full_like(col, 0.98), snow)
            col = np.where(land[..., None], col, sea)
            save(col, f"color_{tag}.webp", quality=82, method=6)
            Image.fromarray((np.clip(col, 0, 1) * 255).astype("uint8")).resize((384, 384), Image.LANCZOS).save(
                OUT / f"color_{tag}_s.webp", quality=70, method=6
            )


def bake_boundary():
    print("boundary")
    from rasterio import features
    from rasterio.transform import from_bounds

    soi = gpd.read_file(fetch(DATAMEET + "Country/india-soi.geojson", "india-soi.geojson")).to_crs("EPSG:4326")
    geom = soi.geometry.union_all()
    m = features.rasterize([(geom, 1)], out_shape=(W, H), transform=from_bounds(*BBOX, W, H), fill=0, all_touched=True)
    m = ndimage.gaussian_filter(m.astype("float32"), 1.2)
    half = [
        np.asarray(Image.fromarray((x * 255).astype("uint8")).resize((1024, 1024), Image.LANCZOS)) / 255
        for x in (m, ndimage.gaussian_filter(elevation()[1].astype("float32"), 0.8))
    ]
    save(np.stack([half[0], half[1], np.zeros_like(half[0])], -1), "mask.webp", quality=92, method=6)  # R India, G land
    # The outline has ~280k vertices; buffering it at full detail needs > 4 GB. The drawn line is simplified to
    # 0.012° below anyway, so simplify to 0.005° (~500 m) first: same picture, about 0.3 GB.
    simple = geom.simplify(0.005)
    tidy = simple.buffer(0.035).buffer(
        -0.035
    )  # drawn line only: close delta channels and creeks so the coast reads as one line
    parts = [
        p
        for p in getattr(tidy, "geoms", [tidy])
        if p.area > (0.0008 if p.centroid.x > 91 or p.centroid.x < 74 and p.centroid.y < 13 else 0.02)
    ]
    rings = [[[round(x, 3), round(y, 3)] for x, y in p.simplify(0.012).exterior.coords] for p in parts]
    for ext in ("shp", "dbf", "shx", "prj"):
        fetch(DATAMEET + f"States/Admin2.{ext}", f"states/Admin2.{ext}")
    st = gpd.read_file(CACHE / "states" / "Admin2.shp").to_crs("EPSG:4326")
    st["geometry"] = st.geometry.simplify(0.02).buffer(0)
    name_col = next(c for c in st.columns if c.lower().startswith("st_nm"))
    inner = []
    coast = simple.boundary.buffer(0.06)
    for g in st.geometry:
        for p in getattr(g, "geoms", [g]):
            d = p.exterior.difference(coast) if not p.is_empty else None
            for line in [] if d is None or d.is_empty else getattr(d, "geoms", [d]):
                if line.length > 0.15:
                    inner.append([[round(x, 2), round(y, 2)] for x, y in line.coords])
    labels = [
        {"name": n, "lon": round(g.representative_point().x, 2), "lat": round(g.representative_point().y, 2)}
        for n, g in zip(st[name_col], st.geometry, strict=False)
    ]
    (OUT / "india.json").write_text(
        json.dumps({"outline": rings, "states": inner, "labels": labels}, separators=(",", ":"))
    )
    print(f"  india.json: {(OUT / 'india.json').stat().st_size // 1024} KB, {len(st)} states/UTs")


def bake_clouds():
    print("clouds")
    cyclone = CYCLONE()
    e, _ = elevation()
    c = gibs("VIIRS_SNPP_CorrectedReflectance_TrueColor", f"clouds_{cyclone}.jpg", W, H, cyclone)
    mn, mx_ = c.min(-1), c.max(-1)
    sat = (mx_ - mn) / np.maximum(mx_, 0.05)
    a = np.clip((mn - 0.42) / 0.45, 0, 1) * np.clip(1.25 - sat * 3.2, 0, 1)
    a *= 1 - 0.8 * np.clip((e - 2800) / 1200, 0, 1)  # high mountains: snow, not cloud
    save(
        np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8")).resize((1400, 1400), Image.LANCZOS)) / 255,
        "clouds.webp",
        quality=80,
        method=6,
    )
    del c, a, mn, mx_, sat


def bake_kit():
    print("kit fields")

    def put(v, lo, hi, gamma):
        v = np.asarray(v, dtype="float32")[::-1]  # north row first
        q = np.clip((v - lo) / (hi - lo), 0, 1) ** gamma
        return np.where(np.isfinite(v), 1 + np.round(q * 254), 0).astype("uint8")  # 0 = no data

    # the wettest monsoon (Jun-Sep, Indian land) in the training years, by rule
    land = regions.mask("india_land")
    arr, times = split_arrays("train")  # one split at a time keeps memory low
    jjas = times.month.isin([6, 7, 8, 9])
    wet = pd.Series(arr[jjas, 1][:, land].mean(axis=1), index=times[jjas]).groupby(lambda t: t.year).mean()
    yr = int(wet.idxmax())
    span = (times >= pd.Timestamp(year=yr, month=5, day=1)) & (times <= pd.Timestamp(year=yr, month=10, day=15))
    tp, ts = arr[span, 1], times[span]
    run_total = np.cumsum(tp[:, land].mean(axis=1))
    frames, meta = [], []
    for s in range(0, min(len(ts), 33 * 5), 5):
        frames.append(put(tp[s : s + 5].mean(axis=0), 0, 120, 0.5))
        meta.append({"date": str(ts[s].date()), "total": round(float(run_total[min(s + 4, len(ts) - 1)]), 0)})
    h, w = arr.shape[2], arr.shape[3]
    cols, rows = 6, 6
    atlas = np.zeros((rows * h, cols * w), "uint8")
    for i, f_ in enumerate(frames):
        y, x = divmod(i, cols)
        atlas[y * h : y * h + h, x * w : x * w + w] = f_
    Image.fromarray(atlas).save(OUT / "monsoon.png", optimize=True)

    fields = []
    days = {p["type"]: p["event_day"] for p in interesting_days("val")}
    arr, times = split_arrays("val")
    for key, typ, ch, lo, hi, gamma, off in (
        ("rain", "heavy_rain", 1, 0, 120, 0.5, 0.0),
        ("tmax", "heatwave", 0, 10, 50, 1, -273.15),
        ("tmin", "winter_disturbance", 0, -5, 30, 1, -273.15),
    ):
        i = times.get_indexer([pd.Timestamp(days[typ])])[0]
        v = arr[i, ch] + off
        Image.fromarray(put(v, lo, hi, gamma)).save(OUT / f"field_{key}.png", optimize=True)
        fields.append(
            {
                "key": key,
                "date": days[typ],
                "lo": lo,
                "hi": hi,
                "gamma": gamma,
                "max": round(float(v.max()), 1),
                "min": round(float(v.min()), 1),
            }
        )
    (OUT / "fields.json").write_text(
        json.dumps(
            {
                "w": w,
                "h": h,
                "cols": cols,
                "rows": rows,
                "clouds": CYCLONE(),
                "scale": {"lo": 0, "hi": 120, "gamma": 0.5},
                "monsoon": meta,
                "fields": fields,
            }
        )
    )
    for p in ("monsoon.png", "field_rain.png", "field_tmax.png", "field_tmin.png"):
        print(f"  {p}: {(OUT / p).stat().st_size // 1024} KB")
    (CACHE / "SOURCE.txt").write_text(__doc__)


def main(stages):
    """Each stage is small; run them as separate processes on a laptop: python -m dashboard.bake.map kit"""
    OUT.mkdir(parents=True, exist_ok=True)
    for st in stages:
        globals()[f"bake_{st}"]()


if __name__ == "__main__":
    import sys

    asked = sys.argv[1:] or list(STAGES)
    assert set(asked) <= set(STAGES), f"stages: {STAGES}"
    main(asked)
