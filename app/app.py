"""India Climate Twin — Streamlit dashboard.

Run: .venv/bin/streamlit run app/app.py

Every twin module is imported lazily inside the tab that needs it. Missing data or a missing
module renders an empty state naming the file and the command to produce it. No fake data.
"""
from __future__ import annotations

import json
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

st.set_page_config(page_title="India Climate Twin", page_icon=":material/satellite_alt:", layout="wide",
                   initial_sidebar_state="expanded")
ui.inject_css()
ss = st.session_state

REGIONS = {"india": "All India", "blr": "Bengaluru", "punjab_delhi": "Punjab to Delhi", "uttarakhand": "Uttarakhand"}
VAR_LABEL = {"rain": "Rainfall", "tmax": "Max temperature", "tmin": "Min temperature", "rh": "Humidity",
             "wind_speed": "Wind speed", "wind_dir": "Wind direction", "blh": "Mixing height",
             "monsoon_onset": "Monsoon onset"}
BLR_CENTRE = (12.97, 77.59)  # (lat, lon) MG Road, used for map centring and the IMD point read-out
CARTO_DARK = "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
CARTO_ATTR = "&copy; OpenStreetMap contributors &copy; CARTO"
BLR_POLY = {"type": "Polygon", "coordinates": [[
    [C.BBOX["blr"][0], C.BBOX["blr"][1]], [C.BBOX["blr"][2], C.BBOX["blr"][1]],
    [C.BBOX["blr"][2], C.BBOX["blr"][3]], [C.BBOX["blr"][0], C.BBOX["blr"][3]],
    [C.BBOX["blr"][0], C.BBOX["blr"][1]]]]}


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


# ====================================================================== data access (cached)
@st.cache_data(show_spinner="Loading IMD state…", max_entries=64)
def nat_state(date: str):
    from twin.national.data import load_state
    return load_state(date).load()


@st.cache_resource(show_spinner="Loading the forecast model…")
def nat_model():
    from twin.national.forecast import Forecaster
    return Forecaster.load()


@st.cache_data(show_spinner="Running the 10-member forecast…", max_entries=64)
def nat_forecast(date: str):
    return nat_model().forecast(nat_state(date), days=3, members=10)


@st.cache_data(ttl=300)
def metrics_table():
    return pd.read_csv(C.need(C.OUTPUTS / "metrics.csv", "Run: .venv/bin/python -m twin.national.evaluate"))


@st.cache_resource(show_spinner="Loading Bengaluru land layers…")
def city_layers():
    from twin.land import load_city
    return load_city("blr")


@st.cache_resource(show_spinner="Preparing drainage (HAND, units)…")
def city_hydro():
    from twin import flood
    return flood.prepare(city_layers())


@st.cache_data(show_spinner="Running the 30-member flood ensemble…", max_entries=12)
def flood_ensemble(rain_mm: float, duration_h: float):
    from twin import flood, risk
    return risk.ensemble(flood.run, n=30, layers=city_layers(), hydro=city_hydro(),
                         rain_mm=float(rain_mm), duration_h=float(duration_h))


@st.cache_data(max_entries=12)
def flood_hotspots(rain_mm: float, duration_h: float):
    from twin import risk
    return risk.hotspot_clusters(flood_ensemble(rain_mm, duration_h)[0], city_layers())


@st.cache_data(max_entries=12)
def flood_assets(rain_mm: float, duration_h: float):
    from twin import risk
    prob, depth = flood_ensemble(rain_mm, duration_h)
    return risk.assets_at_risk(prob, depth, city_layers())


@st.cache_data(show_spinner="Releasing smoke particles…", max_entries=8)
def smoke_run(sources_json: str, speed: float, dir_deg: float, blh: float, region: str, hours: int):
    from twin import smoke
    return smoke.run(json.loads(sources_json), {"speed": speed, "dir_deg": dir_deg}, float(blh),
                     C.BBOX[region], hours=hours)


@st.cache_data(ttl=300)
def firms_points(region: str, date: str):
    files = sorted(C.need(C.RAW / "firms", "Download VIIRS fire points from NASA FIRMS (DATA_SOURCES.md).").rglob("*.csv"))
    if not files:
        raise FileNotFoundError(f"Missing {C.RAW / 'firms'}/*.csv. Put the FIRMS VIIRS CSV exports there (DATA_SOURCES.md).")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    lo, la, hi, ha = C.BBOX[region]
    d = pd.Timestamp(date)
    when = pd.to_datetime(df["acq_date"])
    return df[df["longitude"].between(lo, hi) & df["latitude"].between(la, ha)
              & when.between(d - pd.Timedelta(days=1), d)].reset_index(drop=True)


@st.cache_data(ttl=300)
def aq_stations():
    """Station locations from data/raw/aq/**.csv (any file with lat/lon columns)."""
    # shortcut: locations only; plot station PM2.5 values once the CPCB/OpenAQ file format is fixed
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
    return pd.concat(rows, ignore_index=True).drop_duplicates() if rows else pd.DataFrame(columns=["lat", "lon", "name"])


# ====================================================================== small helpers
def lead_slice(ds, lead: int):
    return ds.sel(lead=lead) if "lead" in ds.coords else ds.isel(lead=lead - 1)


def raster_map(z, layers, scale, unit, title="", zmin=None, zmax=None, zmid=None, how="max", height=440,
               hide_below=None):
    """City raster -> offline plotly map (coarsened for display)."""
    z = np.asarray(z, dtype=float)
    if hide_below is not None:
        z = np.where(z < hide_below, np.nan, z)
    zc, s = ui.coarsen(z, 600, how)
    lon, lat = ui.raster_coords(zc.shape, layers.transform, s)
    return ui.map_fig(zc, lon, lat, scale, unit, title, zmin=zmin, zmax=zmax, zmid=zmid, height=height)


def da_map(da, scale, unit, title="", **kw):
    return ui.map_fig(da.values, da["lon"].values, da["lat"].values, scale, unit, title, **kw)


def describe(e: dict) -> str:
    if not isinstance(e, dict):
        return str(e)
    if e.get("target") == "forcing":
        sym = {"set": "set to", "add": "+", "mul": "×", "shift_days": "shifted by"}.get(e.get("op"), e.get("op"))
        when = e.get("when") or {}
        span = f" for {when['days']:g} d" if when.get("days") else f" for {when['hours']:g} h" if when.get("hours") else ""
        where = f" in {e['where']['name']}" if (e.get("where") or {}).get("name") else ""
        val = e.get("value")
        return f"{VAR_LABEL.get(e.get('var'), e.get('var'))} {sym} {val:g}{span}{where}" if isinstance(val, (int, float)) \
            else f"{VAR_LABEL.get(e.get('var'), e.get('var'))} {sym} {val}"
    if e.get("target") == "unsupported":
        return f"Unsupported: {e.get('what', '?')}"
    parts = [str(e.get("type", "?")).replace("_", " ").capitalize()]
    for k, lab in (("kind", ""), ("name", ""), ("id", "#"), ("pct", "%"), ("ndvi_add", "NDVI +"),
                   ("albedo_add", "albedo +"), ("pm25_kg_h", "kg/h PM2.5 "), ("area_ha", "ha "), ("fuel", ""),
                   ("factor", "×")):
        if e.get(k) is not None:
            v = e[k]
            parts.append(f"{v:g}%" if lab == "%" else f"{lab}{v:g}" if isinstance(v, (int, float)) and lab else str(v))
    if e.get("geom") is not None:
        parts.append("on drawn area")
    if (e.get("where") or {}).get("name"):
        parts.append(f"in {e['where']['name']}")
    return " ".join(parts)


