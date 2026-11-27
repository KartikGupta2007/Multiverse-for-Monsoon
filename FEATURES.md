# Features of the dashboard

Every feature of the working website: **what** it is, **where** it lives, **how** it works, **why** it is there,
and whether the problem statement asks for it (**PS**) or it is our own extra (**USP**). The system design is in
[HLD.md](HLD.md).

**How to open it:** `python serve.py --port 8000`, then `uvicorn dashboard.server:app --port 8600`, then
http://localhost:8600. Everything runs offline. Every forecast on every page is a live call to our own
`/simulate`; nothing is pre-computed except the landing page's introduction, which says so.

## At a glance

| # | Feature | Page (route) | PS or USP |
|---|---|---|---|
| 1 | Model server `/health` + `/simulate` | – (`serve.py`) | **PS** |
| 2 | Timeline Prime: roll forward from 3 observed days | Twin (`#/twin`) | **PS** |
| 3 | Multiverse: shock presets and custom shocks | Twin (`#/twin`) | **PS** |
| 4 | Side-by-side maps and per-day difference map | Twin (`#/twin`) | **PS** (interactive map dashboard) |
| 5 | Zero-shock check and physics health | Twin (`#/twin`) | **PS** (zero shock), health panel is **USP** |
| 6 | Describe a shock in words | Twin (`#/twin`) | **USP** |
| 7 | How the shock spreads | Twin (`#/twin`) | **USP** (shows the PS's causality requirement) |
| 8 | Check against what happened | Twin (`#/twin`) | **USP** |
| 9 | Impact: heat stress, heavy rain, crop water stress | Impact (`#/impact`) | **PS** (impact extension) |
| 10 | Observed: the kit's real days in 3D | Observed (`#/observed`) | **USP** |
| 11 | City zoom: India to a Bengaluru street | City zoom (`#/city`) | **USP** |
| 12 | Self-correcting twin | City zoom (`#/city`) | **USP** |
| 13 | Chance maps and people affected | City zoom (`#/city`) | **USP** (PS lists "ensemble uncertainty" as an example) |
| 14 | City flood | Flood (`#/flood`) | **USP** (PS lists "flood risk" as an example) |
| 15 | Assets at risk + CSV | Risk (`#/risk`) | **USP** |
| 16 | Decision lab: change the city by map | Decision lab (`#/lab`) | **USP** |
| 17 | Decision lab: describe the change in words | Decision lab (`#/lab`) | **USP** |
| 18 | Smoke from fires | Smoke (`#/smoke`) | **USP** |
| 19 | Past: the wettest week replayed | Past (`#/past`) | **USP** |
| 20 | Science checks: dose-response and sensitivity | Checks (`#/checks`) | **USP** |
| 21 | Validation report | Validation (`#/validation`) | **USP** |
| 22 | Landing page story | Landing (`#/`) | **USP** |
| 23 | Top bar, Tools menu, loading spinners and the "Working…" bar | Every page | **USP** (usability) |
| 24 | Runs offline from a clean clone | Whole repo | **PS** for the server; **USP** for the dashboard |

```mermaid
flowchart LR
    subgraph PS["Asked by the problem statement"]
        A1[serve.py API]
        A2[Timeline Prime]
        A3[Multiverse shocks]
        A4[Interactive map dashboard,<br/>live from /simulate]
        A5[Impact extension]
        A6[Offline server]
    end
    subgraph USP["Our extras"]
        B1[City zoom: flood + heat]
        B2[Decision lab + text]
        B3[Smoke and AQI]
        B4[Chance maps + people]
        B5[Self-correction]
        B6[Risk list, Past replay]
        B7[Science checks, Validation]
        B8[Shock in words, physics health]
        B9[Offline dashboard bundle]
    end
    A4 --> B1
    A3 --> B8
    A5 --> B4
```

---

## 1. Model server (`/health`, `/simulate`): **PS**

- **What:** the HTTP server the grader calls. It rolls India's weather forward from 3 observed days, with or
  without a shock.
- **Where:** `serve.py` (repo root), model code in `monsoon/`, weights in `weights/`.
- **How:** `POST /simulate` takes `init_states` [3, 6, 32, 36], `doy_sincos` [2], `steps` (1–100) and an optional
  `perturbation` [6, 32, 36]. It runs the 3-member CNN ensemble autoregressively and returns `rollout`
  [steps, 6, 32, 36] in physical units, plus `inference_ms`. Inputs are validated; the model loads before the
  server listens.
- **Why:** this is what the grader scores (70 of 100 points). The dashboard uses the same endpoint, so what a
  judge sees is exactly what is scored.
- **Numbers:** 1.5 s start-up; 0.52–0.57 s per 10 steps in the sandbox; 206 MiB peak memory.

## 2. Timeline Prime: **PS**

![Twin page](docs/img/twin.jpg)

- **What:** the twin's forecast from a chosen start day: 6 fields (temperature, rain, two wind components,
  pressure, water vapour) on India's 1° grid, day by day.
