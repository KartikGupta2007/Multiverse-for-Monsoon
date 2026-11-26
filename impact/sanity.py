"""Sanity check of the impact modules on OBSERVED validation-year data (not the model).

Usage (from the repo root):  python -m impact.sanity        (needs data/ and impact/params.npz)
Windows are chosen by rule, never by date:
- heat: the 10 days ending on the validation day with the hottest land-mean t2m;
- rain: the 10 days ending on the validation day with the wettest domain-mean rain;
- crop: among the kharif-core months (Jun-Sep) of the validation years, the driest and the wettest month by
  land-mean rain; the 3 days before the month are the input days, the observed month is the "rollout".
"""

import numpy as np
import pandas as pd

from monsoon import data as D

from . import crop_water_stress, heat_stress, heavy_rain
from .common import load_params

KHARIF_CORE_MONTHS = (6, 7, 8, 9)  # season definition (months, not dates)


def _window(arr, sc, end, steps):
    """Observed 'rollout' of `steps` days ending at index `end`, with the 3 days before it as input."""
    start = end - steps + 1
    return arr[start - 3 : start], arr[start : end + 1], sc[start - 1]


def main():
    ds = D.split(D.load(), "val")
    arr, times = D.to_array(ds), pd.DatetimeIndex(ds["time"].values)
    sc = D.doy_sincos(times)
    land = load_params()["land"]

    # heat
    end = int(np.argmax(arr[:, 0][:, land].mean(axis=1)))
    end = max(end, 12)
    init, roll, doy = _window(arr, sc, end, 10)
    h = heat_stress(roll, init, doy)
    print(f"HEAT  10 days ending on the hottest val day (land-mean t2m {arr[end, 0][land].mean() - 273.15:.1f} C):")
    print(
        f"      land cells with a heatwave flag on the last day: {int(h['heatwave'][-1][land].sum())} "
        f"of {int(land.sum())}"
    )
    print(
        f"      max hot-day run: {int(h['hot_day_run'].max())} days; "
        f"max apparent temp {h['apparent_temp_c'].max():.1f} C;"
        f" humid-heat danger cells (last day): {int(h['humid_heat_danger'][-1].sum())}"
    )

    # rain
    end = max(int(np.argmax(arr[:, 1].mean(axis=(1, 2)))), 12)
    init, roll, doy = _window(arr, sc, end, 10)
    r = heavy_rain(roll)
    print(f"RAIN  10 days ending on the wettest val day (domain-mean {arr[end, 1].mean():.1f} mm):")
    print(
        f"      cells > 10 mm on that day: {int(r['rain_gt10'][-1].sum())}; "
        f">= 64.5 mm: {int(r['rain_ge64_5'][-1].sum())};"
        f" max 3-day total {r['acc3_mm'].max():.0f} mm; cells with 3-day >= 100 mm: {int(r['acc3_flag'][-1].sum())}"
    )

    # crop: driest vs wettest kharif-core month
    month = times.to_period("M")
    rows = []
    for m in month.unique():
        idx = np.nonzero(month == m)[0]
        if m.month in KHARIF_CORE_MONTHS and idx[0] >= 3:
            rows.append((arr[idx, 1][:, land].mean(), m, idx))
    rows.sort(key=lambda x: x[0])
    for label, (rain_mm, _month, idx) in (("driest", rows[0]), ("wettest", rows[-1])):
        init, roll, doy = arr[idx[0] - 3 : idx[0]], arr[idx], sc[idx[0] - 1]
        c = crop_water_stress(roll, init, doy)
        s = c["stress"][-1][land]
        print(
            f"CROP  {label} kharif month (land-mean rain {rain_mm:.1f} mm/day, {len(idx)} days): end-of-month"
            f" mean stress {np.nanmean(s):.2f}, share of land cells stressed > 0.5: {np.mean(s > 0.5):.0%},"
            f" median days to wilting {np.nanmedian(c['days_to_wilting'][-1][land]):.0f}"
        )


if __name__ == "__main__":
    main()
