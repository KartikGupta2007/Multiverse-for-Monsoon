# Page 1: The engine (model design, drift and blur, failure modes)

**What it is.** A fast, physics-aware autoregressive CNN ensemble on the kit's 1° India grid (32 × 36).
- **Input:** the last 3 days of 6 fields (t2m, rain, u10, v10, msl, tcwv), plus land-sea mask, orography,
  position and day of year.
- **Output:** the next day, fed back in to roll forward 10 or more days.
- **Members:** 3 (two with 0.52 M parameters, one with 0.92 M), averaged with equal weights fixed in advance.
- **Speed:** a 10-day rollout takes 0.1–0.15 s on 4 CPU threads, and under 1 s in our copy of the offline
  sandbox (6 GB, no network).

**Why this shape.**
- **Residual by design.** Each member predicts the *change* from the last day and starts training as exactly
  "repeat yesterday". All skill is learned on top of persistence.
- **Causal by construction.** Only 3 × 3 convolutions, with no pooling and no attention, so one day moves
  information at most 8 cells.
  - A Bay of Bengal shock stays near its box on day 1: 83–95 % of the day-1 response lies within 2 cells of the
    box in every test window.
  - It then spreads outward day by day.
  - A zero shock is bit-identical to no shock: the model is deterministic and the delta is added only when it is
    non-zero.
- **Physical by construction.**
  - Rain is modelled as log(1 + mm) and is never negative.
  - Water vapour is clipped at 0.
  - A 30-day stress rollout stays finite and inside the training range for every field.

**How we prevent drift and blur.**
1. **Rollout training.** Each member trains one step, then fine-tunes on 4-step and 8-step rollouts, with
   gradients through the whole rollout. It learns to correct its own errors instead of compounding them.
2. **Anti-blur and heavy-rain terms (members G and H).**
   - A spatial-std matching loss.
   - Extra weight on cells above 10 mm.
3. **A heavy-rain calibration chosen on validation.**
   - Rain × 1.25 at day 1, rising to 1.7 at day 8, applied to the first 50 mm only and never fed back.
   - Fitting on 2018 alone or on 2019 alone gives the same factor and the same gain.
4. **Ensemble averaging.** It cuts random error. A member is accepted only if it improves both our 5 event
   windows and 20 random windows.
- **Result:** day-8 spatial variance keeps 65–100 % of the real fields (the grader's floor is 40 %).

**Honest validation.**
- Train 2005–17, choose on 2018–19, test 2020–21.
- The test years were scored **once**, after the model was frozen.
- Normalisation uses training years only. No outside weather data and nothing after 2021 is used.

| Test 2020–21 (5 event / 20 random windows) | Day 1 | Day 4 | Day 8 |
|---|---|---|---|
| Skill vs the better of persistence and climatology, mean of 6 fields | 0.35 / 0.31 | 0.06 / 0.11 | 0.07 / 0.00 |
| Skill vs persistence at day 4 (the qualification gate) | | 0.39 / 0.27 | |
| Heavy rain (> 10 mm): CSI over leads 1/4/8 | 0.46 / 0.40 | | |

Our local copy of the grader estimates **65 / 70** on the test years: RMSE 30, heavy rain 11.6, blur 10,
shocks 13.5. On validation the estimate was 68.9 / 70. The gap is the usual optimism of choosing on validation,
and we report it as is.

**Failure modes (what we know it gets wrong).**
- **By day 8 the skill over climatology is near zero.** The twin drifts towards a sharp, physical climate state,
  not a blurred mean, but it no longer beats climatology.
- **Rare extremes are under-sampled.** 17 years hold only a few cyclones. In one cyclone window the warm-ocean
  shock response peaks at 5.3 std, just above the stability limit.
- **Weak-wind shocks spread slowly.** A weaker Arabian Sea wind changes the next days mostly inside its own
  region, so in 3 of 5 windows the response does not leave the 3-cell ring by day 8.
- **1° cells average out city storms.** The city extensions downscale with a stated, rough local factor.