def edit_kind(e: dict) -> str:
    return "forcing" if e.get("target") == "forcing" else "other" if e.get("target") == "unsupported" else "land"


# ====================================================================== header + sidebar
def status_lights():
    def has(p):
        return Path(p).exists()
    key = quiet(C.env, "ANTHROPIC_API_KEY") is not None
    lights = [
        ("Weather state", "IMD cube", has(C.PROCESSED / "imd_national.nc")),
        ("Forecast model", "UNet weights", has(C.MODELS / "unet.pt")),
        ("Skill scores", "metrics.csv", has(C.OUTPUTS / "metrics.csv")),
        ("Bengaluru layers", "DEM, land cover, drains", has(C.PROCESSED / "blr_layers")),
        ("Fire points", "NASA FIRMS", has(C.RAW / "firms")),
        ("Text what-if", "API key set" if key else "no API key", key),
    ]
    return lights


def sidebar() -> dict:
    with st.sidebar:
        st.markdown("### Twin controls")
        d = st.date_input("Date", value=Date(2022, 9, 4), min_value=Date(1990, 1, 8), max_value=Date(2024, 12, 31),
                          help="State date. The forecast starts the day after.")
        lead = st.select_slider("Forecast lead", options=[1, 2, 3], value=1, format_func=lambda x: f"Day +{x}")
        region = st.selectbox("Region", list(REGIONS), format_func=REGIONS.get, index=0)
        st.caption("Screening models on real inputs. Panels without data say what to download.")
    return {"date": d.isoformat(), "lead": lead, "region": region}


# ====================================================================== 1. National Twin
def tab_national(ctx):
    var = st.segmented_control("Variable", ["rain", "tmax", "tmin"], default="rain", format_func=VAR_LABEL.get,
                               key="nat_var") or "rain"
    unit, scale = ui.UNITS[var], ui.SCALES[var]
    bbox = None if ctx["region"] == "india" else C.BBOX[ctx["region"]]
    lead = ctx["lead"]

    left, right = st.columns(2)
    with left:
        ui.section("Observed state", f"IMD gridded {VAR_LABEL[var].lower()} on {ctx['date']}, 0.25°")
        state = ui.guard("IMD national state", nat_state, ctx["date"])
        if state is not None:
            chart(da_map(state[var].isel(time=-1), scale, unit, bbox=bbox, height=520), "nat_state")
    with right:
        ui.section(f"Forecast for day +{lead}", "Mean of 10 members (UNet with Monte Carlo dropout)")
        fc = ui.guard("UNet forecast", nat_forecast, ctx["date"]) if state is not None else None
        if state is None:
            ui.empty_state("UNet forecast", "The forecast starts from the observed state on the left.")
        if fc is not None:
            f = lead_slice(fc[var], lead)
            valid = pd.Timestamp(lead_slice(fc["time"], lead).values).date() if "time" in fc.coords else ""
            chart(da_map(f.mean("member"), scale, unit, f"Valid {valid}", bbox=bbox, height=520), "nat_fc")

    if fc is not None:
        ui.section("Ensemble spread", "Standard deviation across members. Bright = the model is unsure here.")
        c1, c2 = st.columns([3, 2])
        with c1:
            chart(da_map(lead_slice(fc[var], lead).std("member"), ui.SPREAD, unit, bbox=bbox, height=440), "nat_spread")
        with c2:
            sp = lead_slice(fc[var], lead).std("member")
            ui.kpi("Median spread over land", fmt(float(sp.median())), unit, "Day +%d" % lead, "saffron")
            st.write("")
            ui.kpi("Widest spread", fmt(float(sp.max())), unit, "Where to trust the forecast least", "saffron")

    ui.section("Forecast skill", "Test years %d–%d, all land cells. Skill = 1 − MAE(model) / MAE(reference)." % C.TEST_YEARS)
    m = ui.guard("Skill table", metrics_table)
    if m is not None:
        mv = m[m["var"] == var]
        row = mv[(mv["model"] == "unet") & (mv["lead"] == lead)]
        ref = mv[mv["lead"] == lead].set_index("model")["mae"]
        if len(row):
            r = row.iloc[0]
            ui.kpi_row([
                dict(label=f"UNet error, day +{lead}", value=fmt(r["mae"], 2), unit=unit, sub="Mean absolute error"),
                dict(label="Skill vs persistence", value=fmt(100 * r["skill_vs_persistence"], 0), unit="%",
                     sub=f"Persistence MAE {fmt(ref.get('persistence'), 2)} {unit}", tone="saffron"),
                dict(label="Skill vs climatology", value=fmt(100 * r["skill_vs_climatology"], 0), unit="%",
                     sub=f"Climatology MAE {fmt(ref.get('climatology'), 2)} {unit}", tone="saffron"),
                dict(label="RMSE", value=fmt(r["rmse"], 2), unit=unit, sub="Penalises big misses"),
            ])
        import plotly.express as px
        fig = px.bar(mv, x="lead", y="mae", color="model", barmode="group",
                     color_discrete_map={"unet": ui.CYAN, "persistence": "#5B6B88", "climatology": ui.SAFFRON},
                     labels={"lead": "Lead (days)", "mae": f"MAE ({unit})", "model": ""})
        chart(ui.style(fig, 300), "nat_skill")

    ui.section("Assimilation: correcting the forecast with new observations",
               "Optimal interpolation. Observed cells on a 1° lattice are fed in; error is scored only on cells "
               "the analysis never saw, so the gain is honest. In operations the observations are satellite and gauge data.")
    if state is None:
        ui.empty_state("Assimilation", "Needs the IMD state for the chosen date and the day before.")
        return
    # rough: demo defaults for background/obs error std-devs; tune from metrics.csv MAE
    defaults = {"rain": (10.0, 5.0), "tmax": (2.0, 1.0), "tmin": (2.0, 1.0)}[var]
    with st.expander("Assimilation settings"):
        a1, a2, a3 = st.columns(3)
        sb = a1.slider("Background error σb", 0.5, 30.0, defaults[0], 0.5, key=f"sb_{var}")
        so = a2.slider("Observation error σo", 0.5, 30.0, defaults[1], 0.5, key=f"so_{var}")
        L = a3.slider("Correlation length (cells)", 1.0, 8.0, 3.0, 0.5, key="L_cells")
    out = ui.guard("Assimilation", assimilation_demo, ctx["date"], var, sb, so, L)
    if out is None:
        return
    xb, xa, truth, mae_b, mae_a, n_obs = out
    ui.kpi_row([
        dict(label="Error before", value=fmt(mae_b, 2), unit=unit, sub="Day +1 forecast vs observed"),
        dict(label="Error after", value=fmt(mae_a, 2), unit=unit, sub="Analysis vs observed", tone="cyan"),
        dict(label="Improvement", value=fmt(100 * (1 - mae_a / mae_b), 0) if mae_b else "–", unit="%",
             sub="On withheld cells only", tone="saffron"),
        dict(label="Observations used", value=f"{n_obs:,}", sub="Cells on a 1° lattice"),
    ])
    emax = float(np.nanpercentile(np.abs(xb - truth), 98)) or 1.0
    c1, c2, c3 = st.columns(3)
    with c1:
        chart(da_map(abs(xb - truth), ui.SPREAD, unit, "Error before", zmin=0, zmax=emax, bbox=bbox, height=380), "as_b")
    with c2:
        chart(da_map(abs(xa - truth), ui.SPREAD, unit, "Error after", zmin=0, zmax=emax, bbox=bbox, height=380), "as_a")
    with c3:
        chart(da_map(xa - xb, ui.DELTA, unit, "Correction applied", zmid=0, bbox=bbox, height=380), "as_inc")


