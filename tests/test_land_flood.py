"""Tests for twin.land + twin.flood on a tiny hand-made valley (test fixture only, never used as data)."""

import geopandas as gpd
import numpy as np
import pytest
from affine import Affine
from shapely.geometry import LineString, Point, box

from twin import flood, land

D = 1 / 3600  # 1 arcsec ≈ 30 m
TR = Affine(D, 0, 77.5, 0, -D, 13.0)
N = 30
CH = 15  # channel column


def lonlat(r, c):
    return 77.5 + (c + 0.5) * D, 13.0 - (r + 0.5) * D


@pytest.fixture
def layers():
    y, x = np.mgrid[0:N, 0:N]
    dem = (np.abs(x - CH) * 1.0 + y * 0.1 + 900).astype("float32")  # V-valley draining south
    lake_poly = box(*lonlat(13, 5), *lonlat(10, 8))  # rows 10-13, cols 5-8, west bank
    lakes = gpd.GeoDataFrame(
        {"id": [1], "name": ["Test Lake"], "storage_depth_m": [1.5]}, geometry=[lake_poly], crs="EPSG:4326"
    )
    lake_id = land.features.rasterize([(lake_poly, 1)], out_shape=(N, N), transform=TR, fill=0, dtype="int32")
    drain = LineString([lonlat(0, CH), lonlat(N - 1, CH)])
    drains = gpd.GeoDataFrame(
        {
            "id": [1],
            "name": ["Test Drain"],
            "kind": ["drain"],
            "width_m": [1.0],
            "depth_m": [0.5],
            "velocity_ms": [1.5],
        },
        geometry=[drain],
        crs="EPSG:4326",
    )
    assets = gpd.GeoDataFrame(
        {"name": ["Low Underpass"], "type": ["underpass"]}, geometry=[Point(*lonlat(20, CH + 1))], crs="EPSG:4326"
    )
    lulc = np.full((N, N), land.BUILT, "uint8")
    return land.Layers(
        dem=dem,
        lulc=lulc,
        imperv=np.full((N, N), 0.85, "float32"),
        ndvi=np.full((N, N), 0.12, "float32"),
        albedo=np.full((N, N), 0.15, "float32"),
        burned=np.zeros((N, N), bool),
        lake_id=lake_id,
        transform=TR,
        cell_area_m2=land.cell_area_m2(TR, 12.995),
        lakes=lakes,
        drains=drains,
        assets=assets,
    )


def test_runoff_numbers():
    assert flood.runoff_mm(200, 80) == pytest.approx(139.9, abs=0.1)
    assert flood.runoff_mm(10, 80) == 0.0  # below initial abstraction (12.7 mm)
    assert flood.runoff_mm(50, 100) == pytest.approx(50.0)


def test_fill_levels_simple_and_conserves_volume():
    hand = np.array([[0.0, 1.0, 2.0, 3.0]])
    unit = np.zeros((1, 4), "int32")
    d = flood.fill_levels(hand, unit, np.array([3.0]), cell_area=1.0)
    np.testing.assert_allclose(d, [[2, 1, 0, 0]])
    rng = np.random.default_rng(0)
    hand = rng.uniform(0, 5, (20, 20))
    unit = (np.arange(400).reshape(20, 20) % 3).astype("int32")
    vol = np.array([50.0, 0.0, 400.0])
    d = flood.fill_levels(hand, unit, vol, cell_area=2.0)
    for u in range(3):
        assert d[unit == u].sum() * 2.0 == pytest.approx(vol[u], rel=1e-6)


def test_cn_composition(layers):
    cn = layers.cn()
    assert cn[0, 0] == pytest.approx(0.85 * 98 + 0.15 * 74)
    assert cn[11, 6] == 100.0  # lake cell


def test_prepare_hand(layers):
    h = flood.prepare(layers, cache=False)
    assert h.stream[:, CH].all()
    assert np.nanmax(np.abs(h.hand[:, CH])) == 0
    assert h.hand[5, CH + 5] == pytest.approx(5.0)
    inner = np.s_[1:-1, 1:-1]  # pysheds leaves grid-edge cells without a flow direction
    assert (h.unit[inner][h.stream[inner]] >= 0).all()
    assert 1 in h.drain_units


