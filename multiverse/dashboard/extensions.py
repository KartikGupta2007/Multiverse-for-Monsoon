"""City zoom tab: the live Prime and Multiverse rollouts drive Claude Max's bridge/ (India -> street, self-correction,
chance maps, people affected). Imports bridge only here, never from dashboard/client.py (D11)."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard import client
from dashboard.maps import CHANNELS, line_chart, pair_figure

NAMES = [c[0] for c in CHANNELS]
STRIDE = 4  # the 30 m city grids are about 2000 x 2200 cells; every 4th cell (120 m) keeps the browser fast
BLR = (12.97, 77.59)


def _blocks(z, how):
    """Reduce a 30 m grid to STRIDE x STRIDE blocks: max keeps thin flooded streets visible, mean for smooth fields."""
    h, w = (z.shape[0] // STRIDE) * STRIDE, (z.shape[1] // STRIDE) * STRIDE
    b = np.asarray(z, float)[:h, :w].reshape(h // STRIDE, STRIDE, w // STRIDE, STRIDE)
    return np.nanmax(b, axis=(1, 3)) if how == "max" else np.nanmean(b, axis=(1, 3))


def _city_map(a, b, transform, titles, unit, cmap, zr, how="mean", height=430) -> go.Figure:
    """Two 30 m city maps side by side (Prime, Multiverse), shared colour range."""
    a, b = _blocks(a, how), _blocks(b, how)
    lon = transform.c + transform.a * STRIDE * (np.arange(a.shape[1]) + 0.5)
    lat = transform.f + transform.e * STRIDE * (np.arange(a.shape[0]) + 0.5)
    fig = make_subplots(rows=1, cols=2, subplot_titles=titles, horizontal_spacing=0.05)
    for n, z in enumerate((a, b), start=1):
        fig.add_trace(go.Heatmap(z=z, x=lon, y=lat, zmin=zr[0], zmax=zr[1], colorscale=cmap,
                                 showscale=n == 2, colorbar=dict(title=unit, thickness=10),
                                 hovertemplate=f"%{{y:.3f}}°N %{{x:.3f}}°E<br>%{{z:.2f}} {unit}<extra></extra>"),
                      row=1, col=n)
        fig.update_yaxes(scaleanchor=f"x{'' if n == 1 else n}", showgrid=False, ticksuffix="°N", row=1, col=n)
        fig.update_xaxes(showgrid=False, ticksuffix="°E", row=1, col=n)
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="white")
    return fig


@st.cache_data(show_spinner="Bengaluru flood engine: 10 storm runs (about 20 s, a minute the first time)…",
               max_entries=16)
def _flood(roll, init, day: int, factor: float) -> dict:
    from bridge import city
    f = city.city_flood(roll, init, day, local_factor=factor, n=10)
    keep = ("rain_mm", "lake_fill", "depth", "prob", "flooded_ha", "people", "buildings", "transform")
    return {**{k: f[k] for k in keep}, "hotspots": len(f["hotspots"])}


@st.cache_data(show_spinner="Bengaluru heat map…", max_entries=16)
def _heat(roll, init, day: int) -> dict:
    from bridge import city
    return city.city_heat(roll, init, day)


@st.cache_data(show_spinner="Smoke on the twin's winds…", max_entries=16)
def _smoke(roll, fires: tuple, day: int) -> dict:
    from bridge import city
    s = city.smoke(roll, [dict(f) for f in fires], day)
    d = s["pm25_daily"]
    return {"pm25": d.values, "lat": d.lat.values, "lon": d.lon.values, "bbox": s["bbox"]}


@st.cache_data(show_spinner="Chance maps: 10 live runs per timeline…", max_entries=8)
def _ensemble(url: str, init, doy, steps: int) -> dict:
    from bridge import sim
    e = sim.ensemble(lambda i, d, s, p: client.simulate(url, i, d, s, p)[0], init, doy, steps, n=10)
    return {"chance": e["chance"], "spread": e["spread"]}


def _fmt(v, unit=""):
    return "no data here" if v is None else f"{v:,.0f}{unit}"  # None: that layer is missing on this machine


def render(url, prime, multi, init, init_m, doy, steps, shock_text, lat, lon, lsm, labels):
    st.caption(f"The same two live runs (Timeline Prime, and Multiverse with {shock_text}) drive our India Climate "
               "Twin engines through bridge/. Screening model: 1-degree twin output scaled to a city with rough "
               "rules, then simple flood, heat and smoke engines.")
    try:
        import bridge.city  # noqa: F401  (adds the India Climate Twin root to sys.path)
        import twin.flood, twin.heat, twin.smoke  # noqa: F401,E401  (its packages: geopandas, rasterio, pysheds)
        has_city = True
    except Exception as e:
        has_city = False
        st.info(f"The city engines are not installed on this machine ({e.__class__.__name__}). The national "
                "panels below still work. On the demo laptop: install the WEATHER root requirements.txt.")
    day = st.slider("Forecast day", 1, steps, 1, key="city_day")
    x = list(range(1, steps + 1))

    st.subheader("India → street: Bengaluru")
    from bridge.city import cell_of, city_rain_series
    rp, rm = city_rain_series(prime, init), city_rain_series(multi, init_m)
    st.markdown("The twin's rain in Bengaluru's 1-degree cell, day by day. A shock anywhere in India reaches the "
                "city only if the twin carries it there.")
    st.plotly_chart(line_chart(list(range(-2, steps + 1)), {"Prime": rp, "Multiverse": rm}, "mm/day, Bengaluru cell"),
                    width="stretch")
    if has_city and st.toggle("Run the Bengaluru flood, heat and smoke engines", key="city_on"):
        st.caption("The city layers (30 m terrain, drains, lakes, land cover) come from our earlier India Climate Twin, "
                   "built in this same hackathon. The storm factor below is a rough downscaling knob, not a fitted "
                   "model: it turns the twin's 1-degree cell rain into a city storm.")
        factor = st.slider("Storm factor: city storm rain / 1-degree cell rain (rough)", 1.0, 8.0, 1.0, 0.5,
                           help="A 1-degree cell averages rain over about 100 km; a city storm is heavier. 1 = no "
                                "scaling. Calibrated later against the Sept 2022 hindcast.")
        fp, fm = _flood(prime, init, day, factor), _flood(multi, init_m, day, factor)
        st.markdown(f"**Flood on day {day}.** Rain in the city's cell drives 10 storm runs of the flood engine on "
                    "30 m terrain, drains and lakes. Lakes start part full from the rain of the days before.")
        cols = st.columns(4)
        for c, (lab, key, unit) in zip(cols, [("Storm rain", "rain_mm", " mm"), ("Flooded > 0.3 m", "flooded_ha", " ha"),
                                              ("Hotspots", "hotspots", ""), ("Buildings in water", "buildings", "")]):
            c.metric(lab, _fmt(fm[key], unit), None if fm[key] is None or fp[key] is None
                     else f"{fm[key] - fp[key]:+,.0f} vs Prime")
        dmax = max(float(np.nanmax(fp["depth"])), float(np.nanmax(fm["depth"])), 0.3)
        st.plotly_chart(_city_map(fp["depth"], fm["depth"], fp["transform"], ["Water depth, Prime (m)",
                                  "Water depth, Multiverse (m)"], "m", "Blues", (0, dmax), how="max"), width="stretch")
        st.plotly_chart(_city_map(fp["prob"], fm["prob"], fp["transform"], ["Flood chance, Prime",
                                  "Flood chance, Multiverse"], "0–1", "YlOrRd", (0, 1), how="max"), width="stretch")

        hp, hm = _heat(prime, init, day), _heat(multi, init_m, day)
        st.markdown(f"**Heat on day {day}.** The twin's air temperature in the city's cell, plus the city's own pattern "
                    "from land cover (built-up areas run hotter than parks and lakes).")
        c1, c2, c3 = st.columns(3)
        c1.metric("City cell, Prime", f"{hp['t_cell_c']:.1f} °C")
        c2.metric("City cell, Multiverse", f"{hm['t_cell_c']:.1f} °C", f"{hm['t_cell_c'] - hp['t_cell_c']:+.2f} °C")
        c3.metric("People in the hottest 10 %", _fmt(hm["hottest_10pct_people"]))
        lo_ = float(np.nanmin([np.nanmin(hp["t_map_c"]), np.nanmin(hm["t_map_c"])]))
        hi_ = float(np.nanmax([np.nanmax(hp["t_map_c"]), np.nanmax(hm["t_map_c"])]))
        st.plotly_chart(_city_map(hp["t_map_c"], hm["t_map_c"], hp["transform"], ["Air temperature, Prime (°C)",
                                  "Air temperature, Multiverse (°C)"], "°C", "RdYlBu_r", (lo_, hi_)), width="stretch")

        st.markdown(f"**Crop-fire smoke from day {day}.** A field fire is carried by the twin's own 10 m winds for "
                    "48 hours; the map is the second day's mean PM2.5.")
        c1, c2, c3, c4 = st.columns(4)
        f_lat = c1.number_input("Fire lat (°N)", 8.0, 36.0, 30.5, 0.5, key="fire_lat")
        f_lon = c2.number_input("Fire lon (°E)", 66.0, 99.0, 75.5, 0.5, key="fire_lon")
        f_ha = c3.number_input("Burnt area (ha)", 10.0, 20000.0, 500.0, 50.0, key="fire_ha")
        fuel = c4.selectbox("Fuel", ["rice_straw", "forest"], format_func=lambda f: f.replace("_", " "), key="fuel")
        fires = ((("lat", f_lat), ("lon", f_lon), ("hectares", f_ha), ("fuel", fuel)),)
        sp, sm_ = _smoke(prime, fires, day), _smoke(multi, fires, day)
        k = min(1, len(sp["pm25"]) - 1)
        top = max(float(sp["pm25"][k].max()), float(sm_["pm25"][k].max()), 1.0)
        fig = make_subplots(rows=1, cols=2, subplot_titles=["PM2.5 added, Prime (µg/m³)", "PM2.5 added, Multiverse"],
                            horizontal_spacing=0.05)
        for n, s in enumerate((sp, sm_), start=1):
            fig.add_trace(go.Heatmap(z=s["pm25"][k], x=s["lon"], y=s["lat"], zmin=0, zmax=top, colorscale="OrRd",
                                     showscale=n == 2, colorbar=dict(thickness=10)), row=1, col=n)
            fig.add_trace(go.Scatter(x=[f_lon], y=[f_lat], mode="markers", showlegend=False, hoverinfo="skip",
                                     marker=dict(symbol="x", size=10, color="#1d1d1b")), row=1, col=n)
            fig.update_yaxes(scaleanchor=f"x{'' if n == 1 else n}", ticksuffix="°N", row=1, col=n)
            fig.update_xaxes(ticksuffix="°E", row=1, col=n)
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="white")
        st.plotly_chart(fig, width="stretch")

    st.subheader("Self-correcting twin")
    st.markdown("Add one observation for the last observed day. bridge.sim.assimilate blends it into the start state "
                "(optimal interpolation), and the twin runs again live. The map shows what the observation changes.")
    c1, c2, c3, c4 = st.columns(4)
    o_ch = c1.selectbox("Observed", [0, 1, 5], format_func=lambda i: CHANNELS[i][1], key="obs_ch")
    o_lat = c2.number_input("Lat (°N)", float(lat[0]), float(lat[-1]), BLR[0], 0.5, key="obs_lat")
    o_lon = c3.number_input("Lon (°E)", float(lon[0]), float(lon[-1]), BLR[1], 0.5, key="obs_lon")
    i, j = cell_of(o_lat, o_lon)
    had = float(init[-1, o_ch, i, j]) * CHANNELS[o_ch][3] + CHANNELS[o_ch][4]
    o_val = c4.number_input(f"Value ({CHANNELS[o_ch][2]})", value=round(had + (3.0 if o_ch == 0 else 20.0), 1),
                            key="obs_val", help=f"The twin had {had:.1f} {CHANNELS[o_ch][2]} in that cell.")
    from bridge import sim
    phys = (o_val - CHANNELS[o_ch][4]) / CHANNELS[o_ch][3]
    corrected = sim.assimilate(init, [{"lat": o_lat, "lon": o_lon, "channel": NAMES[o_ch], "value": phys}])
    fixed, ms = client.simulate(url, corrected, doy, steps)
    st.caption(f"The twin had {had:.1f} {CHANNELS[o_ch][2]} there; corrected run took {ms:.0f} ms (live).")
    k0 = o_ch
    a = np.concatenate([init[-1:, k0], prime[:, k0]]) * CHANNELS[k0][3] + CHANNELS[k0][4]
    b = np.concatenate([corrected[-1:, k0], fixed[:, k0]]) * CHANNELS[k0][3] + CHANNELS[k0][4]
    st.plotly_chart(pair_figure(a, b, lat, lon, lsm, labels, [f"Before: {CHANNELS[k0][1]} ({CHANNELS[k0][2]})",
                                "After the observation", f"Change ({CHANNELS[k0][2]})"], CHANNELS[k0][2],
                                CHANNELS[k0][5]), width="stretch")

    st.subheader("Chance maps and people affected")
    st.markdown("Ten live runs per timeline, each from a slightly nudged start state (bridge.sim.ensemble). The map is "
                "the share of runs with more than 10 mm of rain; the chart counts people living in cells flagged for "
                "heavy rain (WorldPop, extras/population_1deg.npz).")
    if st.toggle("Run the chance maps (20 more live calls)", key="ens_on"):
        ep, em = _ensemble(url, init, doy, steps), _ensemble(url, init_m, doy, steps)
        st.plotly_chart(pair_figure(ep["chance"]["tp>10mm"], em["chance"]["tp>10mm"], lat, lon, lsm, labels[1:],
                                    ["Chance of > 10 mm, Prime", "Chance of > 10 mm, Multiverse", "Multiverse minus Prime"],
                                    "", "Blues"), width="stretch")
        pa, pb = sim.people_affected(prime[:, 1] > 10.0), sim.people_affected(multi[:, 1] > 10.0)
        st.plotly_chart(line_chart(x, {"People under > 10 mm rain, Prime": pa["per_day"] / 1e6,
                                       "People under > 10 mm rain, Multiverse": pb["per_day"] / 1e6}, "million people"),
                        width="stretch")
