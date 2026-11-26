# Data Sources & Accounts — India Climate Twin

> Every website, what data it gives, whether an account is needed, and exactly what to download.
> Where a link is followed by **(verify)**, confirm that URL/product code once yourself.

---

## 0. Do today — accounts (ordered by approval time)

| # | Account | Link | Why | Approval |
|---|---|---|---|---|
| 1 | **MOSDAC (ISRO)** | https://www.mosdac.gov.in → Sign Up | INSAT-3D/3DR/3DS: rain, LST, AOD | **Can take days — do it first** |
| 2 | **Bhuvan (NRSC)** | https://bhuvan.nrsc.gov.in → Register | CartoDEM, LULC, fire alerts | Usually same day |
| 3 | **NASA Earthdata** | https://urs.earthdata.nasa.gov/users/new | IMERG, MODIS, SMAP, SRTM | Immediate. In Profile → "Applications → Authorized Apps", approve **NASA GESDISC DATA ARCHIVE** |
| 4 | **Copernicus CDS** | https://cds.climate.copernicus.eu | ERA5 (wind, BLH, humidity) | Immediate. **Accept the licence** on the ERA5 dataset page; API key in `~/.cdsapirc` |
| 5 | **NASA FIRMS MAP_KEY** | https://firms.modaps.eosdis.nasa.gov/api/map_key/ | Fire points API | Immediate, by email |
| 6 | **OpenAQ API key** | https://openaq.org → Register (verify) | CPCB AQI data via API | Immediate |
| 7 | **Kaggle** | https://www.kaggle.com | Free GPU (GPU needs phone verification) | Immediate |
| 8 | **GitHub** (team repo) | https://github.com | Code | Immediate |
| 9 | **Hugging Face** | https://huggingface.co/join | Deploy (Spaces) | Immediate |
| 10 | **Anthropic Console** | https://console.anthropic.com | API key for the text-box what-if | Immediate. **Note:** a Claude Max subscription has no API credits — separate billing |
| 11 | Copernicus Data Space (optional) | https://dataspace.copernicus.eu | Sentinel-2 (10 m NDVI) | Immediate |
| 12 | IMD Data Supply Portal (optional) | https://dsp.imdpune.gov.in (verify) | Station/AWS data request | Request-based, slow, some paid |

**Security:** keep all API keys in the `.env` file, add it to `.gitignore`, never commit it. To share keys in the team, use a private channel.

---

## 0a. Credentials — `.env` file (in the project root)

Use exactly these names, so the code can read the keys without changes. `.env` **will not be committed** (add it to `.gitignore`); commit `.env.example` (with empty values) for the team.

```
# NASA Earthdata (IMERG, MODIS, SMAP, SRTM) — the earthaccess library reads these names
EARTHDATA_USERNAME=
EARTHDATA_PASSWORD=

# Copernicus CDS (ERA5) — cdsapi reads these names (or ~/.cdsapirc)
CDSAPI_URL=https://cds.climate.copernicus.eu/api
CDSAPI_KEY=

# NASA FIRMS (fire points API)
FIRMS_MAP_KEY=

# OpenAQ (CPCB AQI via API)
OPENAQ_API_KEY=

# MOSDAC (ISRO INSAT data)
MOSDAC_USERNAME=
MOSDAC_PASSWORD=

# Bhuvan (NRSC)
BHUVAN_USERNAME=
BHUVAN_PASSWORD=

# Anthropic (text-box what-if)
ANTHROPIC_API_KEY=

# Hugging Face (deploy)
HF_TOKEN=
```

---

## 0b. Data folder layout

All data goes in `data/`. `data/` will also **not be committed** (it is large) — add it to `.gitignore`.

```
data/
  raw/                      # exactly as downloaded — no hand edits
    imd/                    # imdlib "yearwise" layout: imdlib.open_data(var, y1, y2, 'yearwise', 'data/raw/imd')
      rain/                 # IMD daily rain 0.25°, 1990–2024 (<year>.grd)
      tmax/                 # IMD daily tmax 1°, 1990–2024 (<year>.GRD)
      tmin/                 # IMD daily tmin 1°, 1990–2024 (<year>.GRD)
    imerg/
      daily/                # GPM_3IMERGDF, India, 2000–2024
      halfhourly/           # GPM_3IMERGHHL, event dates + last 30 days
    era5/                   # u10, v10, blh, t2m, d2m — India 2015–2024 + events
    mosdac/
      rain/                 # 3RIMG_L2B_HEM / IMR
      lst/                  # 3RIMG_L2B_LST
      aod/                  # 3RIMG_L2B_AOD
    dem/                    # Bengaluru: cartodem/ or glo30/
    lulc/                   # Bengaluru: bhuvan/ or worldcover/
    osm/                    # Bengaluru extract (.osm.pbf or .gpkg)
    opencity/               # wards, storm_drains, lakes, flood_spots
    modis/
      lst/                  # MOD11A1, Bengaluru 2019–2024
      ndvi/                 # MOD13Q1, Bengaluru 2019–2024
    smap/                   # SPL3SMP_E soil moisture
    firms/                  # VIIRS fire points: 2024_oct_nov/, 2024_apr_may/
    aq/                     # CPCB/OpenAQ PM2.5: delhi/, dehradun/, haldwani/
    boundaries/             # official India, state, district
    worldpop/               # (optional) population 100 m
  processed/                # written only by code — do not put anything here by hand
```

