"""Draw every brand asset from the twin's own output (assets/brand/field.npz) and the dashboard's font (Anek).

The mark is a monsoon drop. Its left half is solid: the weather that happened (Timeline Prime). Its right half is
drawn only in contour lines: the weather that could have been (the Multiverse). Those lines are real contours of
the twin's rain response to a 3 °C warmer Bay of Bengal (see field.py). The hero animation is the same run over
India, day 1 to day 10. Text is converted to outlines, so the SVGs need no font file anywhere.

Usage (from the repo root):
  uv run --no-project --with numpy --with scipy --with scikit-image --with fonttools --with brotli \
      --with uharfbuzz python tools/brand/draw.py [--name yugma --native युग्म] [--out assets/brand]
Writes mark, favicon, logo (light and dark), hero and social card; social.png too if rsvg-convert is installed.
"""

import argparse
import io
import json
import shutil
import subprocess
from glob import glob
from pathlib import Path

import numpy as np
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from scipy.ndimage import gaussian_filter, zoom
from skimage.measure import approximate_polygon, find_contours

FONTS = "dashboard/web/dist/assets/"
LATIN = glob(FONTS + "anek-latin-latin-wdth-normal-*.woff2")[0]
DEVA = glob(FONTS + "anek-devanagari-devanagari-wght-normal-*.woff2")[0]
OUTLINE = json.loads(Path("dashboard/web/public/geo/india.json").read_text())["outline"]  # lon/lat polylines
LAT0, LAT1, LON0, LON1 = 6.5, 37.5, 65.5, 100.5  # grid cell centres (monsoon/grid.py)
BAY = (8.0, 20.0, 82.0, 94.0)  # the warm_bay shock box, lat/lon of cell centres (monsoon/regions.py)

# The dashboard's palette, cut to two working colours plus neutrals
INK, TEAL, MIST, PAPER = "#07303a", "#0f7f8a", "#8fb0b6", "#e7f2f2"
SAFFRON, SAFFRON_DEEP, RIVER = "#f3a712", "#e0820b", "#5fb3bd"

# A monsoon drop on a 256 grid (the classic drop proportions, apex up)
DROP = "M128 18C70 67 41 110 41 147C41 200 82 238 128 238C174 238 215 200 215 147C215 110 186 67 128 18Z"
DROP_RIGHT = "M128 18C186 67 215 110 215 147C215 200 174 238 128 238"

field = np.load("assets/brand/field.npz")
TP = field["tp"][:, ::-1]  # rain change, mm/day, days 1-10; the grid runs south to north, so flip to north-up


# ---------- text to outlines ----------
_faces = {}


def text_path(text, font, size, axes, tracking=0.0):
    """SVG path data for `text` shaped by HarfBuzz, baseline at (0, 0). Returns (d, advance width)."""
    if font not in _faces:
        buf = io.BytesIO()
        tt = TTFont(font)
        tt.flavor = None
        tt.save(buf)
        _faces[font] = hb.Face(buf.getvalue())
    face = _faces[font]
    hbf = hb.Font(face)
    hbf.set_variations(axes)
    b = hb.Buffer()
    b.add_str(text)
    b.guess_segment_properties()
    hb.shape(hbf, b)
    s = size / face.upem
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    x = 0.0
    for info, pos in zip(b.glyph_infos, b.glyph_positions):
        t = TransformPen(pen, (s, 0, 0, -s, (x + pos.x_offset) * s, -pos.y_offset * s))
        hbf.draw_glyph_with_pen(info.codepoint, t)
        x += pos.x_advance + tracking * face.upem
    return pen.getCommands(), x * s - tracking * size


def latin(text, size, wght=500, wdth=100, tracking=0.0):
    return text_path(text, LATIN, size, {"wght": wght, "wdth": wdth}, tracking)


def native(text, size, wght=600):
    return text_path(text, DEVA, size, {"wght": wght})


# ---------- fields to contours ----------
def smooth(f, k=10, sigma=4):
    return gaussian_filter(zoom(f, k, order=3), sigma)


