# Data report (Data Claude)

All numbers come from `data/india_climate_train.nc` and `data/stats.json` of kit v1.0.0. "Train" means the years
2005–2017.

## 1. Get the kit
Release page: https://github.com/OfficialAbhinavSingh/yug-monsoon-kit/releases/tag/v1.0.0 (public, no login needed).

```bash
cd multiverse
mkdir -p data
for f in india_climate_train.nc stats.json SHA256SUMS.txt monsoon_r1_kit-1.0.0-py3-none-any.whl; do
  curl -fL -o data/$f https://github.com/OfficialAbhinavSingh/yug-monsoon-kit/releases/download/v1.0.0/$f
done
(cd data && sha256sum -c --ignore-missing SHA256SUMS.txt)   # macOS: shasum -a 256 -c --ignore-missing SHA256SUMS.txt
```
Or, with `gh`: `gh release download v1.0.0 --repo OfficialAbhinavSingh/yug-monsoon-kit --dir data`.

The kit's docs and code are in `team/kit/`: `API_CONTRACT.md`, the `monsoon_r1` package (validator, **the grader's
scoring code**) and the starter server (`team/kit/monsoon_r1/template/serve.py`).

**Two kit files are left out on purpose:** `repo_scan.py` and `build_dataset.py`. The grader's scan treats every
`.py` file that contains `/simulate` as server code, and `repo_scan.py` contains it (in its own regex) together with
the names of 12 weather APIs. With that file in the repo, the kit's own scan gives **0 of 8 anti-cheat points**
(12 critical flags). To run the kit's scan, import it from the wheel in `data/` (gitignored):
`PYTHONPATH=data/monsoon_r1_kit-1.0.0-py3-none-any.whl .venv/bin/python -c "from monsoon_r1.repo_scan import scan; print(scan('.'))"`
(download the wheel with the same commands as below, or `gh release download`).

## 2. File layout
| Variable | Dims | dtype | Notes |
|---|---|---|---|
| `data` | (time 6209, channel 6, lat 32, lon 36) | float32 | channel coord = `t2m tp u10 v10 msl tcwv`; units attr `t2m K \| tp mm/day \| u10 m/s \| v10 m/s \| msl Pa \| tcwv kg/m2` |
| `static` | (static_channel 2, lat 32, lon 36) | float32 | static_channel = `land_sea_mask`, `orography_m` |

One variable holds all 6 channels (not one variable per channel).

## 3. Grid
| | First | Last | Step | Order |
|---|---|---|---|---|
| lat | 6.5 | 37.5 | 1.0 | ascending: row 0 = south |
| lon | 65.5 | 100.5 | 1.0 | ascending: column 0 = west |

Cell centres sit on half degrees. Each cell is the mean of the 4 surrounding 1-degree ERA5 points (kit contract).

## 4. Static fields (shipped as `weights/static.npz`, keys `lsm`, `orog`, float32 [32, 36])
| Field | Min | Max | Notes |
|---|---|---|---|
| land_sea_mask | 0.0 | 1.0 | fractional: 228 cells = 0, 6 cells = 1, 918 in between; 736 cells > 0.5 |
| orography_m | −0.16 | 5284 | mean 1216 m; max at 34.5 N, 81.5 E; 218 cells < 0 (tiny negatives over the sea) |