def test_flood_responds_to_decisions(layers, monkeypatch):
    # pin engine constants: this checks the direction of each decision's effect, not the city calibration
    monkeypatch.setattr(flood, "CAPACITY_FACTOR", 1.0)
    monkeypatch.setattr(flood, "FLOODPLAIN_STAGE_M", 10.0)
    hydro = flood.prepare(layers, cache=False)

    def vol(L, rain=150, dur=3):
        return flood.run(L, hydro, rain, dur).sum()

    assert vol(layers, rain=0) == 0
    base = vol(layers)
    assert vol(layers, rain=250) > base > 0
    narrowed, notes = land.apply_edits(layers, [{"type": "narrow_drain", "id": 1, "pct": 60}])
    assert vol(narrowed) > base and "1.0 → 0.4" in notes[0]
    no_lake, notes = land.apply_edits(layers, [{"type": "remove_lake", "name": "test"}])
    assert vol(no_lake) > base and "storage" in notes[0]
    assert layers.lake_id.max() == 1  # input not mutated


def test_build_detects_what_is_underneath(layers):
    over_lake = box(*lonlat(12, 5), *lonlat(10, 7))
    L, notes = land.apply_edits(layers, [{"type": "build", "kind": "factory", "geom": over_lake, "pm25_kg_h": 8}])
    assert any("Built over lake 'Test Lake'" in n for n in notes)
    assert L.sources and L.sources[0]["pm25_kg_h"] == 8
    across_drain = box(*lonlat(25, CH - 1), *lonlat(23, CH + 1))
    L, notes = land.apply_edits(layers, [{"type": "build", "kind": "residential", "geom": across_drain}])
    assert L.drains["width_m"].iloc[0] == pytest.approx(1.0)  # the drain line keeps its width...
    assert L.drain_cuts and L.drain_cuts[0]["id"] == 1  # ...only the stretch under the footprint is cut
    assert any("Construction over a drain" in n for n in notes)
    hydro = flood.prepare(layers, cache=False)
    cap0, cap1 = flood.unit_capacity(layers, hydro), flood.unit_capacity(L, hydro)
    under = np.unique(hydro.unit[land._mask(layers, across_drain) & (hydro.unit >= 0)])
    assert np.all(cap1[under] <= cap0[under]) and np.all(
        cap1[np.setdiff1d(np.arange(hydro.n_units), under)] == cap0[np.setdiff1d(np.arange(hydro.n_units), under)]
    )


def test_burn_and_trees_change_cn(layers):
    layers.lulc[:] = land.TREE
    layers.imperv[:] = 0
    area = box(*lonlat(29, 0), *lonlat(0, 29))
    burnt, _ = land.apply_edits(layers, [{"type": "burn", "geom": area}])
    assert burnt.cn()[0, 0] == pytest.approx(88)
    assert burnt.ndvi.max() <= 0.12


def test_resolve_place(layers):
    g, src = land.resolve_place("test lake", layers)
    assert g is not None and "lake" in src
    g, src = land.resolve_place("Punjab", None)
    assert g.bounds == land.config.BBOX["punjab_delhi"] and "bbox" in src
    assert land.resolve_place("Atlantis", layers) == (None, None)


