# Data Sources & Accounts — India Climate Twin

> Har website, kya data milega, account chahiye ya nahi, aur exactly kya download karna hai.
> Links ke aage **(verify)** likha hai to us URL/product code ko ek baar khud confirm karo.

---

## 0. Aaj hi karo — accounts (approval time ke hisaab se order)

| # | Account | Link | Kyun | Approval |
|---|---|---|---|---|
| 1 | **MOSDAC (ISRO)** | https://www.mosdac.gov.in → Sign Up | INSAT-3D/3DR/3DS: rain, LST, AOD | **Din lag sakte hain — sabse pehle** |
| 2 | **Bhuvan (NRSC)** | https://bhuvan.nrsc.gov.in → Register | CartoDEM, LULC, fire alerts | Usually same day |
| 3 | **NASA Earthdata** | https://urs.earthdata.nasa.gov/users/new | IMERG, MODIS, SMAP, SRTM | Turant. Profile → "Applications → Authorized Apps" mein **NASA GESDISC DATA ARCHIVE** approve karo |
| 4 | **Copernicus CDS** | https://cds.climate.copernicus.eu | ERA5 (hawa, BLH, humidity) | Turant. ERA5 dataset page pe **licence accept** karo, API key `~/.cdsapirc` mein |
| 5 | **NASA FIRMS MAP_KEY** | https://firms.modaps.eosdis.nasa.gov/api/map_key/ | Fire points API | Email pe turant |
| 6 | **OpenAQ API key** | https://openaq.org → Register (verify) | CPCB AQI data API se | Turant |
| 7 | **Kaggle** | https://www.kaggle.com | Free GPU (phone verify karna padta hai GPU ke liye) | Turant |
| 8 | **GitHub** (team repo) | https://github.com | Code | Turant |
| 9 | **Hugging Face** | https://huggingface.co/join | Deploy (Spaces) | Turant |
| 10 | **Anthropic Console** | https://console.anthropic.com | Text-box what-if ke liye API key | Turant. **Note:** Claude Max subscription mein API credits nahi hote — alag billing |
| 11 | Copernicus Data Space (optional) | https://dataspace.copernicus.eu | Sentinel-2 (10 m NDVI) | Turant |
| 12 | IMD Data Supply Portal (optional) | https://dsp.imdpune.gov.in (verify) | Station/AWS data request | Request-based, slow, kuch paid |

**Security:** saari API keys `.env` file mein rakho, `.gitignore` mein daalo, kabhi commit mat karo. Team mein keys share karni ho to private channel use karo.

---

## 0a. Credentials — `.env` file (project root mein)

Exactly yahi naam use karo, taaki code bina badlaav ke keys padh sake. `.env` **commit nahi hogi** (`.gitignore` mein daalo); team ke liye `.env.example` (khaali values ke saath) commit karo.

```
# NASA Earthdata (IMERG, MODIS, SMAP, SRTM) — earthaccess library ye naam padhti hai
EARTHDATA_USERNAME=
EARTHDATA_PASSWORD=

# Copernicus CDS (ERA5) — cdsapi ye naam padhta hai (ya ~/.cdsapirc)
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

Saara data `data/` mein. `data/` bhi **commit nahi hoga** (bada hai) — `.gitignore` mein daalo.

```
data/
  raw/                      # jaisa download hua, waisa hi — haath se edit nahi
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
    dem/                    # Bengaluru: cartodem/ ya glo30/
    lulc/                   # Bengaluru: bhuvan/ ya worldcover/
    osm/                    # Bengaluru extract (.osm.pbf ya .gpkg)
    opencity/               # wards, storm_drains, lakes, flood_spots
    modis/
      lst/                  # MOD11A1, Bengaluru 2019–2024
      ndvi/                 # MOD13Q1, Bengaluru 2019–2024
    smap/                   # SPL3SMP_E soil moisture
    firms/                  # VIIRS fire points: 2024_oct_nov/, 2024_apr_may/
    aq/                     # CPCB/OpenAQ PM2.5: delhi/, dehradun/, haldwani/
    boundaries/             # official India, state, district
    worldpop/               # (optional) population 100 m
  processed/                # sirf code banayega — haath se kuch mat daalo