## 5. Time coverage and quality
| Item | Value |
|---|---|
| Days | 2005-01-01 to 2021-12-31, 6209 days, daily |
| Missing days | **none** (no gaps, no duplicates; leap days present) |
| NaN / Inf | **none** in any channel or static field |
| Negative rain | **none** (tp min = 0.0; the kit clips ERA5's tiny negatives; 8.0 % of train cell-days are exactly 0) |

## 6. Per channel, train years (all cells, all days)
| Channel | Mean | Std | Min | p0.1 | p1 | p50 | p99 | p99.9 | Max |
|---|---|---|---|---|---|---|---|---|---|
| t2m (K) | 292.3 | 13.45 | 236.3 | 248.5 | 254.6 | 299.2 | 307.9 | 310.7 | 314.9 |
| tp (mm/day) | 3.611 | 7.533 | 0 | 0 | 0 | 0.539 | 35.57 | 71.58 | 235.0 |
| u10 (m/s) | 0.919 | 2.896 | −15.39 | −7.911 | −5.784 | 0.439 | 9.298 | 11.99 | 16.91 |
| v10 (m/s) | 0.194 | 2.436 | −15.27 | −7.747 | −5.858 | 0.088 | 7.221 | 9.214 | 17.24 |
| msl (Pa) | 101100 | 617.4 | 98520 | 99420 | 99740 | 101100 | 102900 | 103600 | 105100 |
| tcwv (kg/m²) | 29.86 | 20.41 | 0.186 | 0.486 | 0.820 | 27.19 | 66.70 | 71.79 | 79.23 |

The grader's validity gate is only: finite, tp ≥ 0, t2m within 233.15–333.15 K.

## 7. Rain, train years
| | All cells (1152) | Land, lsm > 0.5 (736) | Sea, lsm ≤ 0.5 (416) |
|---|---|---|---|
| Wet-day share (≥ 1 mm) | 42.6 % | 38.9 % | 49.1 % |
| Wet-day p95 / p99 (mm) | 26.2 / 47.6 | 23.5 / 43.6 | 29.5 / 52.2 |
| Cell-days per year > 10 mm | 47,024 (11.2 %) | 24,012 (8.9 %) | 23,012 (15.2 %) |
| Cell-days per year ≥ 20 mm | 15,865 (3.8 %) | 7,362 (2.7 %) | 8,503 (5.6 %) |
| Cell-days per year ≥ 50 mm | 1,531 (0.36 %) | 672 (0.25 %) | 859 (0.57 %) |
| Cell-days per year ≥ 64.5 mm | 626 (0.15 %) | 265 (0.10 %) | 361 (0.24 %) |

- Max: **235.0 mm/day on 2006-05-29 at 14.5 N, 72.5 E** (a sea cell off the Konkan–Goa coast, lsm ≈ 0).
- Val (2018–19): 10.7 % of cell-days > 10 mm, max 219.4. Test (2020–21): 11.4 %, max 249.8.
- Share of cells > 10 mm by month (train): Jan 2.4 %, Feb 2.0 %, Mar 2.6 %, Apr 4.0 %, May 10 %, Jun 21 %,
  Jul 26 %, Aug 23 %, Sep 19 %, Oct 11 %, Nov 7.2 %, Dec 4.6 %. 96 % of days have at least one cell > 10 mm.
- **The heavy-rain threshold is not unknown: the grader uses CSI at tp > 10 mm/day** (strictly greater), on all 1152
  cells, at leads 1, 4 and 8 (`team/kit/monsoon_r1/scoring.py`, `RAIN_THRESH`). Our grader reports 10 (the score)
  plus 20, 50 and 64.5 (diagnostics).

## 8. `stats.json`
| Key | Meaning |
|---|---|
| `channels` | `["t2m", "tp", "u10", "v10", "msl", "tcwv"]` |
| `mean` | per-channel mean over all days and all 1152 cells |
| `std` | per-channel population std (ddof 0) over all days and all cells |

Years: **2005–2021, all of them** (val and test included). Recomputed over 2005–2021 it matches to 4e-4 std (mean)
and 1e-6 std (std). Over train years only, the means differ by up to 1.7 % of a std and the stds by 0.4 %.
The grader uses these `std` values as the unit for the shock checks and the null test.
std = [13.464, 7.553, 2.899, 2.427, 619.02, 20.494].

## 9. `doy_sincos`
API_CONTRACT: `doy_sincos = [sin(2π·doy/365), cos(2π·doy/365)]` for the **last input day** (`init_states[-1]`); forecast
step k is day-of-year + k. The kit does not say whether doy starts at 0 or 1 (`contract.doy_sincos(doy)` takes an int;
the validator sends doy = 160 with synthetic data). Proposal: **doy = 1-based day of year** (pandas `day_of_year`,
Jan 1 = 1, Dec 31 = 365 or 366). Jan 1 → [0.01721, 0.99985]. A 1-day mismatch with the grader shifts the angle by
0.0172 rad, which a model will not notice.

## 10. Validator
`PYTHONPATH=team/kit .venv/bin/python -m monsoon_r1.schema_validator http://localhost:8000` (needs `requests`).

It waits up to 120 s for `POST /health` = `{"status": "ready"}`, then sends 6 `/simulate` calls (synthetic random
states, steps 10, doy 160): 3 perturbations (none, warm_ocean, zeros) × 2 request formats (JSON lists, base64
`{"b64", "shape"}`). Each answer must have shape [10, 6, 32, 36], be finite, tp ≥ −1e-6, t2m in 233.15–333.15 K, and
come back in < 5 s. There is no scoring.

On the current stub `serve.py`: lists 3/3 OK (0.05 s), **base64 3/3 FAIL (HTTP 422)**. The judge sends lists only, so
this costs no points, but the validator prints "FIX THE FAILURES ABOVE".

## 11. What the kit's scoring code says (`team/kit/monsoon_r1/scoring.py`)
| Part | Exact rule |
|---|---|
| RMSE skill (30) | per window: lat-weighted (cos lat, normalised to mean 1) RMSE per channel, pooled over leads 1, 4, 8; SS = 1 − RMSE / min(RMSE_persistence, RMSE_climatology). Full 30 points at mean SS = 0.12 |
| Heavy rain (15) | CSI at tp > 10 mm over leads 1, 4, 8; skill = (CSI − best ref) / (1 − best ref). Full 15 points at 0.10 |
| Anti-blur (10) | day-8 spatial variance / real variance per channel, mean over windows; score = clip(r / 0.4, 0, 1), and 0 if r > 2.5 |
| Shocks (15) | per shock: nonzero (some cell moves ≥ 1e-3 std); localised (day 1: ≥ 60 % of the response energy within the box dilated by 3 cells); propagates (energy outside that area at days 4–8 > 1.5 × day 1, and < 5 % of the energy beyond 3 + 8·k cells at day k); stable (never > 5 std). Not localised → only the "nonzero" quarter. Null shock not identical (max \|Δ\|/std > 1e-3) → all shock points halved |
| Shocks | `warm_ocean`: t2m +3.0 K and tcwv +15 % of the current value on **every cell** of box lat 8–20, lon 82–94 (144 cells, 6 of them land). `monsoon_stall`: u10 and v10 × 0.6 on every cell of box lat 8–20, lon 65–75 (120 cells, 10 land) |
| Climatology baseline | `monsoon_r1/stats.py`: 366 day slots (Feb 29 has its own), circular **15-day** running mean (±7 days). Probably built from 2005–2021 like `stats.json` (same build step); our local grader uses train years only |

## 12. Regions (`monsoon/regions.py`, proposal for the contract)
Land = lsm > 0.5 and orog < 3000 m. Boxes on cell centres, inclusive.
| Region | Rule | Cells |
|---|---|---|
| bay_of_bengal | kit box lat 8–20, lon 82–94, every cell (as the grader) | 144 |
| arabian_sea | kit box lat 8–20, lon 65–75, every cell (as the grader) | 120 |
| india_land | land, lat 6–30, lon 68–98 (approximate: includes parts of Pakistan, Nepal, Bangladesh, Myanmar) | 348 |
| west_coast | lat 8–21: in each row, the first 2 cells from the west with lsm > 0.1 | 26 |
| indo_gangetic_plain | land, orog < 500 m, lat 24–31, lon 74–89 | 65 |
| central_india | land, lat 18–25, lon 74–85 | 76 |
| north_west | land, lat 24–34, lon 68–78 | 97 |
| south_peninsula | land, lat 8–18, lon 74–81 | 49 |
