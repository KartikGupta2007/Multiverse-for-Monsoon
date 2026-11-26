"""Flood screening engine: SCS-CN runoff -> drain capacity + lake storage -> HAND fill.

Not a hydraulic simulation. Each cell drains (D8) to its nearest channel cell; channel cells are
grouped into ~1 km reaches ("units") linked upstream -> downstream. Routing in that order: each unit takes its
own runoff + upstream outflow, fills its lakes, passes up to drain capacity × duration downstream, and the rest
floods the unit's lowest ground first (Height Above Nearest Drainage).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
import pyproj
from rasterio import features

from bridge.engines import config

if not hasattr(np, "in1d"):
    np.in1d = np.isin  # shortcut: pysheds 0.5 still calls np.in1d (removed in numpy 2.4); drop when pysheds fixes it

HOTSPOT_DEPTH_M = 0.3
STREAM_MIN_AREA_M2 = 0.25e6  # rough: cells draining ≥ 0.25 km² count as channels (plus all OSM drains)
UNIT_TILE_M = 1000  # shortcut: reaches = channel cells grouped by 1 km tiles; upgrade to true reach segmentation
DEFAULT_CAPACITY = 3 * 1.5 * 1.2  # rough: small natural channel (3 m × 1.5 m × 1.2 m/s) where OSM has no drain
CAPACITY_FACTOR = (
    0.5  # calibrated (rough): Sept 2022 hindcast vs BBMP flood spots, silted drains carry ~half design flow
)
# calibrated (rough), Sept 2022 hindcast: a reach ponds water up to this level above its channel; the rest flows on
# downstream
FLOODPLAIN_STAGE_M = 1.0


@dataclass
class Hydro:
    hand: np.ndarray  # m above nearest drainage, NaN where undefined
    unit: np.ndarray  # int32 drainage unit per cell, -1 = none
    stream: np.ndarray  # bool channel mask
    n_units: int
    drain_units: dict  # drain id -> np.ndarray of unit ids it crosses
    order: np.ndarray = None  # flat indices of valid cells sorted by (unit, hand); makes run() ~10x faster
    down: np.ndarray = None  # downstream unit per unit (-1 = leaves the grid); None = no routing
    topo: np.ndarray = None  # units ordered upstream -> downstream

    def __post_init__(self):
        if self.order is None:
            valid = np.flatnonzero((self.unit.ravel() >= 0) & np.isfinite(self.hand.ravel()))
            self.order = valid[np.lexsort((self.hand.ravel()[valid], self.unit.ravel()[valid]))]


def runoff_mm(P_mm, cn) -> np.ndarray:
    """SCS curve number runoff (mm). Ia = 0.2 S, S = 25400/CN − 254."""
    P = np.asarray(P_mm, dtype="float64")
    cn = np.clip(np.asarray(cn, dtype="float64"), 1, 100)
    S = 25400.0 / cn - 254.0
    Pe = np.maximum(P - 0.2 * S, 0.0)
    denom = Pe + S
    return np.divide(Pe**2, denom, out=np.zeros(np.broadcast(Pe, denom).shape), where=denom > 0)


def _cache_path(layers) -> config.Path:
    h = hashlib.md5(layers.dem.tobytes())
    h.update(str(list(layers.transform)).encode())
    h.update(f"{STREAM_MIN_AREA_M2}|{UNIT_TILE_M}".encode())
    h.update(layers.drains.geometry.to_wkb().sum() if len(layers.drains) else b"")
    return config.PROCESSED / f"hydro_v2_{h.hexdigest()[:12]}.npz"


def prepare(layers, cache: bool = True) -> Hydro:
    """Static hydrology from the DEM + drain network. Independent of edits that keep the DEM."""
    path = _cache_path(layers)
    if cache and path.exists():
        z = np.load(path, allow_pickle=True)
        return Hydro(
            z["hand"],
            z["unit"],
            z["stream"],
            int(z["n_units"]),
            z["drain_units"].item(),
            z["order"],
            z["down"],
            z["topo"],
        )

    from pysheds.grid import Grid
    from pysheds.sview import Raster, ViewFinder

    dem = layers.dem.astype("float64")
    vf = ViewFinder(affine=layers.transform, shape=dem.shape, crs=pyproj.Proj("epsg:4326"), nodata=np.nan)
    grid = Grid(viewfinder=vf)
    raw = Raster(dem, viewfinder=vf)
    cond = grid.resolve_flats(grid.fill_depressions(grid.fill_pits(raw)))
    fdir = grid.flowdir(cond)
    acc = np.asarray(grid.accumulation(fdir))

    drain_ids = np.zeros(dem.shape, "int32")
    if len(layers.drains):
        drain_ids = features.rasterize(
            ((g, i) for g, i in zip(layers.drains.geometry, layers.drains["id"], strict=False)),
            out_shape=dem.shape,
            transform=layers.transform,
            fill=0,
            all_touched=True,
            dtype="int32",
        )
    stream = (acc * layers.cell_area_m2 >= STREAM_MIN_AREA_M2) | (drain_ids > 0)

    # HAND against the raw DEM so real depressions (old lake beds, low spots) flood first
    stream_r = Raster(
        stream,
        viewfinder=ViewFinder(affine=layers.transform, shape=dem.shape, crs=pyproj.Proj("epsg:4326"), nodata=False),
    )
    idx = np.asarray(grid.compute_hand(fdir, raw, stream_r, return_index=True)).astype("int64")
    ok = idx >= 0
    hand = np.full(dem.shape, np.nan)
    hand[ok] = np.maximum(dem[ok] - dem.ravel()[idx[ok]], 0.0)

    tile = max(1, int(round(UNIT_TILE_M / np.sqrt(layers.cell_area_m2))))
    n_tc = int(np.ceil(dem.shape[1] / tile))
    rows, cols = np.divmod(idx, dem.shape[1])
    unit = np.where(ok, (rows // tile) * n_tc + cols // tile, -1).astype("int32")
    n_units = int(np.ceil(dem.shape[0] / tile)) * n_tc

    drain_units = {int(d): np.unique(unit[(drain_ids == d) & (unit >= 0)]) for d in np.unique(drain_ids) if d > 0}
    down, topo = unit_network(unit, acc, np.asarray(fdir), n_units)
    hydro = Hydro(hand.astype("float32"), unit, stream, n_units, drain_units, down=down, topo=topo)
    if cache:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            hand=hydro.hand,
            unit=unit,
            stream=stream,
            n_units=n_units,
            drain_units=np.array(drain_units, dtype=object),
            order=hydro.order,
            down=down,
            topo=topo,
        )
    return hydro


D8 = {64: (-1, 0), 128: (-1, 1), 1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1)}


def unit_network(unit, acc, fdir, n_units):
    """Unit -> downstream unit, by walking D8 flow from each unit's outlet (its highest-accumulation cell).

    Returns (down, topo): topo sorts units by outlet accumulation, i.e. upstream before downstream.
    """
    H, W = unit.shape
    fu, fa = unit.ravel(), np.asarray(acc, dtype="float64").ravel()
    cells = np.flatnonzero(fu >= 0)
    if not len(cells):
        return np.full(n_units, -1, "int32"), np.zeros(0, "int32")
    o = cells[np.lexsort((fa[cells], fu[cells]))]
    us = fu[o]
    last = np.r_[np.flatnonzero(np.diff(us)), len(o) - 1]
    out_units, out_cells = us[last], o[last]
    down = np.full(n_units, -1, "int32")
    out_acc = np.zeros(n_units)
    out_acc[out_units] = fa[out_cells]
    for u, cell in zip(out_units, out_cells, strict=False):
        r, c = divmod(int(cell), W)
        for _ in range(H + W):  # walk until the flow leaves this unit
            dr, dc = D8.get(int(fdir[r, c]), (0, 0))
            r, c = r + dr, c + dc
            if (dr, dc) == (0, 0) or not (0 <= r < H and 0 <= c < W):
                break
            if unit[r, c] >= 0 and unit[r, c] != u:
                down[u] = unit[r, c]
                break
    return down, out_units[np.argsort(out_acc[out_units], kind="stable")].astype("int32")


def route(local, storage, capacity_vol, hydro: Hydro, hold=None) -> np.ndarray:
    """Cascade: each unit fills its lakes, passes up to its drain capacity downstream, ponds the overflow on its
    floodplain up to `hold` (m³), and spills anything beyond that downstream as overland flow."""
    if hydro.down is None:
        return np.maximum(local - storage - capacity_vol, 0.0)
    hold = np.full(len(local), np.inf) if hold is None else hold
    inflow = local.astype("float64").copy()
    excess = np.zeros_like(inflow)
    done = np.zeros(len(inflow), bool)
    for u in hydro.topo:
        avail = inflow[u] - storage[u]
        done[u] = True
        if avail <= 0:
            continue
        out = min(avail, capacity_vol[u])
        excess[u] = min(avail - out, hold[u])
        out = avail - excess[u]
        d = hydro.down[u]
        if d >= 0:
            if done[d]:  # shortcut: flow back into an already-routed unit ponds there instead of re-routing
                excess[d] += out
            else:
                inflow[d] += out
    return excess


def fill_levels(hand: np.ndarray, unit: np.ndarray, volume: np.ndarray, cell_area: float) -> np.ndarray:
    """Water depth when each unit's excess `volume` (m³) fills its lowest-HAND cells first.

    For a level L covering the k lowest cells: volume = A·(k·L − Σh). Vectorized over all units.
    """
    depth = np.zeros(hand.shape, dtype="float32")
    valid = (unit >= 0) & np.isfinite(hand)
    if not valid.any():
        return depth
    u, h = unit[valid], hand[valid].astype("float64")
    order = np.lexsort((h, u))
    u, h = u[order], h[order]
    n = len(u)
    starts = np.r_[0, np.flatnonzero(np.diff(u)) + 1]
    gid = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, n]))
    k = np.arange(n) - starts[gid] + 1
    cs = np.cumsum(h)
    S = cs - np.r_[0.0, cs][starts][gid]
    Vg = volume[u]
    ok = cell_area * (k * h - S) <= Vg
    last = starts + np.add.reduceat(ok.astype("int64"), starts) - 1
    level = (Vg[last] / cell_area + S[last]) / k[last]
    unit_level = np.full(len(volume), -np.inf)
    g_units = u[starts]
    unit_level[g_units] = np.where(volume[g_units] > 0, level, -np.inf)
    d = np.zeros(n)
    d[order] = np.maximum(unit_level[u] - h, 0.0)
    depth[valid] = d
    return depth


def unit_capacity(layers, hydro: Hydro) -> np.ndarray:
    """Outflow capacity m³/s per unit = biggest drain crossing it (current, possibly edited widths)."""
    cap = np.full(hydro.n_units, DEFAULT_CAPACITY)
    has_drain = np.zeros(hydro.n_units, bool)
    cuts = {}  # drain id -> [(units under a construction footprint, factor)]
    for cut in getattr(layers, "drain_cuts", []):
        m = features.geometry_mask(
            [cut["geom"]], out_shape=hydro.unit.shape, transform=layers.transform, invert=True, all_touched=True
        )
        cuts.setdefault(int(cut["id"]), []).append((np.unique(hydro.unit[m & (hydro.unit >= 0)]), cut["factor"]))
    dr = layers.drains
    for did, w, d, v in zip(dr["id"], dr["width_m"], dr["depth_m"], dr["velocity_ms"], strict=True):
        units = hydro.drain_units.get(int(did))
        if units is None or not len(units):
            continue
        c = np.full(len(units), w * d * v)
        for under, f in cuts.get(int(did), []):
            c[np.isin(units, under)] *= f
        cap[units] = np.where(has_drain[units], np.maximum(cap[units], c), c)
        has_drain[units] = True
    return cap


def run(layers, hydro: Hydro, rain_mm, duration_h: float, lake_fill: float = 0.0) -> np.ndarray:
    """Flood depth (m) for an event of total `rain_mm` (scalar or (H, W)) over `duration_h` hours.

    lake_fill: share of the lakes' free storage already used before the storm (0 = empty, 1 = brim-full after a
    wet week, as in early Sept 2022 when Bengaluru's tanks were overflowing before the 4-5 Sept storm).
    """
    A = layers.cell_area_m2
    pre = _static(layers, hydro)
    q = runoff_mm(rain_mm, pre["cn"])
    q = np.broadcast_to(q, layers.shape)
    v_in = np.bincount(pre["unit_valid"], weights=(q[pre["valid"]] / 1000.0) * A, minlength=hydro.n_units)
    storage = pre["storage"] * (1.0 - float(np.clip(lake_fill, 0.0, 1.0)))
    drained = pre["capacity"] * CAPACITY_FACTOR * duration_h * 3600.0
    excess = route(v_in, storage, drained, hydro, pre["hold"])
    return fill_sorted(hydro, pre["include"], excess, A)


_STATIC: dict = {}  # id(layers) -> (weakref to layers, id(hydro), constants); see _static


def _static(layers, hydro) -> dict:
    """The parts of run() that depend only on the city and its drainage, not on the storm: computed once per
    (layers, hydro) pair, so an ensemble of storms does not redo them (identical results, about half the time).
    Keyed by object identity and checked through a weak reference, so an edited copy of the city (decision lab)
    never reuses another city's constants."""
    import weakref

    hit = _STATIC.get(id(layers))
    if hit is not None and hit[0]() is layers and hit[1] == id(hydro):
        return hit[2]
    A = layers.cell_area_m2
    valid = hydro.unit >= 0
    include = layers.lake_id.ravel() == 0  # lakes = storage, not flood ground
    flat_u, flat_h = hydro.unit.ravel(), hydro.hand.ravel()
    ok = (flat_u >= 0) & np.isfinite(flat_h) & include
    pre = {
        "cn": layers.cn(),
        "valid": valid,
        "unit_valid": hydro.unit[valid],
        "include": include,
        "storage": np.bincount(
            hydro.unit[valid], weights=layers.lake_storage_depth()[valid] * A, minlength=hydro.n_units
        ),
        "capacity": unit_capacity(layers, hydro),
        "hold": np.bincount(
            flat_u[ok], weights=np.maximum(FLOODPLAIN_STAGE_M - flat_h[ok], 0.0) * A, minlength=hydro.n_units
        ),
    }
    if len(_STATIC) > 16:
        _STATIC.clear()
    _STATIC[id(layers)] = (weakref.ref(layers), id(hydro), pre)
    return pre


