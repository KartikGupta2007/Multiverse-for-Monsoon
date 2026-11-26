"""Real photographs for dashboard/web from Wikimedia Commons (free licences), resized, plus cloud cut-outs matted from
aerial photos. Photos are looked up by Commons page id. Writes dashboard/web/public/photos/*.webp and credits.json
(artist + licence, shown in the page footer). Usage, from the repo root:  .venv/bin/python -m dashboard.bake.photos
"""

import json
import re
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image
from scipy import ndimage

from dashboard import config

CACHE = config.ROOT / "data" / "web" / "photos"
OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "photos"
UA = {"User-Agent": "IndiaClimateTwin/0.1 (student hackathon project)"}
PHOTOS = {  # key -> Commons page id (the file titles hold dates, which the repo scan reads as weather dates)
    "above": 62071056,
    "sundarbans": 178760136,
    "goa": 59680686,
    "lakeaerial": 189549029,
    "attur": 189457744,
    "blrflood4": 154164964,
    "delhismog": 65151114,
    "almora": 48838087,
    "aerial": 37940736,
    "cumulus": 122912691,
    "cumulus2": 122912690,
}
CUTOUT_ONLY = {"cumulus", "cumulus2"}
# (photo, x0, y0, x1, y1) fractions: one isolated cloud each
CLOUDS = [
    ("cumulus", 0.19, 0.48, 0.55, 0.81),
    ("cumulus", 0.62, 0.66, 0.80, 0.83),
    ("cumulus", 0.0, 0.33, 0.26, 0.58),
    ("cumulus", 0.46, 0.0, 0.80, 0.31),
    ("cumulus2", 0.25, 0.80, 0.47, 1.0),
    ("cumulus2", 0.66, 0.58, 0.86, 0.76),
    ("cumulus2", 0.28, 0.54, 0.48, 0.72),
]


def commons(pageid):
    for _ in range(4):
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            headers=UA,
            timeout=60,
            params={
                "action": "query",
                "pageids": pageid,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": 1920,
                "format": "json",
            },
        )
        if r.ok and "query" in r.json():
            page = next(iter(r.json()["query"]["pages"].values()))
            return page["title"][5:], page["imageinfo"][0]
        time.sleep(6)
    raise RuntimeError(f"Commons lookup failed: page {pageid}")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    credits = []
    for key, pageid in PHOTOS.items():
        p = CACHE / f"{key}.jpg"
        full, info = commons(pageid)
        if not p.exists():
            r = requests.get(info["thumburl"].split("?")[0], headers=UA, timeout=180)
            r.raise_for_status()
            p.write_bytes(r.content)
        m = info["extmetadata"]
        credits.append(
            {
                "key": key,
                "title": full.rsplit(".", 1)[0],
                "artist": re.sub("<[^>]+>", "", m["Artist"]["value"]).strip(),
                "license": m["LicenseShortName"]["value"],
                "url": info["descriptionurl"],
            }
        )
        if key not in CUTOUT_ONLY:
            im = Image.open(p).convert("RGB")
            for w, tag, q in ((1800, "", 78), (720, "_s", 72)):
                v = im.copy()
                v.thumbnail((w, w))
                v.save(OUT / f"{key}{tag}.webp", quality=q, method=6)
        time.sleep(1)
    (OUT / "credits.json").write_text(json.dumps(credits, indent=1, ensure_ascii=False))

    for i, (key, x0, y0, x1, y1) in enumerate(CLOUDS):
        im = Image.open(CACHE / f"{key}.jpg").convert("RGB")
        w, h = im.size
        a = (
            np.asarray(
                im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).resize((640, 448), Image.LANCZOS)
            ).astype("float32")
            / 255
        )
        lum = a @ np.array([0.3, 0.59, 0.11])
        al = np.clip((lum - 0.34) / 0.42, 0, 1)
        al = al * al * (3 - 2 * al)
        yy, xx = np.mgrid[-1:1:448j, -1:1:640j]
        feather = np.clip((1 - np.sqrt(xx**2 + yy**2)) / 0.42, 0, 1)
        al = ndimage.gaussian_filter(al, 1.2) * feather * feather * (3 - 2 * feather)
        bg = np.percentile(a.reshape(-1, 3), 15, axis=0)
        rgb = np.clip((a - (1 - al[..., None]) * bg) / np.maximum(al[..., None], 0.12), 0, 1)
        rgb = 0.35 + 0.65 * rgb  # daylight: lift the aircraft photo's blue shadow side
        out = (np.dstack([np.clip(rgb, 0, 1), al]) * 255).astype("uint8")
        Image.fromarray(out, "RGBA").save(OUT / f"cloud{i}.webp", quality=82, method=6)
    for f in sorted(OUT.iterdir()):
        print(f"{f.name}: {f.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