- **Where:** Twin page `#/twin` (`dashboard/web/src/pages/Twin.svelte`), backend `POST /api/twin`.
- **How:** pick any start day from 2005 to 2021 (or a rule-picked event day: monsoon onset, heavy rain, heatwave,
  cyclone, winter disturbance) and the number of days. The backend reads the 3 observed days from the kit file
  and calls `/simulate` live.
- **Why:** "Simulate (Timeline Prime)" is the first half of the PS mission.

## 3. Multiverse shocks: **PS**

- **What:** a second run from the same 3 days with a local change applied.
- **Where:** Twin page, run bar (`dashboard/web/src/ui/RunBar.svelte`); shock fields from `monsoon/regions.py`.
- **How:** presets match the grader's shocks: **Bay of Bengal warmer by** *n* K, **Arabian Sea wind kept** at a
  fraction of its strength. A **custom** shock changes any channel by any amount in a circle (centre, radius).
  The backend turns the choice into a `perturbation` field and calls `/simulate` a second time.
- **Why:** "Branch (Multiverse)" is the second half of the PS mission, and judges apply a new shock live in the
  desk review.

## 4. Side-by-side maps and the difference map: **PS**

- **What:** Prime and Multiverse as two 3D maps of India, plus the difference (Multiverse minus Prime) for any
  day and channel.
- **Where:** Twin page, "Side by side". Rendering in `dashboard/web/src/lib/IndiaScene.ts` (three.js).
- **How:** both runs come back from the backend as arrays; a day slider and channel picker choose what to draw.
  Drag to turn the map, scroll to zoom.
- **Why:** the PS asks for "an interactive map dashboard" driven live by our own simulation.

## 5. Zero-shock check and physics health: **PS** + **USP**

- **What:** with every run, the backend also runs a zero shock and reports the largest difference from Prime
  (it must be exactly 0). The physics health panel checks the run: finite values, rain ≥ 0, temperature in a
  physical range, inference time.
- **Where:** Twin page, "Physics health"; backend `POST /api/twin` (`zero_max`).
- **Why:** the PS says "a zero shock changes nothing". Showing it on screen with every run proves it live.

## 6. Describe a shock in words: **USP**

- **What:** type a shock in plain English instead of using the controls.
- **Where:** Twin page, "Describe a shock in words"; parser `dashboard/whatif.py`, backend `POST /api/whatif`.
- **How:** fixed rules, offline, no AI service. Examples: "Warm the Bay of Bengal by 2 degrees", "Weaken the
  Arabian Sea winds by 30%", "Cool the area around Delhi by 3 degrees and run 15 days", "no change". Anything
  unclear returns a hint with examples instead of a guess.
- **Why:** judges can try their own shock in one sentence during the live demo.

## 7. How the shock spreads: **USP**

- **What:** a chart of the all-India mean change, day by day, and the mean distance of the change from the shock.
- **Where:** Twin page, "How the shock spreads".
- **How:** computed from the two live runs: share of the response inside the shock area and its energy-weighted
  distance, for each day.
- **Why:** makes the PS's causality rule visible: local first, then spreading outward.

## 8. Check against what happened: **USP**

- **What:** for a historical start day, the real observed fields of the forecast days next to the forecast.
- **Where:** Twin page, "Check against what happened"; backend `GET /api/observed`.
- **Why:** shows honestly where the forecast is right and where it drifts.


