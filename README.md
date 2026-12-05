<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/hero-dark.svg">
  <img src="assets/brand/hero.svg" alt="Twinsoon: a chart of how far a 3 °C warmer Bay of Bengal changes India's rain, day by day, drawn from the twin's own output" width="100%">
</picture>

**Twinsoon is an open-source causal digital twin of India's weather.** A small neural network rolls India's weather
forward day by day. Change one thing, such as a warmer Bay of Bengal, and it runs again beside the original, so you
can watch the consequence travel across the subcontinent and down to a street in Bengaluru. It runs offline, on a
laptop CPU.

```bash
uv venv --python 3.11 .venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt -r dashboard/requirements.txt -r bridge/requirements.txt
gh release download v1.0.0 --repo OfficialAbhinavSingh/yug-monsoon-kit --dir data
python serve.py --port 8000 &
MONSOON_SERVER=http://127.0.0.1:8000 uvicorn dashboard.server:app --port 8600
```

Then open http://127.0.0.1:8600. The trained weights, the built site and the city layers ship in git: nothing to
train, no Node.js. [Full setup](#run-it) · [How it works](#how-it-works) · [Results](#how-good-is-it) ·
[Development](docs/DEVELOPMENT.md) · [Cite](#citation)

<sub>Apache-2.0 · Python 3.11 · PyTorch on CPU · formerly <i>Multiverse of Monsoon</i></sub>

## Two timelines

Weather apps answer whether it will rain tomorrow. Twinsoon answers a different question: *what would India's
atmosphere have done if one thing had been different?*

From three observed days, the model rolls the weather forward one day at a time. That run is **Timeline Prime**. Add
a shock to one region and it runs again beside it. That run is **the Multiverse**. The difference between the two is
the shock's own footprint, and the chart above is one of them: a real run, not an illustration. The dashboard then
turns both timelines into heat stress, heavy rain, crop water stress, city floods and smoke.

- **Fast and offline.** A 10-day forecast takes 0.1–0.15 s on a laptop CPU. No GPU, no internet, no weather service.
- **Causal by construction.** A shock starts where you put it and spreads outward day by day. A zero shock gives a
  bit-identical forecast.
- **From a 110 km grid to a 30 m street.** The twin's rain over Bengaluru drives a city flood and heat engine, down
  to the people and buildings in water.
- **Scored on years it never saw.** 0.76 °C day-1 temperature error on 2020–2021, and every simplified model says
  so on the page that uses it.

## What you can do

![The Twin page: rain difference five days after the Bay of Bengal warmed by 3 °C](docs/img/twin.jpg)

**Twin: "What if the Bay of Bengal were 3 °C warmer?"** Pick a start day (or let the dashboard pick an interesting one
by rule), choose a shock, and run. Timeline Prime and the Multiverse unfold side by side on a 3D India, with a
difference map that isolates the shock's footprint. A shock can be picked from presets, drawn anywhere on the map, or
typed in plain English. Anything the rules cannot read comes back as a question.

<table>
<tr>
<td width="50%"><img src="docs/img/impact.jpg" alt="Impact page"><br>
<b>Impact: "Who actually feels it?"</b> Heatwave days and dangerous humid heat, heavy-rain flags and kharif crop water
stress for every Indian land cell, on both timelines.</td>
<td width="50%"><img src="docs/img/city.jpg" alt="City zoom page"><br>
<b>City zoom: "Will my street flood?"</b> The twin's rain over Bengaluru drives a 30 m flood engine built on the city's
terrain, drains and lakes: water depth, hotspots, and the people and buildings in water.</td>
</tr>
<tr>
<td><img src="docs/img/lab.jpg" alt="Decision lab page"><br>
<b>Decision lab: "What should we build?"</b> Fill a lake, narrow a drain, add houses, trees or cool roofs, or describe
the change in words ("plant trees in Koramangala"). The same storm then falls on today's city and tomorrow's.</td>
<td><img src="docs/img/risk.jpg" alt="Risk page"><br>
<b>Risk: "What should we protect?"</b> Hospitals, schools, underpasses and substations ranked by their chance of
flooding, with the first action to take.</td>
</tr>
<tr>
<td><img src="docs/img/smoke.jpg" alt="Smoke page"><br>
<b>Smoke.</b> Light a crop or forest fire and follow the plume on the twin's winds (or a wind you set), as PM2.5 and an
air-quality index.</td>
<td><img src="docs/img/observed.jpg" alt="Observed page"><br>
<b>Observed.</b> What actually happened on any day from 2005 to 2021, on the same grid and in the same colours as the
twin, so forecast and reality are easy to compare.</td>
</tr>
</table>

<details>
<summary>Four more pages: Flood, Past, Checks and Validation</summary>
<br>
<table>
<tr>
<td width="50%"><img src="docs/img/flood.jpg" alt="Flood page"><br>
<b>Flood.</b> Where Bengaluru holds water after a storm of any size and duration. Thirty engine runs with varied rain
and duration give each street a flood chance.</td>
<td width="50%"><img src="docs/img/past.jpg" alt="Past page"><br>
<b>Past.</b> The wettest week Bengaluru's grid cell saw in the data, run again through the flood engine.</td>
</tr>
<tr>
<td><img src="docs/img/checks.jpg" alt="Checks page"><br>
<b>Checks.</b> Science checks run on demand: a bigger shock gives a bigger answer, and neighbours matter more than
distant regions.</td>
<td><img src="docs/img/validation.jpg" alt="Validation page"><br>
<b>Validation.</b> What each part was checked against, on which data, and what was not checked.</td>
</tr>
</table>
</details>

Every page is listed in [FEATURES.md](FEATURES.md).

## How it works

```mermaid
flowchart LR
  subgraph learn["Learn (offline, once)"]
    D["Weather data<br/>6 fields, 1° grid<br/>2005–2021"] --> T["Training<br/>1-day, then 4- and 8-day chains"]
    T --> E["Ensemble of 3 small CNNs<br/>weights in git, 7.9 MB"]
  end
  subgraph serve["Serve (live, every request)"]
    S["serve.py<br/>POST /simulate<br/>3 days in, N days out"]
    S --> P["Timeline Prime"]
    S --> M["Multiverse<br/>(with shock)"]
  end
  E --> S
  P & M --> C["Consequences<br/>heat, heavy rain, crops<br/>Bengaluru flood, heat, smoke<br/>chance maps, people at risk"]
  C --> B["Dashboard<br/>Svelte + three.js"]
```

The model sees 3 days of India's weather on a 32 × 36 grid of one-degree cells (about 110 km each): temperature, rain,
two wind components, sea-level pressure and water vapour. It predicts the next day, then feeds its own output back in,
as many times as you ask.

| Designed to behave like weather | Trained to stay sharp and stable |
|---|---|
| **Residual.** Each network predicts only the change from yesterday, so every bit of skill is earned on top of "repeat yesterday". | **Learns from its own mistakes.** Fine-tuned on 4- and 8-day chains with gradients through the whole chain, so errors are recovered, not compounded. |
| **Causal.** Only 3 × 3 convolutions, no pooling and no attention, so information cannot jump across the map. | **No blur.** A spatial-variance loss keeps day-8 maps at 60–103 % of the real spatial variation. |
| **Physical.** Rain is modelled as log(1 + mm), so it cannot go negative; per-field limits keep even 100-day runs realistic. | **Heavy rain.** Extra loss weight above 10 mm/day, plus a per-lead rain factor fitted on validation years only. |
| **Lean.** Three members (0.52 M, 0.52 M and 0.92 M parameters), averaged with fixed equal weights. | **Clean splits.** Train 2005–2017, every choice on 2018–2019, test 2020–2021 scored once at the end. |

The dashboard reaches the model only over HTTP (`dashboard/client.py`), exactly like any other client. The full system
design is in [HLD.md](HLD.md).

## How good is it

All numbers are on the **test years 2020–2021**, which the model never saw during training or tuning. Skill compares
the model with two simple baselines, **"repeat yesterday"** (persistence) and **the long-term average for that date**
(climatology): `1 − model error / baseline error`, so 0 means no better and 1 means perfect.

| What | Result |
|---|---|
| Day-1 temperature error | **0.76 °C** (1.4 °C at day 4, 1.7 °C at day 8) |
| Day-1 error vs "repeat yesterday" | **about 30 % smaller**, averaged over all six fields |
| Day-4 skill vs "repeat yesterday" | **0.39** on event windows, **0.27** on random windows |
| Skill vs the better of the two baselines | 0.186 (event windows), 0.127 (random windows) |
| Rain days above 10 mm caught | **61–74 %**, with about 45 % false alarms (CSI 0.40–0.46) |
| Shock stays local on day 1 | **83–95 %** of the effect inside the shocked area |
| Zero shock | bit-identical to no shock in 47 of 47 windows |
| Stress test | 122 of 122 forecasts valid; 100-day runs stay physical |
| Speed | 0.1–0.15 s per 10-day forecast on a laptop; 0.5 s in a locked-down box (4 CPUs, 6 GB, no network), ready in 1.5 s, about 210 MB of memory |

Event windows are five windows picked by rule (monsoon onset, heavy rain, heatwave, cyclone, winter disturbance); random
windows are 20 per period. Skill on random windows is 0.169 on the training years, 0.142 on validation and 0.127 on
test, so the model does not overfit.

| Skill by lead time | Heavy-rain hits by lead time | How a shock spreads |
|---|---|---|
| ![Skill fades with lead; unseen years track the training years](docs/img/chart_skill_by_lead.png) | ![Heavy-rain CSI: the twin beats both baselines at every lead](docs/img/chart_rain_csi.png) | ![A +2 K Bay of Bengal shock starts at the box, then spreads](docs/img/chart_shock_spread.png) |

**The city engines were checked on real events.** For the Bengaluru storm of 5 September 2022, 12 of 20 reported flood
sites fell within 300 m of the engine's flooded cells (60 %), against 39 % for random placement of the same area. The
smoke engine's daily PM2.5 tracks CPCB stations during the 2024 fire seasons (correlation: Rishikesh 0.75, Dehradun
0.32, Delhi 0.23).

<details>
<summary>Where it falls short</summary>

- **The horizon.** By day 8 its skill converges on the seasonal average. The maps are still sharp and physical, but no
  longer ahead of climatology.
- **The extremes.** Above 50 mm a day it rarely fires (validation hit rate 0.03). 17 years hold too few cyclones.
- **A gentle shock.** A weaker Arabian Sea wind tends to fade before it travels, so it seldom leaves its region.
- **The grid.** A one-degree cell averages away a city cloudburst. The city engines scale cell rain with a stated
  storm factor, not a fitted law.

</details>

### A worked example: a stalled monsoon

At the onset of a validation-year monsoon, we weakened the Arabian Sea wind to 60 % of its strength and let both
timelines run for ten days. Less moist air reaches the west coast, so rain fails there first. The drier land then
heats, and inland heatwave days climb. Crops barely react in ten days: soil water responds over weeks, not days.

| India land cells, 10 days | Prime | Stalled monsoon |
|---|---|---|
| West-coast rain, mean | 15.5 mm/day | 12.8 mm/day (−18 %) |
| Cell-days with rain above 10 mm | 796 | 770 |
| Cell-days in a heatwave | 237 | 267 (+30) |
| Crop water stress, day 10 | 0.57 | 0.58 |

Reproduce it with `.venv/bin/python -m impact.worked_example`. In one city: with the Bay of Bengal 3 °C warmer (start
25 July 2019), 216 → 280 ha of Bengaluru end up under more than 0.3 m of water.

## Run it

You need Python 3.11 and [uv](https://docs.astral.sh/uv/). The five lines at the top are the whole setup; here
they are one step at a time, without activating the venv.

```bash
# 1. Install
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt -r dashboard/requirements.txt -r bridge/requirements.txt
.venv/bin/pytest -q                                   # all tests should pass

# 2. Get the weather data (daily 2005–2021) into data/, and check it
gh release download v1.0.0 --repo OfficialAbhinavSingh/yug-monsoon-kit --dir data
(cd data && sha256sum -c --ignore-missing SHA256SUMS.txt)   # macOS: shasum -a 256 -c ...

# 3. Run the model server and the dashboard, in two terminals
.venv/bin/python serve.py --port 8000
MONSOON_SERVER=http://127.0.0.1:8000 .venv/bin/uvicorn dashboard.server:app --port 8600
```

On Windows the venv's programs are in `.venv\Scripts\` instead of `.venv/bin/`. Without `gh`, download
`india_climate_train.nc`, `stats.json` and `SHA256SUMS.txt` from the
[yug-monsoon-kit v1.0.0 release](https://github.com/OfficialAbhinavSingh/yug-monsoon-kit/releases/tag/v1.0.0)
into `data/`.

### The model on its own

`serve.py` is a small FastAPI server. `GET /health` returns `{"status": "ready", "model_name": ...}` once the model is
loaded. `POST /simulate` takes `{"init_states": [3,6,32,36], "doy_sincos": [2], "steps": n, "perturbation":
[6,32,36] | null}` and returns `{"rollout": [steps,6,32,36], "inference_ms": ...}`. Fields in order: t2m (K),
tp (mm/day), u10 (m/s), v10 (m/s), msl (Pa), tcwv (kg/m²), always in physical units.

## Limits

- **Coarse grid.** One-degree cells (about 110 km). A cell's rain is an area mean, much smoother than a rain gauge;
  cities, valleys and coasts are not resolved.
- **Daily means only.** No daily maximum or minimum temperature, so afternoon heat peaks are underestimated.
- **Screening models, not full physics.** Heatwaves are a cell's 95th percentile for the time of year; heavy rain uses
  fixed thresholds; crops use one soil-water bucket per cell. The flood engine is not a 2-D hydraulic model, the smoke
  engine is not a chemistry model, and city heat comes from land cover alone.
- **Learned model.** Skill falls with lead time, rare extremes are hard to forecast, and a shock far outside the
  training range may give unrealistic answers.
- **Data period.** Trained on 2005–2017 only; trends after that are not in the training data.

## FAQ

<details>
<summary><b>Is there an open-source digital twin or AI weather model for India?</b></summary>

Yes. Twinsoon is an open-source causal digital twin of India's weather. An ensemble of three small PyTorch CNNs forecasts
temperature, rain, wind, pressure and water vapour on a 1° grid over India, day by day, from three observed days. The
trained weights ship in this repo.
</details>

<details>
<summary><b>How do I run a what-if (counterfactual) monsoon or climate simulation?</b></summary>

Start the model server and the dashboard ([Quick start](#quick-start)), open the Twin page, pick a start day and a
shock (for example "Bay of Bengal 3 °C warmer"), and run. The twin runs the forecast with and without the shock, and
the difference map shows the shock's own effect. You can also call `POST /simulate` with a `perturbation` directly.
</details>

<details>
<summary><b>Can a weather forecast model run on a laptop without a GPU or internet?</b></summary>

Yes. A 10-day forecast takes 0.1–0.15 s on a laptop CPU, fully offline. The model server needs about 210 MB of memory.
</details>

<details>
<summary><b>Can it model urban flooding, heat or air pollution in Indian cities?</b></summary>

For Bengaluru, yes. The twin's rain drives a 30 m flood engine built on the city's terrain, drains and lakes, plus a
city heat model and a smoke (PM2.5) model. Other cities need their own city layers
([City layers](docs/DEVELOPMENT.md#city-layers)).
</details>

<details>
<summary><b>What does "causal" mean here?</b></summary>

The networks use only 3 × 3 convolutions, with no pooling or attention, so a shock cannot jump across the map. On
unseen years 83–95 % of a shock's day-1 effect stays inside the shocked area, and it then spreads day by day, like real
weather. A zero shock gives a bit-identical forecast.
</details>

## Documentation

| | |
|---|---|
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Retrain the ensemble, evaluate it, rebuild the site, and the project layout |
| [HLD.md](HLD.md) | System design and flowcharts |
| [FEATURES.md](FEATURES.md) | Every dashboard feature |
| [CITATION.cff](CITATION.cff) | How to cite Twinsoon |

## Contributing

Issues and pull requests are welcome. Good first areas are a second city's layers, new shock types and new impact
modules. Before you open a pull request, run `.venv/bin/pytest -q` and `.venv/bin/python tools/repo_scan.py`.
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) shows how everything fits together.

<a href="https://github.com/KartikGupta2007/Multiverse-for-Monsoon/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=KartikGupta2007/Multiverse-for-Monsoon" alt="Contributors">
</a>

## Citation

If Twinsoon helps your work, please cite it (GitHub's "Cite this repository" button reads [CITATION.cff](CITATION.cff)):

```bibtex
@software{twinsoon2026,
  title   = {Twinsoon: a causal digital twin of India's weather},
  author  = {Gupta, Kartik and Gupta, Shwetank and Lakhyani, Suraj and Gangopadhyay, Soham},
  year    = {2026},
  url     = {https://github.com/KartikGupta2007/Multiverse-for-Monsoon},
  license = {Apache-2.0}
}
```

## Acknowledgements

- Weather: the yug-monsoon-kit dataset (`india_climate_train.nc`), daily, 2005–2021, 1° grid
- Population: WorldPop
- Terrain: SRTM, GMTED2010 and ETOPO1; Copernicus DEM © DLR and Airbus for Bengaluru
- Satellite imagery and vegetation: NASA EOSDIS GIBS (MODIS NDVI, Blue Marble, VIIRS)
- Land cover, lakes and drains: ESA WorldCover 2021, OpenStreetMap contributors, BBMP through OpenCity
- National outline: Survey of India, through DataMeet (CC BY 4.0)

<picture><source media="(prefers-color-scheme: dark)" srcset="assets/brand/mark-dark.svg"><img src="assets/brand/mark.svg" alt="" width="40" align="left"></picture>

**The logo is a forecast too.** The solid half of the drop is the weather that happened. The lines in the other half
are the twin's own rain response to a 3 °C warmer Bay of Bengal: the weather that could have been. The chart
at the top comes from the same run.
[How it is drawn →](docs/DEVELOPMENT.md#rebuild-the-web-site-impact-thresholds-or-brand)

## License

The code is released under the [Apache License 2.0](LICENSE). The data layers listed above keep their own licences.