@st.cache_data(show_spinner="Assimilating…", max_entries=32)
def assimilation_demo(date: str, var: str, sigma_b: float, sigma_o: float, L_cells: float):
    from twin.national.assimilate import oi_gridded
    prev = (pd.Timestamp(date) - pd.Timedelta(days=1)).date().isoformat()
    xb = lead_slice(nat_forecast(prev)[var], 1).mean("member").drop_vars(["lead", "time"], errors="ignore")
    truth = nat_state(date)[var].isel(time=-1).drop_vars("time", errors="ignore")
    lattice = np.zeros(truth.shape, bool)
    lattice[::4, ::4] = True  # 0.25° grid -> every 4th cell = 1° lattice
    y = truth.where(lattice)
    xa = oi_gridded(xb, y, sigma_b, sigma_o, L_cells)
    held = ~lattice & np.isfinite(truth.values) & np.isfinite(xb.values)
    mae_b = float(np.abs(xb.values - truth.values)[held].mean())
    mae_a = float(np.abs(xa.values - truth.values)[held].mean())
    return xb, xa, truth, mae_b, mae_a, int((lattice & np.isfinite(truth.values)).sum())


# ====================================================================== 2. City Flood Twin
def flood_deck(z, layers, scale, vmax, min_visible, hotspots=None):
    import pydeck as pdk
    zc, s = ui.coarsen(z, 1200)
    west, north = layers.transform.c, layers.transform.f
    east = west + layers.transform.a * zc.shape[1] * s
    south = north + layers.transform.e * zc.shape[0] * s
    # pdk.types.String: otherwise pydeck parses the "data:..." URL as a JS expression and the map errors
    deck_layers = [pdk.Layer("BitmapLayer", image=pdk.types.String(ui.png_data_url(zc, scale, 0, vmax, min_visible)),
                             bounds=[west, south, east, north])]
    if hotspots is not None and len(hotspots):
        h = pd.DataFrame(hotspots.drop(columns="geometry"))
        h["r"] = np.sqrt(h["area_ha"].astype(float) * 1e4 / np.pi).clip(lower=60)
        h["label"] = h["nearest_asset"].fillna("unnamed area").astype(str)
        deck_layers.append(pdk.Layer("ScatterplotLayer", data=h, get_position=["lon", "lat"], get_radius="r",
                                     stroked=True, filled=False, get_line_color=[246, 166, 35, 230],
                                     line_width_min_pixels=2, pickable=True))
    return pdk.Deck(layers=deck_layers, map_provider="carto", map_style="dark",
                    initial_view_state=pdk.ViewState(latitude=BLR_CENTRE[0], longitude=BLR_CENTRE[1], zoom=10.2),
                    tooltip={"text": "Hotspot near {label}\n{area_ha} ha, peak chance {max_prob}"})


def tab_city_flood(ctx):
    c1, c2, c3 = st.columns([2, 2, 1.4])
    rain = c1.slider("Storm rain (mm)", 10, 400, 150, 10, key="flood_rain")
    dur = c2.slider("Storm duration (h)", 1, 72, 24, 1, key="flood_dur")
    basemap = c3.toggle("Street basemap", value=True, help="Off = offline map without tiles")

    layers = ui.guard("Bengaluru land layers", city_layers)
    if layers is None:
        return
    if ui.guard("Drainage preparation", city_hydro) is None:
        return
    out = ui.guard("Flood ensemble", flood_ensemble, rain, dur)
    if out is None:
        return
    prob, depth = out
    from twin.flood import HOTSPOT_DEPTH_M
    hot = ui.guard("Hotspot clusters", flood_hotspots, rain, dur)
    ha = layers.cell_area_m2 / 1e4
    ui.kpi_row([
        dict(label="Likely flooded area", value=fmt(np.nansum(prob >= 0.5) * ha, 0), unit="ha",
             sub=f"Chance ≥ 50% of water deeper than {HOTSPOT_DEPTH_M} m"),
        dict(label="Hotspots", value=str(len(hot)) if hot is not None else "–", sub="Connected flood clusters",
             tone="saffron"),
        dict(label="Deepest mean water", value=fmt(np.nanmax(depth), 2), unit="m", sub="Across 30 runs"),
        dict(label="Area deeper than 0.3 m", value=fmt(np.nansum(depth > HOTSPOT_DEPTH_M) * ha, 0), unit="ha",
             sub="Ensemble-mean depth", tone="danger"),
    ])
    show = st.segmented_control("Show", ["Flood probability", "Water depth"], default="Flood probability",
                                key="flood_show") or "Flood probability"
    if show == "Flood probability":
        z, vmax, unit, floor = prob, 1.0, "chance", 0.05
    else:
        z, vmax, unit, floor = depth, max(float(np.nanpercentile(depth[depth > 0], 99)) if np.any(depth > 0) else 1.0, 0.3), "m", 0.02
    if basemap:
        st.pydeck_chart(flood_deck(z, layers, ui.FLOOD, vmax, floor, hot), height=560)
        st.caption("Rings mark hotspot clusters. Basemap © CARTO, © OpenStreetMap contributors.")
    else:
        chart(raster_map(z, layers, ui.FLOOD, unit, zmin=0, zmax=vmax, hide_below=floor, height=560), "flood_offline")
    st.caption("Probability = share of 30 runs (rain ±20 %, duration ±25 %) where water exceeds 0.3 m. "
               "Screening model: SCS curve number runoff + drain capacity + height above nearest drainage.")


