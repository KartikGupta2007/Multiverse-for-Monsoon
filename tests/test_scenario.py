import copy
import json
import sys
import types

import geopandas as gpd
import numpy as np
import pytest
import xarray as xr
from rasterio.transform import from_origin
from shapely.geometry import Point, box

import twin
from twin import scenario

# ---------------- validate ----------------


def test_validate_rejects_with_reasons():
    ok, rej = scenario.validate(
        [
            {"target": "forcing", "var": "earthquake", "op": "set", "value": 7},
            {"target": "unsupported", "what": "cloud seeding"},
            {"type": "teleport"},
            {"target": "forcing", "var": "rain", "op": "set", "value": -5},
            {"target": "forcing", "var": "rh", "op": "set", "value": 120},
            {"target": "forcing", "var": "tmax", "op": "mul", "value": 2},
            {"target": "forcing", "var": "rain", "op": "shift_days", "value": 2},
            {"type": "narrow_drain", "name": "Koramangala", "pct": 150},
            {"type": "build", "kind": "factory"},  # no place
            {"type": "build", "kind": "castle", "geom": box(0, 0, 1, 1)},
            {"type": "remove_lake"},
        ]
    )
    assert ok == []
    reasons = [r for _, r in rej]
    assert reasons[0] == "This twin does not model: earthquake"
    assert reasons[1] == "This twin does not model: cloud seeding"
    assert reasons[2] == "This twin does not model: teleport"
    assert "negative" in reasons[3] and "0 and 100" in reasons[4]
    assert "pct" in reasons[7] and "geom missing" in reasons[8] and "kind" in reasons[9]
    assert len(rej) == 11


def test_validate_accepts_and_normalises():
    gj = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
    edits = [
        {"target": "forcing", "var": "rain", "op": "mul", "value": 1.5, "when": {"days": 3}},
        {"target": "land", "type": "plant_trees", "geom": gj, "ndvi_add": 0.3},
        {"type": "narrow_drain", "name": "Koramangala", "pct": 30},
        {"type": "add_impervious", "pct": 20},
        {"type": "burn", "where": {"type": "state", "name": "Punjab"}, "area_ha": 10000, "fuel": "rice_straw"},
    ]
    before = copy.deepcopy(edits)
    ok, rej = scenario.validate(edits)
    assert rej == [] and len(ok) == 5
    assert ok[1]["geom"].geom_type == "Polygon" and "target" not in ok[1]
    assert edits == before  # input not mutated


# ---------------- apply_forcing ----------------


def test_apply_forcing_ops():
    f0 = {
        "rain_mm": 100.0,
        "duration_h": 24.0,
        "tmax": 34.0,
        "rh": 60.0,
        "wind": {"speed": 3.0, "dir_deg": 270.0},
        "blh": 800.0,
        "season": {"rain": [1.0, 2.0, 3.0, 4.0], "tmax": [30.0] * 4},
    }

    def E(var, op, value, **kw):
        return {"target": "forcing", "var": var, "op": op, "value": value, **kw}

    f = scenario.apply_forcing(
        [
            E("rain", "set", 150, unit="mm/day", when={"days": 3}),
            E("tmax", "add", 2),
            E("rh", "add", 50),
            E("wind_dir", "add", 180),
            E("wind_speed", "mul", 0.5),
            E("blh", "mul", 0.25),
            E("monsoon_onset", "shift_days", 2),
        ],
        f0,
    )
    assert f["rain_mm"] == 450 and f["duration_h"] == 72
    assert f["tmax"] == 36 and f["rh"] == 100  # clipped
    assert f["wind"] == {"speed": 1.5, "dir_deg": 90.0} and f["blh"] == 200
    assert f["monsoon_onset_shift_days"] == 2
    np.testing.assert_array_equal(f["season"]["rain"], [0, 0, 1, 2])
    np.testing.assert_array_equal(f["season"]["tmax"], [32] * 4)
    assert f0["rain_mm"] == 100 and f0["wind"]["dir_deg"] == 270  # copy
    g = scenario.apply_forcing([E("rain", "mul", 1.5), E("tmin", "add", 1)], {"rain_mm": np.array([10.0, 20.0])})
    np.testing.assert_array_equal(g["rain_mm"], [15, 30])
    assert "tmin" not in g and any("tmin" in n for n in g["notes"])


# ---------------- run with stand-in engines ----------------

T = from_origin(77.0, 13.0, 0.01, 0.01)