def fill_sorted(hydro: Hydro, include: np.ndarray, volume: np.ndarray, cell_area: float) -> np.ndarray:
    """fill_levels on hydro's presorted cells; `include` (flat bool) drops cells (e.g. lakes) without re-sorting.

    Excluded cells keep their place in the sort but add nothing to k (count) or S (Σhand).
    """
    o = hydro.order
    u = hydro.unit.ravel()[o]
    h = hydro.hand.ravel()[o].astype("float64")
    w = include[o].astype("float64")
    n = len(o)
    depth = np.zeros(hydro.unit.size, dtype="float32")
    if n == 0:
        return depth.reshape(hydro.unit.shape)
    starts = np.r_[0, np.flatnonzero(np.diff(u)) + 1]
    gid = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, n]))
    ck, cs = np.cumsum(w), np.cumsum(w * h)
    k = ck - np.r_[0.0, ck][starts][gid]
    S = cs - np.r_[0.0, cs][starts][gid]
    Vg = volume[u]
    ok = (k > 0) & (cell_area * (k * h - S) <= Vg)
    cnt = np.add.reduceat(ok.astype("int64"), starts)
    first_inc = np.minimum.reduceat(np.where(k > 0, np.arange(n), n), starts)  # first included cell per group
    last = np.where(cnt > 0, first_inc + cnt - 1, starts)
    kk = np.maximum(k[last], 1)
    level = np.where(cnt > 0, (Vg[last] / cell_area + S[last]) / kk, -np.inf)
    g_units = u[starts]
    unit_level = np.full(len(volume), -np.inf)
    unit_level[g_units] = np.where(volume[g_units] > 0, level, -np.inf)
    d = np.maximum(unit_level[u] - h, 0.0) * w
    depth[o] = d
    return depth.reshape(hydro.unit.shape)