def curve(pts):
    """Closed Catmull-Rom spline through pts (n x 2, x/y) as cubic Bezier path data."""
    n, d = len(pts), []
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1, c2 = p1 + (p2 - p0) / 6, p2 - (p3 - p1) / 6
        d.append(f"C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}")
    return f"M{pts[0][0]:.1f} {pts[0][1]:.1f}" + "".join(d) + "Z"


def contours(f, level, box, tol=0.4):
    """Closed contours of 2-D array f (row 0 at the top) at one level, as smooth SVG path data in box (x, y, w, h)."""
    x0, y0, w, h = box
    sy, sx = h / (f.shape[0] - 1), w / (f.shape[1] - 1)
    ds = []
    for c in find_contours(np.pad(f, 1, constant_values=min(f.min(), level - 1)), level):
        c = approximate_polygon(c - 1, tolerance=tol)[:-1]  # the last point repeats the first
        if len(c) >= 3:
            ds.append(curve(np.column_stack([x0 + c[:, 1] * sx, y0 + c[:, 0] * sy])))
    return "".join(ds)


# ---------- the mark ----------
def mark_rings():
    """Three nested contours of the day-5 rain gain around its peak, placed in the drop's right half."""
    t = TP[4]
    r, c = np.unravel_index(np.argmax(t), t.shape)
    k = 9
    crop = np.pad(t, k)[r : r + 2 * k + 1, c : c + 2 * k + 1]
    f = smooth(np.clip(crop, 0, None), 12, 26)
    f /= f.max()
    # levels that enclose areas in the ratio 1 : 4 : 9, so the rings are evenly spaced like ripples
    v = np.sort(f.ravel())[::-1]
    outer = np.searchsorted(-v, -0.3)
    levels = [v[int(outer * (i / 3) ** 2) - 1] for i in (1, 2, 3)]
    return [contours(f, lev, (56, 89, 150, 150), tol=1.2) for lev in levels]


def mark_body(solid, line, uid="m"):
    rings = "".join(f'<path d="{d}"/>' for d in mark_rings())
    return f"""<defs>
  <clipPath id="{uid}-r"><path d="M131 0H256V256H131Z"/></clipPath>
  <clipPath id="{uid}-l"><path d="M0 0H128V256H0Z"/></clipPath>
  <clipPath id="{uid}-d"><path d="{DROP}"/></clipPath>
</defs>
<path d="{DROP}" fill="{solid}" clip-path="url(#{uid}-l)"/>
<g fill="none" stroke="{line}" stroke-linejoin="round" clip-path="url(#{uid}-d)">
  <path d="{DROP_RIGHT}" stroke-width="22" clip-path="url(#{uid}-r)"/>
  <g clip-path="url(#{uid}-r)" stroke-width="11">{rings}</g>
</g>"""


def svg(w, h, body, title, extra=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}"{extra}><title>{title}</title>\n'
            f"{body}\n</svg>\n")


def favicon(title):
    """Two solid halves: line work is noise at 16-32 px. Follows the browser's light or dark tab."""
    return svg(256, 256, f"""<style>.l{{fill:{INK}}} @media (prefers-color-scheme: dark) {{ .l{{fill:{PAPER}}} }}</style>
<clipPath id="fl"><path d="M0 0H128V256H0Z"/></clipPath><clipPath id="fr"><path d="M128 0H256V256H128Z"/></clipPath>
<path class="l" d="{DROP}" clip-path="url(#fl)"/><path d="{DROP}" fill="{SAFFRON}" clip-path="url(#fr)"/>""", title)


def lockup(name, native_name, dark):
    solid, line = (PAPER, SAFFRON) if dark else (INK, SAFFRON_DEEP)
    word, ww = latin(name, 150, 660, 100, -0.02)
    nat, nw = native(native_name, 44, 600) if native_name else ("", 0)
    body = (f'<g transform="translate(6 0)">{mark_body(solid, line, "k")}</g>\n'
            f'<path transform="translate(262 176)" d="{word}" fill="{solid}"/>\n'
            + (f'<path transform="translate({262 + ww - nw:.1f} 238)" d="{nat}" fill="{line}"/>' if nat else ""))
    return svg(262 + ww + 8, 256, body, name.capitalize(), ' height="128"')


