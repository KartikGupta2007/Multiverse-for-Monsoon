# Demo script: 3 minutes

Everything on screen comes from live calls to our own `serve.py`. Say so once at the start, and point at the
inference time whenever a new run appears.

## Before the judges sit down (5 minutes earlier)

From `multiverse/`, two terminals:

```bash
.venv/bin/python serve.py --port 8000                 # terminal 1; ready when /health answers
.venv/bin/streamlit run dashboard/app.py              # terminal 2; opens http://localhost:8501
```

1. Check the sidebar: it says `ready · model <name>`. If it shows "Server not reachable", see the backup plan below.
2. Click through the script once: monsoon onset, warm Bay, the custom shock, Impact. This warms the
   dashboard's cache, so the demo never waits. Every cached result is still a live server output from this
   session. **Run again** in the sidebar forces fresh calls when a judge asks.
3. Leave the browser on the **Timeline Prime** tab, start day **monsoon onset**, split **val**, 10 days, shock
   **Warm Bay of Bengal**, 3 K.

## The script

| Time | Screen | Say |
|---|---|---|
| 0:00–0:30 | **Timeline Prime** tab | "This is our digital twin of India's weather. It starts from 3 observed days and rolls forward one day at a time. Every map is a live call to our model server; here it took *(read the inference time)* milliseconds." Press **Play** under the maps: temperature, rain, winds with arrows, pressure and water vapour move day by day. |
| 0:30–0:50 | Scroll to **Check against what happened** | "This start day is in the dataset, so we can check it. The error against the observed days is below 'repeat yesterday', the baseline the benchmark uses. Skill at days 1, 4 and 8 is *(read the three numbers)*." |
| 0:50–1:30 | **Multiverse** tab | "Now we branch. Same start, but the Bay of Bengal is 3 degrees warmer, the benchmark's own shock. Left is Timeline Prime, middle the Multiverse, right the difference." Press **Play**: "Day 1, the change stays in the Bay. Then it spreads out over land." Point at the spread chart: "The share of the change inside the box falls day by day, and the mean distance grows. That is causality." Point at **Zero shock → max \|difference\| = 0.0**: "A zero shock changes nothing, to the last bit." |
| 1:30–2:10 | Sidebar **Describe a shock in words** | Ask a judge for a place and a change, or type: *Cool the area around Delhi by 3 degrees and run 15 days*. The box shows "Understood: …". Or choose **Custom** in the shock list and **click any cell on the map** to move the centre. "That was a brand-new shock, run live." |
| 2:10–2:40 | **Impact** tab | "Same two runs, three impacts. Heat stress: land cells in a heatwave, Prime vs Multiverse. Heavy rain: cells above 10 mm a day. Crop water stress: a soil-water bucket fed by the twin's rain." Read one Prime-vs-Multiverse difference from the charts. |
| 2:40–3:00 | Any tab | Limits: "It is a screening model on a 1-degree grid, trained only on the provided 2005–2021 data. The impact rules are simple, with thresholds from the training years. It is built to show direction and spread, not station-level forecasts." |

## Questions judges may ask

- **"Is this pre-computed?"** No. Press **Run again** in the sidebar and the inference time changes.
- **"Shock somewhere odd"** Custom shock: any of the 6 channels, any centre, radius 1–8°, any amplitude
  inside the slider range. The text box handles cities, `18N 88E`, `lat 20 lon 85`, km or degrees.
- **"Longer runs?"** Days to simulate goes to 30. Rain never goes negative: the metric on the Prime tab shows it.
- **"What does it mean for a city?"** **City zoom** tab: type *Add 60 mm of rain over Bengaluru*, turn on the city
  engines (about a minute the first time), and the same Multiverse run floods Bengaluru's streets while Prime stays
  dry. Say both of these out loud (they are also on screen): the city layers (terrain, drains, lakes, land cover)
  come from our earlier India Climate Twin, built in this same hackathon; the storm factor is a rough downscaling
  knob that turns the twin's 1-degree cell rain into a city storm, not a fitted model. Needs the India Climate Twin
  packages and city data (Kartik's laptop).
- **"What if the text box does not understand?"** It says so and shows example sentences. It never guesses.

## Backup plan

| Problem | Do this |
|---|---|
| Sidebar says "Server not reachable" | Terminal 1: restart `.venv/bin/python serve.py --port 8000`. It is ready in about 15 s; reload the browser. |
| The server is slow (a run takes more than a few seconds) | Set Days to simulate to 10, which is the benchmark's length. Use the cached flow from the warm-up; only new shocks call the server. |
| The server answers on another port | Type its URL in the sidebar **URL** box, or start the dashboard with `MONSOON_SERVER=http://localhost:<port>`. |
| Streamlit crashes | Terminal 2: run the same command again. The server keeps running. |
| The laptop fails | Second laptop: clone, `uv venv --python 3.11 .venv`, `uv pip install --python .venv/bin/python -r requirements-dev.txt -r dashboard/requirements.txt`, download the kit data (`team/DATA_REPORT.md` section 1), then the two commands above. |
| No time left | Show the brief's page 2 screenshots (taken from the final model) and say they are from the same live dashboard. |