@pytest.fixture
def engines(monkeypatch):
    def install(name, **attrs):
        mod = types.SimpleNamespace(**attrs)
        monkeypatch.setitem(sys.modules, f"twin.{name}", mod)
        monkeypatch.setattr(twin, name, mod, raising=False)

    def apply_edits(layers, edits):
        L = copy.deepcopy(layers)
        for e in edits:
            if e["type"] == "add_impervious":
                L.imperv = L.imperv + e["pct"] / 100
            if e["type"] == "build" and e["kind"] == "factory":
                L.sources = L.sources + [{"lon": 77.01, "lat": 12.99, "pm25_kg_h": 5.0}]
        return L, [f"done {e['type']}" for e in edits]

    calls = []
    install("land", apply_edits=apply_edits, resolve_place=lambda name, layers=None, kind=None: (None, None))
    install(
        "flood",
        HOTSPOT_DEPTH_M=0.3,
        prepare=lambda layers: "hydro",
        run=lambda layers, hydro, rain_mm, duration_h, lake_fill=0.0: layers.imperv * rain_mm / 100,
    )
    install(
        "smoke",
        PRESETS={"rice_straw": {"fuel_t_ha": 6.0, "combustion": 0.8, "ef_g_kg": 10.0}},
        fire_emission_kg=lambda area_ha, fuel_t_ha, combustion, ef_g_kg: area_ha * fuel_t_ha * combustion * ef_g_kg,
        run=lambda sources, wind, blh, bbox: (
            calls.append((sources, wind, blh, bbox))
            or xr.DataArray(np.full((2, 2, 2), 10.0 * len(sources)), dims=("time", "lat", "lon"))
        ),
    )
    install(
        "heat",
        lst_delta=lambda b, a, c=None: (a.imperv - b.imperv) * 10,
        current_coefs=lambda: {},
        air_delta=lambda d, cell_m: d * 0.3,
        heat_index=lambda t, rh: t + rh / 100,
        heatwave=lambda t, n: (t - n > 4.5).astype(int),
    )
    install(
        "vegetation", angstrom_index=lambda rh, t: rh / 20 + (27 - t) / 10, crop_season=lambda **kw: {"yield_loss": 0.1}
    )
    return calls


def _base(**kw):
    layers = types.SimpleNamespace(
        dem=np.zeros((2, 2)),
        imperv=np.array([[0.0, 0.5], [1.0, 0.2]]),
        ndvi=np.zeros((2, 2)),
        transform=T,
        cell_area_m2=900.0,
        sources=[],
        assets=gpd.GeoDataFrame(
            {"name": ["Underpass A"], "type": ["underpass"], "geometry": [Point(77.015, 12.985)]}, crs="EPSG:4326"
        ),
    )
    return {"layers": layers, "hydro": None, "forcing": {"rain_mm": 100.0, "duration_h": 24.0}, "fires": None, **kw}


def test_run_land_only_adds_scale_note(engines):
    r = scenario.run([{"type": "add_impervious", "pct": 20}], _base(ensemble_n=4))
    assert r["engines_run"] == ["flood", "heat", "vegetation"]
    assert scenario.SCALE_NOTE in r["notes"] and "done add_impervious" in r["notes"]
    np.testing.assert_allclose(r["flood"]["depth"], [[0.2, 0.7], [1.2, 0.4]])
    assert r["flood"]["flooded_ha"] == pytest.approx(3 * 0.09)
    assert r["flood"]["assets"].loc[0, "name"] == "Underpass A"  # cell (1,1): depth 0.4
    np.testing.assert_allclose(r["heat"]["lst_delta"], 2.0)
    assert r["smoke"] is None


def test_run_forcing_and_rejected(engines):
    r = scenario.run(
        [
            {"target": "forcing", "var": "rain", "op": "mul", "value": 2},
            {"target": "unsupported", "what": "earthquake"},
        ],
        _base(ensemble_n=4),
    )
    assert r["engines_run"] == ["flood", "vegetation"]
    assert r["forcing"]["rain_mm"] == 200
    assert r["rejected"][0][1] == "This twin does not model: earthquake"
    assert scenario.SCALE_NOTE not in r["notes"]


def test_run_smoke_from_fires_burn_and_factory(engines):
    fires = [{"lon": 75.0, "lat": 30.0, "pm25_kg": 100.0}]
    base = _base(fires=fires, forcing={"wind": {"speed": 3, "dir_deg": 300}, "blh": 500})
    r = scenario.run(
        [
            {"type": "scale_fires", "factor": 0.5},
            {"type": "burn", "geom": box(75, 30, 75.01, 30.01), "area_ha": 10, "fuel": "rice_straw"},
            {"type": "build", "kind": "factory", "geom": box(77.0, 12.98, 77.01, 12.99)},
            {"type": "plant_trees", "where": {"type": "ward", "name": "Koramangala"}},
        ],
        base,
    )
    sources, wind, blh, bbox = engines[0]
    assert sources[0]["pm25_kg"] == 50  # scaled
    assert sources[1]["pm25_kg_h"] == 5.0  # factory from land
    assert sources[2]["pm25_kg"] == 10 * 6 * 0.8 * 10 and sources[2]["lon"] == pytest.approx(75.005)
    assert bbox == pytest.approx((77.0, 12.98, 77.02, 13.0))
    assert r["smoke"]["max_pm25"] == 30
    assert any("Koramangala" in n for n in r["notes"])  # unplaced edit noted, not sent to land
    assert "flood" not in r["engines_run"] or r["flood"] is None


