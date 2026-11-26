"""dashboard.whatif.parse: English sentence -> ShockSpec, with hand-checked expected specs."""
import pytest

from dashboard.whatif import parse

DELHI = {"name": "custom", "lat": 28.6, "lon": 77.2}

CASES = [
    # the four examples from the brief
    ("Warm the Bay of Bengal by 2 degrees", {"name": "warm_bay", "dK": 2.0}),
    ("Weaken the Arabian Sea winds by 30%", {"name": "weak_arabian_wind", "factor": 0.7}),
    ("Cool the area around Delhi by 3 degrees and run 15 days",
     {**DELHI, "channel": "t2m", "radius_deg": 3.0, "amplitude": -3.0, "steps": 15}),
    ("no change", {"name": "zero"}),
    # decimals, signs and defaults
    ("Warm the Bay of Bengal by 1.5 K", {"name": "warm_bay", "dK": 1.5}),
    ("Cool the Bay of Bengal by 0.5 degrees", {"name": "warm_bay", "dK": -0.5}),
    ("Change the Bay of Bengal temperature by -1.5 degrees", {"name": "warm_bay", "dK": -1.5}),
    ("Change the Bay of Bengal temperature by minus 2 degrees", {"name": "warm_bay", "dK": -2.0}),
    ("Make the Bay of Bengal warmer", {"name": "warm_bay", "dK": 3.0}),
    # weaker vs stronger, "by" vs "to"
    ("Make the Arabian Sea winds weaker", {"name": "weak_arabian_wind", "factor": 0.6}),
    ("Strengthen the Arabian Sea winds by 20%", {"name": "weak_arabian_wind", "factor": 1.2}),
    ("Cut the Arabian Sea wind to 40%", {"name": "weak_arabian_wind", "factor": 0.4}),
    ("Halve the Arabian Sea winds", {"name": "weak_arabian_wind", "factor": 0.5}),
    # custom shocks: places, coordinates, radius, other channels
    ("Add 20 mm of rain over Mumbai", {"name": "custom", "channel": "tp", "lat": 19.1, "lon": 72.9,
                                       "radius_deg": 3.0, "amplitude": 20.0}),
    ("Lower the pressure near 18N 88E by 5 hPa", {"name": "custom", "channel": "msl", "lat": 18.0, "lon": 88.0,
                                                  "radius_deg": 3.0, "amplitude": -500.0}),
    ("Warm Delhi by 2.5 degrees within 222 km for 7 days",
     {**DELHI, "channel": "t2m", "radius_deg": 2.0, "amplitude": 2.5, "steps": 7}),
    ("Increase moisture at lat 20 lon 85 by 8", {"name": "custom", "channel": "tcwv", "lat": 20.0, "lon": 85.0,
                                                  "radius_deg": 3.0, "amplitude": 8.0}),
    ("Warm the Arabian Sea by 2 degrees", {"name": "custom", "channel": "t2m", "lat": 14.0, "lon": 70.0,
                                           "radius_deg": 6.0, "amplitude": 2.0}),
    ("Nothing, just the baseline", {"name": "zero"}),
]

UNSURE = [
    "",
    "hello there",                                  # no place, no channel
    "Warm the Bay of Bengal by -2 degrees",          # the verb and the sign disagree
    "Make Delhi hotter",                            # custom shock without an amount
    "Warm Delhi by 2 degrees and run 90 days",      # beyond 30 steps
    "Weaken the Bay of Bengal winds by 30%",        # wind scaling exists only for the Arabian Sea preset
    "Warm the Bay of Bengal by 2 or 3 degrees",     # two numbers
    "Rain more in Atlantis",                        # unknown place
]


@pytest.mark.parametrize("text,expected", CASES)
def test_parse(text, expected):
    got = parse(text)
    assert got is not None, text
    assert got.keys() == expected.keys(), (text, got)
    for k, v in expected.items():
        assert got[k] == pytest.approx(v) if isinstance(v, float) else got[k] == v, (text, k, got[k])


@pytest.mark.parametrize("text", UNSURE)
def test_unsure_returns_none(text):
    assert parse(text) is None, (text, parse(text))


def test_specs_run_through_regions_shock():
    import numpy as np
    from monsoon import regions
    state = np.ones((6, 32, 36), np.float32)
    for text, _ in CASES:
        spec = {k: v for k, v in parse(text).items() if k != "steps"}
        assert regions.shock(spec, state).shape == (6, 32, 36)
