## Impact: from a shock to what it means on the ground

Three national impact modules (`impact/`, numpy only) run on every live rollout from our own `/simulate`, both
with and without a shock. They are **screening models, not full physics**. All thresholds come from the training years
(2005–2017) only.

- **Heat stress.** A cell has a *heatwave day* when its daily-mean temperature is above that cell's 95th percentile for
  the time of year and above 25 °C. Counting consecutive hot days, the run includes the 3 input days. *Humid heat* is
  Steadman's apparent temperature (AT = T + 0.33 e − 4). The vapour pressure e comes from a dew point estimated from
  the water-vapour column (Reitan 1963), because the data has no surface humidity.
- **Heavy rain.** Flags at > 10 mm/day (the grader's heavy-rain event), 20, 50 and 64.5 mm/day (the IMD "heavy" class),
  plus a 3-day total with a 100 mm flood-watch flag.
- **Kharif crop water stress.** One soil-water bucket per Indian land cell, following FAO-56: rain fills it and the
  crop's water use empties it. The stress index runs from 0 (no stress) to 1 (no water left). *Days to wilting* is
  how long the soil water would last with no rain at the crop's full use rate. Evaporation is Hargreaves's
  temperature-only formula, because we have daily-mean temperature only. The bucket starts from the cell's usual soil
  water for that time of year.

**Worked example: a stalled monsoon** (final model, validation monsoon-onset window, 10 days). The shock weakens the
Arabian Sea surface wind to 0.6× (the grader's `weak_arabian_wind` shock).

| India land cells | No shock | Shock | Change |
|---|---|---|---|
| West-coast rain, 10-day mean | 15.5 mm/day | 12.8 mm/day | −18 % |
| Cell-days with rain > 10 mm | 796 | 770 | −26 |
| Cell-days with a heatwave flag | 237 | 267 | +30 |
| Crop stress, day 10, mean | 0.57 | 0.58 | +0.01 |
| Cells with crop stress > 0.5, day 10 | 211 | 216 | +5 |

A weaker moist inflow means less rain on the west coast first, then more hot days inland. Crop stress barely moves
in 10 days. At onset the soils are already dry, and the bucket responds over weeks, not days, so a stalled monsoon
shows up in crop stress only in longer rollouts.

**Limits.**
- One-degree cells (~110 km) smooth out local extremes.
- Daily means hide afternoon heat peaks.
- The dew point comes from the water-vapour column, not the surface.
- There are no soil types, irrigation or crop calendar.
- Each rough constant is in one dict per module, with a note on where to calibrate it.
- The impacts are only as good as the rollout: errors grow with lead time.

*(Final model `monsoon-cnn-ens3`. Reproduce with `python -m impact.worked_example`.)*