# ---------- the hero: a monsoon-style chart of how far the shock reaches, day by day ----------
THEMES = {
    # ground, ink, secondary ink, saffron line, saffron text (deeper on paper for contrast), mark solid, mark line
    "light": dict(ground=PAPER, ink=INK, ink2="#3f6770", line="#e0820b", label="#8f4c00", solid=INK, mline=SAFFRON_DEEP),
    "dark": dict(ground=INK, ink=PAPER, ink2=MIST, line=SAFFRON, label=SAFFRON, solid=PAPER, mline=SAFFRON),
}
DAYS = (0, 2, 4, 6, 9)  # the dated lines drawn: days 1, 3, 5, 7 and 10


CUM = np.maximum.accumulate(np.abs(TP), axis=0)  # largest rain change so far, per cell, by day


def reach_stats(day):
    """Cells the shock has changed by 1 mm/day or more up to this day, and the farthest of them from the box centre."""
    lat = np.linspace(LAT1, LAT0, TP.shape[1])[:, None]
    lon = np.linspace(LON0, LON1, TP.shape[2])[None, :]
    m = CUM[day] >= 1
    km = np.hypot((lat - (BAY[0] + BAY[1]) / 2) * 111, (lon - (BAY[2] + BAY[3]) / 2) * 111 * np.cos(np.radians(lat)))
    return int(m.sum()), int(round(km[m].max(), -1))


def reach(day):
    """Outline of everywhere the Multiverse's rain has differed from Prime by 1 mm/day or more, up to this day."""
    f = smooth(CUM[day], 10, 5)
    keep = []
    for c in find_contours(np.pad(f, 1), 1.0):
        c = approximate_polygon(c - 1, tolerance=0.6)[:-1]
        if len(c) >= 3 and np.ptp(c[:, 0]) * np.ptp(c[:, 1]) > 150:  # drop specks under ~1.5 cells
            keep.append(c)
    return keep, f.shape