```

**File naming:** `<source>_<variable>_<region>_<start>_<end>.<ext>`
Example: `era5_blh_india_2015_2024.nc`, `firms_viirs_punjab_20241015_20241130.csv`, `dem_glo30_blr.tif`

**Har folder mein ek `SOURCE.txt`** likho: kahan se download kiya (URL), kis date ko, product code/version. Pitch aur README mein data provenance ke liye kaam aayega.

---

## 0c. Bina account ke — ye abhi download kar sakte ho

| Data | Kaise | Folder |
|---|---|---|
| IMD rain/tmax/tmin | `pip install imdlib` → `imdlib.get_data(...)` | `raw/imd/` |
| OpenStreetMap Bengaluru | Geofabrik southern-zone ya `osmnx` | `raw/osm/` |
| ESA WorldCover 10 m | https://esa-worldcover.org/en/data-access | `raw/lulc/worldcover/` |
| Copernicus DEM GLO-30 | https://registry.opendata.aws/copernicus-dem/ | `raw/dem/glo30/` |
| OpenCity BBMP data | https://data.opencity.in | `raw/opencity/` |
| Open-Meteo | API, koi download nahi — code se call | — |
| WorldPop (optional) | https://www.worldpop.org | `raw/worldpop/` |

Accounts approve hote hi baaki (IMERG, ERA5, MOSDAC, FIRMS, MODIS, OpenAQ) download karo.

---

## 1. Regions aur dates (download yahi karna hai)

| Region | Bounding box (lon, lat) | Kyun |
|---|---|---|
| **India (national)** | 66.5–100.0 °E, 6.5–38.5 °N | National twin |
| **Bengaluru (city pilot)** | 77.30–77.90 °E, 12.70–13.25 °N | Flood, heat, vegetation, Decision Lab |
| **Punjab–Haryana–Delhi** | 73.5–78.0 °E, 28.0–33.0 °N | Parali smoke |
| **Uttarakhand** | 77.5–81.1 °E, 28.7–31.5 °N | Forest fire |

| Hindcast event | Dates to download |
|---|---|
| Bengaluru flood | 2022-08-25 → 2022-09-10 |
| Delhi smog (parali) | 2024-10-15 → 2024-11-30 |
| Uttarakhand forest fire | 2024-04-01 → 2024-05-31 (+ monsoon 2024-06-15 → 2024-08-31 for cascade) |

---

## 2. National twin (mausam)

| Source | Kya milega | Account | Link | Exactly kya download | Format |
|---|---|---|---|---|---|
| **IMD gridded (via `imdlib`)** | Daily rain 0.25° (1901–), tmax/tmin 1° (1951–) | Nahi | https://www.imdpune.gov.in (Gridded Data) · `pip install imdlib` | Rain 0.25° **1990–2024**, tmax/tmin 1° **1990–2024**; real-time rain bhi try karo (`imdlib` real-time function — verify) | IMD binary `.grd` → NetCDF |
| **NASA IMERG** | Satellite rain 0.1°, half-hourly/daily | Earthdata | https://disc.gsfc.nasa.gov | Daily Final `GPM_3IMERGDF` (2000–2024, India bbox); Half-hourly Late `GPM_3IMERGHHL` for last 30 days + hindcast events | HDF5 / NetCDF |
| **MOSDAC INSAT-3D/3DR/3DS** | Rain (HEM / IMR), LST, AOD, SST | MOSDAC | https://www.mosdac.gov.in | Rain: `3RIMG_L2B_HEM` / `3RIMG_L2B_IMR`; LST: `3RIMG_L2B_LST`; AOD: `3RIMG_L2B_AOD` — hindcast dates + last 30 days **(product codes catalog pe verify karo)** | HDF5 |
| **ERA5 (Copernicus CDS)** | Hourly 10 m wind (u, v), BLH, 2 m temp, dewpoint, precip | CDS | https://cds.climate.copernicus.eu → `reanalysis-era5-single-levels` | Variables: `10m_u_component_of_wind`, `10m_v_component_of_wind`, `boundary_layer_height`, `2m_temperature`, `2m_dewpoint_temperature`; India bbox; **2015–2024** + hindcast dates | NetCDF / GRIB |
| ⚠️ **Date alignment (checked 2026-11-25)** | IMD rain ka din D = D ko 08:30 IST pe khatam 24 ghante. IMERG/ERA5 UTC din hain. **IMD[D] ≈ IMERG[D−1]** (2022: corr 0.97 shift ke saath vs 0.81 bina shift, central India; Bengaluru 0.87 vs 0.37). Assimilation/compare se pehle shift karo | | | | |
| **ERA5 — what we actually used (2026-11-25)** | CDS ab ek user ki sirf 1 queued request allow karta hai, aur queue 4+ ghante. Isliye events ka ERA5 **Open-Meteo archive (`models=era5`)** se liya: `scripts/download_openmeteo_era5.py` → `data/raw/era5/openmeteo_era5_*.nc`. CDS file se check kiya: BLH/t2m/d2m/u10/v10 corr ≥ 0.998 (same data) | Nahi | | | |
| **Open-Meteo** | Live forecast + global model (ECMWF/GFS) baseline + historical | Nahi | https://open-meteo.com | Live wind/BLH/temp fallback; "global baseline" comparison ke liye historical forecast API | JSON API |

---

## 3. City twin — Bengaluru (flood, heat, vegetation, built-up)

| Source | Kya milega | Account | Link | Kya download |
|---|---|---|---|---|
| **CartoDEM (Bhuvan)** | DEM ~30 m (India ka apna) | Bhuvan | https://bhuvan-app3.nrsc.gov.in/data/download/index.php (verify) | Bengaluru bbox tiles |
| Copernicus DEM GLO-30 (fallback) | DEM 30 m | Nahi | https://registry.opendata.aws/copernicus-dem/ | Bengaluru bbox |
| SRTM 30 m (fallback) | DEM 30 m | Earthdata / OpenTopography | https://opentopography.org | Bengaluru bbox |
| **Bhuvan LULC** | Land use (India ka) | Bhuvan | https://bhuvan.nrsc.gov.in (Thematic services) | **Checked 2026-11-25:** Open Data Archive pe LULC download sirf 30″ / 2′ / 5′ (~1 km+) — city 30 m ke liye bekaar, national ke liye theek. City ke liye WorldCover 10 m use karo |
| **ESA WorldCover 10 m** (fallback / extra detail) | Land cover 10 m (built, tree, grass, crop, water) | Nahi | https://esa-worldcover.org/en/data-access | 2021 tile covering Bengaluru |
| **OpenStreetMap** | Naale, jheelein, roads, buildings, underpass, hospital, school, substation, factories (`landuse=industrial`) | Nahi | https://download.geofabrik.de/asia/india.html (southern zone) · ya `osmnx` | Bengaluru bbox: `waterway=*`, `natural=water`, `highway=*`, `building=*`, `tunnel=yes`, `amenity=hospital/school`, `power=substation`, `landuse=industrial` |
| **OpenCity (BBMP data)** | Ward boundaries, storm-water drains, lakes, flood-vulnerable locations | Nahi | https://data.opencity.in | BBMP wards, SWD network, lakes, flood-prone spots **(dataset names verify)** |
| **KSNDMC** | Telemetric rain gauges (dense) | Request | https://www.ksndmc.org | Sept 2022 Bengaluru gauge rain — public download nahi mila to email request **(stretch)** |
| **MODIS LST + NDVI (AppEEARS)** | LST 1 km (MOD11A1), NDVI 250 m (MOD13Q1) | Earthdata | https://appeears.earthdatacloud.nasa.gov | Bengaluru bbox, 2019–2024 — heat engine aur vegetation engine training ke liye |
| **Sentinel-2** (optional) | 10 m NDVI (trees, parks) | Copernicus Data Space | https://dataspace.copernicus.eu | Bengaluru, 2–3 clear dates |
| **WorldPop** (optional) | Population 100 m — "kitne log affected" | Nahi | https://www.worldpop.org | India 2020 100 m, Bengaluru clip |

---

## 4. Smoke engine (parali + forest fire)

| Source | Kya milega | Account | Link | Kya download |
|---|---|---|---|---|
| **NASA FIRMS** | Fire points (VIIRS 375 m, MODIS 1 km), daily | MAP_KEY / Earthdata | https://firms.modaps.eosdis.nasa.gov/download/ | VIIRS SNPP + NOAA-20, India, **Oct–Nov 2024** + **Apr–May 2024**; live via API |
| **Bhuvan fire alerts** | ISRO forest fire points | Bhuvan | https://bhuvan.nrsc.gov.in (verify section) | Uttarakhand 2024 |
| FSI forest fire alerts | Forest Survey of India alerts | Nahi | https://fsiforestfire.gov.in (verify) | Uttarakhand 2024 |
| IARI CREAMS parali reports | Punjab/Haryana daily burning counts | Nahi | https://creams.iari.res.in (verify) | Oct–Nov 2024 bulletins |
| **CPCB CAAQMS** | Station PM2.5, AQI (hourly) | Nahi (website, CAPTCHA) | https://airquality.cpcb.gov.in/ccr/repository/data | **Done 2026-11-25:** 2024 hourly files, 8 Delhi + Dehradun/Rishikesh/Kashipur (Haldwani mein station nahi) → `data/raw/aq/` |
| **OpenAQ** | Same CPCB data, API se | API key | https://openaq.org | **Checked 2026-11-25: CPCB data 2024 mein nahi hai** (sensors 2018 tak, phir Feb 2025 se). 2024 events ke liye CPCB CCR use karo; OpenAQ sirf 2025+ / live ke liye |
| **INSAT AOD (MOSDAC)** | Satellite dhuan (aerosol) | MOSDAC | https://www.mosdac.gov.in | Event dates |
| **ERA5** | Wind + BLH | CDS | (upar) | Event dates, hourly |

---

## 5. Vegetation engine

| Source | Kya milega | Account | Link |
|---|---|---|---|
| **VEDAS (SAC/ISRO)** | NDVI, crop/drought products | Nahi / register (verify) | https://vedas.sac.gov.in |
| **MODIS NDVI (MOD13Q1)** | 250 m, 16-din NDVI 2000– | Earthdata | https://appeears.earthdatacloud.nasa.gov |
| **SMAP soil moisture** | 9 km soil moisture (`SPL3SMP_E`) | Earthdata | https://nsidc.org/data/smap (verify) |
| **Bhuvan LULC / crop maps** | Crop land mask | Bhuvan | https://bhuvan.nrsc.gov.in |
| FAO crop coefficients (Ky, Kc) | Yield response numbers | Nahi | FAO Irrigation & Drainage Paper 33 / 56 (literature) |

---

## 6. Optional / stretch

| Source | Kya | Link |
|---|---|---|
| India-WRIS | River, reservoir data | https://indiawris.gov.in |
| CWC Flood Forecasting | River levels, flood forecasts | https://ffs.india-water.gov.in |
| IMD Doppler radar | ~1 km rain (Bengaluru radar) | MOSDAC / IMD (verify) |
| IMD AWS / ARG | Station data | IMD Data Supply Portal (verify) |

---

## 7. Maps aur boundaries — important

- ISRO judges ke saamne **India ka map official boundary ke saath** dikhna chahiye (J&K, Ladakh sahi). Boundaries **Bhuvan / Survey of India** ki official files se lo — random GeoJSON se nahi.
- District/state boundaries: Bhuvan ya Survey of India (https://onlinemaps.surveyofindia.gov.in — verify).

---

## 8. Compute aur deploy

| Cheez | Link | Note |
|---|---|---|
| Kaggle GPU | https://www.kaggle.com | ~30 h/week free GPU, phone verify |
| Google Colab | https://colab.research.google.com | Free T4 (limited) |
| Hugging Face Spaces | https://huggingface.co/spaces | Streamlit app deploy |
| Streamlit Community Cloud | https://share.streamlit.io | GitHub login se deploy |

---

## 9. Download checklist (tick karte jao)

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