# ====================================================================== 3. Decision Lab
def lab_sliders(layers, imd_tmax):
    """VARUNA-parity sliders -> (edits, forcing overrides)."""
    w, l, a = st.columns(3)
    with w:
        st.markdown("**Weather**")
        rain = st.slider("Storm rain (mm)", 10, 400, 150, 10, key="lab_rain")
        dur = st.slider("Rain duration (h)", 1, 72, 24, key="lab_dur")
        d_rain = st.slider("Δ rainfall (%)", -50, 200, 0, 5, key="lab_drain")
        d_t = st.slider("Δ air temperature (°C)", -3.0, 5.0, 0.0, 0.5, key="lab_dt",
                        help=f"Applied to IMD max temperature for the date ({fmt(imd_tmax)} °C)" if imd_tmax is not None
                        else "Needs the IMD state for the chosen date as the base temperature.")
    with l:
        st.markdown("**Land**")
        ndvi = st.slider("Urban greening (NDVI added)", 0.0, 0.6, 0.0, 0.05, key="lab_ndvi")
        alb = st.slider("Cool-roof albedo added", 0.0, 0.6, 0.0, 0.05, key="lab_alb")
        built = st.slider("Added built-up (%)", 0, 50, 0, key="lab_built")
        cut = st.slider("Drain width cut (%)", 0, 80, 0, key="lab_cut", help="Applied to every mapped drain")
        lakes = []
        if layers is not None and len(layers.lakes):
            opts = layers.lakes.sort_values("name")
            lakes = st.multiselect("Encroach lakes (fill and build)", opts["id"].tolist(),
                                   format_func=lambda i: str(opts.set_index("id").loc[i, "name"] or f"Lake #{i}"),
                                   key="lab_lakes")
        else:
            st.caption("Lake list appears once Bengaluru layers are built.")
    with a:
        st.markdown("**Air (smoke engine)**")
        speed = st.slider("Wind speed (m/s)", 0.5, 10.0, 3.0, 0.5, key="lab_ws")
        wdir = st.slider("Wind from (°)", 0, 359, 270, 5, key="lab_wd", help="Meteorological: 270 = from the west")
        blh = st.slider("Mixing height, BLH (m)", 200, 2000, 1000, 50, key="lab_blh")
        st.caption("Smoke runs only when a factory or a burn is in the scenario. "
                   "Fire area is set on a drawn burn polygon in the map tab.")

    edits = []
    if d_rain:
        edits.append({"target": "forcing", "var": "rain", "op": "mul", "value": 1 + d_rain / 100})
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
    forcing = {"rain_mm": float(rain), "duration_h": float(dur), "wind": {"speed": speed, "dir_deg": float(wdir)},
               "blh": float(blh)}
    if imd_tmax is not None:
        forcing["tmax"] = imd_tmax
    return edits, forcing


DRAW_ACTIONS = {
    "Build housing": {"type": "build", "kind": "residential"},
    "Build factory": {"type": "build", "kind": "factory"},
    "Build road": {"type": "build", "kind": "road"},
    "Plant trees": {"type": "plant_trees"},
    "Burn (fire)": {"type": "burn"},
    "Remove lake under it": {"type": "remove_lake"},
}


def lab_draw(layers):
    import folium
    from folium.plugins import Draw
    from streamlit_folium import st_folium

    m = folium.Map(location=BLR_CENTRE, zoom_start=11, tiles=CARTO_DARK, attr=CARTO_ATTR, control_scale=True)
    if layers is not None:
        folium.GeoJson(layers.lakes[["name", "geometry"]].to_json(), name="Lakes", tooltip=folium.GeoJsonTooltip(["name"]),
                       style_function=lambda _: {"color": ui.CYAN, "weight": 1, "fillOpacity": 0.25}).add_to(m)
        folium.GeoJson(layers.drains[["name", "geometry"]].to_json(), name="Drains",
                       style_function=lambda _: {"color": "#2F7BD9", "weight": 1.5}).add_to(m)
    Draw(draw_options={"polyline": False, "circle": False, "circlemarker": False, "marker": False,
                       "polygon": {"shapeOptions": {"color": ui.SAFFRON}},
                       "rectangle": {"shapeOptions": {"color": ui.SAFFRON}}},
         edit_options={"edit": False}).add_to(m)
    col_map, col_act = st.columns([3, 1.3])
    with col_map:
        out = st_folium(m, height=460, use_container_width=True, returned_objects=["last_active_drawing"], key="lab_map")
    geom = ((out or {}).get("last_active_drawing") or {}).get("geometry")
    with col_act:
        if not geom:
            st.markdown("Draw a polygon or rectangle on the map, then choose what happens there.")
            return
        action = st.radio("What happens in this area?", list(DRAW_ACTIONS), key="lab_action")
        e = dict(DRAW_ACTIONS[action])
        if e["type"] == "build" and e["kind"] == "factory":
            e["pm25_kg_h"] = st.number_input("PM2.5 emission (kg/h)", 0.0, 500.0, 5.0, 0.5)
        if e["type"] == "plant_trees":
            e["ndvi_add"] = st.slider("NDVI added", 0.05, 0.6, 0.3, 0.05)
        if e["type"] == "burn":
            e["fuel"] = st.selectbox("Fuel", ["forest", "rice_straw"], format_func=lambda f: f.replace("_", " "))
            area = st.number_input("Fire area (ha, 0 = polygon area)", 0, 50000, 0, 100)
            if area:
                e["area_ha"] = float(area)
        new = []
        if e["type"] == "remove_lake":
            if layers is None:
                st.caption("Needs Bengaluru layers to find the lake.")
            else:
                from shapely.geometry import shape
                hit = layers.lakes[layers.lakes.intersects(shape(geom))]
                st.caption(f"{len(hit)} mapped lake(s) under the polygon: {', '.join(map(str, hit['name'].fillna('unnamed')))}"
                           if len(hit) else "No mapped lake under this polygon.")
                new = [{"type": "remove_lake", "id": int(i), "replace_with": "built"} for i in hit["id"]]
        else:
            new = [{**e, "geom": geom}]
        if st.button("Add to scenario", type="primary", disabled=not new, key="lab_add_draw"):
            ss.lab_edits += [{"src": "map", "edit": x} for x in new]
            st.toast(f"Added: {action.lower()}")


def lab_text():
    st.markdown("Write the what-if in Hindi, Hinglish or English. The language model only translates it into "
                "edits; the twin's engines do every calculation.")
    txt = st.text_area("What-if", placeholder="Bellandur jheel bhar do aur 3 din 150 mm baarish karo",
                       key="lab_text", label_visibility="collapsed")
    if st.button("Translate to edits", disabled=not txt.strip(), key="lab_parse"):
        with st.spinner("Translating…"):
            parsed = ui.guard("Text what-if", parse_text, txt,
                              hint="Sliders and the map work without it.")
        if parsed is not None:
            ss.lab_parsed = parsed
    if not ss.get("lab_parsed"):
        return
    rows = pd.DataFrame({
        "keep": [not e.get("rejected") for e in ss.lab_parsed],
        "edit": [describe(e) for e in ss.lab_parsed],
        "json": [json.dumps({k: v for k, v in e.items() if k != "rejected"}, ensure_ascii=False, default=str)
                 for e in ss.lab_parsed],
        "problem": [e.get("rejected", "") for e in ss.lab_parsed],
    })
    ui.chips([(describe(e), edit_kind(e)) for e in ss.lab_parsed])
    edited = st.data_editor(rows, hide_index=True, width="stretch", key="lab_parsed_editor",
                            disabled=["edit", "problem"],
                            column_config={"keep": st.column_config.CheckboxColumn("Use", width="small"),
                                           "json": st.column_config.TextColumn("Edit (JSON, editable)", width="large"),
                                           "problem": st.column_config.TextColumn("Needs attention")})
    if st.button("Confirm and add to scenario", type="primary", key="lab_confirm"):
        added = 0
        for _, r in edited[edited["keep"]].iterrows():
            try:
                ss.lab_edits.append({"src": "text", "edit": json.loads(r["json"])})
                added += 1
            except json.JSONDecodeError as err:
                st.error(f"Not valid JSON, skipped: {r['json'][:80]} ({err.msg})")
        ss.lab_parsed = []
        st.toast(f"Added {added} edit(s)")
        st.rerun()