def test_baseline_and_compare(engines):
    a = scenario.run([], _base(ensemble_n=4))
    b = scenario.run([{"type": "add_impervious", "pct": 20}], _base(ensemble_n=4))
    assert a["engines_run"] == ["flood"]
    c = scenario.compare(a, b)
    np.testing.assert_allclose(c["maps"]["flood_depth"], 0.2)
    np.testing.assert_allclose(c["maps"]["heat_lst_delta"], 2.0)
    t = c["table"].set_index("metric")
    assert t.loc["flooded_ha", "A"] == pytest.approx(0.18) and t.loc["flooded_ha", "delta"] == pytest.approx(0.09)
    assert t.loc["mean_lst_delta_c", "B"] == pytest.approx(2.0)


# ---------------- parse_text (mocked Anthropic client) ----------------


def _fake_anthropic(monkeypatch, answers):
    """answers: model id -> dict returned as the JSON text. Records every call in `calls`."""
    calls = []

    class FakeClient:
        def __init__(self, api_key):
            calls.append(("key", api_key))
            self.messages = types.SimpleNamespace(create=self.create)
            self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self.create))

        def create(self, **kw):
            calls.append(("call", kw))
            return types.SimpleNamespace(
                stop_reason="end_turn",
                content=[types.SimpleNamespace(type="text", text=json.dumps(answers[kw["model"]]))],
            )

    import anthropic

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    return calls


def _nulls():
    return {k: None for k in scenario.EDIT_SCHEMA["properties"]["edits"]["items"]["required"]}


def test_parse_text_simple_goes_to_haiku(monkeypatch):
    out = {
        "edits": [
            {**_nulls(), "target": "land", "type": "remove_lake", "name": "Bellandur", "replace_with": "built"},
            {
                **_nulls(),
                "target": "forcing",
                "var": "rain",
                "op": "set",
                "value": 150,
                "when": {"days": 3, "hours": None},
            },
            {**_nulls(), "target": "land", "type": "plant_trees"},
            {**_nulls(), "target": "unsupported", "what": "earthquake"},
        ]
    }
    calls = _fake_anthropic(monkeypatch, {scenario.MODEL_SIMPLE: out})
    edits = scenario.parse_text("Fill Bellandur lake and 150 mm of rain over 3 days")
    kw = [c[1] for c in calls if c[0] == "call"]
    assert ("key", "test-key") in calls and len(kw) == 1  # "ask the user" rejections do not escalate
    assert kw[0]["model"] == scenario.MODEL_SIMPLE and kw[0]["output_config"]["effort"] == "low"
    assert kw[0]["output_config"]["format"]["schema"] is scenario.EDIT_SCHEMA and "fallbacks" not in kw[0]
    assert scenario.parse_text.last_model == scenario.MODEL_SIMPLE
    assert edits[0] == {"type": "remove_lake", "name": "Bellandur", "replace_with": "built"}
    assert edits[1] == {"target": "forcing", "var": "rain", "op": "set", "value": 150.0, "when": {"days": 3}}
    assert "geom missing" in edits[2]["rejected"]
    assert edits[3]["rejected"] == "This twin does not model: earthquake"


def test_parse_text_escalates_bad_haiku_answer(monkeypatch):
    bad = {"edits": [{**_nulls(), "target": "land", "type": "narrow_drain", "name": "Koramangala", "pct": 300}]}
    good = {"edits": [{**_nulls(), "target": "land", "type": "narrow_drain", "name": "Koramangala", "pct": 30}]}
    calls = _fake_anthropic(monkeypatch, {scenario.MODEL_SIMPLE: bad, scenario.MODEL_COMPLEX: good})
    edits = scenario.parse_text("Make the Koramangala drain 30% narrower")
    models = [c[1]["model"] for c in calls if c[0] == "call"]
    assert models == [scenario.MODEL_SIMPLE, scenario.MODEL_COMPLEX]
    assert edits == [{"type": "narrow_drain", "name": "Koramangala", "pct": 30.0}]
    assert scenario.parse_text.last_model == scenario.MODEL_COMPLEX


