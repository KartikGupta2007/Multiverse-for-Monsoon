"""Optimal interpolation (OI): blend a background field with observations."""
import numpy as np
import xarray as xr
from scipy.ndimage import gaussian_filter

EARTH_R_KM = 6371.0


def haversine_km(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_R_KM * np.arcsin(np.sqrt(h))


def oi_points(xb: xr.DataArray, obs_lon, obs_lat, obs_val, sigma_b, sigma_o, L_km) -> xr.DataArray:
    """xa = xb + B_go (B_oo + R)^-1 (y - H xb); B = sigma_b^2 exp(-d^2 / 2L^2), R = sigma_o^2 I, H = nearest cell."""
    obs_lon, obs_lat, y = (np.atleast_1d(np.asarray(v, "float64")) for v in (obs_lon, obs_lat, obs_val))
    hx = xb.sel(lon=xr.DataArray(obs_lon), lat=xr.DataArray(obs_lat), method="nearest").values
    use = np.isfinite(y) & np.isfinite(hx)
    obs_lon, obs_lat, d = obs_lon[use], obs_lat[use], y[use] - hx[use]
    if not use.any():
        return xb.copy()
    cov = lambda dist: sigma_b ** 2 * np.exp(-0.5 * (dist / L_km) ** 2)  # noqa: E731
    b_oo = cov(haversine_km(obs_lon[:, None], obs_lat[:, None], obs_lon[None], obs_lat[None]))
    w = np.linalg.solve(b_oo + sigma_o ** 2 * np.eye(len(d)), d)
    glon, glat = np.meshgrid(xb["lon"].values, xb["lat"].values)
    b_go = cov(haversine_km(glon.ravel()[:, None], glat.ravel()[:, None], obs_lon[None], obs_lat[None]))
    return xb.copy(data=xb.values + (b_go @ w).reshape(glat.shape))  # NaN background stays NaN


def oi_gridded(xb: xr.DataArray, y: xr.DataArray, sigma_b, sigma_o, L_cells, floor=None) -> xr.DataArray:
    """Simplified OI for gridded obs: per-cell gain K = sb^2/(sb^2+so^2), increment spread by a Gaussian.

    NaN-aware normalized convolution; scaled by local obs coverage so that the increment decays away
    from isolated obs (equals K * innovation at a lone obs, smooth average in dense obs areas).
    """
    k = sigma_b ** 2 / (sigma_b ** 2 + sigma_o ** 2)
    innov = (np.asarray(y, "float64") - xb.values)
    ok = np.isfinite(innov)
    num = gaussian_filter(np.where(ok, k * innov, 0.0), L_cells)
    den = gaussian_filter(ok.astype("float64"), L_cells)
    delta = np.zeros(xb.shape)
    delta[tuple(s // 2 for s in delta.shape)] = 1
    peak = gaussian_filter(delta, L_cells).max()  # kernel weight of a single obs at its own cell
    with np.errstate(invalid="ignore", divide="ignore"):
        inc = np.where(den > 0, num / den, 0.0) * np.minimum(den / peak, 1.0)
    out = xb.values + inc
    return xb.copy(data=out if floor is None else np.maximum(out, floor))  # floor=0 for rain