def parse_text(txt):
    from twin import scenario
    return scenario.parse_text(txt)


def validate_edits(edits):
    from twin import scenario
    return scenario.validate(edits)


def run_scenario(edits, base):
    from twin import scenario
    return scenario.run(edits, base)


def tab_decision_lab(ctx):
    ss.setdefault("lab_edits", [])
    ss.setdefault("lab_runs", {})
    ss.setdefault("lab_parsed", [])

    layers = ui.guard("Bengaluru land layers", city_layers)
    imd = quiet(nat_state, ctx["date"])
    imd_tmax = None
    if imd is not None:
        v = float(imd["tmax"].isel(time=-1).sel(lat=BLR_CENTRE[0], lon=BLR_CENTRE[1], method="nearest"))
        imd_tmax = v if np.isfinite(v) else None

    ui.section("Change something", "Three ways in: sliders for common changes, a map for a specific place, "
                                   "or plain words. All of them become the same list of edits below.")
    t1, t2, t3 = st.tabs(["Sliders", "Draw on map", "Describe in words"])
    with t1:
        slider_edits, forcing = lab_sliders(layers, imd_tmax)
    with t2:
        lab_draw(layers)
    with t3:
        lab_text()

    # ---- edit list
    ui.section("Scenario edits", "Slider edits follow the sliders. Map and text edits stay until you remove them.")
    ui.chips([(describe(e), edit_kind(e)) for e in slider_edits])
    keep = [True] * len(ss.lab_edits)
    if ss.lab_edits:
        df = pd.DataFrame({"keep": True, "from": [x["src"] for x in ss.lab_edits],
                           "edit": [describe(x["edit"]) for x in ss.lab_edits]})
        ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["from", "edit"], key="lab_edit_table",
                            column_config={"keep": st.column_config.CheckboxColumn("Use", width="small")})
        keep = ed["keep"].tolist()
        if st.button("Clear map and text edits", key="lab_clear"):
            ss.lab_edits = []
            st.rerun()
    edits = slider_edits + [x["edit"] for x, k in zip(ss.lab_edits, keep) if k]
    if not edits:
        st.caption("No edits yet. Running now gives the baseline.")

    from_val = ui.guard("Scenario validator", validate_edits, edits)
    if from_val is not None and from_val[1]:
        ui.section("Rejected edits", "The twin will not guess at these.")
        ui.rejected(from_val[1], describe)

    c1, c2, _ = st.columns([1, 1.2, 3])
    slot = c1.segmented_control("Save as", ["A", "B"], default="A", key="lab_slot") or "A"
    go_ = c2.button("Run scenario", type="primary", disabled=layers is None, key="lab_run", width="stretch")
    if layers is None:
        return
    if go_:
        hydro = ui.guard("Drainage preparation", city_hydro)
        base = {"layers": layers, "hydro": hydro, "forcing": forcing, "fires": None, "ensemble_n": 30}
        base_key = json.dumps(forcing, sort_keys=True, default=str)
        with st.spinner("Running engines…"):
            if ss.get("lab_baseline_key") != base_key:
                b = ui.guard("Baseline run", run_scenario, [], base)
                if b is None:
                    return
                ss.lab_baseline, ss.lab_baseline_key = b, base_key
            res = ui.guard("Scenario run", run_scenario, edits, base)
        if res is not None:
            ss.lab_runs[slot] = {"res": res, "edits": [describe(e) for e in edits], "baseline": ss.lab_baseline}

    if not ss.lab_runs:
        return
    shown = st.segmented_control("Show result", sorted(ss.lab_runs), default=slot if slot in ss.lab_runs
                                 else sorted(ss.lab_runs)[0], key="lab_show") or sorted(ss.lab_runs)[0]
    render_run(ss.lab_runs[shown])
    if {"A", "B"} <= set(ss.lab_runs):
        render_compare(ss.lab_runs["A"]["res"], ss.lab_runs["B"]["res"])


def render_run(run):
    from twin import scenario
    res, base = run["res"], run["baseline"]
    ui.section("What changes", "Baseline = same weather, today's land. Notes come from the twin itself.")
    ui.chips([(e, "other") for e in run["edits"]])
    ui.notes(res.get("notes") or [])
    if res.get("rejected"):
        ui.rejected(res["rejected"], describe)
    cmp = scenario.compare(base, res)
    t = cmp["table"].set_index("metric")
    labels = {"flooded_ha": ("Flooded area", "ha", 0), "hotspots": ("Hotspots", "", 0),
              "mean_lst_delta_c": ("Mean surface temp change", "°C", 2), "max_pm25": ("Peak smoke PM2.5", "µg/m³", 0)}
    items = []
    for k, (lab, unit, d) in labels.items():
        if k in t.index and np.isfinite(t.loc[k, "B"]):
            delta = t.loc[k, "delta"]
            sub = f"Baseline {fmt(t.loc[k, 'A'], d)} {unit}, change {'+' if delta >= 0 else ''}{fmt(delta, d)}" \
                if np.isfinite(t.loc[k, "A"]) else "Not in baseline"
            items.append(dict(label=lab, value=fmt(t.loc[k, "B"], d), unit=unit, sub=sub,
                              tone="danger" if np.isfinite(delta) and delta > 0 else "cyan"))
    if items:
        ui.kpi_row(items)

    layers = res["layers"]
    fl_a, fl_b = res.get("flood"), base.get("flood")
    if fl_a and fl_b:
        vmax = max(float(np.nanpercentile(fl_b["depth"], 99.5)), 0.3)
        c1, c2, c3 = st.columns(3)
        with c1:
            chart(raster_map(fl_b["depth"], layers, ui.FLOOD, "m", "Before: water depth", 0, vmax, hide_below=0.02), "lab_fb")
        with c2:
            chart(raster_map(fl_a["depth"], layers, ui.FLOOD, "m", "After: water depth", 0, vmax, hide_below=0.02), "lab_fa")
        with c3:
            diff = cmp["maps"].get("flood_depth")
            if diff is not None:
                lim = max(float(np.nanpercentile(np.abs(diff), 99.5)), 0.05)
                chart(raster_map(diff, layers, ui.DELTA, "m", "Difference", -lim, lim, 0, how="mean"), "lab_fd")
    heat, veg, smk = res.get("heat") or {}, res.get("vegetation") or {}, res.get("smoke") or {}
    extra = []
    if heat.get("lst_delta") is not None:
        extra.append(("Surface temperature change", heat["lst_delta"], ui.DELTA, "°C"))
    if heat.get("air_delta") is not None:
        extra.append(("Air temperature change", heat["air_delta"], ui.DELTA, "°C"))
    if veg.get("ndvi_delta") is not None:
        extra.append(("Greenness (NDVI) change", veg["ndvi_delta"], ui.NDVI, "NDVI"))
    for i in range(0, len(extra), 2):
        cols = st.columns(2)
        for col, (title, z, scale, unit) in zip(cols, extra[i:i + 2]):
            lim = max(float(np.nanpercentile(np.abs(z), 99.5)), 0.01)
            with col:
                chart(raster_map(z, layers, scale, unit, title, -lim, lim, 0, how="mean"), f"lab_x{i}{title}")
    if smk.get("pm25") is not None:
        chart(da_map(smk["pm25"].max("time").where(lambda x: x >= 1), ui.PM25_SCALE, "µg/m³",
                     "Peak smoke PM2.5 (added by this scenario's sources)", zmin=0, zmax=ui.PM25_BREAKS[-1]), "lab_smk")
    with st.expander("Impact table"):
        st.dataframe(cmp["table"].rename(columns={"A": "baseline", "B": "scenario"}), hide_index=True, width="stretch")
    fl_assets = (fl_a or {}).get("assets")
    if fl_assets is not None and len(fl_assets):
        with st.expander(f"Assets at risk in this scenario ({len(fl_assets)})"):
            st.dataframe(fl_assets, hide_index=True, width="stretch",
                         column_config={"prob": st.column_config.ProgressColumn("chance", min_value=0, max_value=1)})


