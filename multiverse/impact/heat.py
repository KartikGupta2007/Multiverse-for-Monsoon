"""Heat stress: heatwave flag, humid-heat index, consecutive hot days. Screening model, not full physics.

- Heatwave: daily-mean t2m above the cell's training-years p95 for that time of year (impact/params.npz,
  key t2m_p95 [12, 32, 36]) and above an absolute floor, so cold cells are not flagged in winter.
- Humid heat: Steadman (1994) apparent temperature in the shade with calm wind, as used by the Australian
  Bureau of Meteorology:  AT = Ta + 0.33 e - 4.0  (Ta in deg C, e = vapour pressure in hPa).
  We have no surface humidity, only the water-vapour column (tcwv), so the dew point comes from Reitan's
  (1963) empirical relation  ln(W / cm) = 0.1102 + 0.0614 Td  (Td in deg C), and
  e = 6.105 exp(17.27 Td / (237.7 + Td)) (Magnus form used by the BoM). Td is capped at Ta.
  Limits: daily means hide afternoon peaks; Reitan's fit is for monthly means and is rough day to day.
- Consecutive hot days: run length of heatwave days, counted through the 3 input days into the rollout.
"""
import numpy as np

from .common import T_IDX, TCWV_IDX, doy_from_sincos, load_params, series_doys, slot_of

# rough: literature constants; calibrate the floor against IMD heatwave days and the AT level against
# observed heat-illness reports.
HEAT = {
    "floor_k": 298.15,           # rough: no heatwave flag below a 25 C daily mean (avoids winter/mountain flags)
    "reitan_a": 0.1102,          # rough: Reitan (1963), ln(W[cm]) = a + b Td[C], fitted to US monthly means
    "reitan_b": 0.0614,
    "at_danger_c": 40.0,         # rough: apparent temperature (C) treated as dangerous humid heat
}


def dewpoint_c(tcwv):
    """Dew point (deg C) from total column water vapour (kg/m2 = mm) via Reitan (1963)."""
    w_cm = np.maximum(np.asarray(tcwv, dtype=np.float64), 0.01) / 10.0
    return (np.log(w_cm) - HEAT["reitan_a"]) / HEAT["reitan_b"]


def vapour_pressure_hpa(td_c):
    return 6.105 * np.exp(17.27 * td_c / (237.7 + td_c))


def apparent_temp_c(t2m_k, tcwv):
    """Steadman (1994) shade apparent temperature, calm wind, deg C."""
    ta = np.asarray(t2m_k, dtype=np.float64) - 273.15
    td = np.minimum(dewpoint_c(tcwv), ta)
    return ta + 0.33 * vapour_pressure_hpa(td) - 4.0


def run_length(flags: np.ndarray) -> np.ndarray:
    """Consecutive True count along axis 0 (resets to 0 on False)."""
    out = np.zeros(flags.shape, dtype=np.int32)
    run = np.zeros(flags.shape[1:], dtype=np.int32)
    for i, f in enumerate(flags):
        run = np.where(f, run + 1, 0)
        out[i] = run
    return out


def heat_stress(rollout, init_states, doy_sincos, params=None) -> dict:
    """rollout [steps, 6, 32, 36], init_states [3, 6, 32, 36]. Returns [steps, 32, 36] arrays:
    heatwave (bool), apparent_temp_c (float32), humid_heat_danger (bool), hot_day_run (int32, includes input days).
    """
    p = params or load_params()
    roll, init = np.asarray(rollout, np.float32), np.asarray(init_states, np.float32)
    steps, n_init = roll.shape[0], init.shape[0]
    t = np.concatenate([init[:, T_IDX], roll[:, T_IDX]])                       # [n_init + steps, 32, 36]
    slots = slot_of(series_doys(doy_from_sincos(doy_sincos), n_init, steps))
    hot = (t > p["t2m_p95"][slots]) & (t > HEAT["floor_k"])
    at = apparent_temp_c(roll[:, T_IDX], roll[:, TCWV_IDX]).astype(np.float32)
    return {
        "heatwave": hot[n_init:],
        "apparent_temp_c": at,
        "humid_heat_danger": at >= HEAT["at_danger_c"],
        "hot_day_run": run_length(hot)[n_init:],
    }
