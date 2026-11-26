# India Climate Twin

A digital twin of India's weather that runs on India's own data, forecasts the next three days, corrects itself with
satellite rain, and turns weather into consequences — flooded streets, buildings at risk, smoke plumes, heat, crop
stress — so a decision can be tested before anyone builds, burns or drains. Built for ISRO's Bharatiya Antariksh
Hackathon 2026, problem statement 5.

**Validated results** (details and method in [VALIDATION.md](VALIDATION.md); nothing below was tuned on its test set):

| What | Result |
|---|---|
| 3-day AI forecast, India 0.25°, test years 2021–2024 | Tmax/Tmin 6–21 % better than persistence and 19–53 % better than climatology (days 1–3); next-day rain 25 % better than persistence, 9 % better than median climatology |
| Heavy-rain alarm (IMD ≥ 64.5 mm), rule chosen on 2019–20 | CSI 0.17 vs persistence 0.13 on 2021–2024 |
| Satellite correction (NASA IMERG), latest 28 days of 2026 | forecast error −14 %, better on 75 % of days |
| Bengaluru flood replay, 5 Sept 2022, vs 36 news-reported flooded places | 12 / 20 named spots caught (60 % vs 39 % by chance); satellite rain alone 1.9× chance; ~742,000 residents in modelled flood cells |
| Forest-fire smoke vs CPCB, Rishikesh Apr–May 2024 | daily correlation 0.75 |
| Heat engine vs NASA MODIS land-surface temperature | vegetation cooling −9.3 °C per unit NDVI (literature −10) |
| Crop water stress | Karnataka 2023 drought 0.28 vs 2022 0.07 |

**Engines** (`twin/`): national forecast (UNet + MC-dropout ensemble) and satellite assimilation · city flood
(SCS-CN runoff → BBMP drains → lake cascade → height above drainage) · smoke (FIRMS fires, ERA5 winds, particles) ·
heat (MODIS-checked) · vegetation / crop water balance · risk and exposure (OSM buildings, WorldPop) · scenario
editor (any decision as an edit; text in Hinglish or English, offline rules when no LLM is reachable).

**Data**: IMD gridded archive 1990–2025 + IMD real-time 2026, NASA IMERG (Final + Late), ERA5, NASA FIRMS, CPCB,
NASA MODIS, Copernicus DEM, ESA WorldCover, OpenStreetMap, BBMP/KSRSAC storm drains, lakes, wards and flood spots
(OpenCity), WorldPop. See [DATA_SOURCES.md](DATA_SOURCES.md).

**Run**: see "Run (code)" below; before a demo `.venv/bin/python -u scripts/prepare_demo.py`, then
`.venv/bin/streamlit run app/app.py`. Demo script and answers to hard questions: [PITCH.md](PITCH.md).

---

# Project notes (design discussion, Hinglish)

> Ye file humari poori discussion ka saar hai: problem statement, ISRO BAH 2026 ki research, concepts, aur final architecture.
> Status: **architecture stage** (abhi task division nahi kiya hai).
> Data aur accounts ki poori list: [DATA_SOURCES.md](DATA_SOURCES.md)

### Decisions taken (team)
| Sawaal | Decision |
|---|---|
| Pre-hackathon code/data | **Allowed** — code + data abhi se shuru |
| City pilot | **Bengaluru** |
| MVP engines | **Sab:** Flood + Decision Lab, Smoke, Heat, **Vegetation**, Text-box what-if (LLM), **Built-up types** (building, factory, road — kahan bana: jheel/naala/khula) |
| Accounts | Abhi koi nahi — [DATA_SOURCES.md](DATA_SOURCES.md) se banane hain |
| Time | **Submission tak total 45 ghante** (prep + build dono isi mein) |
| Team skills | ML/PyTorch, GIS, Frontend/UI, Data engineering — sab covered |
| Deliverables | **Live demo (local laptop) + PPT + video + GitHub repo — deploy NAHI karna** |
| LLM (text-box what-if) | **Anthropic API key** lenge (Claude Max mein API credits nahi) |

### Run (code)
```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env                      # fill keys (DATA_SOURCES.md §0)
.venv/bin/python scripts/download_all_noauth.py      # DEM, WorldCover, OSM, IMD
#   OSM slow/blocked? -> curl Geofabrik pbf, then: .venv/bin/python scripts/osm_from_pbf.py
.venv/bin/python -c "from twin.land import build_city; build_city('blr')"
.venv/bin/python -c "from twin.national.data import build_cube; build_cube()"
.venv/bin/python -m twin.national.train --epochs 10 --device mps
.venv/bin/python -m twin.national.evaluate
.venv/bin/python scripts/run_hindcast_smoke.py       # needs FIRMS + ERA5 + OpenAQ
.venv/bin/streamlit run app/app.py
.venv/bin/pytest -q
```
Code map: `twin/` (engines, see CONTRACT.md) · `scripts/` (downloads, hindcasts) · `app/` (dashboard) · `tests/`.

**Implications:**
- MOSDAC approval mein din lag sakte hain → 45 ghante mein shayad na aaye. **Fallback:** IMERG (rain), MODIS (LST/AOD). INSAT data aaya to plug-in karo; pitch mein ISRO data ka plan dikhao.
- Scope bahut bada hai (5 engines + LLM + 5 deliverables) → **Priority order** strictly follow karo; feature freeze ke baad sirf bug fix.
- Live demo venue pe internet pe depend na kare → saare demo scenarios **pre-computed + cached**, LLM fail ho to sliders/map.

---

## Index