### Controls and readouts: Twin page (`#/twin`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Start day** (drop-down) | Picks the 3 observed days the run starts from | Rule-picked event days (monsoon onset, heavy rain, heatwave, cyclone, winter disturbance), grouped as validation, test and training years, from `GET /api/days`; a new choice runs again | PS |
| **Any start day** (date box) | Start from any day in the kit | Limited to the kit's first and last day; loads that day's observed fields (`GET /api/observed`) and runs again | PS |
| **Days to run** (1–30) | Length of the forecast | Sent as `steps`; the backend passes it to `/simulate` | PS |
| **Shock** buttons: Warm Bay, Weaker wind, Zero, Custom, In words | Choose the kind of shock | Each builds a shock spec that the backend turns into the `perturbation` field | PS (In words: USP) |
| **Bay of Bengal warmer by** (0.5–6 K) | Size of the warm-Bay shock | Spec `warm_bay` with `dK`; water vapour rises 5 % per K, as in the benchmark's own shock (+3 K) | PS |
| **Arabian Sea wind kept** (10–100 %) | Size of the weak-wind shock | Spec `weak_arabian_wind` with `factor`; the benchmark's shock keeps 60 % | PS |
| Zero: "Adds nothing…" | A shock of exactly zero | Spec `zero`; the Multiverse must match Prime to the last bit | PS |
| Custom: **Channel** | Which field the custom shock changes | Temperature, rain, either wind, pressure or water vapour | PS |
| Custom: small map | Shows the start day's observed field of that channel; click a cell to centre the shock | A red cross marks the centre and a circle the radius | PS |
| Custom: **Lat °N**, **Lon °E** | Type the centre | 6.5–37.5 °N, 65.5–100.5 °E, in 0.5° steps | PS |
| Custom: **Radius** (1–8°) | Size of the shocked circle | Spec `radius_deg` | PS |
| Custom: **Size** | How much is added inside the circle | Temperature ±10 K, rain ±50 mm/day, winds ±10 m/s, pressure ±20 hPa (sent in Pa), water vapour ±20 kg/m² | PS |
| In words: text box | Type a shock in plain English | Read as you type by `POST /api/whatif` (fixed rules, no AI service); shows "Understood: …" or a hint; Run stays off until it is understood | USP |
| **Run Prime and Multiverse** | Runs both timelines | `POST /api/twin`: one live `/simulate` without the shock, one with it, one with a zero shock; spinner "Running both timelines…" | PS |
| **Shock**, **Model**, **Prime, live**, **Multiverse, live** | What ran and how long each live call took | Shock in words, model name, and the measured time of each `/simulate` call in ms | USP |
| **Zero shock → max \|difference\|** | Proof that a zero shock changes nothing | The separate zero-shock run compared with Prime over every value; green at 0.0, red otherwise | PS |
| 3D map (drag, scroll) | The chosen field on a 3D map of India | three.js; drag to turn, scroll to zoom; for rain, falling rain slanted by the same day's wind | PS |
| **Prime / Multiverse / Difference** | Which run the 3D map shows | Difference is Multiverse minus Prime, on a two-colour scale centred on 0 | PS |
| Channel buttons: Temperature, Rain, Wind E–W, Wind N–S, Pressure, Moisture | Which of the 6 fields to show | The 6 channels of the kit and the API | PS |
| Day label (top left) | The day on screen | "start", or "Day +n" with its calendar date | PS |
| **Play / Pause** | Animates the run | One day every 0.7 s, once through | PS |
| **Day** slider | Pick a day | From the start day to the last forecast day | PS |
| Legend | Colour scale and unit | Same colours on every map of the dashboard | PS |
| "Calling the model server…" | Shown on the map while a run is in flight | Clears when both runs are back | USP |
| **Side by side**: Timeline Prime, Multiverse, Multiverse minus Prime | Flat maps of the chosen field and day | Wind arrows on the wind channels; a dark outline marks the shocked area; hover a cell for its value and position | PS |
| **How the shock spreads**: Share of the change inside the shocked area; Mean distance from it | Shows causality: local first, then spreading | Per day: share of the response energy inside the shocked area, and its energy-weighted distance in cells (`eval.metrics.shock_response`) | USP |
| **Check against what happened**: Skill, day 1 / 4 / 8 / last | Score of this forecast against the observed days | 1 − RMSE(model) / RMSE(repeat yesterday) for the chosen channel, latitude-weighted; green above 0 | USP |
| Error per day chart (Our model, Repeat yesterday) | Error for every forecast day | Latitude-weighted RMSE against the kit's observed days | USP |
| Forecast, day +n / Observed maps | Forecast and truth side by side | Shown once the day slider is past the start | USP |
| "The observed days after this start are not all in the kit data…" | Shown when the run goes past the end of the kit | Nothing to score against | USP |
| **Physics health**: No NaN or Inf; Rain never negative; Water vapour never negative; Every channel inside broad physical bounds; Detail kept on day n | Live checks on the Prime run | Bounds 180–340 K, 0–800 mm/day, ±60 m/s, 850–1,100 hPa, 0–120 kg/m²; detail = spatial spread on the last day over the start day's, above 0.5 | USP |
| Rain vs water-vapour change, per cell | Physical consistency check | Correlation between rain and the day-to-day change in water vapour; the observed value is shown beside it when the kit has those days | USP |
| All-India mean change chart | Drift check | Mean change of each channel from the start day, in units of the start day's spread | USP |

## 9. Impact: heat stress, heavy rain, crop water stress: **PS**

![Impact page](docs/img/impact.jpg)

- **What:** what the two timelines mean on the ground, for every Indian land cell.
- **Where:** Impact page `#/impact`; modules `impact/heat.py`, `impact/rain.py`, `impact/crop.py`; backend
  `POST /api/impact`.
- **How:**
  - **Heat stress:** a heatwave day is a daily mean above the cell's training-years 95th percentile for that
    month (and above 25 °C); humid heat is Steadman's apparent temperature.
  - **Heavy rain:** flags at 10, 20, 50 and 64.5 mm/day, plus a 3-day total over 100 mm.
  - **Crop water stress:** an FAO-56 soil-water bucket per cell: rain fills it, the crop's water use empties it;
    stress from 0 (none) to 1 (no water left) and days to wilting.
  - Each is computed on Prime and on Multiverse, with the change.
- **Why:** the PS asks for "a scientific or social-impact extension", for example "crop stress under a stalled
  monsoon" and "heatwave".


