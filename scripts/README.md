# Data download scripts

Run from the project root with `.venv/bin/python scripts/<script>.py`. Every script skips files that
already exist, so a rerun resumes after a failure. Each target folder gets a `SOURCE.txt` (URL,
product, download date). Regions, dates and `.env` key names come from `twin/config.py` and
`DATA_SOURCES.md`.

| Script | `.env` keys | Output | Approx size / time |
|---|---|---|---|
| `download_all_noauth.py` | none | runs dem, worldcover, osm, imd (below) | ~1 GB / 30–90 min (IMD is the slow one) |
| `download_imd.py` | none | `data/raw/imd/rain/<year>.grd`, `tmax/<year>.GRD`, `tmin/<year>.GRD` (1990–2024) | ~1 GB / 30–90 min (IMD server is slow) |
| `download_dem.py` | none | `data/raw/dem/glo30/dem_glo30_blr.tif` | ~10 MB / 1 min |
| `download_worldcover.py` | none | `data/raw/lulc/worldcover/lulc_worldcover_blr_2021.tif` | ~10 MB / 1–3 min |
| `download_osm.py` | none | `data/raw/osm/osm_blr.gpkg` (layers `waterways`, `lakes`, `assets`, `roads`, `industrial`) | ~10–50 MB / 5–30 min (Overpass speed varies) |
| `download_imerg.py` | `EARTHDATA_USERNAME`, `EARTHDATA_PASSWORD` | `data/raw/imerg/daily/*.india.nc`, `data/raw/imerg/halfhourly/<event>/*.<region>.nc` | daily 2000–2024: ~250 GB transferred, ~3–5 GB kept, many hours; events: ~45 GB transferred, <1 GB kept |
| `download_era5.py` | `CDSAPI_URL`, `CDSAPI_KEY` | `data/raw/era5/era5_met_india_YYYYMM.nc`, `data/raw/era5/events/<event>/*.nc` | hourly 2015–2024: ~15–30 GB, CDS queue minutes–hours per month; `--step 6` is ~6x smaller |
| `download_firms.py` | `FIRMS_MAP_KEY` | `data/raw/firms/<event>/firms_viirs_<region>_<start>_<end>.csv` (+ `chunks/`) | <20 MB / ~2 min (52 requests) |
| `download_openaq.py` | `OPENAQ_API_KEY` | `data/raw/aq/<city>/pm25_<city>_<start>_<end>.csv` (delhi, dehradun, haldwani) | <10 MB / 5–10 min (60 req/min limit) |

## Notes

- **IMERG**: needs the "NASA GESDISC DATA ARCHIVE" app approved in your Earthdata profile. Each
  global granule is subset to the bbox and the global file deleted; if subsetting fails the
  original is kept. Use `--start/--end` (YYYY-MM-DD) to download a shorter period first,
  `--skip-daily` / `--skip-events` to run one part.
- **ERA5**: accept the licence on the `reanalysis-era5-single-levels` dataset page first.
  Args: `--start/--end` (YYYY-MM), `--step` (hours), `--skip-national`, `--skip-events`.
  One CDS request per month; event windows are hourly.
- **FIRMS**: the area API allows at most 5 days per request, so windows are fetched in 5-day
  chunks. Windows: `delhi_smog_2024` = punjab_delhi 2024-10-01..11-30, `uk_fire_2024` =
  uttarakhand 2024-04-01..05-31.
- **OpenAQ**: city bboxes and windows are at the top of `download_openaq.py`. Delhi uses the
  smog window (2024-10-15..11-30), Dehradun/Haldwani the fire window (2024-04-01..05-31).
- **IMD tmax/tmin** files are `.GRD` (upper case), rain is `.grd`; that is imdlib's own naming.
