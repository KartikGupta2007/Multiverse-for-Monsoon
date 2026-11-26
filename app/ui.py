"""Theme, colour scales and shared components for the India Climate Twin dashboard."""

from __future__ import annotations

import base64
import html
import io
import re
import traceback
import warnings

import numpy as np
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------- palette
BG = "#050A14"
PANEL = "#0B1322"
LINE = "#1A2740"
INK = "#E7EEF8"
MUTED = "#8696B0"
SAFFRON = "#F6A623"
CYAN = "#38D6E8"
DANGER = "#FF5A5F"

FONT = "Sora, system-ui, sans-serif"
MONO = "'IBM Plex Mono', ui-monospace, monospace"

# Colour scales: one meaning per scale, used everywhere.
RAIN = [[0, "#0B1A33"], [0.25, "#173E73"], [0.55, "#2F7BD9"], [0.8, "#6FB6FF"], [1, "#D4ECFF"]]
TMAX = "Inferno"
TMIN = "Magma"
FLOOD = [[0, "#A5F6FF"], [0.35, "#38D6E8"], [0.7, "#1E7BE0"], [1, "#2B3FD6"]]
SPREAD = [[0, "#120E06"], [0.5, "#7A5314"], [1, "#F6A623"]]
DELTA = "RdBu_r"
NDVI = "BrBG"

# CPCB National AQI categories (upper bound of AQI, label, official colour).
AQI_BANDS = [
    (50, "Good", "#00B050"),
    (100, "Satisfactory", "#92D050"),
    (200, "Moderate", "#FFFF00"),
    (300, "Poor", "#FF9900"),
    (400, "Very poor", "#FF0000"),
    (500, "Severe", "#C00000"),
]
# CPCB 24-h PM2.5 breakpoints (µg/m³) for the same six categories.
PM25_BREAKS = [30, 60, 90, 120, 250, 380]

SCALES = {"rain": RAIN, "tmax": TMAX, "tmin": TMIN}
UNITS = {"rain": "mm/day", "tmax": "°C", "tmin": "°C"}


def stepped_scale(breaks: list[float], colors: list[str], vmax: float) -> list:
    """Discrete plotly colourscale: colour i covers (breaks[i-1], breaks[i]]."""
    scale, lo = [], 0.0
    for b, c in zip(breaks, colors, strict=False):
        hi = min(b / vmax, 1.0)
        scale += [[lo, c], [hi, c]]
        lo = hi
    return scale


AQI_SCALE = stepped_scale([b for b, _, _ in AQI_BANDS], [c for _, _, c in AQI_BANDS], 500)
PM25_SCALE = stepped_scale(PM25_BREAKS, [c for _, _, c in AQI_BANDS], PM25_BREAKS[-1])


def aqi_category(aqi: float) -> tuple[str, str]:
    for hi, name, color in AQI_BANDS:
        if aqi <= hi:
            return name, color
    return AQI_BANDS[-1][1], AQI_BANDS[-1][2]


# ---------------------------------------------------------------- CSS
CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@300;400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
:root {{ --bg:{BG}; --panel:{PANEL}; --line:{LINE}; --ink:{INK}; --muted:{MUTED};
        --saffron:{SAFFRON}; --cyan:{CYAN}; --danger:{DANGER}; }}
.stApp {{
  font-family: {FONT}; color: var(--ink);
  background:
    radial-gradient(1200px 500px at 85% -10%, rgba(56,214,232,.07), transparent 60%),
    radial-gradient(900px 400px at -10% 0%, rgba(246,166,35,.06), transparent 55%),
    linear-gradient(rgba(56,214,232,.035) 1px, transparent 1px) 0 0/56px 56px,
    linear-gradient(90deg, rgba(56,214,232,.035) 1px, transparent 1px) 0 0/56px 56px,
    var(--bg);
}}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] {{ background: #070E1B; border-right: 1px solid var(--line); }}
.block-container {{ padding-top: 1.6rem; max-width: 1500px; }}
h1, h2, h3, h4 {{ font-family: {FONT}; letter-spacing: -.01em; }}
p, li, label {{ font-size: 15px; }}
:focus-visible {{ outline: 2px solid var(--saffron) !important; outline-offset: 2px; }}

/* tabs */
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid var(--line); }}
.stTabs [data-baseweb="tab"] {{ font-family: {FONT}; font-size: 15px; color: var(--muted);
  padding: 10px 16px; background: transparent; }}
.stTabs [aria-selected="true"] {{ color: var(--ink); }}
.stTabs [data-baseweb="tab-highlight"] {{ background: var(--saffron); height: 2px; }}