### Controls and readouts: Impact page (`#/impact`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| Run bar: **Run**, **Shock**, **Change on the Twin page** | Shows which run this page uses | The start day, days and shock last set on the Twin page; the link goes back there | PS |
| "Running the impact modules on both timelines…" | Shown while the page computes | `POST /api/impact` runs Prime and Multiverse live, then the three modules | PS |
| **Day for the maps** | Picks the forecast day the maps show | 1 to the last forecast day | PS |
| Heat stress chart: Heatwave, Prime / Multiverse; Humid heat, Prime / Multiverse | Land cells in a heatwave, and land cells in dangerous humid heat, per day | Heatwave: daily mean above the cell's training-years 95th percentile for the month and above 25 °C; humid heat: apparent temperature 40 °C or more | PS |
| Feels like maps: Prime, Multiverse, Multiverse minus Prime | Apparent temperature on the chosen day | Steadman's apparent temperature from temperature and a dew point estimated from water vapour; 0–50 °C scale | PS |
| Heavy rain chart: Prime / Multiverse | Cells with more than 10 mm in a day, per day | The benchmark's heavy-rain level | PS |
| 3-day rain maps | Rain added up over three days | 0–250 mm scale; Multiverse minus Prime on a scale centred on 0 | PS |
| Crop water stress chart: Prime / Multiverse | Mean stress over Indian land, per day | FAO-56 soil-water bucket: 0 = enough water, 1 = crops wilt | PS |
| Stress maps | Stress per cell on the chosen day | Same bucket; 0–1 scale | PS |
| Hover on any map | Reads one cell | Value, unit and the cell's latitude and longitude | PS |

## 10. Observed: **USP**

![Observed page](docs/img/observed.jpg)

- **What:** the kit's real daily fields for any day from 2005 to 2021, in the same colours as the twin.
- **Where:** Observed page `#/observed` (`National.svelte`); backend `GET /api/days`, `GET /api/observed`,
  `GET /api/observed/point`.
- **How:** pick a day and a channel; click a cell for its last week as a chart.
- **Why:** context for the forecast: what the atmosphere actually did.


### Controls and readouts: Observed page (`#/observed`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| "Observed data, not a forecast" | Labels the page | Everything here is the kit's real data | USP |
| **Day** | Pick any day from the kit | `GET /api/observed?date=…` | USP |
| **Measure**: the 6 channel buttons | Which field to show | Temperature, rain, two winds, pressure, moisture | USP |
| Facts: Average over the map, Highest cell, Lowest cell | Summary of the day for that field | Mean, maximum and minimum over the grid | USP |
| **Start the twin from this day** | Opens the Twin page from this day | Sets the shared start day | USP |
| 3D map (drag, scroll, hover, click) | The day's field in 3D | Hover reads a cell; click a cell for its last week | USP |
| Cell chart ("… at n° N, n° E") | That cell's last 7 days | `GET /api/observed/point`; bars for rain, a line for the rest | USP |
| Badge and legend | Date and colour scale | Same colours as the twin | USP |

## 11. City zoom: India to a Bengaluru street: **USP**

![City zoom page](docs/img/city.jpg)

- **What:** the twin's rain over Bengaluru, turned into 30 m flood depth and city heat, for both timelines.
- **Where:** City zoom `#/city` (`City.svelte`); backend `POST /api/city/rain`, `POST /api/city/twin`;
  `bridge/city.py` with the engines in `bridge/engines/`.
- **How:** the twin's rain in Bengaluru's 1° cell, times a stated storm factor (1° cells average out city
  storms), drives the flood engine: runoff from land cover, drain capacity, lake storage, then water filling low
  ground by height above the nearest drain. The twin's temperature drives the heat engine, which adds the
  land-cover pattern (vegetation cools, built ground warms).
- **Why:** a national shock only matters if you can see where it floods or heats a street. This is the
  "India to street" step no PS baseline has.

## 12. Self-correcting twin: **USP**

- **What:** add one real observation (a station reading) for the last observed day; the twin blends it into its
  start state and runs again.
- **Where:** City zoom, "Self-correcting twin"; `bridge/sim.py` `assimilate`; backend `POST /api/assimilate`.
- **How:** optimal interpolation: the correction is strongest at the station and fades with distance.
- **Why:** real forecast centres correct their start state with observations; this shows the twin can too.

## 13. Chance maps and people affected: **USP**

- **What:** the chance of more than 10 mm of rain in each cell, and the expected number of people under heavy rain.
- **Where:** City zoom, "Chance maps and people affected"; `bridge/sim.py` `ensemble`, `people_expected`; backend
  `POST /api/chance`.
- **How:** 10 runs per timeline from slightly perturbed start states (20 live `/simulate` calls). The share of
  runs above 10 mm is mapped to an observed chance with a reliability table fitted on 2018 and checked on 2019
  (Brier skill 0.08 → 0.31). Expected people per day = the sum of each cell's people (WorldPop) times its chance.
- **Why:** one forecast hides its uncertainty. The PS lists "ensemble uncertainty" as an example extension.


