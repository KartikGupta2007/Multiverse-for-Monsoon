# Page 1: The engine (model design, drift and blur, failure modes)

**What it is.** A fast, physics-aware autoregressive CNN on the kit's 1° India grid (32 × 36). It takes the last
3 days of 6 fields (t2m, rain, u10, v10, msl, tcwv), plus land-sea mask, orography, position and day of year,
and predicts the next day. That day is fed back in to roll forward 10 or more days. Weights: 0.52 M parameters.
A 10-day rollout takes about NUM ms on 4 CPU cores.

**Why this shape.**
- **Residual by design.** The network predicts the *change* from the last day, and starts as exactly "repeat
  yesterday". Every bit of skill is learned on top of persistence. A warmer 2023–24 shifts levels without
  confusing the model.
- **Causal by construction.** The model uses only 3 × 3 convolutions, with no pooling and no attention, so one
  day can move information at most 8 cells (8°). A shock in the Bay of Bengal can only touch its neighbourhood on
  day 1, and spreads outward day by day, like a real disturbance. A zero shock gives a bit-identical output: the
  model is deterministic and the delta is added only when it is non-zero.
- **Rain done right.** Rain is modelled as log(1 + mm), and clipped at 0 mm after the inverse transform, so it
  is never negative. NUM: heavy-rain calibration chosen on validation.

**How we prevent drift and blur.**
1. Train one step, then fine-tune on 4-step and 8-step rollouts, with gradients through the whole rollout. The
   model learns to correct its own errors instead of compounding them.
2. Latitude-weighted loss in per-channel standard units, so every field counts equally, as in the grader.
3. Checkpoints are chosen on the validation years (2018–19) by mean skill at days 1, 4 and 8.
4. Day-8 spatial variance is checked against the real fields: NUM % (target 40–250 %).

**Honest validation.**
- Train 2005–17, validate 2018–19, test 2020–21. The test years are scored once, at the freeze.
- Normalisation uses training years only. No outside weather data; nothing after 2021.

| Lead | Skill vs persistence | Skill vs best of (persistence, climatology) | Heavy-rain CSI skill |
|---|---|---|---|
| Day 1 | NUM | NUM | NUM |
| Day 4 | NUM | NUM | NUM |
| Day 8 | NUM | NUM | NUM |

**Failure modes (what we know it gets wrong).**
- Rare extremes (cyclone cores, more than 100 mm/day) are smoothed: 17 years hold only a few cyclones.
- At day 8 the model drifts towards climatology. That is honest skill loss, not a bug.
- 1° cells average out city-scale storms. The extensions downscale with a stated local factor.
- Shocks far outside training experience (more than about 5 std) are out of distribution. Responses stay stable
  but are not validated.