def chart(theme="light", W=1280, H=760, animate=True):
    t = THEMES[theme]
    mh = H - 176
    mw = mh * (LON1 - LON0) / (LAT1 - LAT0)
    mx, my = 48, 84
    sx, sy = mw / (LON1 - LON0), mh / (LAT1 - LAT0)

    def px(lo):
        return mx + (lo - LON0) * sx

    def py(la):
        return my + (LAT1 - la) * sy

    def halo_text(d, x, y, fill):
        return (f'<path transform="translate({x:.1f} {y:.1f})" d="{d}" fill="none" stroke="{t["ground"]}" '
                f'stroke-width="5" stroke-linejoin="round"/><path transform="translate({x:.1f} {y:.1f})" d="{d}" fill="{fill}"/>')

    coast = "".join("M" + "L".join(f"{px(lo):.1f} {py(la):.1f}" for lo, la in ln[::2] + [ln[-1]]) for ln in OUTLINE)
    grat = "".join(f"M{px(lo):.1f} {my}V{my + mh:.1f}" for lo in range(70, 101, 5)) + \
        "".join(f"M{mx} {py(la):.1f}H{mx + mw:.1f}" for la in range(10, 36, 5))
    ticks = "".join(halo_text(latin(f"{lo}°E", 16, 560)[0], px(lo) - 17, my + mh + 20, t["ink2"]) for lo in range(70, 101, 10))
    ticks += "".join(halo_text(latin(f"{la}°N", 16, 560)[0], mx + 6, py(la) - 5, t["ink2"]) for la in range(10, 36, 10))
    bx, by = px(BAY[2] - 0.5), py(BAY[1] + 0.5)
    bw, bh = px(BAY[3] + 0.5) - bx, py(BAY[0] - 0.5) - by
    shock_lbl, _ = latin("+3 °C", 15, 640)

    lines, labels = [], []
    for i, d in enumerate(DAYS):
        parts, shape = reach(d)
        fx, fy = mw / (shape[1] - 1), mh / (shape[0] - 1)
        pts = [np.column_stack([mx + c[:, 1] * fx, my + c[:, 0] * fy]) for c in parts]
        delay = 0.4 + i * 0.75
        anim = f' class="draw" style="animation-delay:{delay:.2f}s" pathLength="1"' if animate else ""
        w = 2.6 if d == DAYS[-1] else 1.7
        lines += [f'<path{anim} d="{curve(p)}" fill="none" stroke="{t["line"]}" stroke-width="{w}"/>' for p in pts]
        big = max(pts, key=lambda p: np.ptp(p[:, 0]) * np.ptp(p[:, 1]))
        top = big[np.argmin(big[:, 1])]  # label each date at the northern tip of its main outline
        day = np.datetime64(field["dates"][d]).astype(object)
        lbl, lw = latin(f"{day.day} {day:%b}", 18, 640, 100, 0.02)
        cls = f' class="fade" style="animation-delay:{delay + 0.5:.2f}s"' if animate else ""
        labels.append(f'<g{cls}>{halo_text(lbl, top[0] - lw / 2, top[1] - 7, t["label"])}</g>')

    # legend column
    lx = mx + mw + 44
    lwid = W - 48 - lx
    word, ww = latin("twinsoon", 76, 660, 100, -0.02)
    tag1, _ = latin("India's weather, and the one", 25, 520)
    tag2, _ = latin("that could have been.", 25, 520)
    k1, _ = latin("Where the shock has changed the rain", 19, 480)
    k1b, _ = latin("by 1 mm/day or more, up to that date", 19, 480)
    k2, _ = latin("Bay of Bengal warmed by 3 °C", 19, 480)
    cap, _ = latin("Real output of the twin, not an illustration. Validation run, 1° grid, model monsoon-cnn-ens3.", 17, 480)
    cmd, _ = text_path("$ python serve.py", LATIN, 23, {"wght": 600, "wdth": 88})
    spd, _ = latin("10-day forecast in 0.1 s on a laptop CPU", 17, 480)
    title, _ = latin("How far a warmer Bay of Bengal reaches, day by day", 20, 600, 100, 0.01)
    ly = my
    # the chart's data table: date, cells changed, farthest reach
    cols = (lx + 26, lx + 150, lx + lwid - 26)
    rows = []
    for j, txt in enumerate(("Date", "Cells changed", "Farthest reach")):
        d, w = latin(txt, 16, 600, 100, 0.02)
        x = cols[j] if j == 0 else cols[j] - w if j == 2 else cols[j]
        rows.append(f'<path transform="translate({x:.1f} {ly + 352})" d="{d}" fill="{t["ink2"]}"/>')
    for i, d in enumerate(DAYS):
        day = np.datetime64(field["dates"][d]).astype(object)
        n, km = reach_stats(d)
        y = ly + 388 + i * 24
        for j, txt in enumerate((f"{day.day} {day:%b}", f"{n}", f"{km:,} km")):
            dd, w = latin(txt, 19, 560 if j else 520, 100)
            x = cols[j] if j == 0 else cols[j] - w if j == 2 else cols[j]
            rows.append(f'<path transform="translate({x:.1f} {y})" d="{dd}" fill="{t["ink"]}"/>')
    table = f'<path d="M{lx + 26} {ly + 362}H{lx + lwid - 26}" stroke="{t["ink2"]}" stroke-width="1"/>' + "".join(rows)
    if mh < 560:  # too short for the table (the social card)
        table = ""
    legend = f"""<rect x="{lx}" y="{ly}" width="{lwid}" height="{mh}" fill="none" stroke="{t['ink']}" stroke-width="1.2"/>
<g transform="translate({lx + 24} {ly + 26}) scale(.3)">{mark_body(t['solid'], t['mline'], 'c' + theme)}</g>
<path transform="translate({lx + 112} {ly + 86})" d="{word}" fill="{t['ink']}"/>
<path transform="translate({lx + 26} {ly + 146})" d="{tag1}" fill="{t['ink']}"/>
<path transform="translate({lx + 26} {ly + 178})" d="{tag2}" fill="{t['ink']}"/>
<path d="M{lx} {ly + 214}H{lx + lwid}" stroke="{t['ink']}" stroke-width="1.2"/>
<path d="M{lx + 26} {ly + 252}h40" stroke="{t['line']}" stroke-width="2.6"/>
<path transform="translate({lx + 80} {ly + 258})" d="{k1}" fill="{t['ink']}"/>
<path transform="translate({lx + 80} {ly + 283})" d="{k1b}" fill="{t['ink']}"/>
<rect x="{lx + 26}" y="{ly + 308}" width="40" height="20" fill="none" stroke="{t['ink']}" stroke-width="1.3" stroke-dasharray="5 4"/>
<path transform="translate({lx + 80} {ly + 324})" d="{k2}" fill="{t['ink']}"/>
{table}
<path d="M{lx} {ly + mh - 92}H{lx + lwid}" stroke="{t['ink']}" stroke-width="1.2"/>
<path transform="translate({lx + 26} {ly + mh - 52})" d="{cmd}" fill="{t['ink']}"/>
<path transform="translate({lx + 26} {ly + mh - 24})" d="{spd}" fill="{t['ink2']}"/>"""

    style = """<style>
  .draw { stroke-dasharray: 1; stroke-dashoffset: 1; animation: plot 1.4s cubic-bezier(.16,1,.3,1) forwards; }
  .fade { opacity: 0; animation: show .6s ease-out forwards; }
  @keyframes plot { to { stroke-dashoffset: 0; } }
  @keyframes show { to { opacity: 1; } }
  @media (prefers-reduced-motion: reduce) { .draw { animation: none; stroke-dashoffset: 0; } .fade { animation: none; opacity: 1; } }
</style>""" if animate else ""
    body = f"""{style}
<rect width="{W}" height="{H}" rx="14" fill="{t['ground']}"/>
<path transform="translate({mx} {my - 26})" d="{title}" fill="{t['ink']}"/>
<clipPath id="mf{theme}"><rect x="{mx}" y="{my}" width="{mw:.1f}" height="{mh:.1f}"/></clipPath>
<g clip-path="url(#mf{theme})">
<path d="{grat}" stroke="{t['ink2']}" stroke-opacity=".28" stroke-width="1"/>
<path d="{coast}" fill="none" stroke="{t['ink']}" stroke-width="1.3" stroke-linejoin="round"/>
<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="none" stroke="{t['ink']}" stroke-width="1.3" stroke-dasharray="6 5"/>
{halo_text(shock_lbl, bx + 8, by + 22, t['ink'])}
<g stroke-linejoin="round" stroke-linecap="round">{"".join(lines)}</g>
{"".join(labels)}
</g>
<rect x="{mx}" y="{my}" width="{mw:.1f}" height="{mh:.1f}" fill="none" stroke="{t['ink']}" stroke-width="1.2"/>
{ticks}
<path transform="translate({mx} {my + mh + 46})" d="{cap}" fill="{t['ink2']}"/>
{legend}"""
    return svg(W, H, body, "How far a 3 °C warmer Bay of Bengal changes India's rain, day by day, in the twin")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="twinsoon")
    ap.add_argument("--native", default="")
    ap.add_argument("--out", default="assets/brand")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t = a.name.capitalize()
    files = {
        "mark.svg": svg(256, 256, mark_body(INK, SAFFRON_DEEP), t),
        "mark-dark.svg": svg(256, 256, mark_body(PAPER, SAFFRON), t),
        "favicon.svg": favicon(t),
        "logo.svg": lockup(a.name, a.native, dark=False),
        "logo-dark.svg": lockup(a.name, a.native, dark=True),
        "hero.svg": chart("light"),
        "hero-dark.svg": chart("dark"),
        "social.svg": chart("dark", 1280, 640, animate=False),
    }
    for n, s in files.items():
        (out / n).write_text(s)
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-o", str(out / "social.png"), str(out / "social.svg")], check=True)
    print("wrote", ", ".join(sorted(files)), "in", out)


if __name__ == "__main__":
    main()