### Controls and readouts: City zoom page (`#/city`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| Run bar | Shows which run this page uses | Same as on the Impact page | USP |
| **Rain in Bengaluru's cell** chart (Prime bars, Multiverse line) | The twin's rain over Bengaluru | 3 observed days, then each forecast day, in the 1° cell (`POST /api/city/rain`) | USP |
| **Forecast day** | Which forecast day goes to the city engines | 1 to the last forecast day; opens on the wettest forecast day of the two runs | USP |
| **Storm factor** (×1–×8) | Turns cell rain into a city storm | Multiplies the cell's rain; a rough downscaling knob, not a fitted model | USP |
| "No flooding: … drains away" + **Try storm factor × 8** | Says why a run shows no water | Shown when neither run floods deeper than 0.3 m: the 1° cell's average rain is too light for a city storm; the button reruns at × 8 | USP |
| **Run the Bengaluru engines** / **Run again** | Runs flood and heat for both timelines | `POST /api/city/twin`: flood (10 runs for the chance) and heat on 30 m layers; a 5-hour storm | USP |
| Tiles: Storm rain, Flooded deeper than 0.3 m, Flood hotspots, City air temperature | Prime → Multiverse for each | From the flood and heat engines | USP |
| **Lakes already full, Prime / Multiverse** gauges | How full the lakes are before the storm | Rain of the days before, divided by 150 mm, capped at 100 % | USP |
| People and buildings in water | Exposure on the Multiverse run | WorldPop people and buildings in flooded cells | USP |
| **Water depth / Flood chance / Air temperature** | Layer on both maps | Depth in m; chance = share of the 10 runs that flood a cell; air temperature in °C | USP |
| Timeline Prime and Multiverse maps | The two cities side by side | Street map with the engine layer on top; offline, a plain background with "Street map offline. Engine layers still draw." | USP |
| Self-correcting twin: Temperature / Rain / Moisture, **Lat °N**, **Lon °E**, **Observed …** | One observation for the last observed day | Channel, position and value of the reading | USP |
| **Blend it in and run again** | Corrects the start state and runs again, live | `POST /api/assimilate`: optimal interpolation, strongest at the reading and fading with distance | USP |
| **Day** slider and Before / After the observation / Change maps | What the single reading changes | A cross marks the reading; change on a ±3 scale | USP |
| **Run the chance maps** | Runs the uncertainty ensemble | `POST /api/chance`: 10 runs per timeline from nudged start states (20 live calls) | USP |
| Chance of more than 10 mm, Prime / Multiverse maps; **Day** | Chance of heavy rain per cell | Share of runs above 10 mm, mapped to an observed chance (fitted on 2018, checked on 2019) | USP |
| People chart (million) | Expected people under heavy rain, per day | Each cell's WorldPop people times its calibrated chance, summed (`bridge.sim.people_expected`) | USP |

## 14. City flood: **USP**

![Flood page](docs/img/flood.jpg)

- **What:** where Bengaluru holds water after a storm of a chosen size and duration, with a flood chance.
- **Where:** Flood page `#/flood` (`Flood.svelte`); backend `GET /api/city/flood`; `bridge/engines/flood.py`,
  `bridge/engines/risk.py`.
- **How:** 30 engine runs vary the rain by ±20 % and the duration by ±25 %; the share of runs that flood a cell
  is its flood chance.
- **Why:** flood risk is the most direct impact of a heavy-rain forecast. Checked on a real storm: 12 of 20
  news-reported flooded places hit, against 39 % for random placement.


### Controls and readouts: Flood page (`#/flood`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Storm rain** (10–400 mm), **Storm duration** (1–72 h) | Set the storm | Each change runs again: `GET /api/city/flood` | USP |
| **Use the twin's Bengaluru rain** | Takes the storm from the twin | Wettest forecast day of the Multiverse run in Bengaluru's 1° cell (`POST /api/city/rain`), rounded to 10 mm | USP |
| **Show: Flood chance / Water depth** | Which layer the map draws | Chance of water over 0.3 m, or mean depth | USP |
| Tiles: Likely flooded, Hotspots, Deepest mean water, Deeper than 0.3 m | Summary of the 30 runs | Likely = chance of 0.3 m at least half; hotspot = connected wet area over 1 ha | USP |
| Hotspot outlines (click) | Name the place | Popup: nearest named asset, area and peak chance | USP |
| **Rank assets for this storm** | Opens the Risk page |  | USP |
| Legend | Colour scale | 5–100 % for chance; from 0.05 m for depth | USP |

## 15. Assets at risk: **USP**

![Risk page](docs/img/risk.jpg)

- **What:** hospitals, schools, underpasses and substations in flooded cells, ranked by flood chance, with a CSV
  download.
- **Where:** Risk page `#/risk` (`Risk.svelte`); backend `GET /api/city/assets`.
- **Why:** turns a map into a list someone can act on.


