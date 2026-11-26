"""Multiverse of Monsoon dashboard. Run from multiverse/:  .venv/bin/streamlit run dashboard/app.py

Every map comes from a live call to the server (dashboard/client.py); nothing is pre-rendered.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `streamlit run` finds monsoon/, eval/, dashboard/

import numpy as np
import pandas as pd
import streamlit as st

from dashboard import client, config
from dashboard.maps import rollout_figure
from monsoon import data

st.set_page_config(page_title="Multiverse of Monsoon", layout="wide")
st.markdown("""<style>
  .block-container { padding-top: 2rem; max-width: 1500px; }
  button, input, [data-baseweb="select"] > div, [data-baseweb="input"] { border-radius: 0 !important; }
  .stMetric { border-left: 3px solid #0f7f8a; padding-left: .75rem; }
</style>""", unsafe_allow_html=True)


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


if not config.DATA_PATH.exists():
    st.error(f"Kit data not found at {config.DATA_PATH}. Download it with the commands in issue #25, "
             "or set MONSOON_DATA.")
    st.stop()
arr, times, lat, lon, lsm = dataset()

with st.sidebar:
    st.header("Server")
    url = st.text_input("URL", config.SERVER_URL)
    try:
        h = client.health(url)
        st.caption(f"{h.get('status')} · model `{h.get('model_name')}`")
    except Exception as e:
        st.error(f"Server not reachable: {e}")
        st.stop()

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

win = init_window(arr, times, last)
if win is None:
    st.warning(f"{last.date()} does not have 3 consecutive observed days before it. Pick another day.")
    st.stop()
init, doy, i_last = win

st.title("Timeline Prime")
st.caption(f"Starts from the 3 observed days ending {last.date()}, then rolls forward day by day. Screening model.")

try:
    roll, ms = client.simulate(url, init, doy, steps, timeout=config.TIMEOUT_S)
except Exception as e:
    st.error(f"Simulation failed: {e}")
    st.stop()

c1, c2, c3 = st.columns(3)
c1.metric("Inference time (live, from the server)", f"{ms:.1f} ms")
c2.metric("Days simulated", steps)
c3.metric("Rain never negative", "yes" if float(roll[:, 1].min()) >= 0 else "NO")

days = np.concatenate([init[-1:], roll])
labels = [f"{last.date()} (observed)"] + [f"+{n} {(last + pd.Timedelta(days=n)).date()}" for n in range(1, steps + 1)]
st.plotly_chart(rollout_figure(days, lat, lon, lsm, labels), use_container_width=True)