def render_compare(a, b):
    from twin import scenario
    ui.section("Scenario A vs B", "B minus A, same weather. Red = B is worse.")
    cmp = scenario.compare(a, b)
    st.dataframe(cmp["table"], hide_index=True, width="stretch")
    maps = [(k, v) for k, v in cmp["maps"].items() if k != "smoke_pm25"][:2]
    cols = st.columns(max(len(maps), 1))
    for col, (k, z) in zip(cols, maps):
        lim = max(float(np.nanpercentile(np.abs(z), 99.5)), 0.01)
        with col:
            chart(raster_map(z, a["layers"], ui.DELTA, "", k.replace("_", " "), -lim, lim, 0, how="mean"), f"cmp_{k}")


# ====================================================================== 4. Smoke & Fire
SMOKE = {
    "punjab_delhi": {"label": "Punjab to Delhi, crop-residue fires", "fuel": "rice_straw", "fire": (75.84, 30.25),
                     "receptors": {"Delhi": (77.21, 28.61), "Chandigarh": (76.78, 30.73)}, "dir": 315},
    "uttarakhand": {"label": "Uttarakhand forest fires", "fuel": "forest", "fire": (79.45, 29.38),
                    "receptors": {"Haldwani": (79.51, 29.22), "Dehradun": (78.03, 30.32)}, "dir": 315},
}


def tab_smoke(ctx):
    default = ctx["region"] if ctx["region"] in SMOKE else "punjab_delhi"
    region = st.segmented_control("Case", list(SMOKE), default=default, format_func=lambda r: SMOKE[r]["label"],
                                  key="smoke_region") or default
    cfg = SMOKE[region]
    left, right = st.columns([1.1, 2])
    with left:
        src_mode = st.radio("Fires", ["Satellite fire points (FIRMS)", "Place a fire yourself"], key="smoke_src")
        sources = None
        if src_mode.startswith("Satellite"):
            df = ui.guard("FIRMS fire points", firms_points, region, ctx["date"])
            if df is not None:
                st.caption(f"{len(df):,} VIIRS detections on {ctx['date']} and the day before.")
                if len(df):
                    from twin import smoke
                    sources = smoke.firms_to_sources(df)
                else:
                    st.info("No fire detections in this region for this date. Pick another date or place a fire.")
        else:
            sources = smoke_user_fire(region, cfg)
        st.markdown("**Weather for the run**")
        speed = st.slider("Wind speed (m/s)", 0.5, 10.0, 3.0, 0.5, key="smoke_ws")
        wdir = st.slider("Wind from (°)", 0, 359, cfg["dir"], 5, key=f"smoke_wd_{region}")
        blh = st.slider("Mixing height, BLH (m)", 200, 2000, 1000, 50, key="smoke_blh",
                        help="Winter nights: 200–400 m. Sunny afternoons: 1500 m and more.")
        hours = st.select_slider("Run length", [24, 48], 48, format_func=lambda h: f"{h} h", key="smoke_hours")
        receptor = st.selectbox("Watch city", list(cfg["receptors"]), key=f"smoke_rec_{region}")
        if st.button("Run smoke model", type="primary", disabled=not sources, width="stretch", key="smoke_run"):
            ss.smoke_req = dict(sources_json=json.dumps(sources, default=str), speed=speed, dir_deg=float(wdir),
                                blh=float(blh), region=region, hours=int(hours))
    with right:
        req = ss.get("smoke_req")
        if not req or req["region"] != region:
            ui.empty_state("Smoke plume", "Choose fires and weather on the left, then run the smoke model.")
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
    m = folium.Map(location=[(la + ha) / 2, (lo + hi) / 2], zoom_start=7, tiles=CARTO_DARK, attr=CARTO_ATTR)
    folium.CircleMarker([ss[klat], ss[klon]], radius=8, color=ui.SAFFRON, fill=True).add_to(m)
    out = st_folium(m, height=260, use_container_width=True, returned_objects=["last_clicked"], key=f"fire_map_{region}")
    click = (out or {}).get("last_clicked")
    if click and click != ss.get(f"fire_click_{region}"):
        ss[f"fire_click_{region}"] = click
        ss[klon], ss[klat] = round(click["lng"], 3), round(click["lat"], 3)
        st.rerun()
    st.caption("Click the map to move the fire.")
    c1, c2 = st.columns(2)
    lon = c1.number_input("Longitude", lo, hi, key=klon, format="%.3f")
    lat = c2.number_input("Latitude", la, ha, key=klat, format="%.3f")
    from twin import smoke
    fuels = list(smoke.PRESETS)
    fuel = st.selectbox("Fuel", fuels, index=fuels.index(cfg["fuel"]) if cfg["fuel"] in fuels else 0,
                        format_func=lambda f: f.replace("_", " "), key=f"fire_fuel_{region}")
    area = st.slider("Fire area (ha)", 0, 50000, 5000, 500, key=f"fire_area_{region}")
    burn_h = st.slider("Burning time (h)", 1, 24, 6, key=f"fire_hours_{region}")
    if not area:
        return None
    kg = smoke.fire_emission_kg(area, **smoke.PRESETS[fuel])
    st.caption(f"Emission: {kg:,.0f} kg PM2.5 (area × fuel load × combustion × emission factor).")
    return [{"lon": lon, "lat": lat, "pm25_kg": float(kg), "start_h": 0, "duration_h": float(burn_h)}]