### Controls and readouts: Risk page (`#/risk`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Storm rain**, **Storm duration**, **Use the twin's Bengaluru rain** | Set the storm | As on the Flood page; runs `GET /api/city/assets` | USP |
| Facts: Assets with any flood chance; High, chance 70% or more; Medium, 40 to 70% | How many assets are at risk | From the 30-run flood chance at each asset | USP |
| **Asset type** | Filter the list and the map | All types, or one type (for example hospitals, schools, underpasses, substations) | USP |
| **Download the list as CSV** | Saves the ranked list | Name, type, flood chance, depth, severity, action; the file name carries the storm size | USP |
| Ranked list (click a row) | Assets by flood chance, with depth and a first action | Click flies the map to the asset | USP |
| Map dots (click) | Assets coloured by severity | Click selects the asset and scrolls to its row | USP |

## 16. Decision lab: change the city by map: **USP**

![Decision lab page](docs/img/lab.jpg)

- **What:** change Bengaluru (draw houses, a factory, a road, trees or a fire; fill a lake; narrow a drain; add
  cool roofs), then run the same storm on today's city and the changed one.
- **Where:** Decision lab `#/lab` (`Lab.svelte`); backend `POST /api/scenario/run`; `bridge/engines/land.py`
  `apply_edits`.
- **How:** the edits change the city layers (land cover, drains, lakes); the flood engine runs 10 storms on each
  city; the heat engine and greenness follow. The page shows where the water changed (an orange outline), the
  hectares deeper and shallower, and a before/after table.
- **Why:** planners ask "what if we build here?" This answers it in seconds.

## 17. Decision lab: describe the change in words: **USP**

- **What:** type the change, for example "Fill Bellandur lake and 150 mm of rain over 3 days".
- **Where:** Decision lab, "Or describe it in words"; `bridge/scenario_text.py`; backend
  `POST /api/scenario/parse`.
- **How:** the earlier India Climate Twin's offline rules turn the sentence into the same edits as the map tools,
  plus the storm's rain and duration. Ward, lake and drain names resolve from the city layers (BBMP ward map in
  the repo). Anything unclear comes back as a question ("Which drain? Click it on the map"); nothing is guessed.
- **Why:** a judge or a planner can describe a change without drawing.


### Controls and readouts: Decision lab page (`#/lab`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Place on the map**: Houses, Factory, Road, Trees, Fire, Fill a lake, Narrow a drain | Choose an edit tool | Each shows its own how-to line under the buttons | USP |
| **PM2.5 from the chimney** (Factory) | Smoke source added with the factory | 0.5–50 kg/h | USP |
| **Greenness added (NDVI)** (Trees) | How green the planted area gets | 0.05–0.6 | USP |
| **Forest / Rice straw** (Fire) | Fuel of the burned area | Burned ground sheds more water | USP |
| **Width cut** (Narrow a drain) | How much narrower the drain gets | 10–80 % | USP |
| **Or describe it in words**: text box, **Add**, example sentences | Type the change instead of drawing | `POST /api/scenario/parse` (fixed rules); edits are added to the list and drawn; rain and duration fill the sliders | USP |
| "Added: …" and question lines | What was understood, and what was not | Unclear parts come back as a question, never a guess | USP |
| **Changes** list (remove one), **Remove all changes** | The edits that will run | Each line can be removed on its own | USP |
| **Weather for both runs**: Storm rain, Storm duration, Use the twin's Bengaluru rain, Cool roofs, albedo added | Same storm for today's city and the changed one | Cool roofs raise albedo on built ground (0–0.6) | USP |
| **Run the storm** | Runs both cities | `POST /api/scenario/run`: 10 flood runs each, plus surface heat and greenness | USP |
| Verdict line | Where the water changed | Hectares deeper and shallower; says so when nothing changed | USP |
| Table: Area flooded deeper than 0.3 m (ha); Area with a flood chance of 50 % or more (ha); Deepest water (m); Surface temperature change where land changed (°C); and more | Today vs Changed, with the difference | From the flood, heat and greenness engines | USP |
| **What the engines report** | Notes on each edit | For example the hectares changed | USP |
| **Map shows**: Water change, Water after, Water before, Surface temperature, Greenness | Which result the map draws | Red is more than today, blue is less; an orange outline rings where the water changed | USP |
| Saturation note under the verdict | Says why a huge storm shows little change | When more than 15,000 ha flood deeper than 0.3 m before any edit, most low ground is full in both cities (depth stops at 1 m), so the page suggests 60–120 mm over 24 h | USP |
| Hint under **Map shows** | Says why Surface temperature or Greenness is missing | Those maps appear only when a change moves them: houses, a factory, trees, fire or a filled lake (cool roofs: temperature only); concrete and drains change water only | USP |
| Zoom on **Surface temperature** / **Greenness** | Shows where heat and greenness changed | Picking either view fits the map to the drawn areas and filled lakes (drains are skipped): a factory or a few houses change only a few hectares, too small to see at city scale | USP |

## 18. Smoke from fires: **USP**

![Smoke page](docs/img/smoke.jpg)

