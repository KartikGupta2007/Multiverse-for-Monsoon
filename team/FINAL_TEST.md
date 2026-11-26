# Final test-year score (2020–2021), run ONCE at the freeze

Model frozen at commit 8b50cd6 (`monsoon-cnn-ens3`). Command: `python -m eval.run --target monsoon.rollout:simulate --split test --i-know-this-is-test`. Nothing was tuned after this run.

## eval: `monsoon-cnn-ens3` on test (commit 8b50cd6)

**Qualification gate (our reading): PASS**: valid outputs PASS · beat persistence at day 4 PASS (mean skill 0.390) · shock localised in 5/5 windows

**Estimated Stage 1 points (OUR ESTIMATE, forecast + dynamics only): 65.1 / 70** = RMSE 30.0/30 + CSI 11.6/15 + blur 10.0/10 + shocks 13.5/15. Repo (15) and brief (15) are not measured here.

| Set | Windows | Invalid | Mean SS (grader) | CSI skill | Day-4 skill vs persistence | Blur pts |
|---|---|---|---|---|---|---|
| event (5 rule windows) | 5 | 0 | 0.186 | 0.077 | 0.390 | 10.0 |
| random (20) | 20 | 0 | 0.127 | 0.094 | 0.269 | 10.0 |

Per event window: monsoon_onset 2020-05-31 SS 0.245, heavy_rain 2020-08-08 SS 0.194, heatwave 2021-03-08 SS 0.027, cyclone 2020-05-19 SS 0.203, winter_disturbance 2020-01-27 SS 0.259

**event: lat-weighted RMSE (model / persistence / climatology) and skill vs the better reference**

| Channel | d1 | d4 | d8 | skill d1 | skill d4 | skill d8 | day-8 var ratio | std ratio | high-k ratio |
|---|---|---|---|---|---|---|---|---|---|
| t2m | 0.7023 / 0.9158 / 1.828 | 1.391 / 1.755 / 1.693 | 1.858 / 2.231 / 2.126 | 0.233 | 0.178 | 0.126 | 0.95 | 0.97 | 0.92 |
| tp | 5.553 / 10.43 / 9.505 | 5.389 / 11.79 / 5.015 | 6.198 / 12.46 / 6.215 | 0.416 | -0.075 | 0.003 | 0.83 | 0.83 | 0.42 |
| u10 | 0.92 / 1.677 / 1.921 | 1.18 / 2.12 / 1.16 | 1.366 / 2.327 / 1.384 | 0.451 | -0.018 | 0.013 | 0.84 | 0.91 | 0.73 |
| v10 | 0.9095 / 1.451 / 1.882 | 1.203 / 2.328 / 1.322 | 1.14 / 2.415 / 1.338 | 0.373 | 0.090 | 0.148 | 0.70 | 0.84 | 0.66 |
| msl | 125.9 / 171.4 / 310.8 | 197.9 / 309.6 / 198.9 | 308.8 / 451.2 / 322.2 | 0.265 | 0.005 | 0.042 | 0.75 | 0.86 | 0.99 |
| tcwv | 2.512 / 4.083 / 6.249 | 5.038 / 7.202 / 5.978 | 4.736 / 6.775 / 5.068 | 0.385 | 0.157 | 0.066 | 0.92 | 0.96 | 0.99 |

| Rain > thr (d1, d4, d8 pooled) | POD | FAR | CSI |
|---|---|---|---|
| 10.0 mm | 0.736 | 0.451 | 0.458 |
| 20.0 mm | 0.411 | 0.505 | 0.290 |
| 50.0 mm | 0.162 | 0.312 | 0.151 |
| 64.5 mm | 0.237 | 0.182 | 0.225 |

**random: lat-weighted RMSE (model / persistence / climatology) and skill vs the better reference**