def smoke_views(pm, req, rec_ll, receptor):
    import plotly.express as px
    from twin import smoke

    at = lambda da: float(da.sel(lon=rec_ll[0], lat=rec_ll[1], method="nearest").mean("time"))  # noqa: E731
    night = ui.guard("Winter-night run", smoke_run, **{**req, "blh": 300.0}) if req["blh"] > 300 else None
    c_day = at(pm)
    items = [dict(label=f"Smoke PM2.5 at {receptor}", value=fmt(c_day, 0), unit="µg/m³",
                  sub=f"Mean over {req['hours']} h, BLH {req['blh']:.0f} m"),
             dict(label="Peak anywhere", value=fmt(float(pm.max()), 0), unit="µg/m³", sub="Highest hourly cell")]
    if night is not None:
        c_night = at(night)
        items.append(dict(label="Same smoke, winter night", value=f"×{fmt(c_night / c_day, 1)}" if c_day > 0 else "–",
                          sub=f"BLH {req['blh']:.0f} m → 300 m: {fmt(c_day, 0)} → {fmt(c_night, 0)} µg/m³", tone="danger"))
    ui.kpi_row(items)
    st.caption("Same fires, same wind. A shallow night-time mixing layer squeezes the smoke into less air, "
               "so the concentration rises roughly in proportion.")

    step = max(1, pm.sizes["time"] // 24)
    frames = pm.isel(time=slice(None, None, step))
    z = frames.where(frames >= 1).values
    fig = px.imshow(z, x=pm["lon"].values, y=pm["lat"].values, animation_frame=0, origin="lower",
                    color_continuous_scale=ui.PM25_SCALE, range_color=(0, ui.PM25_BREAKS[-1]), aspect="equal",
                    labels={"color": "µg/m³"})
    hours = [str(t) for t in frames["time"].values]
    for s, h in zip(fig.layout.sliders[0].steps, hours):
        s.label = f"+{h} h" if h.isdigit() else h[:16]
    fig.layout.sliders[0].currentvalue = dict(prefix="", font=dict(color=ui.INK, size=13))
    fig.add_scatter(x=[rec_ll[0]], y=[rec_ll[1]], mode="markers+text", text=[receptor], textposition="top center",
                    marker=dict(color=ui.INK, size=8, symbol="diamond"), textfont=dict(color=ui.INK), showlegend=False)
    ui.section("Plume", "PM2.5 added by these fires (background pollution not included). Press play.")
    chart(ui.style(fig, 520), "smoke_anim")

    ui.section("Air quality category", "CPCB National AQI from the first 24 h mean of smoke PM2.5.")
    day = pm.isel(time=slice(0, 24)).mean("time").values
    aqi = smoke.aqi_pm25(day.ravel()).reshape(day.shape)  # 1-D call: aqi_pm25 transposes 2-D input (smoke.py:157)
    aqi = np.where(np.asarray(aqi) <= 0, np.nan, aqi)
    fig2 = ui.map_fig(aqi, pm["lon"].values, pm["lat"].values, ui.AQI_SCALE, "AQI", zmin=0, zmax=500, height=440)
    st_ = quiet(aq_stations)
    if st_ is not None and len(st_):
        fig2.add_scatter(x=st_["lon"], y=st_["lat"], mode="markers", text=st_["name"], name="CPCB stations",
                         marker=dict(color="rgba(0,0,0,0)", size=9, line=dict(color=ui.INK, width=1.5)),
                         hovertemplate="%{text}<extra>station</extra>")
    else:
        st.caption("Station overlay appears when CPCB/OpenAQ files are in data/raw/aq/.")
    chart(fig2, "smoke_aqi")
    ui.md('<div class="ict-chips">' + "".join(ui.pill(f"{n} ≤{hi}", c, dark_text=n not in ("Very poor", "Severe"))
                                                for hi, n, c in ui.AQI_BANDS) + "</div>")


# ====================================================================== 5. Risk & Actions
def tab_risk(ctx):
    rain, dur = ss.get("flood_rain", 150), ss.get("flood_dur", 24)
    ui.section("What to fix first", f"Bengaluru assets ranked by flood chance for {rain} mm in {dur} h "
                                    "(set on the City Flood Twin tab).")
    if ui.guard("Bengaluru land layers", city_layers) is None or ui.guard("Drainage preparation", city_hydro) is None:
        return
    df = ui.guard("Assets at risk", flood_assets, rain, dur)
    if df is None:
        return
    if not len(df):
        st.info("No mapped asset sits in a flooded cell for this storm.")
        return
    # severity comes from twin.risk.severity (high ≥ 0.7, medium ≥ 0.4)
    tones = {"high": ("High", ui.DANGER), "medium": ("Medium", ui.SAFFRON), "low": ("Low", ui.CYAN)}
    deepest = df.loc[df["depth_m"].idxmax()] if df["depth_m"].notna().any() else None
    ui.kpi_row([
        dict(label="Assets in flood cells", value=f"{len(df):,}", sub="Mapped from OSM and BBMP"),
        dict(label="High severity", value=str(int((df["severity"] == "high").sum())), sub="Chance ≥ 70%", tone="danger"),
        dict(label="Medium severity", value=str(int((df["severity"] == "medium").sum())), sub="Chance 40–70%",
             tone="saffron"),
        dict(label="Deepest at an asset", value=fmt(deepest["depth_m"], 2) if deepest is not None else "–", unit="m",
             sub=str(deepest["name"] or "Unnamed") if deepest is not None else ""),
    ])
    st.write("")
    top = df.head(10)
    ui.asset_cards([dict(rank=i + 1, name=r["name"] or "Unnamed", type=r["type"], prob=float(r["prob"]),
                         depth_m=float(r["depth_m"]) if np.isfinite(r["depth_m"]) else 0.0, action=r["action"],
                         severity=tones.get(r["severity"], tones["low"])[0],
                         color=tones.get(r["severity"], tones["low"])[1]) for i, r in top.iterrows()])
    ui.section("All assets", "")
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "prob": st.column_config.ProgressColumn("Flood chance", min_value=0.0, max_value=1.0, format="percent"),
        "depth_m": st.column_config.NumberColumn("Depth (m)", format="%.2f"),
        "severity": st.column_config.TextColumn("Severity"), "action": st.column_config.TextColumn("Action", width="large")})
    st.download_button("Download CSV", df.to_csv(index=False).encode(), f"blr_assets_at_risk_{rain}mm_{dur}h.csv",
                       "text/csv")


# ====================================================================== 6. Hindcasts
EVENT_TEXT = {
    "blr_flood_2022": ("Bengaluru floods", "Do the twin's hotspots match the places BBMP reported flooded?"),
    "delhi_smog_2024": ("Delhi smog", "Do crop fires in Punjab plus the wind explain the PM2.5 spike at CPCB stations?"),
    "uk_fire_2024": ("Uttarakhand forest fires", "Does the smoke path match station PM2.5 downwind?"),
}


@st.cache_data(ttl=300)
def hindcast_csv(key: str):
    return pd.read_csv(C.need(C.OUTPUTS / f"hindcast_{key}.csv",
                              "Write it from a hindcast run of this event: columns time, observed, model "
                              "(PM2.5 µg/m³ at the station)."), parse_dates=["time"])