/* hero */
.ict-hero {{ position: relative; display: flex; justify-content: space-between; gap: 32px;
  align-items: flex-end; flex-wrap: wrap; padding: 0 0 16px; margin-bottom: 6px;
  border-bottom: 1px solid var(--line); }}
.ict-hero h1 {{ font-size: clamp(28px, 3.2vw, 40px); font-weight: 600; margin: 0; line-height: 1.05; }}
.ict-hero p {{ color: var(--muted); margin: 10px 0 0; max-width: 52ch; font-size: 15.5px; line-height: 1.55; }}
.ict-orbit {{ position: absolute; left: -36px; top: -28px; width: 300px; height: 120px; pointer-events: none; opacity: .9; }}
.ict-orbit .sat {{ offset-path: path('M 10 60 A 140 44 -8 1 1 290 60 A 140 44 -8 1 1 10 60'); animation: ict-orbit 14s linear 1 forwards; }}
@keyframes ict-orbit {{ from {{ offset-distance: 0%; }} to {{ offset-distance: 100%; }} }}
@media (prefers-reduced-motion: reduce) {{ .ict-orbit .sat {{ animation: none; }} }}
.ict-status {{ display: grid; grid-template-columns: repeat(2, minmax(170px, auto)); gap: 6px 22px; }}
.ict-light {{ display: flex; align-items: center; gap: 9px; font-size: 13px; color: var(--muted); }}
.ict-light b {{ color: var(--ink); font-weight: 500; }}
.ict-dot {{ width: 9px; height: 9px; border-radius: 50%; flex: none; }}
.ict-dot.on {{ background: var(--cyan); box-shadow: 0 0 10px rgba(56,214,232,.8); }}
.ict-dot.off {{ border: 1.5px solid var(--saffron); }}

/* section head */
.ict-sec {{ margin: 18px 0 10px; }}
.ict-sec h3 {{ font-size: 19px; font-weight: 600; margin: 0; }}
.ict-sec p {{ color: var(--muted); margin: 4px 0 0; font-size: 14px; max-width: 80ch; }}

/* KPI */
.ict-kpi {{ background: linear-gradient(180deg, rgba(56,214,232,.05), transparent 70%), var(--panel);
  border: 1px solid var(--line); border-radius: 6px; padding: 14px 16px 12px; height: 100%; }}
.ict-kpi .l {{ font-size: 13px; color: var(--muted); }}
.ict-kpi .v {{ font-family: {MONO}; font-size: 32px; font-weight: 500; line-height: 1.15; margin-top: 6px; color: var(--ink); }}
.ict-kpi .v small {{ font-size: 14px; color: var(--muted); margin-left: 4px; }}
.ict-kpi .s {{ font-size: 12.5px; margin-top: 4px; color: var(--muted); }}
.ict-kpi.saffron {{ border-top: 2px solid var(--saffron); }}
.ict-kpi.cyan {{ border-top: 2px solid var(--cyan); }}
.ict-kpi.danger {{ border-top: 2px solid var(--danger); }}

/* empty state */
.ict-empty {{ border: 1px dashed #2A3C5E; border-radius: 10px; padding: 18px 20px;
  background: repeating-linear-gradient(135deg, rgba(246,166,35,.025) 0 10px, transparent 10px 20px), rgba(11,19,34,.6);
  display: flex; gap: 16px; align-items: flex-start; margin: 6px 0 14px; }}
.ict-empty svg {{ flex: none; margin-top: 2px; }}
.ict-empty h4 {{ margin: 0 0 4px; font-size: 16px; font-weight: 600; }}
.ict-empty p {{ margin: 0 0 8px; color: var(--muted); font-size: 14px; line-height: 1.5; }}
.ict-empty code, .ict-code {{ font-family: {MONO}; font-size: 12.5px; background: #0E1A2F; color: {CYAN};
  border: 1px solid var(--line); border-radius: 4px; padding: 2px 6px; word-break: break-all; }}
.ict-empty.bug {{ border-color: rgba(255,90,95,.5); }}
.ict-empty.calm {{ border-style: solid; border-color: var(--line); padding: 14px 18px; align-items: center; }}
.ict-empty.calm p {{ margin: 0; }}
.ict-intro {{ color: var(--muted); font-size: 15px; margin: 2px 0 14px; max-width: 95ch; line-height: 1.55; }}