**File naming:** `<source>_<variable>_<region>_<start>_<end>.<ext>`
Example: `era5_blh_india_2015_2024.nc`, `firms_viirs_punjab_20241015_20241130.csv`, `dem_glo30_blr.tif`

**Write a `SOURCE.txt` in every folder**: where it was downloaded from (URL), on which date, product code/version. It is needed for data provenance in the pitch and README.

---

## 0c. No account needed — you can download these now

| Data | How | Folder |
|---|---|---|
| IMD rain/tmax/tmin | `pip install imdlib` → `imdlib.get_data(...)` | `raw/imd/` |
| OpenStreetMap Bengaluru | Geofabrik southern-zone or `osmnx` | `raw/osm/` |
| ESA WorldCover 10 m | https://esa-worldcover.org/en/data-access | `raw/lulc/worldcover/` |
| Copernicus DEM GLO-30 | https://registry.opendata.aws/copernicus-dem/ | `raw/dem/glo30/` |
| OpenCity BBMP data | https://data.opencity.in | `raw/opencity/` |
| Open-Meteo | API, no download — call it from code | — |
| WorldPop (optional) | https://www.worldpop.org | `raw/worldpop/` |

As soon as the accounts are approved, download the rest (IMERG, ERA5, MOSDAC, FIRMS, MODIS, OpenAQ).

---

## 1. Regions and dates (download exactly these)

| Region | Bounding box (lon, lat) | Why |
|---|---|---|
| **India (national)** | 66.5–100.0 °E, 6.5–38.5 °N | National twin |
| **Bengaluru (city pilot)** | 77.30–77.90 °E, 12.70–13.25 °N | Flood, heat, vegetation, Decision Lab |
| **Punjab–Haryana–Delhi** | 73.5–78.0 °E, 28.0–33.0 °N | Crop-residue burning smoke |
| **Uttarakhand** | 77.5–81.1 °E, 28.7–31.5 °N | Forest fire |

| Hindcast event | Dates to download |
|---|---|
| Bengaluru flood | 2022-08-25 → 2022-09-10 |
| Delhi smog (crop-residue burning) | 2024-10-15 → 2024-11-30 |
| Uttarakhand forest fire | 2024-04-01 → 2024-05-31 (+ monsoon 2024-06-15 → 2024-08-31 for cascade) |

---

## 2. National twin (weather)

| Source | What you get | Account | Link | Exactly what to download | Format |
|---|---|---|---|---|---|
| **IMD gridded (via `imdlib`)** | Daily rain 0.25° (1901–), tmax/tmin 1° (1951–) | No | https://www.imdpune.gov.in (Gridded Data) · `pip install imdlib` | Rain 0.25° **1990–2024**, tmax/tmin 1° **1990–2024**; also try real-time rain (`imdlib` real-time function — verify) | IMD binary `.grd` → NetCDF |
| **NASA IMERG** | Satellite rain 0.1°, half-hourly/daily | Earthdata | https://disc.gsfc.nasa.gov | Daily Final `GPM_3IMERGDF` (2000–2024, India bbox); Half-hourly Late `GPM_3IMERGHHL` for last 30 days + hindcast events | HDF5 / NetCDF |
| **MOSDAC INSAT-3D/3DR/3DS** | Rain (HEM / IMR), LST, AOD, SST | MOSDAC | https://www.mosdac.gov.in | Rain: `3RIMG_L2B_HEM` / `3RIMG_L2B_IMR`; LST: `3RIMG_L2B_LST`; AOD: `3RIMG_L2B_AOD` — hindcast dates + last 30 days **(verify product codes in the catalog)** | HDF5 |
| **ERA5 (Copernicus CDS)** | Hourly 10 m wind (u, v), BLH, 2 m temp, dewpoint, precip | CDS | https://cds.climate.copernicus.eu → `reanalysis-era5-single-levels` | Variables: `10m_u_component_of_wind`, `10m_v_component_of_wind`, `boundary_layer_height`, `2m_temperature`, `2m_dewpoint_temperature`; India bbox; **2015–2024** + hindcast dates | NetCDF / GRIB |
| ⚠️ **Date alignment (checked 2026-11-25)** | IMD rain for day D = the 24 hours ending at 08:30 IST on D. IMERG/ERA5 use UTC days. **IMD[D] ≈ IMERG[D−1]** (2022: corr 0.97 with the shift vs 0.81 without, central India; Bengaluru 0.87 vs 0.37). Shift before assimilation/comparison | | | | |
| **ERA5 — what we actually used (2026-11-25)** | CDS now allows only 1 queued request per user, and the queue is 4+ hours. So event ERA5 came from the **Open-Meteo archive (`models=era5`)**: `scripts/download_openmeteo_era5.py` → `data/raw/era5/openmeteo_era5_*.nc`. Checked against a CDS file: BLH/t2m/d2m/u10/v10 corr ≥ 0.998 (same data) | No | | | |
| **Open-Meteo** | Live forecast + global model (ECMWF/GFS) baseline + historical | No | https://open-meteo.com | Live wind/BLH/temp fallback; historical forecast API for the "global baseline" comparison | JSON API |