@st.cache_data(show_spinner="Re-forecasting each day of the event…")
def blr_rain_hindcast(start: str, end: str):
    rows = []
    for d in pd.date_range(start, end):
        obs = float(nat_state(d.date().isoformat())["rain"].isel(time=-1)
                    .sel(lat=BLR_CENTRE[0], lon=BLR_CENTRE[1], method="nearest"))
        fc = lead_slice(nat_forecast((d - pd.Timedelta(days=1)).date().isoformat())["rain"], 1)
        mem = fc.sel(lat=BLR_CENTRE[0], lon=BLR_CENTRE[1], method="nearest").values
        rows.append({"time": d, "observed": obs, "model": float(np.mean(mem)), "lo": float(np.min(mem)),
                     "hi": float(np.max(mem))})
    return pd.DataFrame(rows)


@st.cache_data(ttl=300)
def blr_flood_spots():
    import geopandas as gpd
    files = [f for f in C.need(C.RAW / "opencity", "Download BBMP flood-vulnerable spots from data.opencity.in "
                                                  "(DATA_SOURCES.md).").rglob("*")
             if "flood" in f.name.lower() and f.suffix.lower() in (".geojson", ".gpkg", ".shp", ".kml")]
    if not files:
        raise FileNotFoundError(f"Missing {C.RAW / 'opencity'}/*flood*.geojson. Save the BBMP flood-spot layer there.")
    return pd.concat([gpd.read_file(f) for f in files], ignore_index=True)


def tab_hindcasts(ctx):
    import plotly.graph_objects as go
    for key, ev in C.EVENTS.items():
        title, question = EVENT_TEXT.get(key, (key, ""))
        ui.section(f"{title}, {pd.Timestamp(ev['start']):%d %b} to {pd.Timestamp(ev['end']):%d %b %Y}", question)
        if key == "blr_flood_2022":
            hindcast_blr(ev)
            continue
        df = ui.guard(f"{title} station series", hindcast_csv, key)
        if df is None:
            continue
        if "city" in df:  # one CPCB city per view
            city = st.radio("Station city", sorted(df["city"].unique()), horizontal=True, key=f"hc_city_{key}")
            df = df[df["city"] == city]
        from twin.hindcast import series_skill
        s = series_skill(df.set_index("time")["model"], df.set_index("time")["observed"])
        ui.kpi_row([dict(label="Mean error", value=fmt(s["mae"], 0), unit="µg/m³", sub=f"{s['n']} hours"),
                    dict(label="Bias", value=fmt(s["bias"], 0), unit="µg/m³", sub="Model minus observed"),
                    dict(label="Correlation", value=fmt(s["r"], 2), sub="Pearson r", tone="saffron"),
                    dict(label="Peak timing", value=fmt(s["peak_lag_h"], 0), unit="h", sub="Model peak minus observed")])
        fig = go.Figure([go.Scatter(x=df["time"], y=df["observed"], name="Observed (CPCB)", line=dict(color=ui.INK)),
                         go.Scatter(x=df["time"], y=df["model"], name="Twin", line=dict(color=ui.SAFFRON))])
        chart(ui.style(fig, 320), f"hc_{key}")


def hindcast_blr(ev):
    import plotly.graph_objects as go
    rain = ui.guard("IMD rain vs forecast at Bengaluru", blr_rain_hindcast, ev["start"], ev["end"])
    if rain is None:
        return
    fig = go.Figure([
        go.Bar(x=rain["time"], y=rain["observed"], name="Observed (IMD)", marker_color="#2F7BD9"),
        go.Scatter(x=rain["time"], y=rain["model"], name="Day +1 forecast", mode="lines+markers",
                   line=dict(color=ui.SAFFRON),
                   error_y=dict(type="data", symmetric=False, array=rain["hi"] - rain["model"],
                                arrayminus=rain["model"] - rain["lo"], color="rgba(246,166,35,.45)")),
    ])
    fig.update_yaxes(title="mm/day")
    chart(ui.style(fig, 320), "hc_blr_rain")
    peak = rain.loc[rain["observed"].idxmax()]
    st.caption(f"Peak IMD day: {peak['time']:%d %b} with {peak['observed']:.0f} mm. "
               "Below, that day's rain drives the flood engine and is checked against reported flood spots.")
    if ui.guard("Bengaluru land layers", city_layers) is None or ui.guard("Drainage preparation", city_hydro) is None:
        return
    spots = ui.guard("BBMP flood spots", blr_flood_spots)
    if spots is None:
        return
    from twin.hindcast import flood_skill
    _, depth = flood_ensemble(float(peak["observed"]), 24.0)
    s = flood_skill(depth, city_layers(), spots)
    ui.kpi_row([dict(label="Reported spots caught", value=f"{s['n_hit']} / {s['n_observed']}",
                     sub="Model water > 0.3 m within 250 m"),
                dict(label="Detection rate", value=fmt(100 * s["pod"], 0), unit="%", sub="Probability of detection",
                     tone="saffron"),
                dict(label="Modelled flooded area", value=fmt(s["flooded_ha"], 0), unit="ha",
                     sub=f"{fmt(100 * s['flooded_frac'], 1)}% of the city grid")])


# ====================================================================== about
def about():
    with st.expander("About this twin and its honest limits"):
        ui.md("""<ul class="ict-limits">
<li>These are <b>screening models</b>, not full physics. Flood = SCS curve-number runoff, drain capacity and
height above nearest drainage, not a 2-D hydraulic model. Smoke = particles in a uniform wind with a well-mixed
boundary layer, not WRF-Chem. Heat = land-cover-based surface temperature change.</li>
<li>Small land changes (a lake, a building, a drain) do not change rainfall or temperature here. The twin says so
and shows the impact on flooding, heat and greenness instead.</li>
<li>Flood probability comes from perturbing rain amount (±20 %) and duration (±25 %), 30 runs.</li>
<li>Smoke maps show PM2.5 added by the fires only, not total air quality.</li>
<li>Rough constants (fuel loads, emission factors, dispersion, heat coefficients) are flagged in code and are
calibrated against CPCB and MODIS where data exists.</li>
<li>Nothing on this page is synthetic. A panel without data says what to download instead of drawing something.</li>
<li><b>Data:</b> IMD gridded rain and temperature, NASA IMERG, ERA5 wind and mixing height, Copernicus DEM,
ESA WorldCover, OpenStreetMap, BBMP / OpenCity layers, NASA FIRMS fire points, CPCB / OpenAQ PM2.5,
MODIS land surface temperature and NDVI.</li></ul>""")


# ====================================================================== main
def main():
    ui.hero(status_lights())
    ctx = sidebar()
    tabs = st.tabs(["National Twin", "City Flood Twin", "Decision Lab", "Smoke & Fire", "Risk & Actions", "Hindcasts"])
    for tab, fn in zip(tabs, (tab_national, tab_city_flood, tab_decision_lab, tab_smoke, tab_risk, tab_hindcasts)):
        with tab:
            ui.guard(fn.__name__.removeprefix("tab_").replace("_", " "), fn, ctx)
    about()


main()