/* chips, pills, notes */
.ict-chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 10px; }}
.ict-chip {{ font-size: 13px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--line); background: #0E1A2F; }}
.ict-chip.forcing {{ border-color: rgba(56,214,232,.55); }}
.ict-chip.land {{ border-color: rgba(246,166,35,.55); }}
.ict-pill {{ display: inline-block; font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 999px; }}
.ict-note {{ border-left: 2px solid var(--saffron); padding: 6px 12px; margin: 6px 0; color: var(--ink); font-size: 14.5px; background: rgba(246,166,35,.04); }}
.ict-reject {{ border-left: 2px solid var(--danger); padding: 6px 12px; margin: 6px 0; font-size: 14px; background: rgba(255,90,95,.05); }}
.ict-reject span {{ color: var(--muted); }}

/* asset cards */
.ict-assets {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px; }}
.ict-asset {{ background: var(--panel); border: 1px solid var(--line); border-radius: 6px; padding: 12px 14px; }}
.ict-asset .top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }}
.ict-asset .rank {{ font-family: {MONO}; color: var(--muted); font-size: 13px; }}
.ict-asset .name {{ font-weight: 600; font-size: 15px; margin: 4px 0 2px; }}
.ict-asset .type {{ color: var(--muted); font-size: 13px; }}
.ict-bar {{ height: 4px; background: #16233B; border-radius: 2px; margin: 10px 0 6px; }}
.ict-bar i {{ display: block; height: 100%; border-radius: 2px; background: linear-gradient(90deg, {CYAN}, #2B3FD6); }}
.ict-asset .nums {{ font-family: {MONO}; font-size: 13px; color: var(--ink); }}
.ict-asset .act {{ font-size: 13.5px; margin-top: 8px; color: var(--ink); }}
.ict-limits {{ padding-left: 1.1em; }}
.ict-limits li {{ color: var(--muted); font-size: 13px; line-height: 1.45; margin-bottom: 6px; }}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def md(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ---------------------------------------------------------------- layout pieces
def hero(lights: list[tuple[str, str, bool]] | None = None) -> None:
    """Title; with lights = [(name, detail, ready)] (developer mode) also the subsystem status strip."""
    dots = "".join(
        f'<div class="ict-light"><span class="ict-dot {"on" if ok else "off"}" aria-hidden="true"></span>'
        f"<span><b>{html.escape(n)}</b> {html.escape(d)}</span></div>"
        for n, d, ok in lights or []
    )
    orbit = (
        '<svg class="ict-orbit" viewBox="0 0 300 120" aria-hidden="true">'
        '<ellipse cx="150" cy="60" rx="140" ry="44" transform="rotate(-8 150 60)" fill="none" '
        f'stroke="{CYAN}" stroke-opacity=".18" stroke-dasharray="2 6"/>'
        f'<circle class="sat" r="3.5" fill="{SAFFRON}"/></svg>'
    )
    md(
        f'<div class="ict-hero">{orbit}<div><h1>India Climate Twin</h1>'
        "<p>A digital twin of India's weather and what it does on the ground. Forecast the next three days, "
        "correct the forecast with new observations, and test a decision before anyone builds, burns or drains.</p></div>"
        + (f'<div class="ict-status" role="list" aria-label="Subsystem status">{dots}</div>' if lights else "")
        + "</div>"
    )


def intro(text: str) -> None:
    """One plain-language line at the top of a tab."""
    md(f'<p class="ict-intro">{html.escape(text)}</p>')


def section(title: str, caption: str = "") -> None:
    cap = f"<p>{html.escape(caption)}</p>" if caption else ""
    md(f'<div class="ict-sec"><h3>{html.escape(title)}</h3>{cap}</div>')


def kpi(label: str, value, unit: str = "", sub: str = "", tone: str = "cyan") -> None:
    unit_html = f"<small>{html.escape(unit)}</small>" if unit else ""
    sub_html = f'<div class="s">{html.escape(sub)}</div>' if sub else ""
    md(
        f'<div class="ict-kpi {tone}"><div class="l">{html.escape(label)}</div>'
        f'<div class="v">{html.escape(str(value))}{unit_html}</div>{sub_html}</div>'
    )


def kpi_row(items: list[dict]) -> None:
    for col, item in zip(st.columns(len(items)), items, strict=False):
        with col:
            kpi(**item)


def chips(items: list[tuple[str, str]]) -> None:
    """items = [(text, kind)] with kind in forcing|land|other."""
    if items:
        md(
            '<div class="ict-chips">'
            + "".join(f'<span class="ict-chip {k}">{html.escape(t)}</span>' for t, k in items)
            + "</div>"
        )


def pill(text: str, color: str, dark_text: bool = True) -> str:
    fg = "#0A0F1A" if dark_text else INK
    return f'<span class="ict-pill" style="background:{color};color:{fg}">{html.escape(text)}</span>'


def notes(lines: list[str]) -> None:
    md("".join(f'<div class="ict-note">{html.escape(str(n))}</div>' for n in lines))


def rejected(items: list[tuple[dict, str]], describe) -> None:
    md(
        "".join(
            f'<div class="ict-reject">{html.escape(describe(e))}<br><span>{html.escape(r)}</span></div>'
            for e, r in items
        )
    )


def depth_text(d: float) -> str:
    """The flood engine ponds at most FLOODPLAIN_STAGE_M per reach, so a value at that cap means 'at least'."""
    from twin.flood import FLOODPLAIN_STAGE_M

    return f"{FLOODPLAIN_STAGE_M:g} m+" if d >= FLOODPLAIN_STAGE_M - 1e-3 else f"{d:.2f} m"


def asset_cards(rows: list[dict]) -> None:
    """rows: dicts with rank, name, type, prob, depth_m, action, severity, color."""
    cards = []
    for r in rows:
        cards.append(
            f'<div class="ict-asset"><div class="top"><span class="rank">#{r["rank"]}</span>'
            f"{pill(r['severity'], r['color'])}</div>"
            f'<div class="name">{html.escape(str(r["name"]))}</div>'
            f'<div class="type">{html.escape(str(r["type"]))}</div>'
            f'<div class="ict-bar" role="img" aria-label="Flood probability {r["prob"]:.0%}">'
            f'<i style="width:{max(0, min(1, r["prob"])) * 100:.0f}%"></i></div>'
            f'<div class="nums">{r["prob"]:.0%} chance, {depth_text(r["depth_m"])} deep</div>'
            f'<div class="act">{html.escape(str(r["action"]))}</div></div>'
        )
    md('<div class="ict-assets">' + "".join(cards) + "</div>")


# ---------------------------------------------------------------- empty states
MISSING = (ImportError, FileNotFoundError, RuntimeError, NotImplementedError)
DEV = False  # app.py sets this from the sidebar "Developer details" toggle

_RADAR = (
    '<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">'
    f'<circle cx="17" cy="17" r="15" fill="none" stroke="{SAFFRON}" stroke-opacity=".7"/>'
    f'<circle cx="17" cy="17" r="9" fill="none" stroke="{SAFFRON}" stroke-opacity=".4"/>'
    f'<circle cx="17" cy="17" r="2.5" fill="{SAFFRON}"/></svg>'
)


def empty_state(title: str, err: BaseException | str, hint: str = "") -> None:
    """Card that says exactly what is missing and how to get it. Never shows fake data."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    msg = str(err).replace(str(root) + "/", "")
    if isinstance(err, ModuleNotFoundError):
        body = (
            f"Module <code>{html.escape(err.name or msg)}</code> is not in the repo yet. "
            "It is being written against CONTRACT.md; this panel lights up once it lands."
        )
    elif isinstance(err, ImportError):
        body = f"Import failed: <code>{html.escape(msg)}</code>"
    elif isinstance(err, NotImplementedError):
        body = f"The module exists but this function is still a stub. <code>{html.escape(msg or 'NotImplementedError')}</code>"
    else:
        body = html.escape(msg)
        # need() messages look like "Missing <path>. <hint>" -> put the path in a code chip
        if msg.startswith("Missing "):
            path, _, rest = msg[8:].partition(". ")
            body = f"Missing <code>{html.escape(path)}</code>. {html.escape(rest)}"
        # commands in hints come as `cmd` or "Run: cmd" -> code chips
        body = re.sub(r"`([^`]+)`", r"<code>\1</code>", body)
        body = re.sub(r"Run: (.+)$", r"Run <code>\1</code>", body)
    hint_html = f"<p>{hint}</p>" if hint else ""
    md(
        f'<div class="ict-empty" role="status">{_RADAR}<div><h4>Waiting for data: {html.escape(title)}</h4>'
        f"<p>{body}</p>{hint_html}</div></div>"
    )


def bug_state(title: str, err: BaseException) -> None:
    """Integration error (signature mismatch etc.): show it plainly so the team can fix it."""
    tb = traceback.extract_tb(err.__traceback__)
    where = f"{tb[-1].filename.split('/')[-1]}:{tb[-1].lineno}" if tb else ""
    md(
        f'<div class="ict-empty bug" role="alert">{_RADAR}<div><h4>Integration error: {html.escape(title)}</h4>'
        f"<p><code>{html.escape(type(err).__name__)}: {html.escape(str(err))}</code></p>"
        f"<p>at {html.escape(where)}. Check the call against CONTRACT.md.</p></div></div>"
    )


def pending(text: str = "This view is being prepared.") -> None:
    """Calm placeholder for end users: no paths, no commands."""
    md(f'<div class="ict-empty calm" role="status">{_RADAR}<div><p>{html.escape(text)}</p></div></div>')


def guard(title: str, fn, *args, hint: str = "", calm: str = "This view is being prepared.", **kwargs):
    """Run fn; on failure show a calm placeholder (or full details in developer mode) and return None.

    calm="" hides the panel entirely for end users.
    """
    try:
        return fn(*args, **kwargs)
    except Exception as e:  # noqa: BLE001 - one broken panel must not take the whole demo down
        if not isinstance(e, MISSING):
            traceback.print_exc()  # the team still sees real bugs in the terminal
        if DEV:
            (empty_state if isinstance(e, MISSING) else bug_state)(
                title, e, *([hint] if isinstance(e, MISSING) else [])
            )
        elif calm:
            pending(calm)
    return None


# ---------------------------------------------------------------- plotting
def style(fig: go.Figure, height: int = 460, title: str = "") -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=40 if title else 10, b=8),
        title=dict(text=title, font=dict(size=14, color=INK), x=0.01) if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=MUTED, size=12),
        hoverlabel=dict(bgcolor=PANEL, bordercolor=LINE, font=dict(family=MONO, color=INK)),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(gridcolor=LINE, zerolinecolor=LINE, linecolor=LINE)
    fig.update_yaxes(gridcolor=LINE, zerolinecolor=LINE, linecolor=LINE)
    return fig


def coarsen(a: np.ndarray, max_px: int = 600, how: str = "max") -> tuple[np.ndarray, int]:
    """Block-reduce a big raster for display. 'max' keeps hotspots visible."""
    a = np.asarray(a, dtype=float)
    s = max(1, int(np.ceil(max(a.shape) / max_px)))
    if s == 1:
        return a, 1
    H, W = a.shape[0] // s * s, a.shape[1] // s * s
    blocks = a[:H, :W].reshape(H // s, s, W // s, s)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        out = np.nanmax(blocks, axis=(1, 3)) if how == "max" else np.nanmean(blocks, axis=(1, 3))
    return out, s


def raster_coords(shape, transform, step: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Cell-centre lon/lat for an (H, W) raster with an affine transform (north-up)."""
    H, W = shape
    lon = transform.c + transform.a * (np.arange(W) * step + step / 2)
    lat = transform.f + transform.e * (np.arange(H) * step + step / 2)
    return lon, lat


def map_fig(
    z,
    lon=None,
    lat=None,
    scale=RAIN,
    unit: str = "",
    title: str = "",
    zmin=None,
    zmax=None,
    zmid=None,
    height: int = 460,
    bbox=None,
) -> go.Figure:
    """Lon/lat heatmap without any tile server (works offline)."""
    z = np.asarray(z, dtype=float)
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=lon,
            y=lat,
            colorscale=scale,
            zmin=zmin,
            zmax=zmax,
            zmid=zmid,
            colorbar=dict(title=dict(text=unit, side="top"), thickness=10, outlinewidth=0, len=0.85, x=1.04),
            hovertemplate="%{y:.2f}°N, %{x:.2f}°E<br>%{z:.2f} " + unit + "<extra></extra>",
            hoverongaps=False,
        )
    )
    # constrain="domain": keep the lon/lat aspect by shrinking the plot, not by padding empty degrees
    fig.update_yaxes(scaleanchor="x", scaleratio=1, showgrid=False, ticksuffix="°N", constrain="domain")
    fig.update_xaxes(showgrid=False, ticksuffix="°E", constrain="domain")
    if bbox:
        fig.update_xaxes(range=[bbox[0], bbox[2]])
        fig.update_yaxes(range=[bbox[1], bbox[3]])
    return style(fig, height, title)


def png_data_url(z: np.ndarray, scale: list, vmin: float, vmax: float, min_visible: float) -> str:
    """Colour a raster into a transparent PNG (for a pydeck BitmapLayer)."""
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("s", [(p, c) for p, c in scale])
    z = np.asarray(z, dtype=float)
    rgba = cmap(np.clip((np.nan_to_num(z, nan=vmin) - vmin) / max(vmax - vmin, 1e-9), 0, 1))
    rgba[..., 3] = np.where(np.isnan(z) | (z < min_visible), 0, 0.85)
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray((rgba * 255).astype(np.uint8)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
