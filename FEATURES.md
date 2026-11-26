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
| 23 | Loading spinners and the "Working…" bar | Every page | **USP** (usability) |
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

## 10. Observed: **USP**

![Observed page](docs/img/observed.jpg)

- **What:** the kit's real daily fields for any day from 2005 to 2021, in the same colours as the twin.
- **Where:** Observed page `#/observed` (`National.svelte`); backend `GET /api/days`, `GET /api/observed`,
  `GET /api/observed/point`.
- **How:** pick a day and a channel; click a cell for its last week as a chart.
- **Why:** context for the forecast: what the atmosphere actually did.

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

- **What:** the chance of more than 10 mm of rain in each cell, and how many people live where it is likely.
- **Where:** City zoom, "Chance maps and people affected"; `bridge/sim.py` `ensemble`, `people_affected`; backend
  `POST /api/chance`.
- **How:** 10 runs per timeline from slightly perturbed start states (20 live `/simulate` calls). The share of
  runs above 10 mm is mapped to an observed chance with a reliability table fitted on 2018 and checked on 2019
  (Brier skill 0.08 → 0.31). Population per cell is from WorldPop.
- **Why:** one forecast hides its uncertainty. The PS lists "ensemble uncertainty" as an example extension.

## 14. City flood: **USP**

![Flood page](docs/img/flood.jpg)

- **What:** where Bengaluru holds water after a storm of a chosen size and duration, with a flood chance.
- **Where:** Flood page `#/flood` (`Flood.svelte`); backend `GET /api/city/flood`; `bridge/engines/flood.py`,
  `bridge/engines/risk.py`.
- **How:** 30 engine runs vary the rain by ±20 % and the duration by ±25 %; the share of runs that flood a cell
  is its flood chance.
- **Why:** flood risk is the most direct impact of a heavy-rain forecast. Checked on a real storm: 12 of 20
  news-reported flooded places hit, against 39 % for random placement.

## 15. Assets at risk: **USP**

![Risk page](docs/img/risk.jpg)

- **What:** hospitals, schools, underpasses and substations in flooded cells, ranked by flood chance, with a CSV
  download.
- **Where:** Risk page `#/risk` (`Risk.svelte`); backend `GET /api/city/assets`.
- **Why:** turns a map into a list someone can act on.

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

## 18. Smoke from fires: **USP**

![Smoke page](docs/img/smoke.jpg)

- **What:** light fires, set the wind (or use the twin's winds), and follow the smoke: PM2.5 added by these fires
  and the CPCB air-quality index.
- **Where:** Smoke page `#/smoke` (`Smoke.svelte`); backend `POST /api/smoke/run`; `bridge/engines/smoke.py`.
- **How:** particles released by each fire are carried by the wind in a well-mixed boundary layer; the
  concentration is turned into AQI.
- **Why:** crop and forest fires are a major air-quality problem in north India; the twin's winds decide where the
  smoke goes. Checked against CPCB stations: daily correlation 0.18–0.75.

## 19. Past: the wettest week replayed: **USP**

![Past page](docs/img/past.jpg)

- **What:** the wettest week over Bengaluru in the kit data, replayed through the flood engine.
- **Where:** Past page `#/past` (`Past.svelte`); backend `GET /api/past`.
- **How:** the observed daily rain of that week, the peak day times a storm factor, and lakes partly full from
  the days before.
- **Why:** shows the city engines on a real historical week, not only on forecasts.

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

## 21. Validation report: **USP**

![Validation page](docs/img/validation.jpg)

- **What:** how far each part of the dashboard was checked, on what data: the twin's validation and test scores,
  the city engines' checks on real events, and what is not validated.
- **Where:** Validation page `#/validation` (`Validation.svelte`).
- **Why:** honesty about limits. Judges ask "how do you know?"; this page answers before they ask.

## 22. Landing page: **USP**

![Landing page](docs/img/landing.jpg)

- **What:** a scrolling introduction: India's daily weather on the 1° grid, a monsoon advancing five days at a
  time, crop smoke over the northern plains, and Bengaluru under 24 hours of rain.
- **Where:** `#/` (`Landing.svelte`); baked images in `dashboard/web/public/geo/`.
- **How:** the weather pictures are real kit days picked by rule. The Bengaluru block was run once through the
  flood engine for 0–250 mm and is labelled "Introduction only"; the live pages are linked from it.
- **Why:** explains the idea in one minute before anyone touches a control.

## 23. Loading spinners and the "Working…" bar: **USP**

- **What:** a spinner on every button that waits for the model or an engine, and a global bar that shows when any
  request is running.
- **Where:** `dashboard/web/src/ui/Spinner.svelte`, `dashboard/web/src/lib/busy.svelte.ts`, `App.svelte`.
- **Why:** some engine runs take seconds; the page must never look frozen.

## 24. Runs offline from a clean clone: **PS** + **USP**

- **What:** the server and the whole dashboard work with no internet.
- **Where:** weights, the built web UI (`dashboard/web/dist/`), the baked images, the Bengaluru layers and the ward
  map are all in git (decision D26). Only the kit `.nc` file is added by the tester.
- **How:** no page calls an outside service at run time. The street basemap is optional: offline, City zoom
  falls back to a plain background and says "Street map offline. Engine layers still draw."
- **Why:** the PS runs `serve.py` offline in a sandbox (required); we made the dashboard offline too, so judges
  can run everything themselves.