---

## 3. City twin — Bengaluru (flood, heat, vegetation, built-up)

| Source | What you get | Account | Link | What to download |
|---|---|---|---|---|
| **CartoDEM (Bhuvan)** | DEM ~30 m (India's own) | Bhuvan | https://bhuvan-app3.nrsc.gov.in/data/download/index.php (verify) | Bengaluru bbox tiles |
| Copernicus DEM GLO-30 (fallback) | DEM 30 m | No | https://registry.opendata.aws/copernicus-dem/ | Bengaluru bbox |
| SRTM 30 m (fallback) | DEM 30 m | Earthdata / OpenTopography | https://opentopography.org | Bengaluru bbox |
| **Bhuvan LULC** | Land use (India's own) | Bhuvan | https://bhuvan.nrsc.gov.in (Thematic services) | **Checked 2026-11-25:** the Open Data Archive offers LULC downloads only at 30″ / 2′ / 5′ (~1 km+) — useless for the city at 30 m, fine for national. Use WorldCover 10 m for the city |
| **ESA WorldCover 10 m** (fallback / extra detail) | Land cover 10 m (built, tree, grass, crop, water) | No | https://esa-worldcover.org/en/data-access | 2021 tile covering Bengaluru |
| **OpenStreetMap** | Drains, lakes, roads, buildings, underpasses, hospitals, schools, substations, factories (`landuse=industrial`) | No | https://download.geofabrik.de/asia/india.html (southern zone) · or `osmnx` | Bengaluru bbox: `waterway=*`, `natural=water`, `highway=*`, `building=*`, `tunnel=yes`, `amenity=hospital/school`, `power=substation`, `landuse=industrial` |
| **OpenCity (BBMP data)** | Ward boundaries, storm-water drains, lakes, flood-vulnerable locations | No | https://data.opencity.in | BBMP wards, SWD network, lakes, flood-prone spots **(verify dataset names)** |
| **KSNDMC** | Telemetric rain gauges (dense) | Request | https://www.ksndmc.org | Sept 2022 Bengaluru gauge rain — if there is no public download, request it by email **(stretch)** |
| **MODIS LST + NDVI (AppEEARS)** | LST 1 km (MOD11A1), NDVI 250 m (MOD13Q1) | Earthdata | https://appeears.earthdatacloud.nasa.gov | Bengaluru bbox, 2019–2024 — for training the heat engine and the vegetation engine |
| **Sentinel-2** (optional) | 10 m NDVI (trees, parks) | Copernicus Data Space | https://dataspace.copernicus.eu | Bengaluru, 2–3 clear dates |
| **WorldPop** (optional) | Population 100 m — "how many people affected" | No | https://www.worldpop.org | India 2020 100 m, Bengaluru clip |

---

## 4. Smoke engine (crop-residue burning + forest fire)

| Source | What you get | Account | Link | What to download |
|---|---|---|---|---|
| **NASA FIRMS** | Fire points (VIIRS 375 m, MODIS 1 km), daily | MAP_KEY / Earthdata | https://firms.modaps.eosdis.nasa.gov/download/ | VIIRS SNPP + NOAA-20, India, **Oct–Nov 2024** + **Apr–May 2024**; live via API |
| **Bhuvan fire alerts** | ISRO forest fire points | Bhuvan | https://bhuvan.nrsc.gov.in (verify section) | Uttarakhand 2024 |
| FSI forest fire alerts | Forest Survey of India alerts | No | https://fsiforestfire.gov.in (verify) | Uttarakhand 2024 |
| IARI CREAMS crop-residue burning reports | Punjab/Haryana daily burning counts | No | https://creams.iari.res.in (verify) | Oct–Nov 2024 bulletins |
| **CPCB CAAQMS** | Station PM2.5, AQI (hourly) | No (website, CAPTCHA) | https://airquality.cpcb.gov.in/ccr/repository/data | **Done 2026-11-25:** 2024 hourly files, 8 Delhi + Dehradun/Rishikesh/Kashipur (no station in Haldwani) → `data/raw/aq/` |
| **OpenAQ** | Same CPCB data, via API | API key | https://openaq.org | **Checked 2026-11-25: no CPCB data for 2024** (sensors until 2018, then from Feb 2025). Use CPCB CCR for the 2024 events; OpenAQ only for 2025+ / live |
| **INSAT AOD (MOSDAC)** | Satellite smoke (aerosol) | MOSDAC | https://www.mosdac.gov.in | Event dates |
| **ERA5** | Wind + BLH | CDS | (above) | Event dates, hourly |

---

## 5. Vegetation engine

| Source | What you get | Account | Link |
|---|---|---|---|
| **VEDAS (SAC/ISRO)** | NDVI, crop/drought products | No / register (verify) | https://vedas.sac.gov.in |
| **MODIS NDVI (MOD13Q1)** | 250 m, 16-day NDVI 2000– | Earthdata | https://appeears.earthdatacloud.nasa.gov |
| **SMAP soil moisture** | 9 km soil moisture (`SPL3SMP_E`) | Earthdata | https://nsidc.org/data/smap (verify) |
| **Bhuvan LULC / crop maps** | Crop land mask | Bhuvan | https://bhuvan.nrsc.gov.in |
| FAO crop coefficients (Ky, Kc) | Yield response numbers | No | FAO Irrigation & Drainage Paper 33 / 56 (literature) |

---

## 6. Optional / stretch

| Source | What | Link |
|---|---|---|
| India-WRIS | River, reservoir data | https://indiawris.gov.in |
| CWC Flood Forecasting | River levels, flood forecasts | https://ffs.india-water.gov.in |
| IMD Doppler radar | ~1 km rain (Bengaluru radar) | MOSDAC / IMD (verify) |
| IMD AWS / ARG | Station data | IMD Data Supply Portal (verify) |

---

## 7. Maps and boundaries — important

- In front of ISRO judges, **the India map must show the official boundary** (J&K, Ladakh correct). Take boundaries from the official **Bhuvan / Survey of India** files — not from a random GeoJSON.
- District/state boundaries: Bhuvan or Survey of India (https://onlinemaps.surveyofindia.gov.in — verify).

---

## 8. Compute and deploy

| Item | Link | Note |
|---|---|---|
| Kaggle GPU | https://www.kaggle.com | ~30 h/week free GPU, phone verification |
| Google Colab | https://colab.research.google.com | Free T4 (limited) |
| Hugging Face Spaces | https://huggingface.co/spaces | Streamlit app deploy |
| Streamlit Community Cloud | https://share.streamlit.io | Deploy with GitHub login |

---

## 9. Download checklist (tick as you go)

- [ ] MOSDAC account approved
- [ ] Bhuvan account
- [ ] Earthdata login + GES DISC authorized
- [ ] CDS account + ERA5 licence + `~/.cdsapirc`
- [ ] FIRMS MAP_KEY
- [ ] OpenAQ key
- [ ] Kaggle phone verified
- [ ] IMD rain 0.25° 1990–2024
- [ ] IMD tmax/tmin 1° 1990–2024
- [ ] IMERG daily 2000–2024 (India) + half-hourly event dates
- [ ] ERA5 wind/BLH/temp/dewpoint 2015–2024 (India) + event dates
- [ ] INSAT rain/LST/AOD event dates
- [ ] Bengaluru DEM (CartoDEM / GLO-30)
- [ ] Bengaluru LULC (Bhuvan / WorldCover)
- [ ] Bengaluru OSM extract
- [ ] OpenCity: wards, drains, lakes, flood spots
- [ ] MODIS LST + NDVI Bengaluru 2019–2024
- [ ] FIRMS fire points (Oct–Nov 2024, Apr–May 2024)
- [ ] CPCB/OpenAQ PM2.5 (Delhi, Dehradun, Haldwani)
- [ ] Official India + district boundaries
