# Demo script: 3 minutes

Everything on screen comes from live calls to our own `serve.py`. Say so once at the start, and point at the
inference time whenever a new run appears.

## Once, the day before (needs internet)

From `multiverse/`:

```bash
uv pip install --python .venv/bin/python -r dashboard/requirements.txt -r bridge/requirements.txt
.venv/bin/python -m dashboard.bake.photos
for s in terrain colour boundary clouds kit; do .venv/bin/python -m dashboard.bake.map $s; done   # one stage per process
.venv/bin/python -m dashboard.bake.city            # needs the Bengaluru layers in data/city/ (D22)
(cd dashboard/web && npm ci && npm run build)      # bake first: the build copies the baked files into dist/
```

After this, the demo needs no internet. Only the street basemap under the city maps is online, and without it the
engine layers draw on a plain ground.

## Before the judges sit down (5 minutes earlier)

From `multiverse/`, two terminals:

```bash
.venv/bin/python serve.py --port 8000                                                   # terminal 1; ready when /health answers
MONSOON_SERVER=http://127.0.0.1:8000 .venv/bin/uvicorn dashboard.server:app --port 8600  # terminal 2; open http://127.0.0.1:8600
```

1. Open **Twin**. The panel shows the model name `monsoon-cnn-ens3` and the live time of each run. If it shows that
   the model server is not answering, see the backup plan below.
2. Click through the script once: Twin with Warm Bay, the words box, Impact, City zoom. The dashboard server keeps
   each answer for the same start day, length and shock, so the demo never waits. Every kept answer is a live
   server output from this session.
3. Leave the browser on **Twin**: start day **Monsoon onset, 24 May 2018**, 10 days, shock **Warm Bay**, 3 K,
   view **Prime**, channel **Temperature**.

## The script

| Time | Screen | Say |
|---|---|---|
| 0:00–0:30 | **Twin**, view **Prime** | "This is our digital twin of India's weather. It starts from 3 observed days and rolls forward one day at a time. Every map is a live call to our model server; this run took *(read Prime, live)* milliseconds." Press **Play**: the 3D map moves day by day. Switch the channel to **Rain**: the columns are rain per cell. |
| 0:30–0:50 | Scroll to **Check against what happened** | "This start day is in the dataset, so we can check it. Skill above 0 beats 'repeat yesterday', the benchmark's baseline. Here it is *(read the skill at days 1, 4 and 8)*." |
| 0:50–1:30 | Back up, view **Difference**, channel **Temperature** | "Now we branch. Same start, but the Bay of Bengal is 3 degrees warmer, the benchmark's own shock." The box sits in the Bay at the start. Press **Play**: "It stays in the Bay on day 1, then spreads over land." Scroll to **How the shock spreads**: "The share of the change inside the box falls day by day, and the distance grows. That is cause and effect." Point at **Zero shock → max \|difference\| = 0.0**: "A separate live run with an all-zero shock matches Prime to the last bit." |
| 1:30–2:00 | Shock **In words** | Ask a judge for a place and a change, or type *Cool the area around Delhi by 3 degrees and run 15 days*. The box shows "Understood: …"; press **Run Prime and Multiverse**. Or choose **Custom** and **select any cell on the small map** to move the centre. "A brand-new shock, run live. The sentence is read by fixed rules on this machine, no AI service." |
| 2:00–2:30 | **Impact** | "The same two runs, three impacts. Heat stress: land cells in a heatwave. Heavy rain: cells above 10 mm a day. Crop water stress: a soil-water bucket fed by the twin's rain." Read one Prime-vs-Multiverse difference from the charts. |
| 2:30–2:45 | **City zoom**, **Run the Bengaluru engines** | "Down to a street. The twin's rain in Bengaluru's cell drives a 30 m flood engine, Prime against Multiverse." Say both out loud (they are on screen too): the city layers come from our earlier India Climate Twin, built in this same hackathon; the storm factor is a rough knob that turns 1-degree cell rain into a city storm, not a fitted model. |
| 2:45–3:00 | Any page | Limits: "It is a screening model on a 1-degree grid, trained only on the provided 2005–2021 data. The impact rules are simple, with thresholds from the training years. It shows direction and spread, not station-level forecasts." |

## Questions judges may ask

- **"Is this pre-computed?"** No. Move any shock slider (for example Warm Bay to 3.5 K) and press **Run Prime and
  Multiverse**: a new live run with a new time. The same settings twice give the kept answer, with its original time.
- **"Does it behave like weather?"** **Checks**: a bigger shock gives a bigger answer and exactly 0 at size 0
  (dose-response), and a warmed region moves its neighbours more than far-away places (sensitivity).
- **"What actually happened?"** **Observed**: the kit's own fields for any day from 2005 to 2021, same grid and
  colours. **Start the twin from this day** carries the day to the Twin.
- **"Shock somewhere odd"** **Custom**: any of the 6 channels, any centre, radius 1–8°, any size inside the slider
  range. The words box handles cities, `18N 88E`, `lat 20 lon 85`, km or degrees.
- **"Longer runs?"** Days to run goes to 30. **Physics health** under the maps shows that rain and water vapour never
  go negative and every channel stays inside physical bounds.
- **"Can it use a new observation?"** **City zoom → Self-correcting twin**: blend one observed value into the start
  state and run again, live.
- **"How sure is it?"** **City zoom → Chance maps**: 10 slightly different starts per timeline, the share of members
  above 10 mm a day, and the people in those cells (about 12 s).
- **"Smoke?"** **Tools → Smoke**: light a fire, then **From the twin** uses the twin's own winds for the plume.
- **"What if the words box does not understand?"** It says so and shows example sentences. It never guesses.

## Backup plan

| Problem | Do this |
|---|---|
| A page says the model server is not answering | Terminal 1: restart `.venv/bin/python serve.py --port 8000`. It is ready in about 15 s; press Run again. |
| The page does not load at all | Terminal 2: run the uvicorn command again. The model server keeps running. |
| A run is slow (more than a few seconds) | Set Days to run to 10, the benchmark's length. Use the settings from the warm-up; only new shocks call the server. |
| The model server answers on another port | Start terminal 2 with `MONSOON_SERVER=http://127.0.0.1:<port>`. |
| No internet at the venue | Nothing changes, except the street basemap under the city maps: they say "Street map offline" and draw on a plain ground. |
| City zoom says the city layers are missing | Unzip the D22 layers to `data/city/processed/blr_layers/` (or set `MONSOON_CITY_DATA`), then restart terminal 2. Every other page works without them. |
| The web dashboard fails | Until it is removed, the Streamlit app still works: `.venv/bin/streamlit run dashboard/app.py` (http://localhost:8501), same model server. |
| The laptop fails | Second laptop: clone, `uv venv --python 3.11 .venv`, `uv pip install --python .venv/bin/python -r requirements-dev.txt -r dashboard/requirements.txt -r bridge/requirements.txt`, download the kit data (`team/DATA_REPORT.md` section 1), copy `dashboard/web/dist/` from this laptop (the baked site, no internet needed), then the two commands above. |