def test_fill_sorted_matches_fill_levels():
    rng = np.random.default_rng(1)
    hand = rng.uniform(0, 5, (30, 30)).astype("float32")
    hand[0, :3] = np.nan
    unit = (np.arange(900).reshape(30, 30) // 100).astype("int32")
    unit[5, 5] = -1
    include = rng.uniform(size=900) > 0.2
    include[:100] = False  # a unit with no flood ground at all
    vol = rng.uniform(0, 300, 9)
    hydro = flood.Hydro(hand, unit, np.zeros((30, 30), bool), 9, {})
    fast = flood.fill_sorted(hydro, include, vol, 2.0)
    ref = flood.fill_levels(np.where(include.reshape(30, 30), hand, np.nan), unit, vol, 2.0)
    np.testing.assert_allclose(fast, ref, atol=1e-5)


def test_route_cascade():
    # chain 0 -> 1 -> 2 -> out; 100 m³ local runoff each, capacity 120, lake storage 50 in unit 1
    hydro = flood.Hydro(
        np.zeros((1, 3), "float32"),
        np.arange(3, dtype="int32").reshape(1, 3),
        np.zeros((1, 3), bool),
        3,
        {},
        down=np.array([1, 2, -1], "int32"),
        topo=np.array([0, 1, 2], "int32"),
    )
    ex = flood.route(np.full(3, 100.0), np.array([0, 50.0, 0]), np.full(3, 120.0), hydro)
    # u0: 100 out; u1: 200-50=150 -> 120 out, 30 floods; u2: 220 -> 120 out, 100 floods
    np.testing.assert_allclose(ex, [0, 30, 100])


def test_prepare_links_units_downstream(layers):
    h = flood.prepare(layers, cache=False)
    assert h.down is not None and len(h.topo) >= 1


def test_route_floodplain_spills_downstream():
    hydro = flood.Hydro(
        np.zeros((1, 2), "float32"),
        np.arange(2, dtype="int32").reshape(1, 2),
        np.zeros((1, 2), bool),
        2,
        {},
        down=np.array([1, -1], "int32"),
        topo=np.array([0, 1], "int32"),
    )
    # u0: 300 in, 100 via drain, ponds max 50, spills 150 -> u1 gets 100+150+100 local = 350, ponds 50
    ex = flood.route(np.array([300.0, 100.0]), np.zeros(2), np.full(2, 100.0), hydro, hold=np.full(2, 50.0))
    np.testing.assert_allclose(ex, [50, 50])


def test_full_lakes_flood_more_and_exposure(layers, monkeypatch):
    from twin import risk

    monkeypatch.setattr(flood, "CAPACITY_FACTOR", 1.0)
    monkeypatch.setattr(flood, "FLOODPLAIN_STAGE_M", 10.0)
    hydro = flood.prepare(layers, cache=False)
    empty = flood.run(layers, hydro, 150, 3, lake_fill=0.0)
    full = flood.run(layers, hydro, 150, 3, lake_fill=1.0)
    assert full.sum() > empty.sum()
    layers.population = np.full(layers.shape, 2.0, "float32")
    layers.buildings = np.ones(layers.shape, "uint16")
    e = risk.exposure(full, layers)
    wet = int((full > flood.HOTSPOT_DEPTH_M).sum())
    assert e == {"flooded_cells": wet, "people": 2.0 * wet, "buildings": float(wet)}
    layers.population = None
    assert risk.exposure(full, layers)["people"] is None


def test_rain_on_city_interpolates_to_grid(layers):
    import xarray as xr

    from twin import outlook

    lat = np.arange(12.0, 14.01, 0.25)
    lon = np.arange(77.0, 78.01, 0.25)
    da = xr.DataArray(np.add.outer(np.zeros(len(lat)), lon * 10), coords={"lat": lat, "lon": lon}, dims=("lat", "lon"))
    r = outlook.rain_on_city(da, layers)
    assert r.shape == layers.shape
    np.testing.assert_allclose(r[0, 0], (77.5 + 0.5 / 3600) * 10, rtol=1e-5)  # linear in lon


def test_lake_fill_from_antecedent(layers, monkeypatch):
    import pandas as pd
    import xarray as xr

    from twin import outlook
    from twin.national import data

    t = pd.date_range("2022-08-26", "2022-09-04")
    ds = xr.Dataset(
        {"rain": (("time", "lat", "lon"), np.full((10, 3, 3), 20.0))},
        coords={"time": t, "lat": [12.75, 13.0, 13.25], "lon": [77.25, 77.5, 77.75]},
    )
    monkeypatch.setattr(data, "load_period", lambda s, e: ds)
    assert outlook.lake_fill_from_antecedent("2022-09-04", layers) == 1.0  # 200 mm >= 150 mm
    monkeypatch.setattr(data, "load_period", lambda s, e: ds * 0.3)
    assert outlook.lake_fill_from_antecedent("2022-09-04", layers) == pytest.approx(60 / 150)
