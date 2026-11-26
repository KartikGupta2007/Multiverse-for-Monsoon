# Pitch & demo script — India Climate Twin (BAH 2026, PS-5)

Every number below is in `VALIDATION.md` with how it was produced. Say only these numbers.

## One line
A digital twin of India's weather that runs on India's own data (IMD, ISRO/NRSC-era layers, BBMP), forecasts the next
three days, corrects itself with NASA satellite rain, and turns weather into consequences — which streets flood,
how many buildings, where smoke goes — so a decision can be tested before anyone builds, burns or drains.

## Demo flow (≈ 4 min)

1. **Live India (30 s)** — National Twin opens on today's IMD data (real-time release, provisional).
   "This is India yesterday from IMD; here is the AI forecast for the next three days, with its uncertainty."
   - Proof (2021–2024, never seen in training): temperatures 6–21 % better than "same as today" and 19–53 % better
     than the seasonal average for all 3 days; next-day rain 25 % better than "same as today" and 9 % better than
     the seasonal median (the fair rain baseline). Heavy-rain alarms (IMD ≥ 64.5 mm) beat persistence: CSI 0.17 vs 0.13.
2. **Satellite correction (30 s)** — the forecast is blended with NASA IMERG satellite rain.
   - Proof: tuned on 2023, then tested on the last 28 days of 2026: error down 14 %, better on 75 % of days.
3. **Replay the 5 Sept 2022 Bengaluru flood (60 s)** — City Flood Twin, real IMD rain for that night.
   - Lakes were already full (BBMP: 162 lakes full after five times normal rain, 30 Aug – 4 Sept).
   - Proof against 36 places the news reported flooded (independent of any tuning): **12 of 20 named spots caught,
     60 % vs 39 % by chance**. Satellite rain alone: 8 of 20, **1.9× chance**.
   - ~742,000 residents (WorldPop) and ~33,000 buildings in the cells it floods across the study area.
   - Honest caveat: 20 spots, several clustered near Bellandur — indicative, not proof.
   - Insight: with empty lakes the same storm floods almost none of those spots (1 of 20). Lake levels are the switch.
4. **Decision Lab (60 s)** — type or click:
   - "Build a factory on Bellandur lake" → lake storage lost, drains narrowed,
     more flooding, more heat, smoke source.
   - "Narrow all drains by 30%" → the encroachment question, answered in numbers
     before a permit is signed.
   - Works offline: text understood by built-in rules when no API is reachable.
5. **Smoke (30 s)** — Punjab crop fires (NASA FIRMS) → plume with ERA5 winds → PM2.5 at CPCB stations.
   - Proof: Rishikesh forest-fire smoke daily correlation 0.75. Delhi only 0.23 — said openly: Delhi's winter smog is
     mostly local emissions trapped by a shallow boundary layer, which the fire model does not include.
6. **Close (20 s)** — "Forecast → satellite correction → consequences → decision. Validated on events, honest about
   limits, built to run from the latest IMD and ISRO data every day."

## Hard questions — straight answers

- **Is the rain forecast really good?** Next-day rain: yes, 9 % better than the seasonal median and 25 % better than
  persistence on unseen years. By day 3 it is no better than the seasonal median — temperature stays skilful to day 3.
  Heatwave alarms do not beat persistence on the test years; we say so in VALIDATION.md.

- **Why did the forecast miss the 5 Sept storm?** Daily-grid models smooth sudden convective bursts; the day-before
  forecast was ~3 mm. That is why the twin also runs a satellite nowcast: observed rain → flood map within hours.
- **Isn't 60 % low?** Random placement with the same flooded area scores 39 %; the model's spots are where the news
  says water was. It is a screening model on a public DEM and default drain sizes; BBMP drain widths and levels would
  raise it.
- **Did you tune on the test?** No. Flood parameters were chosen on the BBMP flood-prone list with a fixed rule
  (maximum lift); the news-sourced list was scored once afterwards. Lake state came from published reports.
  The forecast's test years (2021–2024) were never used for training or model choice. Smoke background comes from
  the 30 days before each event.
- **Why does concrete not heat the city in your model?** NASA MODIS daytime land-surface temperature over Bengaluru
  shows no extra warming from imperviousness once vegetation is accounted for (every fit ≤ 0); concrete heats through
  the trees it replaces (−9.3 °C per unit NDVI). Night-time heat is the next data layer.
- **ISRO data?** IMD gridded and real-time data, BBMP/KSRSAC drain and lake maps, OpenCity, NASA IMERG/MODIS/FIRMS,
  ERA5, CPCB. INSAT products from MOSDAC plug into the same loaders once the account is approved.
- **What is real-time here?** IMD real-time grids (1-day lag) and IMERG Late (~14 h). `scripts/download_recent.py`
  refreshes both before the demo.

## Before the demo
1. `.venv/bin/python -u scripts/prepare_demo.py` (refresh IMD real-time + IMERG Late, precompute the live 3-day
   flood outlook and satellite nowcast into `outputs/live_*`).
2. `.venv/bin/streamlit run app/app.py`, open each tab once (warms the caches).
3. Have `VALIDATION.md` open in a second window for questions.
