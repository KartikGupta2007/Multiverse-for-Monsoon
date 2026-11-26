"""Metrics. The grader's own functions (team/kit/monsoon_r1/scoring.py) are reused as they are; this file adds the
diagnostics the grader does not print. All arrays are physical units, [steps, 6, 32, 36]."""

import numpy as np

from team.kit.monsoon_r1 import scoring as S
from team.kit.monsoon_r1.contract import NLAT, NLON

LEADS = (1, 4, 8)
RAIN_THRESHOLDS = (10.0, 20.0, 50.0, 64.5)


def lead_idx(leads=LEADS):
    return [k - 1 for k in leads]


def rmse_per_lead(pred, true) -> np.ndarray:
    """[len(LEADS), 6] latitude-weighted RMSE."""
    return np.stack([S.rmse_lat(pred[k], true[k]) for k in lead_idx()])


def window_skill(pred, true, persist, clim) -> dict:
    """The grader's per-window numbers: SS per channel (RMSE pooled over leads 1, 4, 8) and heavy-rain CSI skill."""
    li = lead_idx()
    sk = S.skill_vs_best_ref(pred[li], true[li], persist[li], clim[li])
    c = {n: S.csi(a[li, 1], true[li, 1]) for n, a in (("model", pred), ("persist", persist), ("clim", clim))}
    return {
        "ss": sk["ss"],
        "ss_persist": sk["ss_persist"],
        "ss_clim": sk["ss_clim"],
        "ss_mean": float(np.nanmean(sk["ss"])),
        "csi": c,
        "csi_skill": S.csi_skill(c["model"], c["persist"], c["clim"]),
    }


def rain_scores(pred_tp, true_tp, thresholds=RAIN_THRESHOLDS) -> dict:
    """POD, FAR, CSI per threshold (tp > thr), over whatever cells and days are passed in."""
    out = {}
    for thr in thresholds:
        p, t = pred_tp > thr, true_tp > thr
        h, m, f = int((p & t).sum()), int((~p & t).sum()), int((p & ~t).sum())
        out[thr] = {
            "pod": h / (h + m) if h + m else np.nan,
            "far": f / (h + f) if h + f else np.nan,
            "csi": h / (h + m + f) if h + m + f else np.nan,
        }
    return out


def std_ratio(pred_day, true_day) -> np.ndarray:
    """[6] spatial std of the prediction / of the truth (the grader uses the variance: this squared)."""
    return np.sqrt(S.variance_ratio(pred_day, true_day))


def high_k_power_ratio(pred_day, true_day) -> np.ndarray:
    """[6] power above half the Nyquist wavenumber, prediction / truth. Below 1 = small scales smoothed away."""
    ky = np.fft.fftfreq(NLAT)[:, None]
    kx = np.fft.rfftfreq(NLON)[None, :]
    high = np.hypot(ky, kx) > 0.25  # Nyquist = 0.5 cycles per cell

    def power(x):
        x = x - x.mean(axis=(-2, -1), keepdims=True)
        return (np.abs(np.fft.rfft2(x)) ** 2)[:, high].sum(axis=1)

    pt = power(true_day)
    return np.where(pt > 0, power(pred_day) / np.maximum(pt, 1e-30), np.nan)


def stability(roll, lo, hi) -> dict:
    """NaN/Inf, negative rain, share of values outside [lo, hi] per channel ([6] bounds)."""
    finite = bool(np.isfinite(roll).all())
    out = ((roll < lo[None, :, None, None]) | (roll > hi[None, :, None, None])).mean(axis=(0, 2, 3))
    return {
        "finite": finite,
        "neg_rain": bool(finite and roll[:, 1].min() < 0),
        "out_of_range": out.tolist(),
        "grader_validity": S.validity(roll, roll.shape[0]),
    }


def dilate(m: np.ndarray, k: int) -> np.ndarray:
    """Grow a bool [32, 36] mask by k cells (4-neighbour steps, as the grader's near_mask)."""
    out = m.copy()
    for _ in range(k):
        o = out.copy()
        o[1:] |= out[:-1]
        o[:-1] |= out[1:]
        o[:, 1:] |= out[:, :-1]
        o[:, :-1] |= out[:, 1:]
        out = o
    return out


def distance_to(m: np.ndarray) -> np.ndarray:
    """[32, 36] Euclidean distance in cells to the nearest cell of mask m (0 inside)."""
    ii, jj = np.indices(m.shape)
    bi, bj = np.nonzero(m)
    return np.sqrt((ii[..., None] - bi) ** 2 + (jj[..., None] - bj) ** 2).min(axis=-1)


def shock_response(base, pert, mask, std=None) -> dict:
    """For the dashboard and the grader report. base, pert: rollouts [steps, 6, 32, 36]; mask: bool [32, 36].

    energy[k] = sum over channels of (delta / std)^2 per cell; share_k{0,2,4}[step] = share of that energy inside the
    mask grown by k cells; mean_dist[step] = energy-weighted distance (cells) from the mask."""
    std = np.asarray(S.STD_DEFAULT if std is None else std, np.float32)
    d = np.asarray(pert, np.float64) - np.asarray(base, np.float64)
    e = ((d / std[None, :, None, None]) ** 2).sum(axis=1)  # [steps, 32, 36]
    tot = e.sum(axis=(1, 2))
    safe = np.where(tot > 0, tot, 1.0)
    dist = distance_to(mask)
    out = {f"share_k{k}": ((e * dilate(mask, k)).sum(axis=(1, 2)) / safe).tolist() for k in (0, 2, 4)}
    out["mean_dist"] = ((e * dist).sum(axis=(1, 2)) / safe).tolist()
    out["energy"] = tot.tolist()
    out["max_abs_std"] = float(np.abs(d / std[None, :, None, None]).max()) if d.size else 0.0
    return out
