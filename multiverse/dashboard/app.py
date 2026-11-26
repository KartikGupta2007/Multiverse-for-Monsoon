"""Multiverse of Monsoon dashboard. Run from multiverse/:  .venv/bin/streamlit run dashboard/app.py

Every map comes from a live call to the server (dashboard/client.py); nothing is pre-rendered.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `streamlit run` finds monsoon/, eval/, dashboard/

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import client, config, whatif
from dashboard.maps import CHANNELS, compare_figure, pair_figure, pick_figure, rollout_figure
from monsoon import data, regions

st.set_page_config(page_title="Multiverse of Monsoon", layout="wide")
st.markdown("""<style>
  .block-container { padding-top: 2rem; max-width: 1500px; }
  button, input, [data-baseweb="select"] > div, [data-baseweb="input"] { border-radius: 0 !important; }
  .stMetric { border-left: 3px solid #0f7f8a; padding-left: .75rem; }
</style>""", unsafe_allow_html=True)

NAMES = [c[0] for c in CHANNELS]
# Custom shock amplitude slider per channel: (min, max, default) in display units, and display -> physical factor.
CUSTOM = {"t2m": (-10.0, 10.0, 3.0, 1.0), "tp": (-50.0, 50.0, 20.0, 1.0), "u10": (-10.0, 10.0, -4.0, 1.0),
          "v10": (-10.0, 10.0, -4.0, 1.0), "msl": (-20.0, 20.0, -6.0, 100.0), "tcwv": (-20.0, 20.0, 10.0, 1.0)}
PRESETS = {"Warm Bay of Bengal": "warm_bay", "Weaker Arabian Sea wind": "weak_arabian_wind",
           "Zero shock": "zero", "Custom": "custom"}


@st.cache_resource
def dataset():
    """(arr float32 [T, 6, 32, 36], times, lat, lon, land-sea mask) from the local kit file."""
    ds = data.load(config.DATA_PATH)
    return (data.to_array(ds), pd.DatetimeIndex(ds.time.values), ds.lat.values, ds.lon.values,
            data.static(config.DATA_PATH)["lsm"])


@st.cache_data
def interesting(split: str) -> list[dict]:
    from eval.windows import interesting_days  # chosen by rule, never by date
    return interesting_days(split)


def init_window(arr, times, last: pd.Timestamp):
    """3 consecutive days ending at `last` -> (init_states, doy_sincos, index of last) or None if there is a gap."""
    i = times.get_indexer([last])[0]
    if i < 2 or times[i] - times[i - 2] != pd.Timedelta(days=2):
        return None
    return arr[i - 2:i + 1], data.doy_sincos(times[i:i + 1])[0], i


@st.cache_data(show_spinner="Running the model on the server…", max_entries=64)
def run(url: str, last_iso: str, steps: int, spec_json: str):
    """One live call. spec_json 'null' = Timeline Prime (no perturbation); otherwise a ShockSpec."""
    arr, times, *_ = dataset()
    init, doy, _ = init_window(arr, times, pd.Timestamp(last_iso))
    spec = json.loads(spec_json)
    pert = None if spec is None else delta(spec, init[-1])
    return client.simulate(url, init, doy, steps, pert, timeout=config.TIMEOUT_S)


def delta(spec: dict, state) -> np.ndarray:
    """ShockSpec -> physical delta. 'region' (Science tab only): t2m + dK over one monsoon.regions mask."""
    if spec["name"] != "region":
        return regions.shock(spec, state)
    d = np.zeros((6,) + state.shape[1:], np.float32)
    d[0][regions.mask(spec["region"])] = spec["dK"]
    return d


def fmt_max(v: float) -> str:
    return "0.0" if v == 0 else f"{v:.3g}"


def describe(spec: dict) -> str:
    if spec["name"] == "warm_bay":
        return f"Bay of Bengal temperature {spec['dK']:+g} K"
    if spec["name"] == "weak_arabian_wind":
        return f"Arabian Sea wind × {spec['factor']:g}"
    if spec["name"] == "zero":
        return "no shock (zero)"
    k = NAMES.index(spec["channel"])
    amp = spec["amplitude"] / CUSTOM[spec["channel"]][3]
    return (f"{CHANNELS[k][1].lower()} {amp:+g} {CHANNELS[k][2]} within {spec['radius_deg']:.1f}° of "
            f"{spec['lat']:.1f}°N, {spec['lon']:.1f}°E")


def lines(x, series: dict, ytitle: str, height=240) -> go.Figure:
    colours = ["#0f7f8a", "#c73a1d", "#6b7f2a", "#7a5195", "#d08c00", "#3b5b92"]
    fig = go.Figure([go.Scatter(x=x, y=y, name=n, mode="lines+markers", line=dict(color=colours[i % 6]))
                     for i, (n, y) in enumerate(series.items())])
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=1.2), xaxis=dict(title="Day", dtick=1),
                      yaxis=dict(title=ytitle, rangemode="tozero", gridcolor="#eee"))
    return fig


if not config.DATA_PATH.exists():
    st.error(f"Kit data not found at {config.DATA_PATH}. Download it with the commands in issue #25, "
             "or set MONSOON_DATA.")
    st.stop()
arr, times, lat, lon, lsm = dataset()

# A click on the pick map moves the custom shock centre. Applied before the inputs exist (Streamlit rule).
_pts = (st.session_state.get("pick") or {}).get("selection", {}).get("points", [])
if _pts and (_pts[0]["y"], _pts[0]["x"]) != st.session_state.get("pick_seen"):
    st.session_state.pick_seen = (_pts[0]["y"], _pts[0]["x"])
    st.session_state.c_lat, st.session_state.c_lon = float(_pts[0]["y"]), float(_pts[0]["x"])

with st.sidebar:
    st.header("Server")
    url = st.text_input("URL", config.SERVER_URL)
    try:
        h = client.health(url)
        st.caption(f"{h.get('status')} · model `{h.get('model_name')}`")
    except Exception as e:
        st.error(f"Server not reachable: {e}")
        st.stop()
    if st.button("Run again (new live calls)"):
        run.clear()

    st.header("Start day")
    split = st.radio("Split", ["val", "test", "train"], horizontal=True)
    picks = interesting(split)
    names = ["Pick a date"] + [f"{p['type'].replace('_', ' ')} ({p['event_day']})" for p in picks]
    choice = st.selectbox("Interesting days (chosen by rule)", names, index=1 if picks else 0)
    if choice == "Pick a date":
        last = pd.Timestamp(st.date_input("Last observed day", times[-1].date(),
                                          min_value=times[2].date(), max_value=times[-1].date()))
    else:
        p = picks[names.index(choice) - 1]
        last = pd.Timestamp(p["event_day"]) - pd.Timedelta(days=1)
        st.caption(p["label"])
    steps = st.slider("Days to simulate", 1, 30, 10)

    st.header("Shock")
    said = st.text_input("Describe a shock in words", placeholder="Warm the Bay of Bengal by 2 degrees")
    wished = whatif.parse(said) if said.strip() else None
    if said.strip() and wished is None:
        st.info(f"Not sure what that means. {whatif.HINT}")
    if wished:
        steps = wished.pop("steps", steps)
        spec, preset = wished, wished["name"]
        st.success(f"Understood: {describe(spec)}, {steps} days.")
        st.caption("Clear the text box to use the controls instead.")
    else:
        preset = PRESETS[st.selectbox("Shock", list(PRESETS))]
        if preset == "warm_bay":
            spec = {"name": "warm_bay", "dK": st.slider("Warming (K)", 0.5, 6.0, 3.0, 0.5)}
            st.caption("Bay of Bengal box: temperature up, water vapour up 5 % per K.")
        elif preset == "weak_arabian_wind":
            spec = {"name": "weak_arabian_wind",
                    "factor": st.slider("Wind kept (share of today's wind)", 0.1, 1.0, 0.6, 0.05)}
            st.caption("Arabian Sea box: both wind components scaled down.")
        elif preset == "zero":
            spec = {"name": "zero"}
            st.caption("Adds nothing. The Multiverse must equal Timeline Prime exactly.")
        else:
            ch = st.selectbox("Channel", NAMES, format_func=lambda n: CHANNELS[NAMES.index(n)][1])
            st.session_state.setdefault("c_lat", 20.5)
            st.session_state.setdefault("c_lon", 88.5)
            c1, c2 = st.columns(2)
            c_lat = c1.number_input("Centre lat (°N)", float(lat[0]), float(lat[-1]), key="c_lat", step=0.5)
            c_lon = c2.number_input("Centre lon (°E)", float(lon[0]), float(lon[-1]), key="c_lon", step=0.5)
            radius = st.slider("Radius (degrees)", 1.0, 8.0, 3.0, 0.5)
            lo, hi, default, to_phys = CUSTOM[ch]
            unit = CHANNELS[NAMES.index(ch)][2]
            amp = st.slider(f"Amplitude ({unit})", lo, hi, default, 0.5)
            spec = {"name": "custom", "channel": ch, "lat": c_lat, "lon": c_lon, "radius_deg": radius,
                    "amplitude": amp * to_phys}
            st.caption("Full amplitude inside the radius, fading outside it. Click the map in the Multiverse tab to "
                       "move the centre.")

win = init_window(arr, times, last)
if win is None:
    st.warning(f"{last.date()} does not have 3 consecutive observed days before it. Pick another day.")
    st.stop()
init, doy, i_last = win
iso = str(last.date())
labels = [f"{iso} (start)"] + [f"+{n} {(last + pd.Timedelta(days=n)).date()}" for n in range(1, steps + 1)]

try:
    prime, ms_prime = run(url, iso, steps, "null")
    multi, ms_multi = run(url, iso, steps, json.dumps(spec))
    zero, ms_zero = run(url, iso, steps, json.dumps({"name": "zero"}))
except Exception as e:
    st.error(f"Simulation failed: {e}")
    st.stop()

tab_prime, tab_multi, tab_impact, tab_sci = st.tabs(["Timeline Prime", "Multiverse", "Impact", "Science checks"])

with tab_prime:
    st.caption(f"Starts from the 3 observed days ending {iso}, then rolls forward day by day. Screening model.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Inference time (live, from the server)", f"{ms_prime:.1f} ms")
    c2.metric("Days simulated", steps)
    c3.metric("Rain never negative", "yes" if float(prime[:, 1].min()) >= 0 else "NO")
    st.plotly_chart(rollout_figure(np.concatenate([init[-1:], prime]), lat, lon, lsm, labels),
                    width="stretch")

    st.subheader("Check against what happened")
    j = i_last + steps
    if j >= len(times) or times[j] - times[i_last] != pd.Timedelta(days=steps):
        st.caption("The observed days after this start day are not all in the dataset, so there is nothing to "
                   "check against. Pick an earlier day or fewer days.")
    else:
        from team.kit.monsoon_r1.scoring import rmse_lat
        obs = arr[i_last + 1:j + 1]
        persist = np.repeat(init[-1:], steps, axis=0)
        kt = st.radio("Channel ", range(6), format_func=lambda i: CHANNELS[i][1], horizontal=True, key="truth_ch")
        unit, scale = CHANNELS[kt][2], CHANNELS[kt][3]
        r_model = np.array([rmse_lat(prime[n], obs[n])[kt] for n in range(steps)]) * scale
        r_pers = np.array([rmse_lat(persist[n], obs[n])[kt] for n in range(steps)]) * scale
        st.caption('Forecast against the observed days in the dataset, and against "repeat yesterday" (the last '
                   "observed day held fixed). Skill = 1 − model error / repeat-yesterday error; above 0 is better.")
        cols = st.columns(4)
        for c, d in zip(cols, sorted({d for d in (1, 4, 8, steps) if d <= steps})):
            if r_pers[d - 1] > 0:
                c.metric(f"Skill vs repeat yesterday, day {d}", f"{1 - r_model[d - 1] / r_pers[d - 1]:+.2f}")
        st.plotly_chart(lines(list(range(1, steps + 1)), {"Model error": r_model, "Repeat-yesterday error": r_pers},
                              f"RMSE ({unit}), latitude-weighted"), width="stretch")
        titles = [f"Forecast: {CHANNELS[kt][1]} ({unit})", "Observed", f"Observed minus forecast ({unit})"]
        st.plotly_chart(compare_figure(prime, obs, kt, lat, lon, lsm, labels[1:], titles), width="stretch")

with tab_multi:
    pert = regions.shock(spec, init[-1])
    st.caption("The same start day, once as observed (Timeline Prime) and once with the shock added to the last "
               "observed day (Multiverse). The difference map shows where the change goes, day by day. "
               "Screening model.")
    if preset == "custom" and not wished:
        left, right = st.columns([2, 3])
        with left:
            k = NAMES.index(spec["channel"])
            st.plotly_chart(pick_figure(init[-1, k], lat, lon, lsm, (spec["lat"], spec["lon"]), spec["radius_deg"]),
                            width="stretch", key="pick", on_select="rerun", selection_mode="points")
        with right:
            st.markdown(f"**Custom shock:** {CHANNELS[k][1].lower()} {spec['amplitude'] / CUSTOM[spec['channel']][3]:+g} "
                        f"{CHANNELS[k][2]} within {spec['radius_deg']:g}° of {spec['lat']:.1f}°N, "
                        f"{spec['lon']:.1f}°E. Click any cell on the map to move it.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Inference, Prime (live)", f"{ms_prime:.1f} ms")
    c2.metric("Inference, Multiverse (live)", f"{ms_multi:.1f} ms")
    c3.metric("Zero shock → max |difference|", fmt_max(float(np.abs(zero - prime).max())),
              help="A separate live run with an all-zero perturbation, compared with Timeline Prime over every "
                   "channel, cell and day.")

    headline = {"warm_bay": "t2m", "weak_arabian_wind": "u10", "zero": "t2m"}.get(preset) or spec["channel"]
    k = st.radio("Channel", range(6), index=NAMES.index(headline),
                 format_func=lambda i: CHANNELS[i][1], horizontal=True)
    c4.metric("This shock → max |difference|, last day", f"{np.abs(multi[-1, k] - prime[-1, k]).max() * CHANNELS[k][3]:.2f} "
              f"{CHANNELS[k][2]}", help=f"{CHANNELS[k][1]}, largest change anywhere on day {steps}.")
    p_days = np.concatenate([init[-1:], prime])
    m_days = np.concatenate([init[-1:] + pert, multi])
    st.plotly_chart(compare_figure(p_days, m_days, k, lat, lon, lsm, labels), width="stretch")

    if pert.any():
        from eval.metrics import shock_response
        if preset == "custom":
            area = np.hypot(lat[:, None] - spec["lat"], lon[None, :] - spec["lon"]) <= spec["radius_deg"]
        else:
            area = regions.mask("bay_of_bengal" if preset == "warm_bay" else "arabian_sea")
        r = shock_response(prime, multi, area)
        days_x = list(range(1, steps + 1))
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=days_x, y=[100 * v for v in r["share_k0"]], name="Share inside the shocked area (%)",
                                 mode="lines+markers", line=dict(color="#0f7f8a")))
        fig.add_trace(go.Scatter(x=days_x, y=r["mean_dist"], name="Mean distance from it (cells)", yaxis="y2",
                                 mode="lines+markers", line=dict(color="#c73a1d")))
        fig.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                          legend=dict(orientation="h", y=1.15), xaxis=dict(title="Day", dtick=1),
                          yaxis=dict(title="%", range=[0, 100]),
                          yaxis2=dict(title="cells", overlaying="y", side="right", rangemode="tozero"))
        st.markdown("**How the shock spreads.** A causal shock starts inside its area, then spreads outward: the "
                    "share inside falls and the mean distance grows.")
        st.plotly_chart(fig, width="stretch")

with tab_impact:
    from impact import crop_water_stress, heat_stress, heavy_rain
    init_m = init.copy()
    init_m[-1] = init_m[-1] + regions.shock(spec, init[-1])
    st.caption(f"National impact on the live rollouts, Timeline Prime vs Multiverse ({describe(spec)}). "
               "Screening model: simple rules with thresholds from the training years, not full physics.")
    x, dl = list(range(1, steps + 1)), labels[1:]
    land = regions.mask("india_land")  # the mask impact/params.npz uses: India, orography < 3000 m

    st.subheader("Heat stress")
    st.markdown("How hot it feels (apparent temperature from temperature and moisture), and land cells in a "
                "heatwave: hotter than 95 % of the same dates in the training years.")
    hp, hm = heat_stress(prime, init, doy), heat_stress(multi, init_m, doy)
    st.plotly_chart(lines(x, {"Heatwave cells, Prime": (hp["heatwave"] & land).sum((1, 2)),
                              "Heatwave cells, Multiverse": (hm["heatwave"] & land).sum((1, 2)),
                              "Dangerous humid heat, Prime": (hp["humid_heat_danger"] & land).sum((1, 2)),
                              "Dangerous humid heat, Multiverse": (hm["humid_heat_danger"] & land).sum((1, 2))},
                          "land cells"), width="stretch")
    st.plotly_chart(pair_figure(hp["apparent_temp_c"], hm["apparent_temp_c"], lat, lon, lsm, dl,
                                ["Feels like, Prime (°C)", "Feels like, Multiverse (°C)", "Multiverse minus Prime (°C)"],
                                "°C", "RdYlBu_r"), width="stretch")

    st.subheader("Heavy rain")
    st.markdown("Cells with more than 10 mm of rain in a day (the heavy-rain level the benchmark uses), and rain "
                "added up over the last 3 days.")
    rp, rm = heavy_rain(prime), heavy_rain(multi)
    st.plotly_chart(lines(x, {"Cells > 10 mm/day, Prime": rp["rain_gt10"].sum((1, 2)),
                              "Cells > 10 mm/day, Multiverse": rm["rain_gt10"].sum((1, 2))}, "cells"),
                    width="stretch")
    st.plotly_chart(pair_figure(rp["acc3_mm"], rm["acc3_mm"], lat, lon, lsm, dl,
                                ["3-day rain, Prime (mm)", "3-day rain, Multiverse (mm)", "Multiverse minus Prime (mm)"],
                                "mm", "Blues"), width="stretch")

    st.subheader("Crop water stress")
    st.markdown("A soil-water bucket on land, filled by the twin's rain and emptied by evaporation from its "
                "temperature: 0 = crops have enough water, 1 = crops wilt.")
    cp, cm = crop_water_stress(prime, init, doy), crop_water_stress(multi, init_m, doy)
    st.plotly_chart(lines(x, {"Mean stress on land, Prime": np.nanmean(cp["stress"], axis=(1, 2)),
                              "Mean stress on land, Multiverse": np.nanmean(cm["stress"], axis=(1, 2))}, "0–1"),
                    width="stretch")
    st.plotly_chart(pair_figure(cp["stress"], cm["stress"], lat, lon, lsm, dl,
                                ["Stress, Prime (0–1)", "Stress, Multiverse (0–1)", "Multiverse minus Prime"],
                                "", "YlOrBr"), width="stretch")

with tab_sci:
    st.caption("Three checks that the twin behaves like weather. Each uses extra live calls to the same server. "
               "Screening model.")
    india = regions.mask("india_land")
    x = list(range(1, steps + 1))

    st.subheader("Physics health")
    st.markdown("Live checks on the Timeline Prime run above: values stay physical, the domain mean does not drift "
                "away, and the maps keep their detail instead of blurring into an average.")
    lo = np.array([180.0, 0.0, -60.0, -60.0, 85000.0, 0.0])      # broad physical bounds, physical units
    hi = np.array([340.0, 800.0, 60.0, 60.0, 110000.0, 120.0])
    mn, mx = prime.min(axis=(0, 2, 3)), prime.max(axis=(0, 2, 3))
    sd0 = init[-1].std(axis=(1, 2))
    blur = prime[-1].std(axis=(1, 2)) / np.maximum(sd0, 1e-9)
    rows = [("No NaN or Inf", "all finite" if np.isfinite(prime).all() else "NaN/Inf found", np.isfinite(prime).all()),
            ("Rain never negative", f"min {mn[1]:.2f} mm/day", mn[1] >= 0),
            ("Water vapour never negative", f"min {mn[5]:.2f} kg/m²", mn[5] >= 0),
            ("Every channel inside broad physical bounds",
             ", ".join(f"{CHANNELS[k][0]} {CHANNELS[k][3] * mn[k] + CHANNELS[k][4]:.0f}…"
                       f"{CHANNELS[k][3] * mx[k] + CHANNELS[k][4]:.0f}" for k in range(6)),
             bool(((mn >= lo) & (mx <= hi)).all())),
            (f"Detail kept on day {steps} (map spread vs start day, 1.0 = same)",
             ", ".join(f"{CHANNELS[k][0]} {blur[k]:.2f}" for k in range(6)), bool((blur > 0.5).all()))]
    st.dataframe(pd.DataFrame([{"Check": c, "Value": v, "Pass": "yes" if ok else "NO"} for c, v, ok in rows]),
                 hide_index=True, width="stretch")
    drift = (prime.mean(axis=(2, 3)) - init[-1].mean(axis=(1, 2))) / np.maximum(sd0, 1e-9)
    st.plotly_chart(lines(x, {CHANNELS[k][1]: drift[:, k] for k in range(6)},
                          "domain-mean change / start-day spread", height=280).update_yaxes(rangemode="normal"),
                    width="stretch")
    st.caption("Drift: how far each channel's all-domain mean moves from the start day, in units of the start day's "
               "spatial spread. Real weather moves too; a runaway line would mean the model is drifting.")
    dq = np.diff(np.concatenate([init[-1:, 5], prime[:, 5]]), axis=0).ravel()
    r_model = float(np.corrcoef(prime[:, 1].ravel(), dq)[0, 1])
    j = i_last + steps
    obs_ok = j < len(times) and times[j] - times[i_last] == pd.Timedelta(days=steps)
    msg = f"Correlation between a day's rain and that day's water-vapour change, per cell: model {r_model:+.2f}"
    if obs_ok:
        ob = arr[i_last:j + 1]
        r_obs = float(np.corrcoef(ob[1:, 1].ravel(), np.diff(ob[:, 5], axis=0).ravel())[0, 1])
        msg += f", observed {r_obs:+.2f} (same days). Close values mean the model links rain and moisture like the data."
    st.markdown(msg)

    if not st.toggle("Run the dose-response and sensitivity checks (11 more live calls)", key="sci_more"):
        st.stop()

    st.subheader("Dose-response: a bigger shock gives a bigger answer")
    st.markdown("One preset shock at 4 sizes, plus the zero shock. The answer is the mean change over Indian land. "
                "A well-behaved twin answers in proportion and gives exactly 0 at size 0.")
    c1, c2 = st.columns(2)
    kind = c1.radio("Shock", ["Warm Bay of Bengal", "Weaker Arabian Sea wind"], horizontal=True, key="dose_kind")
    kr = c2.radio("Answer in", [0, 1], format_func=lambda i: CHANNELS[i][1], horizontal=True, key="dose_ch")
    if kind.startswith("Warm"):
        sizes, mk, xt = [0.0, 1.0, 2.0, 3.0, 4.0], lambda v: {"name": "warm_bay", "dK": v}, "Bay of Bengal warming (K)"
    else:
        sizes, mk, xt = [1.0, 0.8, 0.6, 0.4, 0.2], lambda v: {"name": "weak_arabian_wind", "factor": v}, \
            "Share of the Arabian Sea wind kept"
    runs = [zero] + [run(url, iso, steps, json.dumps(mk(v)))[0] for v in sizes[1:]]
    resp = np.array([[(r[d - 1, kr] - prime[d - 1, kr])[india].mean() * CHANNELS[kr][3] for r in runs] for d in x])
    fig = go.Figure([go.Scatter(x=sizes, y=resp[d - 1], name=f"day {d}", mode="lines+markers")
                     for d in sorted({d for d in (1, 4, 8, steps) if d <= steps})])
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=1.15), xaxis=dict(title=xt),
                      yaxis=dict(title=f"mean change over Indian land ({CHANNELS[kr][2]})", gridcolor="#eee"))
    st.plotly_chart(fig, width="stretch")

    st.subheader("Sensitivity: which region moves the target most")
    st.markdown("Each region is warmed by 2 K on the start day, one live run per region. The map colours every "
                "region by how much it changes the target region on the chosen day.")
    c1, c2, c3 = st.columns(3)
    sources = [r for r in regions.REGIONS if r != "india_land"]
    target = c1.selectbox("Target region", sources, index=sources.index("central_india"),
                          format_func=lambda r: r.replace("_", " "))
    day = c2.slider("Day", 1, steps, min(4, steps), key="sens_day")
    ks = c3.radio("Measure", [0, 1], format_func=lambda i: CHANNELS[i][1], horizontal=True, key="sens_ch")
    tm = regions.mask(target)
    eff = {r: float((run(url, iso, steps, json.dumps({"name": "region", "region": r, "dK": 2.0}))[0][day - 1, ks]
                     - prime[day - 1, ks])[tm].mean() * CHANNELS[ks][3]) for r in sources}
    z = np.full(lsm.shape, np.nan)
    for r in sorted(sources, key=lambda r: regions.mask(r).sum(), reverse=True):  # small regions drawn last, on top
        z[regions.mask(r)] = eff[r]
    m = max(abs(v) for v in eff.values()) or 1.0
    left, right = st.columns([3, 2])
    from dashboard.maps import coastline
    cx, cy = coastline(lat, lon, lsm)
    edge = np.argwhere(tm)
    fig = go.Figure([go.Heatmap(z=z, x=lon, y=lat, zmin=-m, zmax=m, colorscale="RdBu_r",
                                colorbar=dict(title=CHANNELS[ks][2], thickness=10),
                                hovertemplate="%{z:.3f}<extra></extra>"),
                     go.Scatter(x=cx, y=cy, mode="lines", line=dict(color="#333", width=1), hoverinfo="skip",
                                showlegend=False),
                     go.Scatter(x=lon[edge[:, 1]], y=lat[edge[:, 0]], mode="markers", name="target",
                                marker=dict(symbol="square-open", size=7, color="#1d1d1b"), hoverinfo="skip")])
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", showlegend=False)
    fig.update_yaxes(scaleanchor="x", ticksuffix="°N", showgrid=False)
    fig.update_xaxes(ticksuffix="°E", showgrid=False)
    left.plotly_chart(fig, width="stretch")
    order = sorted(sources, key=lambda r: abs(eff[r]))
    bar = go.Figure(go.Bar(x=[eff[r] for r in order], y=[r.replace("_", " ") for r in order], orientation="h",
                           marker_color=["#c73a1d" if eff[r] > 0 else "#0f7f8a" for r in order]))
    bar.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                      xaxis=dict(title=f"change in {target.replace('_', ' ')}, day {day} ({CHANNELS[ks][2]})",
                                 gridcolor="#eee"))
    right.plotly_chart(bar, width="stretch")
