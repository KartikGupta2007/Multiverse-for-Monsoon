"""Decision lab text box: the ported offline rules (cases from the earlier twin's tests) and the Lab mapping."""

import pytest

from bridge import scenario_text as st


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
        ("20% extra concrete", [{"type": "add_impervious", "pct": 20.0}]),
        (
            "130 mm rain in 4 hours",
            [{"target": "forcing", "var": "rain", "op": "set", "value": 130.0, "when": {"hours": 4.0}}],
        ),
        ("what if an earthquake hits?", [{"target": "unsupported", "what": "earthquake"}]),
        ("bellandur lake is already full", [{"target": "forcing", "var": "lake_fill", "op": "set", "value": 1.0}]),
        (
            "plant trees in koramangala",
            [{"type": "plant_trees", "ndvi_add": 0.3, "where": {"type": "ward", "name": "Koramangala"}}],
        ),
    ],
)
def test_rules_match_the_earlier_twin(text, expect):
    assert st.rules(text) == expect


def test_all_drains_get_the_city_box():
    e = st.rules("narrow all drains by 30%")[0]
    assert e["type"] == "narrow_drain" and e["pct"] == 30.0 and e["geom"]["type"] == "Polygon"
    assert e["geom"]["coordinates"][0][0] == [77.30, 12.70]  # BBOX["blr"] lower-left


LAKES, PLACES = {"bellandur"}, {"Koramangala": {"type": "Point", "coordinates": [77.62, 12.93]}}


def lab(text):
    return st.to_lab(st.rules(text), lambda kind, n: n.lower() in LAKES, PLACES.get)


def test_to_lab_rain_lake_and_trees():
    r = lab("Fill Bellandur lake, plant trees in Koramangala and 50 mm per day for 3 days")
    assert [e["type"] for e in r["edits"]] == ["remove_lake", "plant_trees"]
    assert r["edits"][1]["geom"] == PLACES["Koramangala"] and "where" not in r["edits"][1]
    assert r["rain_mm"] == 150.0 and r["duration_h"] == 72.0  # 50 mm/day x 3 days, hand-checked
    assert r["labels"] == ["Fill Bellandur lake", "Trees in Koramangala, greenness +0.3"] and not r["rejected"]


def test_to_lab_asks_instead_of_guessing():
    r = lab("narrow the drains by 20%, fill Varthur lake, raise the temperature by 2 degrees, earthquake")
    reasons = " | ".join(x["reason"] for x in r["rejected"])
    assert not r["edits"] and len(r["rejected"]) == 4
    assert "Which drain?" in reasons and "No lake called 'Varthur'" in reasons
    assert "Twin page" in reasons and "does not model: earthquake" in reasons
    assert lab("2000 mm of rain")["rejected"][0]["reason"].startswith("Rain must be")
