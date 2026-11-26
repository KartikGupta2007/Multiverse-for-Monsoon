"""India Climate Twin — Streamlit dashboard.

Run: .venv/bin/streamlit run app/app.py

Every twin module is imported lazily inside the tab that needs it, and only the open tab runs.
Missing data shows a calm "being prepared" note; the sidebar "Developer details" toggle shows the
file and command instead. No fake data.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date as Date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # so `import twin` works however streamlit was launched

import ui  # noqa: E402

from twin import config as C  # noqa: E402

st.set_page_config(
    page_title="India Climate Twin",
    page_icon=":material/satellite_alt:",
    layout="wide",
    initial_sidebar_state="expanded",
)
ui.inject_css()
ss = st.session_state

ZOOM = {"india": "All India", "punjab_delhi": "Punjab to Delhi", "uttarakhand": "Uttarakhand"}
VAR_LABEL = {
    "rain": "Rainfall",
    "tmax": "Max temperature",
    "tmin": "Min temperature",
    "rh": "Humidity",
    "wind_speed": "Wind speed",
    "wind_dir": "Wind direction",
    "blh": "Mixing height",
    "monsoon_onset": "Monsoon onset",
}
BLR_CENTRE = (12.97, 77.59)  # (lat, lon) MG Road, used for map centring and the IMD point read-out
LAB_DATE = "2022-09-04"  # Decision Lab base weather: the day before the Sept 2022 Bengaluru flood
# CARTO raster tiles now need an API key; Esri's dark canvas does not (labels come as a second layer)
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_{}/MapServer/tile/{{z}}/{{y}}/{{x}}"
ESRI_ATTR = "Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"


def dark_map(location, zoom):
    import folium

    m = folium.Map(location=location, zoom_start=zoom, tiles=ESRI.format("Base"), attr=ESRI_ATTR, control_scale=True)
    folium.TileLayer(ESRI.format("Reference"), attr=ESRI_ATTR, overlay=True, control=False).add_to(m)
    return m


BLR_POLY = {
    "type": "Polygon",
    "coordinates": [
        [
            [C.BBOX["blr"][0], C.BBOX["blr"][1]],
            [C.BBOX["blr"][2], C.BBOX["blr"][1]],
            [C.BBOX["blr"][2], C.BBOX["blr"][3]],
            [C.BBOX["blr"][0], C.BBOX["blr"][3]],
            [C.BBOX["blr"][0], C.BBOX["blr"][1]],
        ]
    ],
}
EVENT_NPZ = C.OUTPUTS / "hindcast_blr_flood_2022.npz"
EVENT_JSON = C.OUTPUTS / "hindcast_blr_flood_2022.json"
BBMP_SPOTS = {
    "flood_prone": "opencity_flood_prone_locations_blr.kml",
    "flood_vulnerable": "opencity_flood_vulnerable_points_blr.kml",
    "low_lying": "opencity_low_lying_areas_blr.kml",
}


def fmt(v, d: int = 1) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "–"
    return "–" if not np.isfinite(v) else f"{v:,.{d}f}"


def quiet(fn, *a, **k):
    """Optional extras (overlays, defaults): absent data just means the extra is not shown."""
    try:
        return fn(*a, **k)
    except Exception:  # noqa: BLE001
        return None


def chart(fig, key=None):
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, key=key)


# ====================================================================== twin messages
def condensed_notes(notes: list[str]) -> list[str]:
    """Engine notes as given; per-drain width lines collapse into one line when there are many."""
    big = lambda m: f"{float(m.group(0)):,.0f}" if float(m.group(0)) >= 1000 else m.group(0)  # noqa: E731
    notes = [re.sub(r"(?<![#\d.,])(?:\d{5,}(?:\.\d+)?|\d{4}\.\d+)", big, str(n)) for n in notes]
    drains = [n for n in notes if re.search(r": width .* capacity ", n)]
    if len(drains) > 3:
        notes = [n for n in notes if n not in drains] + [f"Width and flow capacity changed for {len(drains):,} drains."]
    return notes


# ====================================================================== data access (cached)
@st.cache_data(show_spinner="Loading IMD observations…", max_entries=32)
def nat_window(date: str):
    """8 IMD days ending on `date`: the state for `date` and for the day before, in one read."""
    from twin.national.data import load_state

    return load_state(date, days=8)  # archive cube, then IMD real-time; unpublished last-day fields carried forward


@st.cache_data(ttl=3600)
def nat_latest():
    from twin.national.data import latest_date

    return latest_date().date()


def nat_state(date: str, prev: bool = False):
    w = nat_window(date)
    return w.isel(time=slice(0, 7) if prev else slice(1, 8))


@st.cache_resource(show_spinner="Loading the forecast model…")
def nat_model():
    from twin.national.forecast import Forecaster

    C.need(C.MODELS / "unet.pt", "The national UNet is still training: .venv/bin/python -m twin.national.train")
    return Forecaster.load()


@st.cache_data(show_spinner="Running the 10-member forecast…", max_entries=64)
def nat_forecast(date: str, prev: bool = False):
    """Forecast from the state ending on `date` (prev=True: ending the day before)."""
    return nat_model().forecast(nat_state(date, prev), days=3, members=10)


@st.cache_data(ttl=300)
def metrics_table():
    return pd.read_csv(C.need(C.OUTPUTS / "metrics.csv", "Run: .venv/bin/python -m twin.national.evaluate"))


@st.cache_data(max_entries=256)
def imd_point(var: str, date: str, lat: float, lon: float):
    from twin.national.data import load_period

    v = float(load_period(date, date)[var].isel(time=0).sel(lat=lat, lon=lon, method="nearest"))
    return v if np.isfinite(v) else None


@st.cache_resource(show_spinner="Loading Bengaluru land layers…")
def city_layers():
    from twin.land import load_city

    return load_city("blr")


@st.cache_resource(show_spinner="Preparing Bengaluru's drainage network…")
def city_hydro():
    from twin import flood

    return flood.prepare(city_layers())


@st.cache_data(show_spinner=False, max_entries=12)
def flood_result(rain_mm, duration_h):
    """(chance, mean depth). rain_mm=None -> the real 5 Sept 2022 storm (IMD rain), precomputed."""
    if rain_mm is None:
        d = np.load(C.need(EVENT_NPZ, "Run: .venv/bin/python scripts/run_hindcast_flood.py"))
        return d["prob"], d["mean_depth"]
    from twin import flood, risk

    return risk.ensemble(
        flood.run, n=30, layers=city_layers(), hydro=city_hydro(), rain_mm=float(rain_mm), duration_h=float(duration_h)
    )


@st.cache_data(show_spinner="Finding flood hotspots…", max_entries=12)
def flood_hotspots(rain_mm, duration_h):
    from twin import risk

    return risk.hotspot_clusters(flood_result(rain_mm, duration_h)[0], city_layers())


@st.cache_data(show_spinner="Checking hospitals, schools, underpasses and substations…", max_entries=12)
def flood_assets(rain_mm, duration_h):
    from twin import risk

    prob, depth = flood_result(rain_mm, duration_h)
    return risk.assets_at_risk(prob, depth, city_layers())


@st.cache_data(ttl=3600)
def event_summary():
    return json.loads(C.need(EVENT_JSON, "Run: .venv/bin/python scripts/run_hindcast_flood.py").read_text())


@st.cache_data(show_spinner="Running the smoke model…", max_entries=8)
def smoke_run(sources_json: str, speed: float, dir_deg: float, blh: float, region: str, hours: int):
    from twin import smoke

    return smoke.run(
        json.loads(sources_json), {"speed": speed, "dir_deg": dir_deg}, float(blh), C.BBOX[region], hours=hours
    )


@st.cache_resource(show_spinner="Loading NASA FIRMS fire detections…")
def firms_all():
    """All FIRMS VIIRS rows under data/raw/firms, once. Folders overlap, so duplicates are dropped."""
    files = sorted(
        C.need(C.RAW / "firms", "Download VIIRS fire points from NASA FIRMS (DATA_SOURCES.md).").rglob("*.csv")
    )
    if not files:
        raise FileNotFoundError(
            f"Missing {C.RAW / 'firms'}/*.csv. Put the FIRMS VIIRS CSV exports there (DATA_SOURCES.md)."
        )
    cols = ["latitude", "longitude", "acq_date", "acq_time", "frp", "confidence"]
    df = pd.concat([pd.read_csv(f, usecols=cols) for f in files], ignore_index=True)
    df = df.drop_duplicates(["latitude", "longitude", "acq_date", "acq_time"])
    df["day"] = pd.to_datetime(df["acq_date"])
    return df


def firms_points(region: str, date: str):
    df = firms_all()
    lo, la, hi, ha = C.BBOX[region]
    d = pd.Timestamp(date)
    return df[
        df["longitude"].between(lo, hi)
        & df["latitude"].between(la, ha)
        & df["day"].between(d - pd.Timedelta(days=1), d)
    ].reset_index(drop=True)


@st.cache_data(max_entries=64)
def era5_day(region: str, date: str):
    """ERA5 over the region on `date`: (daily mean wind speed m/s, wind-from deg, afternoon mixing height m,
    humidity % at 09 UTC). Afternoon = 06–10 UTC (11:30–15:30 IST), when the mixing layer is deepest."""
    from twin import met

    files = sorted((C.RAW / "era5").glob(f"openmeteo_era5_{region.replace('_', '-')}_*.nc"))
    ds = met.load_era5(
        C.need(
            files[0] if files else C.RAW / "era5" / f"openmeteo_era5_{region}_*.nc",
            "Run scripts/download_era5_openmeteo.py",
        )
    )
    lo, la, hi, ha = C.BBOX[region]
    d = ds.sel(lat=slice(la, ha), lon=slice(lo, hi), time=slice(date, f"{date}T23:00"))
    if not d.sizes["time"]:
        raise FileNotFoundError(f"No ERA5 hours for {region} on {date}")
    u, v = float(d["u10"].mean()), float(d["v10"].mean())
    speed = float(np.hypot(d["u10"], d["v10"]).mean())
    wfrom = float(np.degrees(np.arctan2(-u, -v)) % 360)
    rh = float(d["rh"].sel(time=f"{date}T09:00").mean()) if "rh" in d else None
    day_blh = float(d["blh"].sel(time=slice(f"{date}T06:00", f"{date}T10:00")).mean())
    # some ERA5 extracts carry no mixing height (all NaN): None -> the slider keeps its default
    return speed, wfrom, day_blh if np.isfinite(day_blh) else None, rh


@st.cache_data(ttl=300)
def aq_stations():
    """Station locations from data/raw/aq/**.csv (any file with lat/lon columns)."""
    rows = []
    for f in sorted(C.need(C.RAW / "aq", "Download CPCB/OpenAQ PM2.5 (DATA_SOURCES.md).").rglob("*.csv")):
        d = pd.read_csv(f, nrows=500)
        cols = {c.lower(): c for c in d.columns}
        lat = next((cols[c] for c in ("latitude", "lat") if c in cols), None)
        lon = next((cols[c] for c in ("longitude", "lon", "lng") if c in cols), None)
        if lat and lon:
            name = next((cols[c] for c in ("station", "location", "name") if c in cols), None)
            g = d[[lat, lon] + ([name] if name else [])].dropna().drop_duplicates()
            rows.append(pd.DataFrame({"lat": g[lat], "lon": g[lon], "name": g[name] if name else f.stem}))
    return (
        pd.concat(rows, ignore_index=True).drop_duplicates() if rows else pd.DataFrame(columns=["lat", "lon", "name"])
    )


# ====================================================================== small helpers
def lead_slice(ds, lead: int):
    return ds.sel(lead=lead) if "lead" in ds.coords else ds.isel(lead=lead - 1)


def raster_map(
    z, layers, scale, unit, title="", zmin=None, zmax=None, zmid=None, how="max", height=440, hide_below=None
):
    """City raster -> offline plotly map (coarsened for display)."""
    z = np.asarray(z, dtype=float)
    if zmid == 0:  # change maps: unchanged cells stay transparent instead of a white sheet
        z = np.where(np.abs(z) < 1e-6, np.nan, z)
    if hide_below is not None:
        z = np.where(z < hide_below, np.nan, z)
    zc, s = ui.coarsen(z, 600, how)
    lon, lat = ui.raster_coords(zc.shape, layers.transform, s)
    return ui.map_fig(zc, lon, lat, scale, unit, title, zmin=zmin, zmax=zmax, zmid=zmid, height=height)


def da_map(da, scale, unit, title="", **kw):
    return ui.map_fig(da.values, da["lon"].values, da["lat"].values, scale, unit, title, **kw)


TYPE_LABEL = {
    "add_impervious": "More concrete",
    "build": "Build",
    "remove_lake": "Fill lake",
    "narrow_drain": "Narrow drains",
    "widen_drain": "Widen drains",
    "plant_trees": "Plant trees",
    "burn": "Burn",
    "cool_roof": "Cool roofs",
    "scale_fires": "Scale fires",
}


def describe(e: dict) -> str:
    if not isinstance(e, dict):
        return str(e)
    if e.get("target") == "forcing":
        sym = {"set": "set to", "add": "+", "mul": "×", "shift_days": "shifted by"}.get(e.get("op"), e.get("op"))
        when = e.get("when") or {}
        span = (
            f" for {when['days']:g} d" if when.get("days") else f" for {when['hours']:g} h" if when.get("hours") else ""
        )
        where = f" in {e['where']['name']}" if (e.get("where") or {}).get("name") else ""
        val = e.get("value")
        u = {
            "tmax": " °C",
            "tmin": " °C",
            "rain": "" if e.get("op") == "mul" else " mm",
            "blh": " m",
            "wind_speed": " m/s",
            "rh": " %",
            "wind_dir": "°",
            "monsoon_onset": " days",
        }.get(e.get("var"), "")
        return (
            f"{VAR_LABEL.get(e.get('var'), e.get('var'))} {sym}{val:g}{u}{span}{where}"
            if isinstance(val, (int, float))
            else f"{VAR_LABEL.get(e.get('var'), e.get('var'))} {sym} {val}"
        )
    if e.get("target") == "unsupported":
        return f"Not modelled: {e.get('what', '?')}"
    t = str(e.get("type", "?"))
    parts = [TYPE_LABEL.get(t, t.replace("_", " ").capitalize())]
    if t == "remove_lake" and e.get("id") is not None and not e.get("name"):
        lakes = quiet(city_layers)
        hit = lakes.lakes.loc[lakes.lakes["id"] == e["id"], "name"] if lakes is not None else []
        if len(hit) and hit.iloc[0]:
            return f"Fill {hit.iloc[0]}"
    for k, lab in (
        ("kind", ""),
        ("name", ""),
        ("id", "#"),
        ("pct", "%"),
        ("ndvi_add", "greenness +"),
        ("albedo_add", "reflectivity +"),
        ("pm25_kg_h", "kg/h PM2.5"),
        ("area_ha", "ha "),
        ("fuel", ""),
        ("factor", "×"),
    ):
        if e.get(k) is not None:
            v = e[k]
            if k == "kind":
                v = {"residential": "housing"}.get(v, v)
            if k == "pm25_kg_h":
                parts.append(f"{v:g} {lab}")
                continue
            parts.append(
                f"{v:g}%"
                if lab == "%"
                else f"{lab}{v:g}"
                if isinstance(v, (int, float)) and lab
                else str(v).replace("_", " ")
            )
    if e.get("geom") is not None and e.get("geom") != BLR_POLY:
        parts.append("on drawn area")
    if (e.get("where") or {}).get("name"):
        parts.append(f"in {e['where']['name']}")
    return " ".join(parts)


def edit_kind(e: dict) -> str:
    return "forcing" if e.get("target") == "forcing" else "other" if e.get("target") == "unsupported" else "land"


def show_rejected(items):
    ui.rejected([(e, str(r)) for e, r in items], describe)


# ====================================================================== header + sidebar
def status_lights():
    def has(p):
        return Path(p).exists()

    key = quiet(C.env, "ANTHROPIC_API_KEY") is not None
    return [
        ("Weather state", "IMD cube", has(C.PROCESSED / "imd_national.nc")),
        ("Forecast model", "UNet weights", has(C.MODELS / "unet.pt")),
        ("Skill scores", "metrics.csv", has(C.OUTPUTS / "metrics.csv")),
        ("Bengaluru layers", "DEM, land cover, drains", has(C.PROCESSED / "blr_layers")),
        ("Fire points", "NASA FIRMS", has(C.RAW / "firms")),
        ("Text what-if", "API key set" if key else "no API key", key),
    ]


ABOUT = """<ul class="ict-limits">
<li><b>Screening models, not full physics.</b> Flood: runoff by land cover and soil, drain capacity, height above
the nearest drain (no 2-D hydraulics). Smoke: particles in one wind, well-mixed air layer (no chemistry). Heat:
surface temperature from land cover. Forecast: a UNet trained on IMD data, 10 runs.</li>
<li>Flood chance = share of 30 runs with rain ±20 % and duration ±25 %. Smoke = PM2.5 added by fires only.</li>
<li><b>Calibration:</b> 5 Sept 2022 Bengaluru storm, real IMD rain: {calib}</li>
<li><b>Data:</b> IMD rain and temperature · ISRO/NRSC Bhuvan-era land layers · NASA IMERG, FIRMS · ERA5 ·
CPCB / OpenAQ · BBMP / OpenCity · Copernicus DEM, ESA WorldCover · OpenStreetMap. Nothing synthetic.</li>
</ul>"""


def sidebar():
    with st.sidebar:
        st.markdown("### India Climate Twin")
        st.caption("Real observations, fast screening models, decisions you can test.")
        with st.expander("About & limits", expanded=False):
            ev = quiet(event_summary)
            calib = (
                f"{100 * ev['all']['pod']:.0f} % of {ev['all']['n']} BBMP flood spots caught, against "
                f"{100 * ev['chance_level']:.0f} % by chance."
                if ev
                else "about a third of BBMP flood spots caught, about twice the chance rate."
            )
            ui.md(ABOUT.format(calib=calib))
        dev = st.toggle(
            "Developer details", value=False, key="dev", help="Show data files, model names and error details."
        )
    ui.DEV = dev
    return dev


# ====================================================================== 1. National Twin
def tab_national():
    ui.intro(
        "India's weather today from IMD, a 3-day AI forecast with its uncertainty, and how NASA satellite rain "
        "corrects that forecast. Pick any day since 1990 to replay it."
    )
    latest = quiet(nat_latest) or Date(2025, 12, 31)
    c1, c2, c3, c4 = st.columns([1, 1, 1, 1.6])
    d = c1.date_input(
        "Date",
        value=latest,
        min_value=Date(1990, 1, 9),
        max_value=latest,
        key="nat_date",
        help="Observed day. The forecast starts the day after.",
    )
    lead = c2.selectbox("Forecast day", [1, 2, 3], format_func=lambda x: f"Day +{x}", key="nat_lead")
    zoom = c3.selectbox("Zoom", list(ZOOM), format_func=ZOOM.get, key="nat_zoom")
    with c4:
        var = (
            st.segmented_control(
                "Variable",
                ["rain", "tmax", "tmin"],
                default="rain",
                key="nat_var",
                format_func={"rain": "Rainfall", "tmax": "Max temp", "tmin": "Min temp"}.get,
            )
            or "rain"
        )
    date = d.isoformat()
    unit, scale = ui.UNITS[var], ui.SCALES[var]
    bbox = C.BBOX[zoom]

    state = ui.guard("IMD national state", nat_state, date)
    if state is None:
        return
    if d == latest:
        filled = state.attrs.get("filled") or []
        late = sorted({VAR_LABEL[f.split()[0]].lower() for f in filled})
        st.caption(
            f"**Live**: latest IMD data ({d:%d %b %Y}, provisional real-time release)"
            + (f". IMD has not published today's {' and '.join(late)} yet, so the day before is used." if late else "")
        )
    model_ready = (C.MODELS / "unet.pt").exists()
    fc = ui.guard("UNet forecast", nat_forecast, date, calm="") if model_ready else None
    obs = state[var].isel(time=-1)
    # one colour range for observed and forecast so the two maps compare by eye
    rng = dict(
        zmin=0.0 if var == "rain" else float(np.nanpercentile(obs, 1)),
        zmax=float(np.nanpercentile(obs, 99.5 if var == "rain" else 99)),
    )
    left, right = st.columns(2)
    with left:
        ui.section("Observed", f"IMD gridded {VAR_LABEL[var].lower()}, {d:%d %b %Y}, 0.25° grid")
        chart(da_map(obs, scale, unit, bbox=bbox, height=500, **rng), "nat_state")
    with right:
        if fc is None:
            ui.section(f"Forecast, day +{lead}", "AI forecast, average of 10 runs")
            ui.pending("The forecast model is still training. This view is being prepared.")
            return
        f = lead_slice(fc[var], lead)
        valid = pd.Timestamp(lead_slice(fc["time"], lead).values) if "time" in fc.coords else None
        ui.section(
            f"Forecast for {valid:%d %b %Y}" if valid is not None else f"Forecast, day +{lead}",
            "AI forecast (UNet), average of 10 runs",
        )
        chart(da_map(f.mean("member"), scale, unit, bbox=bbox, height=500, **rng), "nat_fc")

    sp = f.std("member")
    ui.section("How sure is the forecast?", "Spread between the 10 runs. Bright areas = the model is less sure.")
    c1, c2 = st.columns([3, 1.2])
    with c1:
        chart(da_map(sp, ui.SPREAD, unit, bbox=bbox, height=420), "nat_spread")
    with c2:
        ui.kpi("Typical spread", fmt(float(sp.median())), unit, f"Median over land, day +{lead}", "saffron")
        st.write("")
        ui.kpi("Largest spread", fmt(float(sp.max())), unit, "Where to trust the forecast least", "saffron")

    m = ui.guard("Skill table", metrics_table, calm="")
    if m is not None:
        ui.section(
            "Forecast skill",
            f"Test years {C.TEST_YEARS[0]}–{C.TEST_YEARS[1]}, all land cells. Skill = how much smaller the model's "
            "error is than a simple reference forecast.",
        )
        mv = m[m["var"] == var]
        row = mv[(mv["model"] == "unet") & (mv["lead"] == lead)]
        ref = mv[mv["lead"] == lead].set_index("model")["mae"]
        if len(row):
            r = row.iloc[0]
            ui.kpi_row(
                [
                    dict(
                        label=f"Model error, day +{lead}", value=fmt(r["mae"], 2), unit=unit, sub="Mean absolute error"
                    ),
                    dict(
                        label="Better than 'same as today'",
                        value=fmt(100 * r["skill_vs_persistence"], 0),
                        unit="%",
                        sub=f"That forecast's error: {fmt(ref.get('persistence'), 2)} {unit}",
                        tone="saffron",
                    ),
                    dict(
                        label="Better than the seasonal average",
                        value=fmt(100 * r["skill_vs_climatology"], 0),
                        unit="%",
                        sub=f"That forecast's error: {fmt(ref.get('climatology'), 2)} {unit}",
                        tone="saffron",
                    ),
                ]
            )
        import plotly.express as px

        names = {"unet": "AI model", "persistence": "Same as today", "climatology": "Seasonal average"}
        fig = px.bar(
            mv.assign(model=mv["model"].map(names).fillna(mv["model"])),
            x="lead",
            y="mae",
            color="model",
            barmode="group",
            color_discrete_map={"AI model": ui.CYAN, "Same as today": "#5B6B88", "Seasonal average": ui.SAFFRON},
            labels={"lead": "Forecast day", "mae": f"Mean error ({unit})", "model": ""},
        )
        chart(ui.style(fig, 280), "nat_skill")

    sat = var == "rain" and quiet(imerg_rain, date) is not None
    if sat:
        ui.section(
            "Satellite rain (NASA IMERG) corrects the forecast",
            "The forecast issued the day before is blended with NASA's IMERG satellite rain for the same day. "
            "Both are then scored against IMD rain gauges, which the satellite never saw.",
        )
    else:
        ui.section(
            "Correcting the forecast with new observations",
            "The forecast issued the day before is blended with observations from one cell per 1° square "
            "(like gauges or satellite passes). Error is scored only on cells the correction never saw.",
        )
    # rough: demo defaults for background/obs error std-devs; tune from metrics.csv MAE
    defaults = {"rain": (10.0, 5.0), "tmax": (2.0, 1.0), "tmin": (2.0, 1.0)}[var]
    with st.expander("Correction settings"):
        a1, a2, a3 = st.columns(3)
        sb = a1.slider(f"Forecast error ({unit})", 0.5, 30.0, defaults[0], 0.5, key=f"sb_{var}")
        so = a2.slider(f"Observation error ({unit})", 0.5, 30.0, defaults[1], 0.5, key=f"so_{var}")
        L = a3.slider("Spread of each observation (grid cells)", 1.0, 8.0, 3.0, 0.5, key="L_cells")
    out = ui.guard("Assimilation", assimilation_demo, date, var, sb, so, L, sat)
    if out is None:
        return
    xb, xa, truth, mae_b, mae_a, n_obs = out
    ui.kpi_row(
        [
            dict(label="Error before", value=fmt(mae_b, 2), unit=unit, sub="AI forecast vs IMD observed"),
            dict(
                label="Error after",
                value=fmt(mae_a, 2),
                unit=unit,
                sub=f"{'With satellite rain' if sat else 'Corrected'} vs IMD observed",
                tone="cyan",
            ),
            dict(
                label="Improvement",
                value=fmt(100 * (1 - mae_a / mae_b), 0) if mae_b else "–",
                unit="%",
                sub=f"Using {n_obs:,} {'satellite' if sat else 'observed'} cells",
                tone="saffron",
            ),
        ]
    )
    emax = float(np.nanpercentile(np.abs(xb - truth), 98)) or 1.0
    inc = xa - xb
    inc = inc.where(np.abs(inc) >= 0.02 * float(np.nanmax(np.abs(inc)) or 1))  # hide untouched cells
    st.write("")
    c1, c2, c3 = st.columns(3)
    with c1:
        chart(
            da_map(abs(xb - truth), ui.SPREAD, unit, "Error before", zmin=0, zmax=emax, bbox=bbox, height=380), "as_b"
        )
    with c2:
        chart(da_map(abs(xa - truth), ui.SPREAD, unit, "Error after", zmin=0, zmax=emax, bbox=bbox, height=380), "as_a")
    with c3:
        chart(da_map(inc, ui.DELTA, unit, "Correction applied (red = raised)", zmid=0, bbox=bbox, height=380), "as_inc")


@st.cache_data(show_spinner="Loading NASA IMERG satellite rain…", max_entries=32)
def imerg_rain(date: str):
    from twin.national.data import load_imerg

    return load_imerg(date)


@st.cache_data(show_spinner="Blending observations into the forecast…", max_entries=32)
def assimilation_demo(date: str, var: str, sigma_b: float, sigma_o: float, L_cells: float, satellite: bool = False):
    """Background = day +1 forecast issued the day before; truth = IMD on `date`.

    satellite=True: observations = IMERG rain everywhere (independent of IMD), scored on every land cell.
    Otherwise: IMD itself on a 1° lattice, scored only on the cells left out.
    """
    from twin.national.assimilate import oi_gridded

    xb = lead_slice(nat_forecast(date, prev=True)[var], 1).mean("member").drop_vars(["lead", "time"], errors="ignore")
    truth = nat_state(date)[var].isel(time=-1).drop_vars("time", errors="ignore")
    if satellite:
        y = imerg_rain(date).drop_vars("time", errors="ignore")
        y = y.assign_coords(lat=truth["lat"], lon=truth["lon"])  # same 0.25° grid; avoid float-label mismatch
        used = np.isfinite(y.values)
        held = np.isfinite(truth.values) & np.isfinite(xb.values)
    else:
        lattice = np.zeros(truth.shape, bool)
        lattice[::4, ::4] = True  # 0.25° grid -> every 4th cell = 1° lattice
        y = truth.where(lattice)
        used = lattice & np.isfinite(truth.values)
        held = ~lattice & np.isfinite(truth.values) & np.isfinite(xb.values)
    xa = oi_gridded(xb, y, sigma_b, sigma_o, L_cells)
    mae_b = float(np.abs(xb.values - truth.values)[held].mean())
    mae_a = float(np.abs(xa.values - truth.values)[held].mean())
    return xb, xa, truth, mae_b, mae_a, int(used.sum())


# ====================================================================== 2. City Flood Twin
def flood_deck(z, layers, scale, vmax, min_visible, hotspots=None, spots=None, height=560):
    import pydeck as pdk

    zc, s = ui.coarsen(z, 1200)
    west, north = layers.transform.c, layers.transform.f
    east = west + layers.transform.a * zc.shape[1] * s
    south = north + layers.transform.e * zc.shape[0] * s
    # pdk.types.String: otherwise pydeck parses the "data:..." URL as a JS expression and the map errors
    deck_layers = [
        pdk.Layer(
            "BitmapLayer",
            image=pdk.types.String(ui.png_data_url(zc, scale, 0, vmax, min_visible)),
            bounds=[west, south, east, north],
        )
    ]
    tip = None
    if hotspots is not None and len(hotspots):
        h = pd.DataFrame(hotspots.drop(columns="geometry")).head(80)  # biggest first; small ones clutter the map
        h["r"] = np.sqrt(h["area_ha"].astype(float) * 1e4 / np.pi).clip(lower=60)
        h["label"] = h["nearest_asset"].fillna("unnamed area").astype(str)
        h["area_txt"] = h["area_ha"].map(lambda a: f"{a:,.0f}")
        h["chance_txt"] = h["max_prob"].map(lambda p: f"{p:.0%}")
        deck_layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=h,
                get_position=["lon", "lat"],
                get_radius="r",
                stroked=True,
                filled=False,
                get_line_color=[246, 166, 35, 230],
                line_width_min_pixels=2,
                pickable=True,
            )
        )
        tip = {"text": "Hotspot near {label}\n{area_txt} ha, peak chance {chance_txt}"}
    if spots is not None and len(spots):
        deck_layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=spots,
                get_position=["lon", "lat"],
                get_radius=90,
                radius_min_pixels=3,
                get_fill_color="c",
                pickable=True,
            )
        )
        tip = {"text": "{label}"}
    return pdk.Deck(
        layers=deck_layers,
        map_provider="carto",
        map_style="dark",
        tooltip=tip,
        initial_view_state=pdk.ViewState(latitude=BLR_CENTRE[0], longitude=BLR_CENTRE[1], zoom=10.2),
    )


def flood_case_label(req) -> str:
    return "the real storm of 5 Sept 2022" if req is None else f"{req[0]:g} mm of rain in {req[1]:g} h"


def tab_city_flood():
    ui.intro(
        "Where Bengaluru floods for a given storm, street by street: the chance of water deeper than 0.3 m, "
        "from 30 model runs on real terrain, land cover, lakes and storm drains."
    )
    ss.setdefault("flood_req", None)
    ss.setdefault("flood_design", None)  # last design storm that ran: (rain mm, hours)
    case = (
        st.segmented_control(
            "Storm",
            ["event", "design"],
            key="flood_case",
            default="event",
            format_func={"event": "Real storm: 5 Sept 2022", "design": "Your own storm"}.get,
        )
        or "event"
    )
    ss.flood_req = None if case == "event" else ss.flood_design
    if case == "design":
        with st.form("flood_form", border=False):
            c1, c2, c3 = st.columns([2, 2, 1])
            rain = c1.slider("Storm rain (mm)", 10, 300, 130, 10, key="flood_rain")
            dur = c2.slider("Storm duration (hours)", 1, 72, 4, 1, key="flood_dur")
            c3.write("")
            go_ = c3.form_submit_button("Run flood model", type="primary", width="stretch")
        if go_:
            with st.spinner(f"Running 30 flood simulations for {rain} mm in {dur} h (about a minute)…"):
                if ui.guard("Flood ensemble", flood_result, float(rain), float(dur)) is not None:
                    ss.flood_req = ss.flood_design = (float(rain), float(dur))
        if ss.flood_req is None:
            st.caption("Set the storm and press Run. Example: 130 mm in 4 h is a severe Bengaluru cloudburst.")
            return

    req = ss.flood_req
    layers = ui.guard("Bengaluru land layers", city_layers)
    if layers is None:
        return
    with st.spinner("Loading the flood result…"):
        out = ui.guard("Flood ensemble", flood_result, *(req or (None, None)))
    if out is None:
        return
    prob, depth = out
    hot = ui.guard("Hotspot clusters", flood_hotspots, *(req or (None, None)), calm="")
    ha = layers.cell_area_m2 / 1e4
    likely = np.nansum(prob >= 0.5) * ha
    if req is None:
        ev = quiet(event_summary) or {}
        rain_kpi = dict(
            label="Rain (IMD, night of 4–5 Sept 2022)",
            value=fmt(ev.get("imd_rain_city_mean_mm"), 0),
            unit="mm",
            sub=f"City average, up to {fmt(ev.get('imd_rain_city_max_mm'), 0)} mm; "
            f"about {fmt(ev.get('duration_h', 4), 0)} h",
        )
    else:
        rain_kpi = dict(label="Storm", value=fmt(req[0], 0), unit="mm", sub=f"Over {fmt(req[1], 0)} hours")
    ui.kpi_row(
        [
            rain_kpi,
            dict(
                label="Likely flooded area",
                value=fmt(likely, 0),
                unit="ha",
                sub="Chance of > 0.3 m water ≥ 50 %",
                tone="danger",
            ),
            dict(
                label="Share of the city grid",
                value=fmt(100 * likely / (prob.size * ha), 1),
                unit="%",
                sub="Of the mapped Bengaluru area",
            ),
            dict(
                label="Flood hotspots",
                value=f"{len(hot):,}" if hot is not None else "–",
                sub="Flooded patches of 1 ha or more",
                tone="saffron",
            ),
        ]
    )
    st.write("")
    show = (
        st.segmented_control("Show", ["Flood chance", "Water depth"], default="Flood chance", key="flood_show")
        or "Flood chance"
    )
    if show == "Flood chance":
        z, vmax, unit, floor = prob, 1.0, "chance", 0.05
    else:
        z, vmax, unit, floor = (
            depth,
            max(float(np.nanpercentile(depth[depth > 0], 99)) if np.any(depth > 0) else 1.0, 0.3),
            "m",
            0.02,
        )
    offline = ui.DEV and st.toggle("Offline map (no basemap tiles)", value=False, key="flood_offline")
    if offline:
        chart(
            raster_map(z, layers, ui.FLOOD, unit, zmin=0, zmax=vmax, hide_below=floor, height=560), "flood_offline_map"
        )
    else:
        st.pydeck_chart(flood_deck(z, layers, ui.FLOOD, vmax, floor, hot), height=560)
    legend = "light cyan = low, deep blue = high" + (" chance" if show == "Flood chance" else f" (0 to {vmax:.1f} m)")
    st.caption(
        f"Showing {flood_case_label(req)}. Colour: {legend}. Orange rings: the largest hotspots "
        "(hover for the nearest hospital, school or underpass). Basemap © CARTO, © OpenStreetMap contributors."
    )


# ====================================================================== 3. Decision Lab
@st.cache_data(max_entries=4)
def lab_base_weather():
    """Bengaluru base weather for LAB_DATE: IMD max temperature, ERA5 wind, mixing height, afternoon humidity."""
    tmax = quiet(imd_point, "tmax", LAB_DATE, *BLR_CENTRE)
    era = quiet(era5_day, "blr", LAB_DATE)
    return tmax, era


def lab_sliders(layers, era):
    """Sliders -> (edits, forcing overrides)."""
    w, land_col, a = st.columns(3)
    with w:
        st.markdown("**Weather**")
        rain = st.slider("Storm rain (mm)", 10, 300, 130, 10, key="lab_rain")
        dur = st.slider("Storm duration (hours)", 1, 72, 4, key="lab_dur")
        d_t = st.slider(
            "Warmer air (°C)",
            0.0,
            5.0,
            0.0,
            0.5,
            key="lab_dt",
            format="+%.1f",
            help="Added to the IMD max temperature of the base day.",
        )
    with land_col:
        st.markdown("**Land**")
        lakes = []
        if layers is not None and len(layers.lakes):
            opts = layers.lakes.sort_values("name")
            names = opts.set_index("id")["name"]
            lakes = st.multiselect(
                "Fill and build over lakes",
                opts["id"].tolist(),
                key="lab_lakes",
                format_func=lambda i: str(names.get(i) or f"Lake #{i}"),
                placeholder="e.g. Bellandur Lake",
            )
        cut = st.slider(
            "Narrow all storm drains (%)",
            0,
            80,
            0,
            key="lab_cut",
            help="Silt, encroachment or debris: every mapped drain loses this share of its width.",
        )
        built = st.slider("More concrete (% of open ground)", 0, 50, 0, key="lab_built")
        ndvi = st.slider(
            "Plant trees (greenness added)",
            0.0,
            0.6,
            0.0,
            0.05,
            key="lab_ndvi",
            help="Added to the satellite greenness index (NDVI) across the city.",
        )
        alb = st.slider(
            "Cool roofs (reflectivity added)",
            0.0,
            0.6,
            0.0,
            0.05,
            key="lab_alb",
            help="Added to roof albedo on built-up cells: white or reflective roofs.",
        )
    with a:
        st.markdown("**Air** (for factories and fires)")
        ws, wd, bl = (era[0], era[1], era[2] or 1000.0) if era else (3.0, 270.0, 1000.0)
        speed = st.slider("Wind speed (m/s)", 0.5, 10.0, float(np.clip(round(ws * 2) / 2, 0.5, 10)), 0.5, key="lab_ws")
        wdir = st.slider(
            "Wind from (degrees)",
            0,
            355,
            int(round(wd / 5) * 5) % 360,
            5,
            key="lab_wd",
            help="0 = from the north, 90 = east, 270 = west.",
        )
        blh = st.slider(
            "Mixing height (m)",
            200,
            2000,
            int(np.clip(round(bl / 50) * 50, 200, 2000)),
            50,
            key="lab_blh",
            help="Depth of the air layer smoke mixes into. Low at night, high on sunny afternoons.",
        )
        if era:
            st.caption(f"Wind and afternoon mixing height start at ERA5 values for {pd.Timestamp(LAB_DATE):%d %b %Y}.")

    edits = []
    if d_t:
        # tmax only: it is the temperature the heat engine uses, and the only one the base forcing carries
        edits.append({"target": "forcing", "var": "tmax", "op": "add", "value": d_t})
    if ndvi:
        edits.append({"type": "plant_trees", "ndvi_add": ndvi, "geom": BLR_POLY})
    if alb:
        edits.append({"type": "cool_roof", "albedo_add": alb})
    if built:
        edits.append({"type": "add_impervious", "pct": built})
    if cut:
        edits.append({"type": "narrow_drain", "pct": cut, "geom": BLR_POLY})
    edits += [{"type": "remove_lake", "id": int(i), "replace_with": "built"} for i in lakes]
    forcing = {
        "rain_mm": float(rain),
        "duration_h": float(dur),
        "wind": {"speed": speed, "dir_deg": float(wdir)},
        "blh": float(blh),
    }
    return edits, forcing


DRAW_ACTIONS = {
    "Build housing": {"type": "build", "kind": "residential"},
    "Build a factory": {"type": "build", "kind": "factory"},
    "Build a road": {"type": "build", "kind": "road"},
    "Plant trees": {"type": "plant_trees"},
    "Burn (fire)": {"type": "burn"},
    "Fill the lake under it": {"type": "remove_lake"},
}


@st.cache_data
def big_lakes_geojson(n: int = 400) -> str:
    """The n largest lakes as GeoJSON: enough to aim at, light enough for the browser."""
    lk = city_layers().lakes
    area = lk.to_crs(lk.estimate_utm_crs()).area
    return lk.assign(a=area.values).nlargest(n, "a")[["name", "geometry"]].to_json()


def lab_draw(layers):
    import folium
    from folium.plugins import Draw
    from streamlit_folium import st_folium

    col_map, col_act = st.columns([3, 1.3])
    with col_map:
        m = dark_map(BLR_CENTRE, 12)
        if layers is not None:
            folium.GeoJson(
                big_lakes_geojson(),
                name="Lakes",
                tooltip=folium.GeoJsonTooltip(["name"]),
                style_function=lambda _: {"color": ui.CYAN, "weight": 1, "fillOpacity": 0.25},
            ).add_to(m)
        Draw(
            draw_options={
                "polyline": False,
                "circle": False,
                "circlemarker": False,
                "marker": False,
                "polygon": {"shapeOptions": {"color": ui.SAFFRON}},
                "rectangle": {"shapeOptions": {"color": ui.SAFFRON}},
            },
            edit_options={"edit": False},
        ).add_to(m)
        out = st_folium(
            m, height=460, use_container_width=True, returned_objects=["last_active_drawing"], key="lab_map"
        )
    geom = ((out or {}).get("last_active_drawing") or {}).get("geometry")
    with col_act:
        if not geom:
            st.markdown(
                "Use the square or polygon tool (top left of the map) to outline an area, "
                "then choose what happens there. Lakes are outlined in cyan."
            )
            return
        action = st.radio("What happens in this area?", list(DRAW_ACTIONS), key="lab_action")
        e = dict(DRAW_ACTIONS[action])
        if e["type"] == "build" and e["kind"] == "factory":
            e["pm25_kg_h"] = st.number_input("Smoke from the factory (kg PM2.5 per hour)", 0.0, 500.0, 5.0, 0.5)
        if e["type"] == "plant_trees":
            e["ndvi_add"] = st.slider("Greenness added", 0.05, 0.6, 0.3, 0.05)
        if e["type"] == "burn":
            e["fuel"] = st.selectbox("Fuel", ["forest", "rice_straw"], format_func=lambda f: f.replace("_", " "))
            area = st.number_input("Fire area (ha, 0 = the drawn area)", 0, 50000, 0, 100)
            if area:
                e["area_ha"] = float(area)
        new = []
        if e["type"] == "remove_lake":
            if layers is not None:
                from shapely.geometry import shape

                hit = layers.lakes[layers.lakes.intersects(shape(geom))]
                st.caption(
                    f"Lakes under the area: {', '.join(map(str, hit['name'].fillna('unnamed')))}"
                    if len(hit)
                    else "No mapped lake under this area."
                )
                new = [{"type": "remove_lake", "id": int(i), "replace_with": "built"} for i in hit["id"]]
        else:
            new = [{**e, "geom": geom}]
        if st.button("Add to scenario", type="primary", disabled=not new, key="lab_add_draw"):
            ss.lab_edits += [{"src": "map", "edit": x} for x in new]
            st.toast(f"Added: {action.lower()}")


TEXT_DOWN = "Text input is unavailable right now — use the sliders or draw on the map."


def lab_text():
    st.markdown(
        "Describe the change in plain English. A language model only turns your words into "
        "the same edits the sliders make; the twin's own engines do every calculation."
    )
    txt = st.text_area(
        "What-if",
        placeholder="Fill Bellandur lake and make it rain 150 mm in 6 hours",
        key="lab_text",
        label_visibility="collapsed",
    )
    if st.button("Turn into edits", disabled=not txt.strip(), key="lab_parse"):
        with st.spinner("Reading your what-if…"):
            try:
                from twin import scenario

                ss.lab_parsed = scenario.parse_text(txt)
                ss.lab_parse_err = None
                ss.lab_parse_model = scenario.parse_text.last_model
            except Exception as err:  # noqa: BLE001 - 401, network, refusal: sliders and map still work
                ss.lab_parse_err = f"{type(err).__name__}: {err}"
                ss.lab_parsed = []
    if ss.get("lab_parse_err"):
        st.info(TEXT_DOWN)
        if ui.DEV:
            st.code(ss.lab_parse_err, language=None)
    if not ss.get("lab_parsed"):
        return
    if ui.DEV and ss.get("lab_parse_model"):
        st.caption(f"Parsed by {ss.lab_parse_model}")
    rows = pd.DataFrame(
        {
            "keep": [not e.get("rejected") for e in ss.lab_parsed],
            "edit": [describe(e) for e in ss.lab_parsed],
            "problem": [e.get("rejected") or "" for e in ss.lab_parsed],
        }
    )
    cfg = {
        "keep": st.column_config.CheckboxColumn("Use", width="small"),
        "edit": st.column_config.TextColumn("Change"),
        "problem": st.column_config.TextColumn("Needs attention"),
    }
    if ui.DEV:  # raw JSON stays editable for the team
        rows["json"] = [
            json.dumps({k: v for k, v in e.items() if k != "rejected"}, ensure_ascii=False, default=str)
            for e in ss.lab_parsed
        ]
        cfg["json"] = st.column_config.TextColumn("Edit (JSON, editable)", width="large")
    edited = st.data_editor(
        rows, hide_index=True, width="stretch", key="lab_parsed_editor", disabled=["edit", "problem"], column_config=cfg
    )
    if st.button("Confirm and add to scenario", type="primary", key="lab_confirm"):
        added = 0
        for i, r in edited[edited["keep"]].iterrows():
            try:
                e = (
                    json.loads(r["json"])
                    if "json" in r
                    else {k: v for k, v in ss.lab_parsed[i].items() if k != "rejected"}
                )
            except json.JSONDecodeError as err:
                st.error(f"Not valid JSON, skipped: {r['json'][:80]} ({err.msg})")
                continue
            ss.lab_edits.append({"src": "text", "edit": e})
            added += 1
        ss.lab_parsed = []
        st.toast(f"Added {added} change(s)")
        st.rerun()


def validate_edits(edits):
    from twin import scenario

    return scenario.validate(edits)


def run_scenario(edits, base):
    from twin import scenario

    return scenario.run(edits, base)


def tab_decision_lab():
    ss.setdefault("lab_edits", [])
    ss.setdefault("lab_runs", {})
    ss.setdefault("lab_parsed", [])
    ui.intro(
        "Test a decision before anyone builds, burns or drains: change Bengaluru's land or weather, run the "
        "twin, and see the change in flooding, heat, greenness and smoke against today's city."
    )

    layers = ui.guard("Bengaluru land layers", city_layers)
    if layers is None:
        return
    tmax, era = lab_base_weather()

    t1, t2, t3 = st.tabs(["Sliders", "Draw on map", "Describe in words"])
    with t1:
        slider_edits, forcing = lab_sliders(layers, era)
    with t2:
        lab_draw(layers)
    with t3:
        lab_text()
    if tmax is not None:
        forcing["tmax"] = tmax
    if era and era[3] is not None:
        forcing["rh"] = era[3]

    ui.section("Your scenario", "Slider changes follow the sliders. Map and text changes stay until you remove them.")
    ui.chips([(describe(e), edit_kind(e)) for e in slider_edits])
    keep = [True] * len(ss.lab_edits)
    if ss.lab_edits:
        df = pd.DataFrame(
            {
                "keep": True,
                "from": [x["src"] for x in ss.lab_edits],
                "edit": [describe(x["edit"]) for x in ss.lab_edits],
            }
        )
        ed = st.data_editor(
            df,
            hide_index=True,
            width="stretch",
            disabled=["from", "edit"],
            key="lab_edit_table",
            column_config={
                "keep": st.column_config.CheckboxColumn("Use", width="small"),
                "from": st.column_config.TextColumn("From", width="small"),
                "edit": st.column_config.TextColumn("Change"),
            },
        )
        keep = ed["keep"].tolist()
        if st.button("Remove map and text changes", key="lab_clear"):
            ss.lab_edits = []
            st.rerun()
    edits = slider_edits + [x["edit"] for x, k in zip(ss.lab_edits, keep, strict=False) if k]
    if not edits:
        st.caption(
            f"No changes yet: running now shows today's city under {forcing['rain_mm']:g} mm "
            f"in {forcing['duration_h']:g} h."
        )

    val = ui.guard("Scenario validator", validate_edits, edits, calm="")
    if val is not None and val[1]:
        ui.section("Changes the twin will not make", "It does not guess at these.")
        show_rejected(val[1])

    c1, c2, _ = st.columns([1, 1.2, 3])
    slot = c1.segmented_control("Save result as", ["A", "B"], default="A", key="lab_slot") or "A"
    c2.write("")
    go_ = c2.button("Run scenario", type="primary", key="lab_run", width="stretch")
    if go_:
        base = {
            "layers": layers,
            "hydro": ui.guard("Drainage preparation", city_hydro, calm=""),
            "forcing": forcing,
            "fires": None,
            "ensemble_n": 30,
        }
        base_key = json.dumps(forcing, sort_keys=True, default=str)
        with st.spinner("Running flood (30 runs), heat, greenness and smoke engines — about a minute…"):
            if ss.get("lab_baseline_key") != base_key:
                b = ui.guard("Baseline run", run_scenario, [], base, calm="The run could not finish. Try again.")
                if b is None:
                    return
                ss.lab_baseline, ss.lab_baseline_key = b, base_key
            res = ui.guard("Scenario run", run_scenario, edits, base, calm="The run could not finish. Try again.")
        if res is not None:
            ss.lab_runs[slot] = {"res": res, "edits": [describe(e) for e in edits], "baseline": ss.lab_baseline}

    if not ss.lab_runs:
        return
    if {"A", "B"} <= set(ss.lab_runs):
        shown = st.segmented_control("Show", ["A", "B", "A vs B"], default="A vs B", key="lab_show") or "A vs B"
    else:
        shown = next(iter(ss.lab_runs))
    if shown == "A vs B":
        render_compare(ss.lab_runs["A"]["res"], ss.lab_runs["B"]["res"])
    else:
        render_run(ss.lab_runs[shown], shown)


IMPACT = {
    "flooded_ha": ("Flooded area (> 0.3 m)", "ha", 0),
    "hotspots": ("Flood hotspots", "", 0),
    "mean_lst_delta_c": ("Mean surface temperature change", "°C", 2),
    "max_pm25": ("Peak added smoke PM2.5", "µg/m³", 0),
    "heat_index": ("Feels-like temperature (heat index)", "°C", 1),
}
DIFF_TITLE = {
    "flood_depth": ("Water depth change", "m"),
    "flood_prob": ("Flood chance change", ""),
    "heat_lst_delta": ("Surface temperature change", "°C"),
    "vegetation_ndvi_delta": ("Greenness change", ""),
}


def heat_index_of(run) -> float:
    """Mean heat index of a run; computed from its forcing when the heat engine did not report one."""
    hi = (run.get("heat") or {}).get("heat_index")
    if hi is None:
        f = run.get("forcing") or {}
        if "tmax" not in f or "rh" not in f:
            return np.nan
        from twin import heat

        hi = heat.heat_index(f["tmax"], f["rh"])
    return float(np.nanmean(hi))


def impact_table(a, b, a_name, b_name):
    from twin import scenario

    t = scenario.compare(a, b)["table"].set_index("metric")
    t.loc["heat_index"] = [heat_index_of(a), heat_index_of(b), heat_index_of(b) - heat_index_of(a)]
    if "mean_lst_delta_c" in t.index:  # a change vs today: missing means no change
        r = t.loc["mean_lst_delta_c", ["A", "B"]].astype(float)
        if r.notna().any():
            r = r.fillna(0.0)
            t.loc["mean_lst_delta_c"] = [r["A"], r["B"], r["B"] - r["A"]]
    rows = []
    for k, (lab, unit, d) in IMPACT.items():
        if k in t.index and (np.isfinite(t.loc[k, "A"]) or np.isfinite(t.loc[k, "B"])):
            r = t.loc[k]
            rows.append(
                {
                    "Measure": lab + (f" ({unit})" if unit else ""),
                    a_name: fmt(r["A"], d),
                    b_name: fmt(r["B"], d),
                    "Change": ("+" if r["delta"] > 0 else "") + fmt(r["delta"], d),
                }
            )
    return t, pd.DataFrame(rows)


def render_run(run, slot):
    res, base = run["res"], run["baseline"]
    ui.section(f"Result {slot}: what changes", "Compared with today's city under the same weather.")
    ui.chips([(e, "other") for e in run["edits"]] or [("No changes: baseline", "other")])
    t, table = impact_table(base, res, "Today", f"Scenario {slot}")
    items = []
    for k in ("flooded_ha", "hotspots", "heat_index", "max_pm25"):
        lab, unit, d = IMPACT[k]
        if k in t.index and np.isfinite(t.loc[k, "B"]):
            delta = t.loc[k, "delta"]
            sub = (
                f"Today {fmt(t.loc[k, 'A'], d)} {unit}, change {'+' if delta >= 0 else ''}{fmt(delta, d)}"
                if np.isfinite(t.loc[k, "A"])
                else "Not present today"
            )
            items.append(
                dict(
                    label=lab,
                    value=fmt(t.loc[k, "B"], d),
                    unit=unit,
                    sub=sub,
                    tone="danger" if np.isfinite(delta) and delta > 0 else "cyan",
                )
            )
    if items:
        ui.kpi_row(items)
    notes = condensed_notes(res.get("notes") or [])
    if notes:
        ui.notes(notes[:5])
        if len(notes) > 5:
            with st.expander(f"All {len(notes)} notes from the engines"):
                ui.notes(notes[5:])
    if res.get("rejected"):
        show_rejected(res["rejected"])

    from twin import scenario

    cmp = scenario.compare(base, res)
    layers = res["layers"]
    fl_a, fl_b = res.get("flood"), base.get("flood")
    if fl_a and fl_b:
        vmax = max(float(np.nanpercentile(fl_b["depth"], 99.5)), 0.3)
        c1, c2, c3 = st.columns(3)
        with c1:
            chart(
                raster_map(
                    fl_b["depth"], layers, ui.FLOOD, "m", "Today: water depth", 0, vmax, hide_below=0.02, height=400
                ),
                "lab_fb",
            )
        with c2:
            chart(
                raster_map(
                    fl_a["depth"],
                    layers,
                    ui.FLOOD,
                    "m",
                    f"Scenario {slot}: water depth",
                    0,
                    vmax,
                    hide_below=0.02,
                    height=400,
                ),
                "lab_fa",
            )
        with c3:
            diff = cmp["maps"].get("flood_depth")
            if diff is not None:
                lim = max(float(np.nanpercentile(np.abs(diff), 99.5)), 0.05)
                chart(
                    raster_map(
                        diff, layers, ui.DELTA, "m", "Change (red = deeper)", -lim, lim, 0, how="mean", height=400
                    ),
                    "lab_fd",
                )
    heat, veg, smk = res.get("heat") or {}, res.get("vegetation") or {}, res.get("smoke") or {}
    extra = []
    if heat.get("lst_delta") is not None:
        extra.append(("Surface temperature change", heat["lst_delta"], ui.DELTA, "°C"))
    if veg.get("ndvi_delta") is not None:
        extra.append(("Greenness change (NDVI)", veg["ndvi_delta"], ui.NDVI, ""))
    if smk.get("pm25") is not None:
        if float(smk["pm25"].max()) >= 1:
            extra.append(("smoke", smk["pm25"], None, "µg/m³"))
        else:
            st.caption("The smoke model ran, but the added PM2.5 stays below 1 µg/m³ everywhere.")
    cols = st.columns(len(extra)) if extra else []
    for col, (title, z, scale, unit) in zip(cols, extra, strict=False):
        with col:
            if title == "smoke":
                chart(
                    da_map(
                        z.max("time").where(lambda x: x >= 1),
                        ui.PM25_SCALE,
                        unit,
                        "Peak added smoke PM2.5",
                        zmin=0,
                        zmax=ui.PM25_BREAKS[-1],
                        height=400,
                    ),
                    "lab_smk",
                )
                continue
            lim = max(float(np.nanpercentile(np.abs(z), 99.5)), 0.01)
            chart(raster_map(z, layers, scale, unit, title, -lim, lim, 0, how="mean", height=400), f"lab_x{title}")
    st.markdown("**Impact table**")
    st.dataframe(table, hide_index=True, width="stretch")
    fl_assets = (fl_a or {}).get("assets")
    if fl_assets is not None and len(fl_assets):
        with st.expander(
            f"Assets ranked by flood chance in this scenario ({int((fl_assets['prob'] > 0).sum()):,} at risk)"
        ):
            st.dataframe(assets_view(fl_assets), hide_index=True, width="stretch", column_config=ASSET_COLS)


def render_compare(a, b):
    from twin import scenario

    ui.section("Scenario A vs B", "B minus A, same weather. Red = B is worse.")
    _, table = impact_table(a, b, "Scenario A", "Scenario B")
    st.dataframe(table, hide_index=True, width="stretch")
    cmp = scenario.compare(a, b)
    maps = [(k, v) for k, v in cmp["maps"].items() if k in DIFF_TITLE and np.nanmax(np.abs(v)) > 0][:3]
    if not maps:
        st.caption("A and B give the same maps.")
        return
    cols = st.columns(len(maps))
    for col, (k, z) in zip(cols, maps, strict=False):
        lim = max(float(np.nanpercentile(np.abs(z), 99.5)), 0.01)
        title, unit = DIFF_TITLE[k]
        with col:
            chart(raster_map(z, a["layers"], ui.DELTA, unit, title, -lim, lim, 0, how="mean", height=400), f"cmp_{k}")


# ====================================================================== 4. Smoke & Fire
SMOKE = {
    "punjab_delhi": {
        "label": "Punjab to Delhi: crop-residue fires",
        "fuel": "rice_straw",
        "fire": (75.84, 30.25),
        "receptors": {"Delhi": (77.21, 28.61), "Chandigarh": (76.78, 30.73)},
        "dates": (Date(2024, 10, 15), Date(2024, 11, 30)),
        "default": Date(2024, 11, 1),
    },
    "uttarakhand": {
        "label": "Uttarakhand: forest fires",
        "fuel": "forest",
        "fire": (79.45, 29.38),
        "receptors": {"Haldwani": (79.51, 29.22), "Dehradun": (78.03, 30.32)},
        "dates": (Date(2024, 4, 1), Date(2024, 5, 31)),
        "default": Date(2024, 5, 1),
    },
}


def tab_smoke():
    ui.intro(
        "Follow smoke from real satellite-detected fires (or a fire you place) to the cities downwind, "
        "and see why the same smoke is far worse on a calm winter night."
    )
    region = (
        st.segmented_control(
            "Case", list(SMOKE), default="punjab_delhi", format_func=lambda r: SMOKE[r]["label"], key="smoke_region"
        )
        or "punjab_delhi"
    )
    cfg = SMOKE[region]
    left, right = st.columns([1.1, 2])
    with left:
        lo_d, hi_d = cfg["dates"]
        d = st.date_input(
            "Date",
            value=cfg["default"],
            min_value=lo_d,
            max_value=hi_d,
            key=f"smoke_date_{region}",
            help="Fires from this day and the day before.",
        )
        date = d.isoformat()
        src_mode = st.radio(
            "Fires",
            ["Satellite fire detections (NASA FIRMS)", "Place a fire yourself"],
            key="smoke_src",
            horizontal=False,
        )
        sources = None
        if src_mode.startswith("Satellite"):
            with st.spinner("Loading NASA FIRMS fire detections…"):
                df = ui.guard("FIRMS fire points", firms_points, region, date)
            if df is not None:
                if len(df):
                    from twin import smoke

                    sources = smoke.firms_to_sources(df)
                    st.caption(
                        f"{len(df):,} fire detections (VIIRS) on {d - pd.Timedelta(days=1):%d %b} and {d:%d %b}."
                    )
                else:
                    st.info("No fires detected in this region on these days. Pick another date or place a fire.")
        else:
            sources = smoke_user_fire(region, cfg)
        era = quiet(era5_day, region, date)
        ws, wd, bl = (era[0], era[1], era[2] or 1000.0) if era else (3.0, 315.0, 1000.0)
        st.markdown("**Weather for the run**")
        speed = st.slider(
            "Wind speed (m/s)",
            0.5,
            10.0,
            float(np.clip(round(ws * 2) / 2, 0.5, 10)),
            0.5,
            key=f"smoke_ws_{region}_{date}",
        )
        wdir = st.slider(
            "Wind from (degrees)",
            0,
            355,
            int(round(wd / 5) * 5) % 360,
            5,
            key=f"smoke_wd_{region}_{date}",
            help="0 = from the north, 270 = from the west, 315 = from the north-west.",
        )
        blh = st.slider(
            "Mixing height (m)",
            200,
            2000,
            int(np.clip(round(bl / 50) * 50, 200, 2000)),
            50,
            key=f"smoke_blh_{region}_{date}",
            help="Depth of the air layer smoke mixes into. Winter nights: 200–400 m. Sunny afternoons: 1,500 m+.",
        )
        if era:
            st.caption(
                f"Weather starts at ERA5 values for {d:%d %b %Y} (wind: daily average"
                + ("; mixing height: afternoon)." if era[2] else "). Mixing height: typical afternoon value.")
            )
        c1, c2 = st.columns(2)
        hours = c1.selectbox("Run length", [24, 48], index=1, format_func=lambda h: f"{h} hours", key="smoke_hours")
        receptor = c2.selectbox("Watch city", list(cfg["receptors"]), key=f"smoke_rec_{region}")
        if st.button("Run smoke model", type="primary", disabled=not sources, width="stretch", key="smoke_run"):
            ss.smoke_req = dict(
                sources_json=json.dumps(sources, default=str),
                speed=speed,
                dir_deg=float(wdir),
                blh=float(blh),
                region=region,
                hours=int(hours),
            )
    with right:
        req = ss.get("smoke_req")
        if not req or req["region"] != region:
            ui.pending("Choose the fires and the weather on the left, then press Run smoke model.")
            return
        pm = ui.guard("Smoke engine", smoke_run, **req)
        if pm is None:
            return
        smoke_views(pm, req, cfg["receptors"][receptor], receptor)


def smoke_user_fire(region, cfg):
    import folium
    from streamlit_folium import st_folium

    klon, klat = f"fire_lon_{region}", f"fire_lat_{region}"
    ss.setdefault(klon, cfg["fire"][0])
    ss.setdefault(klat, cfg["fire"][1])
    lo, la, hi, ha = C.BBOX[region]
    m = dark_map([(la + ha) / 2, (lo + hi) / 2], 7)
    folium.CircleMarker([ss[klat], ss[klon]], radius=8, color=ui.SAFFRON, fill=True).add_to(m)
    out = st_folium(
        m, height=260, use_container_width=True, returned_objects=["last_clicked"], key=f"fire_map_{region}"
    )
    click = (out or {}).get("last_clicked")
    if click and click != ss.get(f"fire_click_{region}"):
        ss[f"fire_click_{region}"] = click
        ss[klon] = float(np.clip(round(click["lng"], 3), lo, hi))
        ss[klat] = float(np.clip(round(click["lat"], 3), la, ha))
        st.rerun()
    st.caption(f"Fire at {ss[klat]:.2f}°N, {ss[klon]:.2f}°E. Click the map to move it.")
    from twin import smoke

    fuels = list(smoke.PRESETS)
    c1, c2 = st.columns(2)
    fuel = c1.selectbox(
        "Fuel",
        fuels,
        index=fuels.index(cfg["fuel"]) if cfg["fuel"] in fuels else 0,
        format_func=lambda f: f.replace("_", " ").capitalize(),
        key=f"fire_fuel_{region}",
    )
    burn_h = c2.slider("Burning time (h)", 1, 24, 6, key=f"fire_hours_{region}")
    area = st.slider("Fire area (ha)", 0, 50000, 5000, 500, key=f"fire_area_{region}")
    if not area:
        return None
    kg = smoke.fire_emission_kg(area, **smoke.PRESETS[fuel])
    st.caption(f"Emits {kg:,.0f} kg of PM2.5 (area × fuel load × share burned × emission factor).")
    return [{"lon": ss[klon], "lat": ss[klat], "pm25_kg": float(kg), "start_h": 0, "duration_h": float(burn_h)}]


def smoke_views(pm, req, rec_ll, receptor):
    import plotly.express as px

    from twin import smoke

    at = lambda da: float(da.sel(lon=rec_ll[0], lat=rec_ll[1], method="nearest").mean("time"))  # noqa: E731
    night = ui.guard("Winter-night run", smoke_run, **{**req, "blh": 300.0}, calm="") if req["blh"] > 300 else None
    c_day = at(pm)
    misses = c_day < 0.5
    items = [
        dict(
            label=f"Added smoke at {receptor}",
            value=fmt(c_day, 0),
            unit="µg/m³",
            sub=(
                f"The plume misses {receptor} with this wind. Try another wind direction."
                if misses
                else f"PM2.5, mean over {req['hours']} h, mixing height {req['blh']:,.0f} m"
            ),
            tone="saffron" if misses else "cyan",
        ),
        dict(label="Peak anywhere", value=fmt(float(pm.max()), 0), unit="µg/m³", sub="Highest hourly value"),
    ]
    if night is not None:
        # at the watched city if the plume reaches it, else the regional peak
        a, b = (c_day, at(night)) if not misses else (float(pm.max()), float(night.max()))
        where = receptor if not misses else "the peak"
        items.append(
            dict(
                label="Same smoke, shallow night air",
                value=f"×{fmt(b / a, 1)}" if a > 0 else "–",
                sub=f"At {where}, mixing height {req['blh']:,.0f} → 300 m: {fmt(a, 0)} → {fmt(b, 0)} µg/m³",
                tone="danger",
            )
        )
    ui.kpi_row(items)
    if night is not None:
        st.caption(
            "Same fires, same wind. A shallow night-time air layer squeezes the smoke into less air, "
            "so the concentration rises roughly in proportion."
        )

    step = max(1, pm.sizes["time"] // 24)
    frames = pm.isel(time=slice(None, None, step))
    z = frames.where(frames >= 1).values
    fig = px.imshow(
        z,
        x=pm["lon"].values,
        y=pm["lat"].values,
        animation_frame=0,
        origin="lower",
        # continuous scale: fire-only increments are mostly inside the first AQI band
        color_continuous_scale="Plasma",
        range_color=(0, max(10.0, float(np.nanpercentile(z, 99.5)))),
        aspect="equal",
        labels={"color": "µg/m³"},
    )
    hours = [str(t) for t in frames["time"].values]
    for s, h in zip(fig.layout.sliders[0].steps, hours, strict=False):
        s.label = f"+{h} h" if h.isdigit() else h[:16]
    fig.layout.sliders[0].currentvalue = dict(prefix="Hour ", font=dict(color=ui.INK, size=13))
    fig.add_scatter(
        x=[rec_ll[0]],
        y=[rec_ll[1]],
        mode="markers+text",
        text=[receptor],
        textposition="top center",
        marker=dict(color=ui.INK, size=8, symbol="diamond"),
        textfont=dict(color=ui.INK),
        showlegend=False,
    )
    fig.update_xaxes(ticksuffix="°E")
    fig.update_yaxes(ticksuffix="°N")
    ui.section(
        "Smoke plume",
        "PM2.5 added by these fires (background pollution not included). Press ▶ to play. "
        "Colour shows the plume shape; the air-quality category is below.",
    )
    chart(ui.style(fig, 540), "smoke_anim")

    ui.section(
        "Air quality from this smoke", "CPCB National AQI category of the first 24 h average of the added PM2.5."
    )
    day = pm.isel(time=slice(0, 24)).mean("time").values
    aqi = smoke.aqi_pm25(day.ravel()).reshape(day.shape)  # 1-D call: aqi_pm25 transposes 2-D input (smoke.py:157)
    aqi = np.where(day < 1, np.nan, aqi)  # below 1 µg/m³ the smoke adds nothing worth colouring
    fig2 = ui.map_fig(aqi, pm["lon"].values, pm["lat"].values, ui.AQI_SCALE, "AQI", zmin=0, zmax=500, height=440)
    st_ = quiet(aq_stations)
    if st_ is not None and len(st_):
        lo, la, hi, ha = C.BBOX[req["region"]]
        st_ = st_[st_["lon"].between(lo, hi) & st_["lat"].between(la, ha)]
        fig2.add_scatter(
            x=st_["lon"],
            y=st_["lat"],
            mode="markers",
            text=st_["name"],
            name="Monitoring stations",
            marker=dict(color="rgba(0,0,0,0)", size=9, line=dict(color=ui.INK, width=1.5)),
            hovertemplate="%{text}<extra>station</extra>",
        )
        fig2.update_layout(legend=dict(orientation="h", y=-0.08))
    chart(fig2, "smoke_aqi")
    ui.md(
        '<div class="ict-chips">'
        + "".join(ui.pill(f"{n} ≤{hi}", c, dark_text=n not in ("Very poor", "Severe")) for hi, n, c in ui.AQI_BANDS)
        + "</div>"
    )


# ====================================================================== 5. Risk & Actions
ASSET_COLS = {
    "name": st.column_config.TextColumn("Asset"),
    "type": st.column_config.TextColumn("Type"),
    "prob": st.column_config.ProgressColumn("Flood chance", min_value=0.0, max_value=1.0, format="percent"),
    "depth_m": st.column_config.TextColumn("Depth"),
    "severity": st.column_config.TextColumn("Severity"),
    "action": st.column_config.TextColumn("Action", width="large"),
}


def assets_view(df):
    return df.assign(
        name=df["name"].fillna("Unnamed"),
        type=df["type"].astype(str).str.capitalize(),
        depth_m=df["depth_m"].map(lambda d: ui.depth_text(d) if np.isfinite(d) else "–"),
        severity=df["severity"].astype(str).str.capitalize(),
    )


def tab_risk():
    req = ss.get("flood_req")
    ui.intro(
        f"What to protect first: Bengaluru hospitals, schools, underpasses and substations ranked by flood "
        f"chance for {flood_case_label(req)}. Change the storm on the City Flood Twin tab."
    )
    if ui.guard("Bengaluru land layers", city_layers) is None:
        return
    df = ui.guard("Assets at risk", flood_assets, *(req or (None, None)))
    if df is None:
        return
    if not len(df):
        st.info("No mapped asset sits in a flooded cell for this storm.")
        return
    raw, df = df, assets_view(df)
    tones = {"High": ui.DANGER, "Medium": ui.SAFFRON, "Low": ui.CYAN}
    ui.kpi_row(
        [
            dict(
                label="Assets with some flood chance",
                value=f"{int((df['prob'] > 0).sum()):,}",
                sub=f"Of {len(df):,} mapped (OpenStreetMap, BBMP)",
            ),
            dict(
                label="High severity",
                value=f"{int((df['severity'] == 'High').sum()):,}",
                sub="Flood chance ≥ 70 %",
                tone="danger",
            ),
            dict(
                label="Medium severity",
                value=f"{int((df['severity'] == 'Medium').sum()):,}",
                sub="Flood chance 40–70 %",
                tone="saffron",
            ),
        ]
    )
    ui.section("Top 10", "Highest flood chance first, then deepest water.")
    top = df.head(10)
    ui.asset_cards(
        [
            dict(
                rank=i + 1,
                name=r["name"],
                type=r["type"],
                prob=float(r["prob"]),
                depth_m=float(raw.loc[r.name, "depth_m"]) if np.isfinite(raw.loc[r.name, "depth_m"]) else 0.0,
                action=r["action"],
                severity=r["severity"],
                color=tones.get(r["severity"], ui.CYAN),
            )
            for i, (_, r) in enumerate(top.iterrows())
        ]
    )
    ui.section(f"All {len(df):,} mapped assets", "")
    st.dataframe(df, hide_index=True, width="stretch", column_config=ASSET_COLS, height=420)
    tag = "2022-09-05_storm" if req is None else f"{req[0]:g}mm_{req[1]:g}h"
    st.download_button(
        "Download as CSV",
        df.to_csv(index=False).encode(),
        f"bengaluru_assets_at_risk_{tag}.csv",
        "text/csv",
        icon=":material/download:",
    )


# ====================================================================== 6. Hindcasts
EVENT_TEXT = {
    "delhi_smog_2024": (
        "Delhi smog, Oct–Nov 2024",
        "Do Punjab crop fires plus ERA5 winds explain the PM2.5 at CPCB stations?",
    ),
    "uk_fire_2024": ("Uttarakhand forest fires, Apr–May 2024", "Does the smoke path match station PM2.5 downwind?"),
}


@st.cache_data(ttl=120)
def hindcast_csv(key: str):
    df = pd.read_csv(
        C.need(C.OUTPUTS / f"hindcast_{key}.csv", "Run: .venv/bin/python scripts/run_hindcast_smoke.py --event " + key),
        parse_dates=["time"],
    )
    if df.empty:
        raise FileNotFoundError(f"{C.OUTPUTS / f'hindcast_{key}.csv'} has no rows yet (hindcast still running).")
    return df


@st.cache_data(ttl=3600)
def bbmp_spots():
    import geopandas as gpd

    names = {
        "flood_prone": "Flood-prone location",
        "flood_vulnerable": "Flood-vulnerable point",
        "low_lying": "Low-lying area",
    }
    frames = []
    for kind, f in BBMP_SPOTS.items():
        g = gpd.read_file(C.need(C.RAW / "opencity" / f, "Download OpenCity BBMP flood maps (DATA_SOURCES.md §3)."))
        c = g.to_crs("EPSG:4326").geometry.force_2d().representative_point()
        frames.append(
            pd.DataFrame(
                {
                    "lon": c.x,
                    "lat": c.y,
                    "kind": kind,
                    "label": [
                        f"BBMP: {names[kind]}" + (f" ({n})" if n else "")
                        for n in g.get("Name", pd.Series([""] * len(g))).fillna("")
                    ],
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


@st.cache_data(show_spinner="Re-forecasting each day of the event…")
def blr_rain_hindcast(start: str, end: str):
    """Observed IMD rain vs the day +1 forecast at Bengaluru, one read of the cube for the whole window."""
    from twin.national.data import load_period

    s, e = pd.Timestamp(start), pd.Timestamp(end)
    cube = load_period(str((s - pd.Timedelta(days=7)).date()), str(e.date()))
    model = nat_model()
    rows = []
    for d in pd.date_range(s, e):
        obs = float(cube["rain"].sel(time=d).sel(lat=BLR_CENTRE[0], lon=BLR_CENTRE[1], method="nearest"))
        state = cube.sel(time=slice(d - pd.Timedelta(days=7), d - pd.Timedelta(days=1)))
        mem = (
            lead_slice(model.forecast(state, days=1, members=10)["rain"], 1)
            .sel(lat=BLR_CENTRE[0], lon=BLR_CENTRE[1], method="nearest")
            .values
        )
        rows.append(
            {
                "time": d,
                "observed": obs,
                "model": float(np.mean(mem)),
                "lo": float(np.min(mem)),
                "hi": float(np.max(mem)),
            }
        )
    return pd.DataFrame(rows)


def tab_hindcasts():
    ui.intro(
        "Would the twin have seen it coming? Past events replayed with real data and checked against what "
        "was actually reported."
    )
    hindcast_blr()
    for key, (title, question) in EVENT_TEXT.items():
        ui.section(title, question)
        df = ui.guard(
            f"{title} station series",
            hindcast_csv,
            key,
            calm="This comparison is being computed. Reload the page in a few minutes.",
        )
        if df is None:
            continue
        hindcast_series(key, df)


def hindcast_series(key, df):
    import plotly.graph_objects as go

    cities = sorted(df["city"].dropna().unique()) if "city" in df else []
    if len(cities) > 1:  # one city per view
        city = st.radio(
            "City",
            cities,
            horizontal=True,
            key=f"hc_city_{key}",
            format_func=lambda c: str(c).replace("_", " ").title(),
        )
        df = df[df["city"] == city]
    from twin.hindcast import series_skill

    s = series_skill(df.set_index("time")["model"], df.set_index("time")["observed"])
    ui.kpi_row(
        [
            dict(label="Typical error", value=fmt(s["mae"], 0), unit="µg/m³", sub=f"Mean absolute, {s['n']:,} hours"),
            dict(label="Bias", value=fmt(s["bias"], 0), unit="µg/m³", sub="Model minus observed"),
            dict(label="Correlation", value=fmt(s["r"], 2), sub="1 = rises and falls together", tone="saffron"),
            dict(label="Peak timing", value=fmt(s["peak_lag_h"], 0), unit="h", sub="Model peak minus observed"),
        ]
    )
    traces = [
        go.Scatter(x=df["time"], y=df["observed"], name="Observed (CPCB)", line=dict(color=ui.INK, width=1.2)),
        go.Scatter(
            x=df["time"], y=df["model"], name="Twin: background + fire smoke", line=dict(color=ui.SAFFRON, width=1.5)
        ),
    ]
    if "fire_increment" in df:
        traces.append(
            go.Scatter(
                x=df["time"],
                y=df["fire_increment"],
                name="Fire smoke alone",
                line=dict(color=ui.DANGER, width=1, dash="dot"),
            )
        )
    fig = go.Figure(traces)
    fig.update_yaxes(title="PM2.5 (µg/m³)")
    fig.update_layout(legend=dict(orientation="h", y=1.08))
    chart(ui.style(fig, 340), f"hc_{key}")


def hindcast_blr():
    ui.section(
        "Bengaluru floods, 5 Sept 2022",
        "The real overnight IMD rain drove the flood model. Did it flood where BBMP reported flooding?",
    )
    ev = ui.guard("Bengaluru flood hindcast", event_summary)
    if ev is None:
        return
    a = ev["all"]
    lift = a["pod"] / ev["chance_level"] if ev.get("chance_level") else np.nan
    ui.kpi_row(
        [
            dict(
                label="Reported flood spots caught",
                value=f"{a['hit']:,} / {a['n']:,}",
                sub=f"Model water > 0.3 m within {ev['radius_m']:.0f} m",
            ),
            dict(
                label="Detection rate",
                value=fmt(100 * a["pod"], 0),
                unit="%",
                sub="Share of reported spots caught",
                tone="saffron",
            ),
            dict(
                label="Expected by chance",
                value=fmt(100 * ev["chance_level"], 0),
                unit="%",
                sub=f"Same flooded area placed at random: model is {fmt(lift, 1)}× better",
                tone="cyan",
            ),
            dict(
                label="Modelled flooded area", value=fmt(ev["flooded_ha_bbmp"], 0), unit="ha", sub="Inside BBMP limits"
            ),
        ]
    )
    st.write("")
    c1, c2 = st.columns([1.8, 1.2])
    with c1:
        layers = ui.guard("Bengaluru land layers", city_layers, calm="")
        out = ui.guard("Flood result", flood_result, None, None, calm="") if layers is not None else None
        spots = ui.guard("BBMP flood spots", bbmp_spots, calm="")
        if out is not None:
            if spots is not None:
                colors = {
                    "flood_prone": [255, 90, 95, 230],
                    "flood_vulnerable": [246, 166, 35, 230],
                    "low_lying": [231, 238, 248, 220],
                }
                spots = spots.assign(c=spots["kind"].map(colors))
            st.pydeck_chart(flood_deck(out[0], layers, ui.FLOOD, 1.0, 0.05, spots=spots), height=460)
            st.caption(
                "Blue: modelled flood chance. Dots: BBMP-reported spots — red flood-prone, orange "
                "flood-vulnerable, white low-lying. Basemap © CARTO, © OpenStreetMap contributors."
            )
    with c2:
        names = {"flood_prone": "Flood-prone", "flood_vulnerable": "Flood-vulnerable", "low_lying": "Low-lying"}
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "BBMP list": names[k],
                        "Spots": ev[k]["n"],
                        "Caught": ev[k]["hit"],
                        "Rate": f"{100 * ev[k]['pod']:.0f} %",
                    }
                    for k in names
                    if k in ev
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            f"IMD rain: {fmt(ev['imd_rain_city_mean_mm'], 0)} mm city average, up to "
            f"{fmt(ev['imd_rain_city_max_mm'], 0)} mm, over about {ev['duration_h']:g} h. "
            "A screening model catching about a third of reported spots, twice the chance rate, shows "
            "where to look first, not every flooded street."
        )
    if (C.MODELS / "unet.pt").exists():
        with st.expander("Did the national AI forecast see the rain coming? (re-forecasts 17 days, a few seconds)"):
            if st.button("Run re-forecast", key="hc_rain_go") or ss.get("hc_rain_done"):
                ss.hc_rain_done = True
                ev2 = C.EVENTS["blr_flood_2022"]
                rain = ui.guard("IMD rain vs forecast at Bengaluru", blr_rain_hindcast, ev2["start"], ev2["end"])
                if rain is not None:
                    import plotly.graph_objects as go

                    fig = go.Figure(
                        [
                            go.Bar(x=rain["time"], y=rain["observed"], name="Observed (IMD)", marker_color="#2F7BD9"),
                            go.Scatter(
                                x=rain["time"],
                                y=rain["model"],
                                name="Forecast one day ahead",
                                mode="lines+markers",
                                line=dict(color=ui.SAFFRON),
                                error_y=dict(
                                    type="data",
                                    symmetric=False,
                                    array=rain["hi"] - rain["model"],
                                    arrayminus=rain["model"] - rain["lo"],
                                    color="rgba(246,166,35,.45)",
                                ),
                            ),
                        ]
                    )
                    fig.update_yaxes(title="Rain at Bengaluru (mm/day)")
                    fig.update_layout(legend=dict(orientation="h", y=1.1))
                    chart(ui.style(fig, 320), "hc_blr_rain")
                    st.caption(
                        "Bars: what fell (IMD grid cell over central Bengaluru). Line: the forecast made the day "
                        "before; whiskers: lowest and highest of 10 runs."
                    )


# ====================================================================== main
TABS = {
    "National Twin": tab_national,
    "City Flood Twin": tab_city_flood,
    "Decision Lab": tab_decision_lab,
    "Smoke & Fire": tab_smoke,
    "Risk & Actions": tab_risk,
    "Hindcasts": tab_hindcasts,
}


def main():
    dev = sidebar()
    ui.hero(status_lights() if dev else None)
    # on_change="rerun": only the open tab runs, so a slow tab never blocks the others
    tabs = st.tabs(list(TABS), key="main_tab", on_change="rerun")
    for tab, (name, fn) in zip(tabs, TABS.items(), strict=False):
        if tab.open is False:
            continue
        with tab:
            ui.guard(name, fn, calm="This view is unavailable right now.")


main()