- **What:** light fires, set the wind (or use the twin's winds), and follow the smoke: PM2.5 added by these fires
  and the CPCB air-quality index.
- **Where:** Smoke page `#/smoke` (`Smoke.svelte`); backend `POST /api/smoke/run`; `bridge/engines/smoke.py`.
- **How:** particles released by each fire are carried by the wind in a well-mixed boundary layer; the
  concentration is turned into AQI.
- **Why:** crop and forest fires are a major air-quality problem in north India; the twin's winds decide where the
  smoke goes. Checked against CPCB stations: daily correlation 0.18–0.75.


### Controls and readouts: Smoke page (`#/smoke`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Punjab to Delhi / Uttarakhand** | Load a preset case | Sets the fire, fuel, wind and map view | USP |
| Map click (add or remove fires) | Up to five fires | Click to add; select a fire mark to remove it | USP |
| **Rice straw / Forest litter** | Fuel | Changes the emission factor | USP |
| **Burned area** (500–50,000 ha) | Total burned area | Shared between the fires; the hint shows tonnes of PM2.5 emitted | USP |
| **Burning time** (1–24 h) | How long the fires burn | Spreads the emission over these hours | USP |
| **Wind: Set here / From the twin** | Where the wind comes from | From the twin: its 10 m winds day by day, with a day and night mixing height | USP |
| **Timeline Prime / Multiverse**, **Fires start on forecast day** | Which twin run and day | Only with wind from the twin | USP |
| Wind rose, **Wind from**, **Wind speed**, **Mixing height** | A wind you set | 0–355°, 0.5–10 m/s, 200–2,000 m | USP |
| **24 hours / 48 hours** | Length of the run | Hours the smoke is followed | USP |
| **Run the smoke** | Moves the smoke | `POST /api/smoke/run`: particles in the wind, well mixed up to the mixing height | USP |
| Tiles: Added at (city); same smoke on a winter night | PM2.5 added at the case's two cities | Mean over the run; the winter-night ratio uses a 300 m mixing height | USP |
| PM2.5 added chart | Hour by hour at each city | µg/m³ | USP |
| **Play / Pause**, **Hours after the fires start**, colour bands | Animate the plume | Bands: Good, Satisfactory, Moderate, Poor, Very poor, Severe (CPCB PM2.5 breakpoints); the space bar plays | USP |

## 19. Past: the wettest week replayed: **USP**

![Past page](docs/img/past.jpg)

- **What:** the wettest week over Bengaluru in the kit data, replayed through the flood engine.
- **Where:** Past page `#/past` (`Past.svelte`); backend `GET /api/past`.
- **How:** the observed daily rain of that week, the peak day times a storm factor, and lakes partly full from
  the days before.
- **Why:** shows the city engines on a real historical week, not only on forecasts.


### Controls and readouts: Past page (`#/past`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| Heading: The wettest week, … to … | The week picked by rule | Wettest seven days in Bengaluru's 1° cell in the kit | USP |
| Rain chart | Observed daily rain in the cell | Kit data | USP |
| **Storm factor** (×1–×8) | Turns cell rain into a city storm | Runs again: `GET /api/past` | USP |
| Facts: Storm rain on the wettest day, Flooded deeper than 0.3 m, Flood hotspots, Deepest water | Flood on the wettest day | Flood engine on 30 m layers | USP |
| **Lakes already full from the days before** gauge | Lake level before the peak day | Rain of the earlier days in the week, over 150 mm, capped at 100 % | USP |
| Map | Water depth on the wettest day | Street map with the depth layer | USP |

## 20. Science checks: **USP**

![Checks page](docs/img/checks.jpg)

- **What:** two tests that the twin behaves like weather, each built from extra live runs:
  - **Dose and response:** a bigger shock should give a bigger answer (Bay of Bengal 0–4 K, or Arabian Sea wind
    100 % down to 20 %).
  - **Sensitivity:** warm each region by 2 K in turn and see how much each one moves a target region a few days
    later; neighbours should matter more than far-away places.
- **Where:** Checks page `#/checks` (`Checks.svelte`); backend `POST /api/science/dose`,
  `POST /api/science/sensitivity`.
- **Why:** gives judges evidence that the model is physically sensible, beyond the score.


### Controls and readouts: Checks page (`#/checks`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| Run bar | Which start day and length are used | From the Twin page | USP |
| **Warm Bay of Bengal / Weaker Arabian Sea wind** | Which shock gets the dose test | Warm Bay at 0, 1, 2, 3, 4 K; wind kept at 100, 80, 60, 40, 20 % | USP |
| **Temperature / Rain** | Which response is measured | Mean change over Indian land | USP |
| Dose chart (one line per day) | Response against shock size | Days 1, 4, 8 and the last day; 0 at size 0 | USP |
| **Target region**, **Day**, **Temperature / Rain** | Sensitivity set-up | Seven regions, each warmed by 2 K in turn (`POST /api/science/sensitivity`); "Running 7 regions…" | USP |
| Sensitivity map and bar list | How much each region moves the target | The map colours each source region; bars sorted by size; the target is outlined | USP |

## 21. Validation report: **USP**

![Validation page](docs/img/validation.jpg)

- **What:** how far each part of the dashboard was checked, on what data: the twin's validation and test scores,
  the city engines' checks on real events, and what is not validated.
- **Where:** Validation page `#/validation` (`Validation.svelte`).
- **Why:** honesty about limits. Judges ask "how do you know?"; this page answers before they ask.


### Controls and readouts: Validation page (`#/validation`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **What holds up** (7 tiles) | The checked facts to tell a judge first | 65.1/70 on unseen test years; beats both baselines; 83–95 % of a shock's day-1 effect at the shock; 0.5 s per 10-day run offline; no overfit (train 0.169, val 0.142, test 0.127); 122/122 valid in the stress test; repo scan 15/15. From FINAL_TEST, FINAL_VAL, eval/stress.py and the sandbox test | USP |
| **Data used, strictly** | What each part learned from or reads | The twin: the kit file only (train 2005–2017, choices 2018–2019, test 2020–2021 once, nothing from 2022 on). Impact: training-year thresholds. Bengaluru maps: static layers. Engine checks: 2022–24 events, never reaching the twin | USP |
| The twin's forecast table | Validation vs test numbers | Points, gate, skill, heavy-rain skill, day-4 skill, points by part, run time | USP |
| Known weak spots | What the model gets wrong | From the validation report | USP |
| The city engines cards | How flood, smoke and heat were checked | Where, result, how it was scored, limits | USP |
| Not validated | What has no check | Impact rules and the storm factor | USP |

## 22. Landing page: **USP**

![Landing page](docs/img/landing.jpg)

- **What:** a scrolling introduction: India's daily weather on the 1° grid, a monsoon advancing five days at a
  time, crop smoke over the northern plains, and Bengaluru under 24 hours of rain.
- **Where:** `#/` (`Landing.svelte`); baked images in `dashboard/web/public/geo/`.
- **How:** the weather pictures are real kit days picked by rule. The Bengaluru block was run once through the
  flood engine for 0–250 mm and is labelled "Introduction only"; the live pages are linked from it.
- **Why:** explains the idea in one minute before anyone touches a control.


### Controls and readouts: Landing page (`#/`)

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Open the twin**, **See what happened** | Start buttons | Go to the Twin and Observed pages | USP |
| Layer buttons: Terrain, Heavy rain day, Hottest stretch, Winter day, Cloud | Change the 3D map | Real kit days picked by rule, labelled with their date; Cloud is a satellite view | USP |
| **State lines** | Show or hide state borders | Checkbox | USP |
| Hover on the map | Read a cell | A small card with the cell's values | USP |
| The monsoon, five days at a time | The wettest training-year monsoon, animated on scroll | Five days from, and average rain over India since 1 May | USP |
| Crop smoke worked example | PM2.5 from 10,000 ha of rice straw | Fixed worked numbers; **Move the smoke** opens the Smoke page | USP |
| **Rain in 24 hours** (0–250 mm), Ground deeper than 0.3 m | Bengaluru block under a storm | Introduction only: computed once in 50 mm steps, interpolated between; **Build on this ground** opens the Lab | USP |
| Tools, Where the numbers come from, What it cannot tell you | Closing section | Links to the tools, data sources, limits and photo credits | USP |
| "This browser has WebGL turned off…" | Shown when 3D cannot draw | The menu tools still work | USP |

## 23. Loading spinners and the "Working…" bar: **USP**

- **What:** a spinner on every button that waits for the model or an engine, and a global bar that shows when any
  request is running.
- **Where:** `dashboard/web/src/ui/Spinner.svelte`, `dashboard/web/src/lib/busy.svelte.ts`, `App.svelte`.
- **Why:** some engine runs take seconds; the page must never look frozen.


### Controls and readouts: Every page: top bar and status

| Control or readout | What it does | How it works | PS or USP |
|---|---|---|---|
| **Multiverse of Monsoon** (logo) | Back to the landing page |  | USP |
| Twin, Observed, Impact, City zoom, Checks, Validation | Main pages | The current page is marked | USP |
| **Tools** menu: Flood, Decision lab, Smoke, Risk, Past | City tools | Opens a menu; Escape closes it | USP |
| **Menu / Close** (narrow screens) | Shows the links on a phone |  | USP |
| Thin top bar and "Working…" | Any live call is running | Counts requests in flight to the model or an engine | USP |
| "Loading the page…" | A page is being fetched |  | USP |
| "… is not available right now." | Data for a panel is missing | The backend answers HTTP 424 with a short note; the panel says what is missing instead of drawing | USP |
| "This page did not load. Check the connection and reload." | A page failed to load |  | USP |

## 24. Runs offline from a clean clone: **PS** + **USP**

- **What:** the server and the whole dashboard work with no internet.
- **Where:** weights, the built web UI (`dashboard/web/dist/`), the baked images, the Bengaluru layers and the ward
  map are all in git (decision D26). Only the kit `.nc` file is added by the tester.
- **How:** no page calls an outside service at run time. The street basemap is optional: offline, City zoom
  falls back to a plain background and says "Street map offline. Engine layers still draw."
- **Why:** the PS runs `serve.py` offline in a sandbox (required); we made the dashboard offline too, so judges
  can run everything themselves.
