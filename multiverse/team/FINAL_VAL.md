# Final validation report (2018–2019), `monsoon-cnn-ens3`

Validation years only. The test years (2020–2021) were scored once by Claude Max at the freeze: see
[FINAL_TEST.md](FINAL_TEST.md).

Model: `weights/ensemble.json` = equal-weight mean of `members/v0cal`, `members/G`, `members/H` (main e6e5eb7; 8b50cd6
has the same weights). Command:
`.venv/bin/python -m eval.run --target monsoon.rollout:simulate --split val`. The scoring functions are the grader's
own (`team/kit/monsoon_r1/scoring.py`); the points are our estimate. Sets: the 5 rule-picked event windows
(`eval/windows.py`: onset 2018-05-25, heavy rain 2019-07-26, heatwave 2019-04-27, cyclone Fani 2019-05-01, winter
disturbance 2018-01-23) and 20 random windows (seed 0). Each window = 3 input days, 10 forecast days.

## Headline
| | Event (5) | Random (20) |
|---|---|---|
| Gate (valid outputs, beat persistence at day 4, localised shock) | PASS | – |
| Estimated Stage 1 points (forecast + dynamics, of 70) | **68.9** = RMSE 30.0 + CSI 15.0 + blur 10.0 + shocks 13.9 | – |
| Mean SS vs the better of persistence and climatology (full points at 0.12) | 0.140 | 0.142 |
| Heavy-rain CSI skill at 10 mm (full points at 0.10) | 0.119 | 0.112 |
| Day-4 skill vs persistence (gate needs > 0) | 0.255 | 0.277 |

## 1. Skill per channel vs the better baseline (latitude-weighted RMSE)
`1 − RMSE / min(RMSE persistence, RMSE climatology)`, per lead.

| Channel | Event d1 | d4 | d8 | Random d1 | d4 | d8 |
|---|---|---|---|---|---|---|
| t2m | 0.267 | 0.007 | −0.015 | 0.310 | 0.185 | 0.048 |
| tp | 0.197 | 0.074 | −0.040 | 0.205 | 0.071 | 0.003 |
| u10 | 0.288 | 0.122 | −0.066 | 0.292 | 0.154 | 0.092 |
| v10 | 0.286 | 0.130 | 0.005 | 0.311 | 0.160 | 0.074 |
| msl | 0.345 | 0.231 | −0.045 | 0.416 | 0.197 | 0.072 |
| tcwv | 0.410 | 0.176 | 0.015 | 0.349 | 0.134 | 0.032 |

Persistence is the better baseline at day 1, climatology at days 4 and 8. By day 8 the model is close to
climatology (skill within ±0.1 on every channel).

## 2. Heavy rain (tp > 10 mm/day, the grader's threshold)
| Lead | Event: CSI model / persistence / climatology | CSI skill | Random: CSI model / persistence / climatology | CSI skill |
|---|---|---|---|---|
| day 1 | 0.661 / 0.568 / 0.510 | 0.214 | 0.592 / 0.441 / 0.349 | 0.270 |
| day 4 | 0.421 / 0.292 / 0.324 | 0.144 | 0.465 / 0.291 / 0.370 | 0.150 |
| day 8 | 0.428 / 0.302 / 0.394 | 0.056 | 0.322 / 0.208 / 0.240 | 0.108 |

Leads 1, 4 and 8 pooled: event POD 0.697, FAR 0.369, CSI 0.495; random POD 0.652, FAR 0.413, CSI 0.447.
Above 50 mm the model almost never fires: POD 0.033 (event) and 0.003 (random).

## 3. Blur: day-8 spatial variance / real variance (grader: full points from 0.40 up to 2.50)
| Channel | t2m | tp | u10 | v10 | msl | tcwv |
|---|---|---|---|---|---|---|
| Event | 1.01 | 0.60 | 0.74 | 0.83 | 0.87 | 0.93 |
| Random | 1.03 | 0.76 | 0.74 | 0.83 | 0.93 | 0.89 |

Small scales are smoothed more than the large ones: the day-8 power above half the Nyquist wavenumber is
0.42 (event) and 0.48 (random) of the real one for tp, 0.66–0.68 for v10.

## 4. Shocks (the grader's 2 shocks on each of the 5 event windows)
| Window | warm_ocean: localised / propagates / stable | max \|Δ\|/std | monsoon_stall: localised / propagates / stable | max \|Δ\|/std |
|---|---|---|---|---|
| monsoon onset | PASS / PASS / PASS | 3.26 | PASS / PASS / PASS | 2.61 |
| heavy rain | PASS / PASS / PASS | 1.75 | PASS / PASS / PASS | 1.49 |
| heatwave | PASS / PASS / PASS | 2.45 | PASS / **FAIL** / PASS | 0.95 |
| cyclone | PASS / PASS / PASS | 4.02 | PASS / **FAIL** / PASS | 0.78 |
| winter disturbance | PASS / PASS / PASS | 1.90 | PASS / **FAIL** / PASS | 0.88 |

Day-1 share of the response energy within 3 cells of the box (the grader's `near_frac_day1`): 0.956–0.996 for
both shocks (grader needs ≥ 0.60).
Null shock: identical to the unperturbed run in 5/5 windows. Deterministic: yes. 30-step stress run: finite, rain
≥ 0, no value outside the training min/max. Median 10-step time: 0.099 s on 4 CPU threads (limit 5 s).

## 5. How we avoided overfitting
- **Test years untouched until the freeze.** Every choice below used 2018–2019 only; the test years were run once,
  after the freeze ([FINAL_TEST.md](FINAL_TEST.md)).
- **Rain factor checked across years (#41).** Fitted on 2018 alone and scored on 2019 (and the reverse), the
  per-lead factor came out the same (day 1 / 4 / 8: 1.25 / 1.65 / 1.75 vs 1.25 / 1.70 / 1.65) and gained the same
  on the unseen year (40.7 → 52.6 and 42.7 → 55.0 points of 55). It scales only the first 50 mm of rain.
- **Members must win on both window sets (D15).** A member is added only if it improves the 5 event windows **and**
  the 20 random windows. The ensemble weights are fixed at 1/n, never tuned.
- **Rejected E_var01 (#51).** It was the best single model (68.5), but as a 3rd member it raised the event-window
  scores and lowered the random ones (CSI skill 0.115 / 0.097 vs 0.098 / 0.101): the pattern of overfitting to 5
  windows.
- **Rejected a 4th member** (68b7a91): CSI skill went down on both sets.
- **Noise is measured, not guessed.** Retraining the v0 settings on CUDA (A_base) gave 56.5 raw against 52.4 on the
  Mac, so single-model differences under about 4 points are noise. Picks rely on changes that hold on both sets.
- **Many windows, not 5.** The rain calibration was scored on 359 val windows; all statistics, thresholds and
  climatology come from the training years (2005–2017).

## Failure modes (validation numbers)
- **Extreme rain is under-forecast:** POD above 50 mm is 0.033 (event) and 0.003 (random).
- **Skill fades to climatology by day 8:** day-8 skill is within ±0.1 of 0 on every channel.
- **One window carries the event mean:** cyclone Fani has SS 0.276; the other 4 event windows have 0.087–0.128.
- **A weaker Arabian Sea wind does not spread far enough** in 3 of 5 windows ("propagates" FAIL): 13.9 of 15 shock
  points.
- **Small-scale rain is smoothed:** the tp high-wavenumber power ratio at day 8 is 0.42–0.48.