1. [Problem Statement](#1-problem-statement)
2. [ISRO BAH 2026 — PS5 research](#2-isro-bah-2026--ps5-research)
3. [Humari soch — kya sahi, kya correct karna hai](#3-humari-soch--kya-sahi-kya-correct-karna-hai)
4. [Concepts explained](#4-concepts-explained)
   - 4.1 Baselines (persistence, climatology)
   - 4.2 Data assimilation
   - 4.3 Bengaluru rajakaluve (naala patla karna)
   - 4.4 Parali burning aur forest fire
   - 4.5 Jheel/nadi hata ke ghar banaye to kya badlega
5. [Final Architecture](#5-final-architecture)
6. [Appendix A — Earlier execution plan (team + timeline)](#appendix-a--earlier-execution-plan-team--timeline)
7. [Appendix B — Unverified items / open questions](#appendix-b--unverified-items--open-questions)

---

## 1. Problem Statement

**Original (humara version):**

> Dynamic system modelling. A twin of India's climate and weather system which is accurate for India specifically. This is a PS from ISRO so a lot of datasets required also come from there. How this is different from something like Windy is that instead of just seeing globally, you look at India in particular so the accuracy could be better and you're not just looking but also taking decisions based on that by testing hypothetical scenarios — like what will the weather be if a forest fire happened, or will it flood if it rained for this long here, will crops survive etc.

### Matlab kya hai

Ek **digital twin** banana hai — India ke mausam ka live, data se chalne wala computer copy. Do kaam:

1. **Mirror (nowcast + forecast):** satellite, ground stations, radar ka asli data lekar ek gridded picture banao (baarish, temperature, humidity, hawa, soil moisture, nadi ka level, hariyali) aur use update karte raho.
2. **Simulator (what-if):** kuch badlo, model aage chalao, aur asar dekho — mausam, flood, fasal, log.

### Windy se fark

| | Windy | Humara twin |
|---|---|---|
| Scope | Global | Sirf India, zyada baarik |
| Data | Global models (ECMWF, GFS), 9–25 km | Global + ISRO/IMD ka India data |
| Use | Forecast dekhna | Sawaal poochna, decision lena |
| Interaction | Sirf padhna | Input badlo, simulate karo, compare karo |

Global models India ki khaas cheezein miss karte hain: monsoon onset, Western Ghats ki baarish, Bay of Bengal cyclone, Himalaya cloudburst, urban heat island. Ek hi sheher mein 2 km ke fark pe baarish alag hoti hai — 9–25 km ka grid ye nahi pakad sakta.

### What-if examples
- **Forest fire:** X km² jala → dhuan kahan gaya, AQI, local temperature.
- **Flood:** 150 mm/din, 3 din → kaunse gaon doobenge, nadi kab peak karegi.
- **Fasal:** monsoon 2 hafte late ya grain-filling ke time heatwave → yield loss, kaunse district risk mein.
- Aur: dam release, cyclone landfall shift, jungle katai, urban heat island.

---

## 2. ISRO BAH 2026 — PS5 research

### PS kaunsa hai
- **Hackathon:** Bharatiya Antariksh Hackathon (BAH) 2026 — ISRO + Hack2skill, 3rd edition.
- **Problem Statement #5:** *"AI-Powered Digital Twin of India's Climate using India's National Data"*
- **Timeline:** launch 10 June 2026 → explainer sessions 15–16 June → idea submission 1 July → shortlist 16/20 July → **Grand Finale 6–7 Aug 2026, NRSC Hyderabad** (30 ghante).
- 15 PS, 1 lakh+ registrations, 15,104 teams, 34 finalist teams.
- "Jan 2026" wali yaad shayad IIRS ke article (12 Jan 2026) se hai — wo ek explainer hai, PS nahi: [How Digital Twins of the Earth Are Changing Decision-Making](https://science.iirs.gov.in/how-digital-twins-of-the-earth-are-changing-decision-making/) (DestinE, Virtual Singapore, Netherlands flood twins ke examples).

### PS5 kya maangta hai (participant ke copy kiye PS text se)
1. **Live state** — national data se (INSAT, Oceansat, IMD, reanalysis, hydrology).
2. **AI/ML forecast** — rain + temperature, baselines se behtar.
3. **Data assimilation** — observations continuously model state ko correct karein.
4. **Uncertainty** — kai models / ensemble.
5. **Sector applications** — agriculture, paani, disaster, sheher, health.
6. **What-if** — climate change, urbanisation, land-use change.
7. **Interactive geospatial dashboard**, poore India tak scalable.
8. Monsoon variability, extremes, drought pakadna.

### Results
- **PS5 finalists:** M.A.U.S.A.M (IIT Patna), 'A' GAME / project AGNI, MausamSetu (UIET MDU Rohtak).
- **Overall winners (koi bhi PS5 se nahi):** Winner — The Fellowship of the Ring (PS12), 1st runner-up — Flux Fixers (PS1), 2nd runner-up — ASAP (PS9). Consolation — I.N.T.E.R.S.T.E.L.L.A.R (PS6), Cosmic Crasherzzz (PS8).
- Finalists ka code public nahi mila.

### Existing solutions

| Project | Approach | Link |
|---|---|---|
| **VARUNA** (sabse complete) | IMD gridded 1981–2024 + INSAT-3DR LST. ClimateUNet 10-din forecast. Optimal Interpolation assimilation, ensemble uncertainty, physics checks. What-if: temp/rain/greening/cool-roof → heat + AQI. Temp MAE 0.6–0.8 °C. | [GitHub](https://github.com/Aditya060806/VARUNA) · [Demo](https://huggingface.co/spaces/Aditya1002/VARUNA) |
| **MIRR** | IMD binary + MOSDAC INSAT-3D decode, ConvLSTM, SPI/CWSI indices, ENSO/IOD, river-basin. MIT license. | [GitHub](https://github.com/FTS18/ISRO-BAH-2026) · [Demo](https://ananaydubey-mirr.hf.space) |
| **Project Meghdoot** | Physics-informed FNO surrogate, what-if: ocean heat, aerosol, NDVI. Open-Meteo data (ISRO data nahi). | [GitHub](https://github.com/Sangramjeet18/Project-Meghdoot) |
| **climate-twin** | RF/XGBoost per state, Streamlit, what-if → crop/reservoir/heat. | [GitHub](https://github.com/Dhanveer-7/climate-twin-) |
| M.A.U.S.A.M (finalist) | GNN + temporal transformer, 7-din forecast, monsoon-delay/El Niño what-if, ESP32 weather station. | [LinkedIn](https://www.linkedin.com/posts/nikhil1901_isro-nrsc-bah2026-activity-7492523443494518784-oh27) |
| INDRA-DT | VAE-compressed 3D-Var, Swin transformer, NeuralGCM, GenCast ensemble (claims). | [LinkedIn](https://www.linkedin.com/posts/reetabrata-mandal-8740bb385_isro-hackathon-ai-activity-7491850747551162368-gUCG) |
| VYOMFORGE | Idea-round deck. | [SlideShare](https://www.slideshare.net/slideshow/ai-powered-digital-twin-of-india-s-climate-using-national-data/288591023) |

**Strong teams mein common:** asli IMD + MOSDAC data (synthetic nahi), deep learning forecast, assimilation step, uncertainty, what-if sliders se sector impact, baselines ke against skill.

**Note:** kisi repo ka code reuse karne se pehle hackathon rules aur repo license check karo (sirf MIRR ka MIT confirm hua).

### Sources
- [ISRO — BAH 2026 Grand Finale](https://www.isro.gov.in/ISRO%5FEN/Bharatiya_Antariksh_Hackathon_2026_Grand_Finale.html)
- [ISRO — Shortlisted teams PDF](https://www.isro.gov.in/media_isro/pdf/BAH_2026_Shortlisted_Teams_16072026_Publication.pdf)
- [Hack2skill — BAH 2026](https://hack2skill.com/event/bah2026)
- [Winners post (LinkedIn)](https://www.linkedin.com/feed/update/urn:li:activity:7491732885893275648)

---

## 3. Humari soch — kya sahi, kya correct karna hai

Humari soch: *"India ka saara data lo, past se future predict karo, aur decisions (jaise bridge ke liye nadi 10–15 m patli karna) ka asar dekho. Bangalore mein 24–48 ghante baarish ho to kahan paani bharega? India mein har chhote hisse pe mausam alag hai, 9–25 km se neeche jaana hai. Baarish predict karne ke baad consequences simulate karo (±), jo sabse zyada fat sakta hai use pehle theek karo."*

**Direction sahi hai. 4 corrections:**

### 3.1 Twin = sirf past se predict nahi
Twin ke 3 kaam:
- **Past data se train** (offline, ek baar).
- **Live data se roz correct** (assimilation) — model retrain nahi hota, sirf state update hoti hai.
- **What-if** — input badlo, asar dekho.

"Live model train karna" galat hai. Model offline train hota hai; live data se sirf state sudharti hai.

### 3.2 Chhote decisions weather nahi, impact badalte hain
Nadi 10–15 m patli karne se **baarish ya temperature nahi badlega** (weather km-scale cheez hai). Asar **paani ke behaav** pe aata hai:
- Same paani, patla rasta → upstream level badhta hai (afflux/backwater). Rough: width 100 → 85 m, same flow ke liye depth ~15–18% badhti hai.
- Bridge ke neeche paani tez → pillars ke neeche mitti katti hai (scour).
- Upstream colonies jo safe thi, doob sakti hain.

```
Weather layer  -> kitni baarish (input)
Hydrology      -> kitna paani nadi/nale mein (runoff)
Hydraulics     -> nadi patli to level kitna upar (decision ka asar yahan)
Impact         -> kaunsi colony, road, bridge risk mein
```

Weather tab badalta hai jab decision bahut bada ho (hazaaron km² jungle katai, bada dam, poora sheher concrete).

### 3.3 "Kahan paani bharega" — sirf sensors se nahi
| Cheez | Source |
|---|---|
| Zameen ki unchai | DEM — CartoDEM (Bhuvan) / SRTM 30 m |
| Kitna concrete | Land use (Bhuvan LULC) |
| Naale, jheelein | OpenStreetMap, BBMP storm-drain maps |
| Pehle kahan bhara | BBMP flood-prone list, news (training labels) |
| Live baarish | KSNDMC telemetric rain gauges (Karnataka mein hazaaron), IMD AWS, IMD Doppler radar |
| Live naale ka level | BBMP storm-drain water-level sensors (kuch jagah) |

Flow: forecast → runoff (concrete zyada = zyada paani) → DEM se paani neeche behta hai → naale ki capacity kam padi to wahan bharega → purane waterlogging spots se check.

**Risk:** live data ka clean public API mostly nahi hai — scrape ya officially maangna padega. Backup: IMERG satellite (~10 km, ~30 min delay) ya historical replay.

### 3.4 9–25 km se neeche: downscaling
- **Input:** moti grid (ERA5 25 km, IMD 0.25°) + baarik static data (DEM 30 m, land use, coast distance, urban fraction).
- **Target (asli sach):** ghane ground stations (KSNDMC), radar (~1 km), INSAT rain (~4 km).
- Model seekhta hai: "is pahadi/concrete patch pe average se itni zyada/kam baarish."
- Ground truth ghana ho tabhi kaam karega → **ek sheher ka pilot** (Bengaluru best). National view mota, pilot baarik.

### 3.5 Baarish ke baad ke steps — ye soch sahi hai (stress-testing)
1. **Ensemble:** 20–50 forecast (baarish ±10%, ±20 mm, timing aage-peeche).
2. Har run pe **consequence chain:** baarish → naala overflow → underpass/road band → ambulance ka rasta → substation mein paani → bijli gayi → lake breach → basti doobi.
3. **Ranking:** "50 mein se 38 runs mein Silk Board underpass doobta hai" = 76% risk → pehle theek karo.
4. **Pehle action:** naala safai, pump, underpass band, evacuation.

Ye Windy nahi karta — yahi asli USP hai.

---

## 4. Concepts explained

### 4.1 Baselines — persistence aur climatology

Model ko **bina dimaag wale tareekon** se behtar saabit karna padta hai:

- **Persistence:** "kal bhi aaj jaisa." Aaj Pune 32 °C → kal ka forecast 32 °C. Mausam dheere badalta hai, isliye isko harana aasaan nahi.
- **Climatology:** "har saal is din jo hota hai." 30 saal ka 15 July average 29.5 °C → forecast 29.5 °C.

**Example (asli = 31 °C):**

| Tareeka | Forecast | Galti |
|---|---|---|
| Persistence | 32 °C | 1.0 °C |
| Climatology | 29.5 °C | 1.5 °C |
| **Humara model** | 30.8 °C | **0.2 °C** |

Test ke 4 saal (2021–2024) ke har din, har cell pe average galti = **MAE**. Agar persistence MAE 1.0 aur model MAE 0.8 → **skill = 1 − 0.8/1.0 = 20%** ("persistence se 20% behtar").

Kyun zaroori: judges yahi poochte hain; "90% accurate" bina comparison ke bekaar hai; agar model persistence ko nahi hara paa raha to bug hai.

Optional teesra comparison: **global model** (Open-Meteo se ECMWF/GFS). India pe usse behtar nikle to "India ke liye special" ka seedha proof.

### 4.2 Data assimilation

Model kal raat forecast karta hai; aaj subah asli data aata hai; dono mein fark hota hai. **Assimilation** = model ki value ko asli data ki taraf khiskaana, aur aage ka forecast sudhri value se shuru karna.

**Analogy:** Google Maps tunnel mein speed se andaza lagata hai (model); bahar aate hi GPS signal se blue dot sahi jagah aa jaata hai (assimilation).

**Example — Kolhapur:**
- Model: 5 mm. Satellite (IMERG): 60 mm.
- Model ki typical galti ±20 mm, satellite ki ±10 mm.

```
K = 20² / (20² + 10²) = 400 / 500 = 0.8
sahi value = model + K × (satellite − model)
           = 5 + 0.8 × (60 − 5) = 49 mm
```

Aas-paas ke cells bhi thode sudharte hain (jitna door, utna kam) — **Optimal Interpolation (OI)**.

```
Din 1: forecast
Din 2: asli data -> correct -> naya forecast
Din 3: asli data -> correct -> naya forecast ...
```

**Iske bina twin nahi:** bina assimilation model apni alag duniya ban jaata hai (simulation). Assimilation se virtual India roz asli India se **sync** hota hai — mirror. Isliye PS mein "data assimilation" alag likha hai.

**Demo:** galti pehle 12 mm → baad mein 4 mm, aur agle din ka forecast bhi behtar.

(±20/±10 mm samjhane ke liye; asli mein gauge data se nikalne padenge.)

### 4.3 Bengaluru rajakaluve — "naala patla karo"

**Rajakaluve:** Bengaluru mein nadi nahi, **jheelon ki chain** hai. Ek jheel bhare to extra paani naale se agli jheel mein. In bade stormwater naalon ko rajakaluve kehte hain (~800+ km network).

**Problem:** naalon pe kabza — deewar, compound, building, dhak ke parking. 10 m naala 5–6 m reh gaya, kahin gaayab. Jheelon pe bhi kabza. **Sept 2022** flood mein ORR, Yemalur, Bellandur doobe; baad mein BBMP ne encroachment drive chalaya.

**Bridge wale idea se connection:** Bengaluru mein wahi ho chuka hai — bridge ki jagah kabza. Physics same: *paani utna hi, rasta patla, jo nahi nikla wo phailega.*

**Numbers (simplified):** catchment 5 km², 3 ghante mein 100 mm baarish, ~70 mm runoff → 5,000,000 m² × 0.07 m = **3,50,000 m³**.

| | Original naala (10 m) | Kabze ke baad (6 m) |
|---|---|---|
| Capacity | 10 × 2 × 1.5 = 30 m³/s | 6 × 2 × 1.5 = 18 m³/s |
| 3 ghante mein nikla | 3,24,000 m³ | 1,94,400 m³ |
| **Bacha paani** | 26,000 m³ | **1,55,600 m³** |
| 0.5 m gehra phaile to | ~5 ha | **~31 ha** |

Naala 40% patla → doobne wala area ~**6 guna**.

**Twin mein 3 use:**
1. **Hindcast proof:** aaj ke patle naalon ke saath Sept 2022 chalao → wahi jagah doobe to bharosa.
2. **Sudhaar what-if:** "ye 5 naale wapas chaude → kitne hotspot kam?" → kaunsa kabza pehle hatana.
3. **Naye decision ka test:** builder ko naale pe 3 m chahiye → approval se pehle twin pe check.

**Dikkat:** naalon ki asli chaudai ka data mushkil — assumption (primary ~10 m, secondary ~4 m), pitch mein saaf bolna.

### 4.4 Parali burning aur forest fire

Dono ki physics same: **aag → dhuan → hawa le jaati hai → kahin aur ki hawa kharab.**

#### Case 1: Parali → Delhi AQI
- Oct–Nov mein Punjab-Haryana mein dhaan ki parali jalti hai.
- Hawa north-west se (Punjab → Delhi).
- Sardi mein **BLH (boundary layer height, hawa ki "chhat")** 200–300 m tak gir jaata hai → dhuan neeche phansa.

**Chain:**
```
1. Aag kahan          -> satellite fire points
2. Kitna dhuan        -> jala area × parali × emission factor
3. Hawa kahan le gayi -> wind forecast se particles move
4. Kitna ghana        -> dhuan ÷ (area × BLH)
5. AQI                -> PM2.5 se AQI (CPCB formula)
6. Action             -> alert, school band, construction ban, burning enforcement
```

**Data:** NASA FIRMS (VIIRS 375 m), ISRO/IARI parali monitoring, Bhuvan fire alerts · ERA5/Open-Meteo (hawa, BLH) · CPCB stations / OpenAQ · **INSAT-3D/3DR AOD (MOSDAC)**.

**Numbers (rough):** 10,000 ha jali.
```
Parali ~6 t/ha, ~80% jali -> 4800 kg/ha
PM2.5 ~10 g/kg -> 48 kg/ha
Total = 48 kg × 10,000 ha = 480 tonne PM2.5
```
5% (24 t) Delhi (~1500 km²) pahuncha:

| | BLH 300 m (sardi raat) | BLH 1000 m (dhoop dopahar) |
|---|---|---|
| Volume | 4.5 × 10¹¹ m³ | 15 × 10¹¹ m³ |
| **Extra PM2.5** | **~53 µg/m³** | **~16 µg/m³** |

Same dhuan, sardi mein **3 guna nuksan** — mausam bhi decide karta hai.

**What-ifs:** burning 50% kam (Happy Seeder/bio-decomposer) → AQI kitna gira · kis din burning sabse khatarnak (hawa Delhi ki taraf + BLH neeche) → us din strict enforcement · hawa ki direction badli → dhuan kahan.

#### Case 2: Forest fire — Nainital ke paas 5,000 ha
1. **Dhuan (turant):** Haldwani/Dehradun AQI agle 48 ghante.
2. **Zameen garam (hafte):** NDVI gira, LST badha.
3. **Monsoon mein flood/landslide:** jali zameen paani nahi sokhti → CN 70 → ~85–90 → zyada runoff, mitti beh, landslide risk.

```
Aag (April) -> dhuan -> AQI kharab
           -> jungle khatam -> zameen garam
           -> CN badha -> monsoon (July) mein zyada runoff -> flash flood/landslide
```

Ek event ka asar mahino baad doosre system pe — yahi twin ka asli matlab.

Optional: **fire danger index** (temperature, humidity, hawa, sookhe din) → what-if "+2 °C, −20% humidity → kaunse jungle red zone."

**Simple smoke model:** har fire point se 100 particles; har ghante hawa ki direction mein move + random spread + kuch girein; cell mein gino ÷ BLH = concentration. Map animation achha dikhta hai.

**Proof events:** Delhi Nov 2024 smog ("severe+") · Uttarakhand Apr–May 2024 aag.

(Numbers rough; literature + CPCB calibration chahiye. Ye simple dispersion hai, WRF-Chem nahi.)

### 4.5 Jheel/nadi hata ke ghar banaye to kya badlega?

**Baarish nahi badlegi — ±1 mm bhi nahi.** Ek jheel/colony itni chhoti hai ki baarish pe asar naapa nahi ja sakta. Baarish tab thodi badalti hai jab **poora sheher** concrete ho (bade sheheron ke downwind side mein kuch %).

**Jo badlega (example: 2 ha jheel bhar ke colony):**

| Kya badla | Kitna (rough) | Kyun |
|---|---|---|
| Paani rokne ki jagah | 2 ha × 1.5 m = **30,000 m³ storage khatam** | Jheel ka paani ab sadkon/colonies mein |
| Flood | 0.3 m gehra phaile to **~10 ha naya area** | Downstream/neeche |
| Runoff | Us 2 ha pe CN ~98 | Seedha behta hai |
| Zameen ka temperature (LST) | Paani ~28 °C → chhatein ~45 °C = **+10–15 °C** (garmi ki dopahar) | Evaporation ki thandak gayi, concrete garmi sokhta hai |
| Hawa ka temperature (aas-paas) | **~+0.5–1.5 °C** | Hawa mix ho jaati hai |
| Humidity | Thodi kam | Evaporation band |
| Groundwater | Recharge kam, borewell level girega | Jheel ka paani zameen mein jaata tha |
| Naalon ki chain | Agli jheel tak rasta toota | Paani naya rasta dhoondhta hai, aksar sadak |

**Nadi patli / floodplain pe ghar:** upstream level badhta hai · patle hisse mein tez paani, kinare aur pillars ke neeche mitti katti hai · floodplain ka extra paani ab gharon mein.

**Twin mein:**
1. Map pe jheel select → "Remove + build houses".
2. Layers update: LULC paani → concrete, storage 0, CN 98, naala chain toot.
3. Flood engine dobara → naye hotspots laal.
4. Heat engine dobara → LST garam.
5. Pehle/baad side-by-side + table: "+10 ha flood, +12 °C LST, 3 naye hotspot".

---

## 5. Final Architecture

### Ek line mein
"India ka twin jo mausam predict karta hai, naye data se roz khud ko sahi karta hai, aur kisi bhi decision (naala patla, jheel bharna, parali jalana, jungle ki aag) ka asar pehle se dikha deta hai — kahan paani bharega, kahan dhuan jaayega, kahan garmi badhegi, aur pehle kya theek karna hai."

### Core idea
```
Mausam (baarish, temperature, hawa)                       -> INPUT
        +
Zameen ki halat (land use, naale, jheelein, jala area)    -> DECISION se badalti hai
        =
Asar (flood, dhuan/AQI, garmi)                            -> OUTPUT
```
Chhote decisions **mausam nahi**, **mausam ka asar** badalte hain. Har decision = **zameen ki layers mein edit**, phir engines dobara chalte hain.

### Do level
| Layer | Scale | Kaam |
|---|---|---|
| **National twin** | Poora India, 0.25° (~25 km), daily | State, 3-din ML forecast, assimilation, skill — PS requirements |
| **City twin (pilot)** | Bengaluru, 30 m DEM | Flood map, ensemble risk, Decision Lab, actions — USP |
| **Regional smoke** | Punjab → Delhi, Uttarakhand | Parali + jungle aag ka dhuan |

**Bengaluru kyun:** Sept 2022 flood ka hindcast proof; rajakaluve encroachment = natural "naala patla" what-if; dense KSNDMC gauges.

### Diagram
```
                 ┌──────────────────────────────────────────────────┐
DATA             │ IMD grids · INSAT/MOSDAC · IMERG · ERA5 wind/BLH │
                 │ DEM · LULC · OSM (naale, jheel, assets)          │
                 │ FIRMS fire points · CPCB AQI                     │
                 └──────────────────────┬───────────────────────────┘
                                        │
STATE            ┌──────────────────────▼───────────────────────────┐
                 │ 1. Mausam state (national 0.25°, roz)            │
                 │ 2. Zameen layers (city 30 m): LULC, CN,          │
                 │    storage, naale, jheelein, jala hua area       │
                 └───────┬──────────────────────────┬───────────────┘
                         │                          │
FORECAST         ┌───────▼────────┐        ┌────────▼─────────┐
                 │ ML forecast    │◄──────►│ Assimilation     │
                 │ (3 din, 10     │  roz   │ (naya data aaya, │
                 │  members)      │ correct│  state sudhri)   │
                 └───────┬────────┘        └──────────────────┘
                         │
DECISION         ┌───────▼──────────────────────────────────────────┐
(what-if)        │ Scenario editor                                  │
                 │ - forcing edit: baarish ×, ghante, hawa          │
                 │ - land edit: naala patla, jheel hatao,           │
                 │   concrete badhao, parali/jungle jalao           │
                 └───────┬──────────────────────────────────────────┘
                         │
IMPACT           ┌───────▼──────┐ ┌──────────────┐ ┌─────────────┐ ┌──────────────┐
ENGINES          │ Flood        │ │ Smoke        │ │ Heat        │ │ Vegetation   │
                 │ CN + HAND    │ │ particles +  │ │ land use -> │ │ NDVI, crop   │
                 │              │ │ wind + BLH   │ │ LST change  │ │ stress, fuel │
                 └───────┬──────┘ └──────┬───────┘ └──────┬──────┘ └──────┬───────┘
                         └───────────────┴────────┬───────┴───────────────┘
                                          │
RISK             ┌────────────────────────▼─────────────────────────┐
                 │ Ensemble (30 runs) -> probability -> ranking     │
                 │ -> action list (kya pehle theek karna hai)       │
                 └────────────────────────┬─────────────────────────┘
                                          │
UI               ┌────────────────────────▼─────────────────────────┐
                 │ Streamlit dashboard (map + sliders + tables)     │
                 └──────────────────────────────────────────────────┘
```

### Modules

**1. National forecast**
- IMD 1990–2024 (baarish 0.25°, temperature 1° → 0.25°).
- UNet: 7 din in → 3 din out. 10 members (MC-dropout).
- Train 1990–2018, validate 2019–2020, test 2021–2024.
- Persistence + climatology se compare (MAE, skill %).
- Fallback: XGBoost.

**2. Assimilation**
- `sahi = model + K × (observation − model)` (Optimal Interpolation).
- Agla forecast sudhri value se. Demo: galti pehle vs baad.

**3. Zameen layers (decisions yahin lagte hain)** — Bengaluru 30 m:

| Layer | Kya batata hai |
|---|---|
| LULC | Concrete, ped, khet, paani |
| CN | Kitna paani behega |
| Storage | Jheel/talaab kitna rok sakta hai |
| Naale | Rasta + capacity |
| Burned | Jala hua area |

**4. Flood engine**
1. Runoff: `Q = (P − 0.2S)² / (P + 0.8S)`, `S = 25400/CN − 254`. CN: concrete 98, open 79, ped 70, paani 100. (P = 200, CN = 80 → ~140 mm.)
2. Naala capacity = chaudai × gehrai × speed; usse zyada = extra paani.
3. Extra paani pehle jheelein bharega, phir phailega.
4. HAND (Height Above Nearest Drainage): level h dhundho jahan Σ max(h − HAND, 0) × cell area = extra volume; depth = max(h − HAND, 0). `pysheds` mein `compute_hand`.
4b. **Routing (cascade):** ~1 km units upstream → downstream jude hain. Har unit: apna runoff + upar se aaya paani → jheel bharo → naale ki capacity tak aage bhejo → floodplain pe max 2 m tak rukta hai → baaki aage behta hai. (Bengaluru ki jheel-chain jaisa.) Real DEM pe: prepare ~20 s (cached), ek run ~0.3 s, 30-run ensemble ~10 s.
5. Depth > 0.3 m = **hotspot**.

**5. Smoke engine** — FIRMS points (ya user ki lagayi aag) → emission → particles hawa ke saath → ÷ (area × BLH) → PM2.5 → AQI. Check: CPCB + INSAT AOD.

**6. Heat engine** — har land type ka typical LST satellite se seekho; land use badla to LST fark map pe.

**6b. Vegetation engine**
- **Kya karta hai:** hariyali (NDVI), fasal ki paani ki kami (crop water stress), ped/park ka cooling asar, aur jungle kitna sookha hai (fire fuel).
- **Input:** baarish, temperature, soil moisture (SMAP), NDVI history (MODIS/VEDAS), land use.
- **Output:**
  - NDVI change map (ped lagaye → badha, jungle kata/jala → gira, phir dheere recovery).
  - Fasal stress + yield loss: `loss = Ky × (1 − ETa/ETm)` (soybean Ky ≈ 0.85 → ETa/ETm 0.6 pe ~34% loss).
  - Fuel dryness → fire danger index (smoke engine ko feed).
- **Doosre engines se link:** NDVI ↑ → heat engine (LST ↓) + flood (CN ↓, kam runoff) · burned → NDVI ↓ → CN ↑ · sookha jungle → fire risk ↑.
- **What-ifs:** "is polygon mein 10,000 ped/park", "jungle kaato", "monsoon 2 hafte late → fasal", "heatwave during grain-filling".

**6c. Built-up types (kya bana, aur kahan bana)**

Har construction ek jaisa nahi. **Type** aur **jagah** dono matter karte hain:

| Type | CN | Heat | Extra asar |
|---|---|---|---|
| Ghar/building (residential) | ~92–98 | LST ↑ | — |
| **Factory** | ~98 | LST ↑ + factory ki apni garmi (anthropogenic heat) | **Emission source** → smoke engine (PM2.5 per ghanta, user/category se) |
| Road / parking | ~98 | LST ↑ (dark surface) | — |
| Solar farm / open | CN thoda ↑ | — | — |

| Kahan bana | Extra asar |
|---|---|
| **Jheel/talaab ke upar** | Storage khatam (jaise 2 ha × 1.5 m = 30,000 m³), naalon ki chain toot, LST +10–15 °C patch pe |
| **Naale/nadi ke upar ya kinare** | Naala width ↓ → capacity ↓, upstream level ↑ |
| **Jungle/hariyali ke upar** | NDVI ↓, LST ↑, CN ↑ |
| **Khuli/oonchi zameen** | Sirf apna runoff + garmi — sabse kam nuksan |

System **khud detect karega** ki polygon kis cheez ke upar hai (layers se) aur sahi asar lagayega. Isse "factory jheel pe banao vs khuli zameen pe" jaisa comparison seedha mil jaata hai.

**7. Cascade** — ek edit ("jungle jala") saare engines mein: dhuan → AQI, ped gaye → garmi + NDVI ↓, CN badha → monsoon flood risk.

**8. Ensemble aur risk**
- Input perturb (baarish ±20%, timing ±, hawa direction ±), 30 runs → probability.
- Assets (OSM: underpass, hospital, substation, school, basti) × probability → ranking.
- **Action rules:** underpass → band · naala → safai/pump · substation → pehle band · hospital → rasta khula · basti → alert · AQI severe → school band, construction ban, burning strict.

### Scenario list

| Type | Scenario | Engine |
|---|---|---|
| Mausam | Baarish ×1.5, 48 ghante | Flood |
| Mausam | +2 °C | Heat |
| Mausam | Hawa ki direction badli | Smoke |
| Zameen | Naala 30% patla | Flood |
| Zameen | Jheel hatao, ghar banao | Flood + Heat |
| Zameen | 20% extra concrete | Flood + Heat |
| Zameen | Kabza hatao, naala wapas chauda | Flood (sudhaar) |
| Aag | Punjab mein X ha parali | Smoke |
| Aag | Parali 50% kam | Smoke (sudhaar) |
| Aag | Uttarakhand 5,000 ha jungle | Smoke + Heat + Flood (monsoon) |

Upar ki list sirf examples hai. What-if **open-ended** hai — neeche dekho.

### What-if: koi bhi condition (open-ended)

User fixed sliders tak limited nahi hai. **Koi bhi condition** 4 sawaalon mein tootti hai:

| Sawaal | Example |
|---|---|
| **Kya** (kaunsa variable/layer) | baarish, temperature, hawa, humidity, BLH, land use, NDVI, albedo, naala, jheel, aag |
| **Kahan** | poora India, state, district, city, ward, map pe banaya polygon, point, ek jheel/naala |
| **Kab** | aaj se 3 din, monsoon onset, specific dates, kitne ghante |
| **Kitna** (operation) | set (= 150 mm), add (+2 °C), multiply (×1.5), shift (monsoon 14 din late), remove/replace (jheel → concrete) |

Har condition ek **structured edit** ban jaati hai. Do target:
- **forcing** (mausam input): `rain, tmax, tmin, humidity, wind_speed, wind_dir, blh, monsoon_onset`
- **land** (zameen layers): `lulc, impervious_pct, ndvi, albedo, drain_width, lake_storage, burned, fire_emission`

```json
{
  "edits": [
    {"target": "forcing", "var": "rain", "op": "set", "value": 150, "unit": "mm/day",
     "where": {"type": "district", "name": "Bengaluru Urban"},
     "when": {"start": "D+0", "days": 3}},
    {"target": "land", "layer": "lulc", "op": "replace", "value": "built",
     "where": {"type": "lake", "name": "Bellandur"}}
  ]
}
```

**Input ke 3 tareeke:**
1. **Sliders** — common cheezon ke liye (neeche minimum list).
2. **Map pe draw** — polygon banao → "kya badalna hai" chuno (jheel hatao, concrete, aag, ped lagao).
3. **Text box (natural language)** — *"Bellandur jheel bhar do aur 3 din 150 mm baarish karo"* → LLM isko upar wale JSON mein badalta hai (schema se validate) → user ko parsed edits dikhte hain confirm ke liye → engines chalte hain. **LLM sirf translate karta hai, calculation nahi.**

**Coverage matrix — kaunsa edit kis engine ko chalata hai:**

| Edit | Flood | Smoke | Heat | Vegetation | Forecast |
|---|---|---|---|---|---|
| rain | ✅ | (washout) | (humidity) | ✅ | ✅ |
| tmax/tmin, humidity | | | ✅ | ✅ | ✅ |
| wind, blh | | ✅ | | | |
| monsoon_onset | ✅ | | ✅ | ✅ | ✅ |
| lulc, impervious_pct | ✅ | | ✅ | ✅ | |
| build (kind = residential/factory/road) | ✅ | ✅ (factory) | ✅ | ✅ | |
| ndvi, albedo, plant_trees | ✅ (CN) | | ✅ | ✅ | |
| drain_width, lake_storage | ✅ | | | | |
| burned, fire_emission | ✅ (CN) | ✅ | ✅ | ✅ | |

**Honest rules (physically galat jawab nahi dena):**
- **Scale rule:** chhota edit (ek jheel, ek building, ek naala) → forcing (baarish/temperature field) **nahi badlega**; sirf impact engines chalenge. Twin explain karega: *"Itne chhote badlaav ka baarish pe naapne layak asar nahi hota; asar flood/garmi pe hai."*
- **Unsupported:** jo variable koi engine model nahi karta (jaise earthquake, cloud seeding) → *"Ye twin ye model nahi karta"* — andaza nahi lagana.
- **Combine + compare:** kai edits ek saath; Scenario A vs B vs baseline side-by-side.

**Minimum sliders jo zaroor kaam karne chahiye** (VARUNA jaise existing solution ki parity + humare extra):

| Slider | Range (draft) | Impact |
|---|---|---|
| Δ Air temperature | −3 se +5 °C | Heat stress, heatwave days |
| Δ Rainfall | −50% se +200% | Flood, drought, crop stress |
| Urban greening (NDVI) | 0 se +0.6 | Cooling (LST ↓) |
| Cool-roof albedo | 0 se +0.6 | Cooling (LST ↓) |
| Added built-up | 0 se +50% | Runoff ↑, LST ↑ |
| Baarish duration | 1–72 ghante | Flood |
| Naala width cut | 0–80% | Flood |
| Jheel encroachment | on/off per jheel | Flood + Heat |
| Fire area / parali burning | 0–50,000 ha | Smoke/AQI |
| Wind direction / BLH | ±90°, 200–2000 m | Smoke/AQI |

Impact layers (output): **heat-stress index, AQI, cooling Δ °C, flood depth/probability, hotspots + actions.**

```python
# Scenario interface
scenario.parse(text) -> edits          # LLM -> JSON, schema-validated
scenario.validate(edits) -> (ok_edits, rejected_with_reason)
scenario.run(edits, base_state) -> {flood, smoke, heat, risk}
scenario.compare(run_a, run_b) -> diff maps + table
```

### Data sources

| Cheez | Source |
|---|---|
| Baarish/temperature history | IMD gridded (`imdlib`) |
| Satellite baarish | NASA IMERG (Earthdata login), INSAT-3DR (MOSDAC) |
| LST, AOD | INSAT-3D/3DR (MOSDAC), MODIS |
| Hawa, BLH | ERA5 / Open-Meteo |
| DEM | CartoDEM (Bhuvan) / SRTM 30 m |
| Land use | Bhuvan LULC / ESA WorldCover 10 m |
| Naale, jheelein, assets | OpenStreetMap, BBMP maps |
| Aag | NASA FIRMS, Bhuvan fire alerts |
| AQI | CPCB stations, OpenAQ |
| Flood ka sach | BBMP flood-prone list, news |
| Live gauges (stretch) | KSNDMC, IMD AWS, IMD Doppler radar |

### Interfaces (contract)

```python
# Mausam
national.load_state(date) -> Dataset[rain, tmax, tmin]          # 0.25°
national.forecast(state, days=3, members=10) -> Dataset
national.assimilate(xb, obs) -> Dataset

# Zameen + decisions
land.load(city="blr") -> Layers                                   # LULC, CN, storage, drains, burned
land.apply_edits(layers, edits) -> Layers
# edits = [{"type": "narrow_drain", "id": 12, "pct": 30},
#          {"type": "remove_lake", "id": 5, "replace_with": "built"},
#          {"type": "add_impervious", "pct": 20},
#          {"type": "burn", "geom": polygon},
#          {"type": "build", "kind": "factory", "geom": polygon, "emission_pm25_kg_h": 5},
#          {"type": "plant_trees", "geom": polygon, "ndvi_add": 0.3}]
# "build" ke liye system khud detect karega ki geom jheel/naala/jungle/khuli zameen pe hai

# Engines
flood.run(rain_series, layers) -> depth[H, W]
smoke.run(fires + factory_sources, wind, blh, hours=48) -> pm25[T, H, W]
heat.run(layers_before, layers_after) -> lst_delta[H, W]
vegetation.run(weather, layers) -> {ndvi_delta[H, W], crop_stress, yield_loss, fuel_dryness}

# Risk
risk.ensemble(engine, inputs, n=30) -> (prob[H, W], hotspots)
risk.actions(hotspots) -> table[name, type, prob, value, action]
```

Stack: Python, xarray, imdlib, torch, pysheds, rasterio, geopandas, osmnx, streamlit, pydeck. Alag backend nahi — Streamlit functions direct call karta hai.

### Dashboard tabs
1. **National Twin** — aaj ka mausam, 3-din forecast, accuracy, assimilation pehle/baad.
2. **City Flood Twin** — Bengaluru flood probability map.
3. **Decision Lab** — sliders + map pe draw + text box (koi bhi condition), parsed edits confirm, pehle/baad aur Scenario A vs B side-by-side.
4. **Smoke & Fire** — parali → Delhi, jungle aag → Uttarakhand, dhuan animation.
5. **Risk & Actions** — top 10 khatre + actions.
6. **Hindcasts** — teen asli events.

### Proof (real events)
| Event | Kya dikhana |
|---|---|
| Bengaluru Sept 2022 flood | Model hotspots vs sach mein doobi jagah |
| Delhi Nov 2024 smog | Fire points + hawa se AQI spike (CPCB compare) |
| Uttarakhand Apr–May 2024 aag | Dhuan ka rasta + NDVI/LST badlaav |

### Demo flow (3–4 min)
1. India forecast + accuracy + assimilation.
2. Alert: Bengaluru mein bhaari baarish.
3. Flood probability map → top 10 khatre + actions.
4. **Decision Lab:** jheel hatao → +10 ha flood, LST garam; naala wapas chauda → hotspots kam.
5. **Smoke:** Punjab parali → Delhi AQI, "sardi ki raat 3 guna nuksan".
6. **Cascade:** jungle aag → July mein flood risk.
7. Hindcast proof → limits → aage ka plan (radar, KSNDMC, aur sheher).

### Kya nahi banana
- WRF / WRF-Chem jaisa bada model.
- Live model retraining.
- Poora India 1 km pe.
- Alag React frontend/backend.
- Chhote decisions ka baarish pe asar (physically sahi nahi).

**Time bache to:** Bengaluru baarish 1 km downscale, KSNDMC gauge data, INSAT LST layer, fire danger index.

### Priority (team ne sab MVP mein rakha hai — ye order sirf tab jab kuch atke)
1. National forecast + assimilation (PS base).
2. Flood engine + Decision Lab + built-up types (main USP).
3. Heat + Vegetation engine (VARUNA parity sliders).
4. Smoke engine + cascade.
5. Text-box what-if (LLM) — sliders/map hamesha backup.

### Principles
- **Synthetic data kabhi nahi** — data na mile to ruko aur batao.
- Har formula ka chhota test (jaise P = 200, CN = 80 → ~140 mm).
- Saare engines **screening models** hain, poore hydraulic/chemistry simulation nahi — pitch mein yahi bolna.

### Risks
- Scope bada (3 engines) → priority follow karo.
- Downloads slow (Bhuvan, Earthdata, MOSDAC) → accounts + downloads sabse pehle.
- Live sensor API shayad nahi → replay mode safety net.
- Naalon ki chaudai / jheelon ki gehrai ka data mushkil → assumptions, saaf bolna.

---

## Appendix A — Earlier execution plan (team + timeline)

> Abhi architecture stage hai, task division baad mein. Ye reference ke liye rakha hai (45 ghante, 4 log, Claude Max).

**Roles (draft):**
- **P1 Data:** downloads (IMD, IMERG, DEM, LULC, OSM, BBMP list), baad mein live fetcher + smoke data (FIRMS, hawa, CPCB).
- **P2 ML:** baselines, UNet, ensemble, assimilation, metrics.
- **P3 City engine:** runoff, flood (HAND), ensemble, actions, tests.
- **P4 Product:** Streamlit skeleton (mock data), tabs, hindcast story, slides, video, deploy.

**Timeline (draft):**

| Ghanta | Milestone |
|---|---|
| 0–2 | Contract, repo, setup, downloads chalu, dashboard skeleton |
| 2–12 | Parallel build (stubs ke against) |
| **12** | **Checkpoint 1:** kachcha end-to-end (national map + Bengaluru flood map) |
| 12–24 | Asli model, ensemble, what-if, assimilation |
| **24** | **Checkpoint 2:** saare features asli data pe |
| 24–34 | Hindcast, accuracy, actions, polish |
| **34** | **Feature freeze** |
| 34–40 | Deploy, slides, video |
| 40–45 | Practice ×2, buffer |

Neend: 5 ghante each, pairs mein staggered; checkpoint pe koi na soye.

**Pehle se karna (rules allow karein to):** MOSDAC registration (approval mein din lag sakte hain), NASA Earthdata login, data pre-download, hackathon rules mein pre-written code / repo reuse check.

**Claude rules:** har session `CLAUDE.md` + `CONTRACT.md` padhe · apne folder mein kaam · synthetic data nahi · har formula ka test · har 2 ghante commit · contract chaaron ki agreement se hi badle.

---

## Appendix B — Unverified items / open questions

- Official PS5 PDF nahi mila — PS summary participant ki copy se hai.
- `imdlib` ka real-time data, BBMP flood-prone list, OSM pe Bengaluru naalon/jheelon ki coverage — check nahi kiya.
- KSNDMC / BBMP / IMD AWS ka live data kis form mein milta hai, API hai ya nahi — **sabse bada blocker**, pehle confirm karo.
- INSAT AOD ka MOSDAC format, IARI parali reports public hain ya nahi — check nahi kiya.
- Saare example numbers (afflux 15–18%, runoff 70 mm, naala speed 1.5 m/s, parali 6 t/ha, EF 10 g/kg, 5% Delhi tak, jheel 1.5 m storage, LST +10–15 °C) **samjhane ke liye rough** hain — asli values literature/data se lene honge.
- Existing repos run/audit nahi kiye; unke accuracy numbers unke apne claims hain.
- Approval times, training time, hindcast fit — estimates, test nahi kiye.