| Channel | d1 | d4 | d8 | skill d1 | skill d4 | skill d8 | day-8 var ratio | std ratio | high-k ratio |
|---|---|---|---|---|---|---|---|---|---|
| t2m | 0.7557 / 1.096 / 1.786 | 1.443 / 1.866 / 1.885 | 1.67 / 2.118 / 1.728 | 0.310 | 0.227 | 0.034 | 1.00 | 1.00 | 0.95 |
| tp | 3.738 / 4.854 / 5.51 | 5.667 / 7.372 / 5.728 | 6.288 / 8.029 / 6.204 | 0.230 | 0.011 | -0.013 | 0.65 | 0.72 | 0.72 |
| u10 | 0.7782 / 1.018 / 1.449 | 1.283 / 1.747 / 1.441 | 1.827 / 2.333 / 1.808 | 0.236 | 0.110 | -0.010 | 0.89 | 0.92 | 0.77 |
| v10 | 0.7562 / 1.093 / 1.318 | 1.241 / 1.787 / 1.33 | 1.516 / 1.891 / 1.494 | 0.308 | 0.067 | -0.015 | 0.85 | 0.89 | 0.70 |
| msl | 138.5 / 227.6 / 290.4 | 221.6 / 346.9 / 256.8 | 301.1 / 425.4 / 309.9 | 0.392 | 0.137 | 0.029 | 1.01 | 0.99 | 0.99 |
| tcwv | 2.332 / 3.727 / 5.755 | 5.495 / 7.065 / 6.132 | 6.752 / 7.86 / 6.592 | 0.374 | 0.104 | -0.024 | 0.94 | 0.96 | 1.02 |

| Rain > thr (d1, d4, d8 pooled) | POD | FAR | CSI |
|---|---|---|---|
| 10.0 mm | 0.609 | 0.463 | 0.400 |
| 20.0 mm | 0.329 | 0.558 | 0.232 |
| 50.0 mm | 0.055 | 0.389 | 0.053 |
| 64.5 mm | 0.000 | – | 0.000 |

**Shocks** (grader checks; share of day-1 response energy inside the box grown by k cells; energy-weighted distance from the box in cells, day 1 → 4 → 8)

| Window | Shock | Non-zero | Localised (≥ 0.6) | Propagates | Stable | Share k0 / k2 / k4 | Distance d1 → d4 → d8 | Max \|Δ\|/std | Pts |
|---|---|---|---|---|---|---|---|---|---|
| monsoon_onset | warm_ocean | PASS | PASS | PASS | PASS | 0.87 / 0.96 / 0.99 | 0.3 → 0.8 → 1.8 | 1.72 | 13.1 |
| monsoon_onset | monsoon_stall | PASS | PASS | FAIL | PASS | 0.95 / 1.00 / 1.00 | 0.1 → 0.3 → 0.7 | 1.66 | 13.1 |
| heavy_rain | warm_ocean | PASS | PASS | PASS | PASS | 0.83 / 0.96 / 0.99 | 0.3 → 1.3 → 3.2 | 1.20 | 15.0 |
| heavy_rain | monsoon_stall | PASS | PASS | PASS | PASS | 0.92 / 0.99 / 1.00 | 0.1 → 0.7 → 1.2 | 1.99 | 15.0 |
| heatwave | warm_ocean | PASS | PASS | PASS | PASS | 0.87 / 0.97 / 1.00 | 0.2 → 1.3 → 0.8 | 0.50 | 13.1 |
| heatwave | monsoon_stall | PASS | PASS | FAIL | PASS | 0.94 / 0.99 / 1.00 | 0.1 → 1.2 → 3.1 | 0.63 | 13.1 |
| cyclone | warm_ocean | PASS | PASS | PASS | FAIL | 0.93 / 0.97 / 1.00 | 0.2 → 1.4 → 1.2 | 5.29 | 13.1 |
| cyclone | monsoon_stall | PASS | PASS | PASS | PASS | 0.95 / 0.99 / 1.00 | 0.1 → 0.6 → 1.2 | 1.13 | 13.1 |
| winter_disturbance | warm_ocean | PASS | PASS | PASS | PASS | 0.95 / 0.99 / 1.00 | 0.1 → 0.4 → 0.6 | 0.24 | 13.1 |
| winter_disturbance | monsoon_stall | PASS | PASS | FAIL | PASS | 0.94 / 0.99 / 0.99 | 0.1 → 3.4 → 3.1 | 0.54 | 13.1 |

Null shock: identical 5/5, within grader tolerance 5/5. Deterministic: PASS. Median 10-step time: 0.145 s (limit 5 s). 30-step stress: finite PASS, rain ≥ 0 PASS, grader validity PASS, share outside train min/max t2m 0.000, tp 0.000, u10 0.000, v10 0.000, msl 0.000, tcwv 0.000

JSON: eval/out/2026-11-26T1142_monsoon_cnn_ens3_test.json
Scoreboard row appended: team/SCOREBOARD.md