def test_parse_text_complex_goes_to_opus(monkeypatch):
    out = {"edits": [{**_nulls(), "target": "forcing", "var": "tmax", "op": "add", "value": 2}]}
    calls = _fake_anthropic(monkeypatch, {scenario.MODEL_COMPLEX: out})
    scenario.parse_text("Fill Bellandur lake, narrow the drains by 30% and 3 days of rain, then 2 degrees warmer")
    kw = [c[1] for c in calls if c[0] == "call"]
    assert [k["model"] for k in kw] == [scenario.MODEL_COMPLEX] and kw[0]["fallbacks"] == "default"


@pytest.mark.parametrize(
    "text, expect",
    [
        (
            "Fill Bellandur lake and 150 mm of rain over 3 days",
            [
                {"type": "remove_lake", "name": "Bellandur", "replace_with": "built"},
                {"target": "forcing", "var": "rain", "op": "set", "value": 150.0, "when": {"days": 3.0}},
            ],
        ),
        ("raise the temperature by 2 degrees", [{"target": "forcing", "var": "tmax", "op": "add", "value": 2.0}]),
        ("monsoon 2 weeks late", [{"target": "forcing", "var": "monsoon_onset", "op": "shift_days", "value": 14.0}]),
        ("20% extra concrete", [{"type": "add_impervious", "pct": 20.0}]),
        ("50% less stubble burning", [{"type": "scale_fires", "factor": 0.5}]),
        (
            "130 mm rain in 4 hours",
            [{"target": "forcing", "var": "rain", "op": "set", "value": 130.0, "when": {"hours": 4.0}}],
        ),
    ],
)
def test_parse_rules(text, expect):
    assert scenario.parse_rules(text) == expect


def test_parse_rules_drains_unsupported_and_places():
    e = scenario.parse_rules("narrow all drains by 30%")
    assert e[0]["type"] == "narrow_drain" and e[0]["pct"] == 30.0 and e[0]["geom"]["type"] == "Polygon"
    assert scenario.parse_rules("what if an earthquake hits?") == [{"target": "unsupported", "what": "earthquake"}]
    assert scenario.parse_rules("Build a factory on Bellandur lake") == [
        {"type": "build", "kind": "factory", "where": {"type": "lake", "name": "Bellandur"}}
    ]
    assert scenario.parse_rules("Plant trees in Koramangala")[0]["where"]["name"] == "Koramangala"


def test_parse_text_falls_back_to_rules_without_api(monkeypatch):
    import anthropic

    def broken(**kw):
        raise anthropic.APIConnectionError(request=None)

    monkeypatch.setattr(scenario, "_parse_llm", lambda text: broken())
    edits = scenario.parse_text("raise the temperature by 2 degrees")
    assert edits == [{"target": "forcing", "var": "tmax", "op": "add", "value": 2.0}]
    assert scenario.parse_text.last_model.startswith("rules")


@pytest.mark.parametrize(
    "text, expect",
    [
        # each keyword stays in its own clause (audit cases)
        ("what if we remove bellandur lake", [{"type": "remove_lake", "name": "Bellandur", "replace_with": "built"}]),
        ("bellandur lake is already full", [{"target": "forcing", "var": "lake_fill", "op": "set", "value": 1.0}]),
        (
            "add cool roofs and raise the temperature by 2 degrees",
            [{"type": "cool_roof", "albedo_add": 0.3}, {"target": "forcing", "var": "tmax", "op": "add", "value": 2.0}],
        ),
        (
            "lakes already full and monsoon 10 days late",
            [
                {"target": "forcing", "var": "lake_fill", "op": "set", "value": 1.0},
                {"target": "forcing", "var": "monsoon_onset", "op": "shift_days", "value": 10.0},
            ],
        ),
        (
            "monsoon 10 days late and 100 mm of rain",
            [
                {"target": "forcing", "var": "monsoon_onset", "op": "shift_days", "value": 10.0},
                {"target": "forcing", "var": "rain", "op": "set", "value": 100.0},
            ],
        ),
        (
            "plant trees in koramangala",
            [{"type": "plant_trees", "ndvi_add": 0.3, "where": {"type": "ward", "name": "Koramangala"}}],
        ),
        ("30% more stubble burning", [{"type": "scale_fires", "factor": 1.3}]),
        ("raise the temperature by 2.5 degrees", [{"target": "forcing", "var": "tmax", "op": "add", "value": 2.5}]),
    ],
)
def test_parse_rules_clauses(text, expect):
    assert scenario.parse_rules(text) == expect


def test_parse_rules_asks_instead_of_guessing():
    ok, rej = scenario.validate(scenario.parse_rules("narrow the drains by 20%, the weather changed"))
    assert not ok and "which one?" in rej[0][1]
    ok, rej = scenario.validate(scenario.parse_rules("forest fire in Uttarakhand"))
    assert not ok and "hectare" in rej[0][1]
    assert scenario.parse_rules("citywide drains 20% narrow")[0]["geom"]["type"] == "Polygon"
