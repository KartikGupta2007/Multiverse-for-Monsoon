# Multiverse of Monsoon: High-Level Design

A fast, physics-aware digital twin of India's daily weather, plus extensions that carry its forecasts down to a
city street. This document explains **what** the system does, **how** each part works, and **why** it is built
this way. For each dashboard page, see [FEATURES.md](FEATURES.md).

> Every number here comes from a real run on the kit data (`india_climate_train.nc`) by our local copy of the
> grader (`eval/`, built on the kit's own `scoring.py`). The official score uses hidden 2023–24 windows and is
> unknown until the organisers run it.

---

## 1. What we build

| | Problem statement asks | We deliver |
|---|---|---|
| **Timeline Prime** | Roll India's weather forward from 3 days, without exploding or blurring | Autoregressive residual CNN ensemble, 10 days in 0.1–0.15 s |
| **Multiverse** | Accept a local shock and show how it ripples across India | Shock presets, custom shocks and plain-English shocks; local on day 1, spreading later; a zero shock changes nothing |
| **Server** | `serve.py` at the repo root, offline, CPU, 6 GB, under 5 s per 10 steps | 1.5 s start-up, 0.5 s per 10 steps in the sandbox, 206 MiB peak RAM |
| **Dashboard** | An interactive map dashboard driven live by our own `/simulate` | 3D web dashboard; every forecast is a live call to `serve.py` |
| **Impact extension** | One scientific or social-impact extension | National heat stress, heavy rain and crop water stress, **plus** our own extras (USPs): Bengaluru flood, heat and smoke, chance maps, self-correction, people affected, a decision lab, science checks |

```mermaid
mindmap
  root((Multiverse of Monsoon))
    Core twin
      Residual CNN ensemble
      serve.py /health /simulate
      Offline, CPU, deterministic
    National impact
      Heat stress
      Heavy rain
      Crop water stress
    India to street
      Bengaluru flood 30 m
      City heat
      Smoke and AQI
      Decision lab
    Trust
      Chance maps, calibrated
      Self-correction
      Science checks
      Validation page
```

---

## 2. System context

Two users: the **grader**, which only talks to `serve.py`, and a **person**, who uses the dashboard. Every
forecast the person sees comes from the same `/simulate` the grader scores.

```mermaid
flowchart LR
    G([Grader<br/>8 hidden requests]) -->|POST /health, /simulate| S
    U([Person in a browser]) -->|HTTPS| W[Web dashboard<br/>Svelte + three.js + MapLibre]
    W -->|/api/...| B[Dashboard backend<br/>FastAPI :8600]
    B -->|dashboard/client.py<br/>POST /simulate| S[serve.py :8000]
    S --> M[monsoon/rollout.py<br/>ensemble of 3 CNNs]
    M --> WT[(weights/<br/>plain git, 7.9 MB)]
    B --> I[impact/<br/>national modules]
    B --> BR[bridge/<br/>city engines, chance maps,<br/>self-correction]
    B --> K[(kit data .nc<br/>start days, truth)]
    BR --> CL[(data/city/<br/>Bengaluru layers)]
```

### Three layers, kept apart

| Layer | Paths | Rule |
|---|---|---|
| **Core** (what the grader scores) | `serve.py`, `monsoon/`, `weights/` | Offline; only allowed libraries (torch, numpy, fastapi, uvicorn); never imports the other layers |
| **Extensions** | `impact/`, `bridge/` | Take `/simulate` output as input; never reachable from `serve.py` |
| **Dashboard** | `dashboard/` | Reaches the model only over HTTP through `dashboard/client.py` |

**Route isolation (decision D11).** The grader's repo scan treats any file that contains the `/simulate` route,
plus everything it imports, as inference code. Only three files contain the route: `serve.py`,
`dashboard/client.py` and `eval/client.py`. The two clients import no local code. So weather engines, plotting
and data files can never leak into what the grader calls inference code.

```mermaid
flowchart TB
    subgraph Inference["Inference code (grader scan)"]
        S[serve.py] --> R[monsoon/rollout.py] --> MD[monsoon/model.py]
        R --> GR[monsoon/grid.py]
    end
    subgraph Clients["Route files that import nothing local"]
        C1[dashboard/client.py]
        C2[eval/client.py]
    end
    subgraph Outside["Never imported by inference code"]
        D[dashboard/server.py] --> C1
        D --> IM[impact/]
        D --> BR[bridge/]
        E[eval/run.py] --> C2
    end
```

---

## 3. Data

| Data | Where | Used for | In git? |
|---|---|---|---|
| Kit dataset: daily t2m, tp, u10, v10, msl, tcwv on a 32 × 36 grid at 1°, 2005–2021 | `data/india_climate_train.nc` | Training, start days, truth | No (testers have it) |
| Land-sea mask, orography | `weights/static.npz` | Model input | Yes |
| Impact thresholds (t2m p95 per month, soil-water means), training years only | `impact/params.npz` | Heat and crop modules | Yes |
| Bengaluru layers: 30 m elevation, land cover, drains, lakes, buildings, population | `data/city/processed/blr_layers/` | City engines | Yes (D26) |
| BBMP ward map (public domain) | `data/city/raw/opencity/` | Place names in the Lab | Yes (D26) |
| Population per 1° cell (WorldPop) | `extras/population_1deg.npz` | People affected | Yes |

**Fixed splits.** Train 2005–2017 (4,738 windows), validation 2018–2019 (every choice is made here), test
2020–2021 (scored once, after the freeze). Normalisation, climatology and thresholds come from the training years
only. Nothing from 2022 onward is used, because the hidden windows are from 2023–24.

```mermaid
gantt
    title Data splits (kit years)
    dateFormat YYYY
    axisFormat %Y
    section Model
    Train (fit weights, statistics)        :done, 2005, 2018
    Validation (all choices)               :active, 2018, 2020
    Test (scored once at the freeze)       :crit, 2020, 2022
    section Hidden
    Grader windows (unknown to us)         :2023, 2025
```

---

## 4. The model

### 4.1 One step

Input: the last 3 days of all 6 fields, plus land-sea mask, orography, position and day of year. Output: the
change to the next day. The output is added to the last day, so the network starts from "repeat yesterday" and
learns only the correction.

```mermaid
flowchart LR
    X["3 days × 6 fields<br/>[3, 6, 32, 36]"] --> N[Normalise<br/>train-year mean/std<br/>rain as log1p]
    ST["Static planes<br/>land-sea, orography,<br/>lat, lon, day of year"] --> CAT
    N --> CAT[Stack channels]
    CAT --> CNN["8 conv layers, 3×3 only<br/>no pooling, no attention<br/>width 96 or 128"]
    CNN --> D["Δ (change)"]
    N --> L[Last day] --> ADD((+))
    D --> ADD --> P["Next day<br/>physical units"]
    P --> CL["Clamp: rain ≥ 0,<br/>water vapour ≥ 0"]
```

### 4.2 Rolling forward

The prediction is fed back in as the newest day, and the oldest day is dropped. Three members run this loop
and their outputs are averaged with equal weights fixed in advance. A per-lead rain factor is applied to each
member's **output** only (never fed back), and only to the first 50 mm.

```mermaid
flowchart LR
    A[Days t-2, t-1, t] --> M1[Member v0cal<br/>width 96]
    A --> M2[Member G<br/>width 96, heavy-rain + anti-blur loss]
    A --> M3[Member H<br/>width 128, heavy-rain + anti-blur loss]
    M1 --> F1[rain × factor by lead]
    M2 --> F2[as trained]
    M3 --> F3[rain × factor by lead]
    F1 --> AVG[Equal-weight mean]
    F2 --> AVG
    F3 --> AVG
    AVG --> OUT[Day t+1 ... t+steps]
    M1 -. "own prediction fed back,<br/>steps times" .-> M1
```

### 4.3 Why this shape

| Design choice | What it buys |
|---|---|
| **Residual** (predict the change) | Starts as "repeat yesterday"; all skill is learned on top of persistence |
| **3 × 3 convolutions only, no pooling or attention** | A day can move information at most a few cells, so a shock stays local on day 1 and then spreads. This is causality by construction, not by luck |
| **Rain as log(1 + mm)**, clamped at 0 | Rain is never negative; heavy and light rain both train well |
| **Rollout fine-tuning** (gradients through 4 and 8 steps) | The model learns to correct its own errors instead of compounding them: no drift |
| **Anti-blur loss** (spatial-std matching, members G and H) | Day-8 maps keep 60–103 % of the real spatial variance (grader floor: 40 %) |
| **Ensemble of 3, equal weights** | Lower random error; a member is accepted only if it helps on both the event and the random validation windows |
| **Deterministic**, perturbation added only when non-zero | A zero shock is bit-identical to no shock |

---

## 5. Training pipeline

```mermaid
flowchart TB
    D[(Kit data 2005–2017)] --> P[Prepare windows<br/>normalise with train-year stats]
    P --> K1[Stage K=1<br/>one-step loss]
    K1 --> K4[Stage K=4<br/>rollout loss, 4 steps]
    K4 --> K8[Stage K=8<br/>rollout loss, 8 steps]
    K8 --> KEEP{Better on validation<br/>than the incoming weights?}
    KEEP -- yes --> SAVE[Keep the new weights]
    KEEP -- no --> OLD[Keep the incoming weights]
    SAVE --> CAL[Rain factor per lead<br/>picked on validation;<br/>2018 alone and 2019 alone agree]
    OLD --> CAL
    CAL --> ENS{Add as ensemble member?<br/>must help event AND random windows}
    ENS -- yes --> FREEZE[Freeze weights<br/>weights/ensemble.json]
    ENS -- no --> DROP[Rejected<br/>e.g. a 4th member hurt rain skill]
    FREEZE --> TEST[Score test 2020–21 once]
```

- Loss: mean squared error in normalised units with extra weight on rain, on cells above 10 mm (members G, H),
  and a spatial-variance term (anti-blur).
- Training runs on CUDA, Apple MPS or CPU (`monsoon/train.py`). The heavy runs used a laptop RTX 5060.
- Reproduce with the commands in [README.md](README.md) ("Train").

---

## 6. The API (`serve.py`)

| Endpoint | Request | Response |
|---|---|---|
| `POST /health` (the kit's method; `GET` also works) | (empty) | `{"status": "ready", "model_name": "monsoon-cnn-ens3"}` |
| `POST /simulate` | `init_states` [3, 6, 32, 36], `doy_sincos` [2], `steps` 1–100, optional `perturbation` [6, 32, 36]; nested lists or the kit's base64 form | `{"rollout": [steps, 6, 32, 36], "inference_ms": ...}` |

Inputs are validated (shapes, step range, no NaN). The model is loaded before the server listens, so `/health`
only answers when the model is ready.

```mermaid
sequenceDiagram
    participant P as Person
    participant W as Web page
    participant B as Backend :8600
    participant C as client.py
    participant S as serve.py :8000
    P->>W: Pick a start day + a shock, press Run
    W->>B: POST /api/twin {date, steps, shock}
    B->>B: 3 observed days from the kit file, shock → perturbation field
    B->>C: simulate(prime) and simulate(multiverse)
    C->>S: POST /simulate (no perturbation)
    S-->>C: Timeline Prime [steps, 6, 32, 36]
    C->>S: POST /simulate (perturbation)
    S-->>C: Multiverse [steps, 6, 32, 36]
    B->>B: difference, spread metrics, zero-shock check
    B-->>W: both runs + difference
    W-->>P: Side-by-side 3D maps
```

If `serve.py` is down, the dashboard answers HTTP 424 and says so. Nothing is pre-computed.

---

## 7. How drift, blur and runaway shocks are prevented

| Risk | Guard | Measured |
|---|---|---|
| Drift (errors compound) | Rollout fine-tuning to 8 steps; residual design | 30-step stress run stays finite and inside the training range on every field |
| Very long runs drift (60–100 days) | Physical limits per channel inside the rollout loop (training range plus a margin; `BOUNDS` in `monsoon/rollout.py`) | 100-day runs: 10/10 valid (4/10 before). Never reached in 10- or 30-day runs: bit-identical output on 301 runs |
| Blur (forecast fades to a flat average) | Anti-blur loss; no averaging toward climatology | Day-8 spatial variance 60–103 % of the real one (floor 40 %); blur 10/10 |
| Teleporting shocks | 3 × 3 convolutions only | Day 1: 83–95 % of the response sits inside the shock box |
| Exploding shocks | Clamps, rollout training | Largest response 0.2–2.0 std in 9 of 10 test cases; one cyclone case peaks at 5.3 std |
| Zero shock changes something | Perturbation added only when non-zero; deterministic | Identical output in 5/5 windows |

![A +2 K Bay of Bengal shock starts at the box, then spreads](docs/img/chart_shock_spread.png)

---

## 8. Results

![Estimated points by part, validation vs test](docs/img/chart_points.png)

| Grader part | Max | Validation 2018–19 | Test 2020–21 (run once) |
|---|---|---|---|
| Forecast error (RMSE skill vs the better baseline) | 30 | 30.0 | 30.0 |
| Heavy rain (CSI skill at 10 mm/day) | 15 | 15.0 | 11.6 |
| No blur (day-8 variance) | 10 | 10.0 | 10.0 |
| Shocks (local, spreading, stable, zero shock) | 15 | 13.9 | 13.5 |
| **Forecast + dynamics** | **70** | **68.9** | **65.1** |
| Repo check (grader's own scan) | 15 | 15.0 | 15.0 |
| Brief (read by a person) | 15 | – | – |

### No overfitting

The same scorer on training-year windows, on validation and on the never-seen test years:

![Skill by lead for train, validation and test](docs/img/chart_skill_by_lead.png)

| Years | Skill, event / random windows | Heavy-rain skill | Day-4 skill vs "repeat yesterday" |
|---|---|---|---|
| Train 2005–17 (seen) | 0.225 / 0.169 | 0.214 / 0.163 | 0.410 / 0.337 |
| Validation 2018–19 | 0.140 / 0.142 | 0.119 / 0.112 | 0.255 / 0.277 |
| Test 2020–21 (unseen) | 0.186 / 0.127 | 0.077 / 0.094 | 0.390 / 0.269 |

The unseen years sit close to each other and only a little below the training years. The shipped model is the
test-scored one: same weights, and the current code gives a bit-identical output on a test window with and
without a shock.

![Heavy-rain CSI by lead, model vs baselines](docs/img/chart_rain_csi.png)

---

### Stress test (tougher than the grader)

`python -m eval.stress --target monsoon.rollout:simulate --split val` runs 122 windows (5 per event type + 100
random), both grader shocks on 47 windows, shock doses, ten 100-day runs, a 15-year trend and the API checks. Passes:
every output valid; skill >= 0.12 in every season; day 4 beats "repeat yesterday" in 99 % of windows; zero shock
bit-identical in 47/47; no decline in later years (0.177 first five years, 0.171 last five). Still failing, and why:

| Check | Result | Why |
|---|---|---|
| Winter-disturbance windows, skill >= 0.12 | 0.109 | Fast mid-latitude systems at the grid's northern edge |
| Weaker Arabian Sea wind spreads outward | 21 % of cases | The model damps a one-off wind change within days, so little energy reaches far cells (needs retraining) |
| Every shock under 5 std | 96 % of cases | Rain in cyclone cores: a 40 % change of 150 mm is over 5 rain-std (8 mm) |
| Day-100 rain spatial variance | 9x climatology | Rain turns patchy after ~60 days; far beyond any graded lead |

## 9. Extensions: from India down to a street

All extensions take the live `/simulate` output as their input. All are **screening models, not full physics**,
and the UI says so.

```mermaid
flowchart LR
    T[Live rollout<br/>Prime + Multiverse] --> IMP[impact/<br/>heat stress, heavy rain,<br/>crop water stress]
    T --> CH[bridge/sim.py<br/>chance maps: 10 runs per timeline<br/>from perturbed start states, calibrated]
    T --> OI[bridge/sim.py<br/>self-correction:<br/>optimal interpolation]
    T --> CITY[bridge/city.py<br/>twin rain at the Bengaluru cell<br/>× storm factor]
    CITY --> FL[Flood engine<br/>runoff → drains → lakes → HAND, 30 m]
    CITY --> HT[Heat engine<br/>land cover → surface temperature]
    T --> SM[Smoke engine<br/>fires carried by the twin's winds → PM2.5, AQI]
    CH --> PPL[People affected<br/>WorldPop 1°]
    FL --> RISK[Assets at risk<br/>hospitals, schools, underpasses]
    LAB[Decision lab<br/>map edits or a sentence] --> FL
    LAB --> HT
```

| Extension | Method | Calibrated or checked on |
|---|---|---|
| Heat stress | Daily mean above the cell's training-years p95 for that month; Steadman apparent temperature | Training-year thresholds |
| Heavy rain | Flags at 10, 20, 50, 64.5 mm/day; 3-day total over 100 mm | Grader and IMD thresholds |
| Crop water stress | FAO-56 soil-water bucket, Hargreaves evaporation | Training-year soil-water means |
| Chance maps | 10 runs per timeline from slightly perturbed start states; share above 10 mm, then a reliability mapping | Fitted on 2018, checked on 2019: Brier skill 0.08 → 0.31 |
| Self-correction | One observation blended into the start state by optimal interpolation | Unit tests on hand-checked numbers |
| City flood | Curve-number runoff, drain capacity, lake storage, height above nearest drain; 30 runs varying rain ±20 % and duration ±25 % | One real storm: 12 of 20 news-reported flooded places hit (60 %), random placement 39 % |
| City heat | Surface temperature from land cover (vegetation −9.3 °C per unit NDVI, fitted on MODIS) | Spatial hold-out R² 0.05–0.28 (weak, stated) |
| Smoke | Particles from fires in the twin's winds, well-mixed layer, PM2.5 to CPCB AQI | Daily correlation with CPCB stations 0.18–0.75 |
| Decision lab | Land edits (houses, factory, road, trees, fire, fill a lake, narrow a drain, cool roofs), by map or by sentence | Same flood and heat engines |

---

## 10. Running offline (what the testers get)

The testers have no internet, so a clean clone must run with nothing downloaded (decision D26).

```mermaid
flowchart LR
    CLONE[git clone] --> KIT[+ kit .nc file<br/>testers have it]
    KIT --> SRV["python serve.py --port 8000<br/>weights in git"]
    KIT --> DB["uvicorn dashboard.server:app --port 8600<br/>built UI, city layers, ward map in git"]
    SRV --> OK1[Validator: all checks pass]
    DB --> OK2[Every page works, no npm, no downloads]
```

| Check (Docker: no network, read-only repo, 4 CPU, 6 GB) | Limit | Result |
|---|---|---|
| Start-up to `/health` ready | 120 s | 1.5 s |
| 10-step `/simulate`, full HTTP round trip | 5 s | median 0.52–0.57 s, max 0.71 s |
| Peak memory | 6 GB | 206 MiB |
| Kit validator, 30-step run, zero shock, determinism | pass | all pass |

- No weather API anywhere in the repo; no hardcoded dates in code; no weather archives. Grader's scan: 15/15.
- Weights are plain git (no LFS, nothing downloaded at start-up).
- `tools/sandbox_test.sh` reproduces the box; `tools/repo_scan.py` reproduces the scan (stricter).

### Repo layout

```mermaid
flowchart TB
    ROOT[repo root] --> SV[serve.py]
    ROOT --> MO[monsoon/<br/>model, rollout, training, data, regions]
    ROOT --> WE[weights/<br/>3 members + static fields]
    ROOT --> DA[dashboard/<br/>web/ dist/ server.py client.py bake/]
    ROOT --> BRI[bridge/<br/>sim, city, scenario_text, engines/]
    ROOT --> IMP2[impact/]
    ROOT --> EV[eval/<br/>local grader]
    ROOT --> TO[tools/<br/>sandbox, repo scan]
    ROOT --> TE[tests/]
    ROOT --> TM[team/<br/>PS, plan, contract, decisions, kit]
    ROOT --> DD[data/city/<br/>Bengaluru layers]
```

---

## 11. Limits and failure modes

- **By day 8 the skill over climatology is near zero.** The twin stays sharp and physical but no longer beats the
  seasonal average.
- **Rare extremes are under-forecast.** Above 50 mm/day the model rarely fires (validation POD 0.03); 17 years
  hold only a few cyclones.
- **Weak-wind shocks spread slowly.** A weaker Arabian Sea wind mostly changes its own region, so in 3 of 5
  windows it does not leave the 3-cell ring by day 8 (that costs 1–1.5 of the 15 shock points).
- **1° cells average out city storms.** The city engines scale the cell's rain by a stated, rough storm factor.
- **Screening engines.** Flood, heat and smoke are fast approximations, checked on a few real events each, and
  labelled as such on every page.

---

## 12. Screens

| Twin: Prime vs Multiverse, live | City zoom: India to a Bengaluru street |
|---|---|
| ![Twin page](docs/img/twin.jpg) | ![City zoom page](docs/img/city.jpg) |

More screens, page by page: [FEATURES.md](FEATURES.md).
