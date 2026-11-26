"""What-if text box: an English sentence -> ShockSpec (team/CONTRACT.md section 3), offline, rules only.

parse("Warm the Bay of Bengal by 2 degrees")       -> {"name": "warm_bay", "dK": 2.0}
parse("Weaken the Arabian Sea winds by 30%")       -> {"name": "weak_arabian_wind", "factor": 0.7}
parse("Cool the area around Delhi by 3 degrees and run 15 days")
    -> {"name": "custom", "channel": "t2m", "lat": 28.6, "lon": 77.2, "radius_deg": 3.0, "amplitude": -3.0, "steps": 15}
parse("no change")                                  -> {"name": "zero"}
Anything unclear returns None, and the dashboard shows HINT.
"""

import re

from monsoon import regions

HINT = (
    'Try: "Warm the Bay of Bengal by 2 degrees", "Weaken the Arabian Sea winds by 30%", '
    '"Cool the area around Delhi by 3 degrees and run 15 days", or "no change".'
)

MAX_STEPS = 30
DEFAULT_RADIUS_DEG = 3.0
KM_PER_DEG = 111.0

# City centres (static coordinates, not weather data), rounded to 0.1 degree.
PLACES = {
    "delhi": (28.6, 77.2),
    "mumbai": (19.1, 72.9),
    "bombay": (19.1, 72.9),
    "kolkata": (22.6, 88.4),
    "calcutta": (22.6, 88.4),
    "chennai": (13.1, 80.3),
    "madras": (13.1, 80.3),
    "bengaluru": (13.0, 77.6),
    "bangalore": (13.0, 77.6),
    "hyderabad": (17.4, 78.5),
    "ahmedabad": (23.0, 72.6),
    "pune": (18.5, 73.9),
    "jaipur": (26.9, 75.8),
    "lucknow": (26.8, 80.9),
    "patna": (25.6, 85.1),
    "bhopal": (23.3, 77.4),
    "nagpur": (21.1, 79.1),
    "guwahati": (26.1, 91.7),
    "kochi": (9.9, 76.3),
    "bhubaneswar": (20.3, 85.8),
    "chandigarh": (30.7, 76.8),
    "srinagar": (34.1, 74.8),
    "goa": (15.5, 73.8),
    "thiruvananthapuram": (8.5, 76.9),
}


def _box(b):
    """(lat, lon, radius_deg) roughly covering a (lat0, lat1, lon0, lon1) box."""
    lat0, lat1, lon0, lon1 = b
    return (lat0 + lat1) / 2, (lon0 + lon1) / 2, max(lat1 - lat0, lon1 - lon0) / 2


SEAS = {
    "bay of bengal": ("bay", _box(regions.BOX_BAY_OF_BENGAL)),
    "the bay": ("bay", _box(regions.BOX_BAY_OF_BENGAL)),
    "arabian sea": ("arabian", _box(regions.BOX_ARABIAN_SEA)),
}

CHANNEL_WORDS = [  # first match wins, so "water vapour" is found before plain "water"
    ("tcwv", r"moisture|humidity|humid|water vapou?r|vapou?r"),
    ("msl", r"pressure"),
    ("wind", r"winds?|breeze"),
    ("tp", r"rain\w*|precipitation|wetter|drier|dry|downpours?"),
    ("t2m", r"temperatures?|temp|warm\w*|heat\w*|hotter|hot|cool\w*|colder|cold|chill\w*"),
]
UP = r"warm\w*|heat\w*|hotter|increase\w*|rais\w*|more|add\w*|boost\w*|strengthen\w*|stronger|wetter|higher|intensif\w*"
DOWN = (
    r"cool\w*|colder|chill\w*|decrease\w*|reduc\w*|lower\w*|less|weaken\w*|weaker|drier|cut\w*|slow\w*|"
    r"calm\w*|lessen\w*|halve\w*|drop\w*"
)
NUM = r"[+-]?\d+(?:\.\d+)?"


def _norm(text: str) -> str:
    t = text.lower().replace("−", "-").replace("–", "-").replace("°", " deg ")
    t = re.sub(r"\bminus\s+(?=\d)", "-", t)
    t = re.sub(r"\bplus\s+(?=\d)", "+", t)
    return " " + re.sub(r"\s+", " ", t).strip() + " "


def _take(pattern: str, t: str):
    """First match of pattern and the text with it blanked out (so its numbers are not read twice)."""
    m = re.search(pattern, t)
    return (m, t[: m.start()] + " " + t[m.end() :]) if m else (None, t)


def parse(text: str) -> dict | None:
    if not text or not text.strip():
        return None
    t = _norm(text)
    if re.search(r"\b(no change|no shock|nothing|zero shock|do nothing|unchanged|baseline)\b", t):
        return {"name": "zero"}

    spec = {}
    m, t = _take(r"\b(?:run|simulate|forecast|for|over)\s+(?:the next\s+|for\s+)?(\d+)\s+days?\b", t)
    if m:
        n = int(m.group(1))
        if not 1 <= n <= MAX_STEPS:
            return None
        spec["steps"] = n

    radius = None
    m, t = _take(rf"\b(?:within|radius(?: of)?|over)\s+({NUM})\s*(km|kilometres?|kilometers?|deg\w*)\b", t)
    if m:
        r = float(m.group(1))
        radius = r / KM_PER_DEG if m.group(2).startswith("k") else r
        if radius <= 0:
            return None

    where = None
    m, t = _take(rf"({NUM})\s*(?:deg\s*)?n\b[ ,]*(?:and\s+)?({NUM})\s*(?:deg\s*)?e\b", t)
    if not m:
        m, t = _take(rf"\blat(?:itude)?\s*({NUM})[ ,]*(?:and\s+)?lon(?:gitude)?\s*({NUM})", t)
    if m:
        where = ("point", (float(m.group(1)), float(m.group(2)), None))
    else:
        for name, (kind, box) in SEAS.items():
            if f" {name} " in t or (name != "the bay" and name in t):
                where = (kind, box)
                break
        if where is None:
            for name, ll in PLACES.items():
                if re.search(rf"\b{name}\b", t):
                    where = ("point", (*ll, None))
                    break
    if where is None:
        return None

    channel = next((c for c, pat in CHANNEL_WORDS if re.search(rf"\b(?:{pat})\b", t)), None)
    if channel is None:
        return None
    up, down = re.search(rf"\b(?:{UP})\b", t), re.search(rf"\b(?:{DOWN})\b", t)
    if up and down:  # "make it less hot"-style sentences are ambiguous: the earlier word wins only if clear
        direction = 1 if up.start() < down.start() else -1
        if channel == "t2m" and re.search(r"\b(warm\w*|hotter|heat\w*)\b", t) and re.search(r"\b(cool\w*|colder)\b", t):
            return None
    else:
        direction = 1 if up else -1 if down else 0

    nums = list(re.finditer(rf"(?<![\w.])({NUM})\s*(%|percent\b|per cent\b|deg\w*|k\b|kelvin\b|c\b|mm\b|hpa\b)?", t))
    amount, unit = (float(nums[0].group(1)), (nums[0].group(2) or "").strip()) if nums else (None, "")
    if len(nums) > 1:
        return None
    if amount is not None:
        signed = nums[0].group(1)[0] in "+-"
        if direction == 0:  # neutral verb ("change ... by -1.5"): the number's own sign decides
            direction = -1 if amount < 0 else 1
        elif signed and (amount < 0) == (direction > 0):
            return None  # "warm by -2": the verb and the sign disagree
        amount = abs(amount) * direction
    if re.search(r"\bhalve\w*\b", t):
        amount, unit, direction = -50.0, "%", -1

    if where[0] == "arabian" and channel == "wind":
        if amount is None:
            f = 0.6 if direction < 0 else None
        elif unit in ("%", "percent", "per cent"):
            to = re.search(r"\bto\s+[+-]?\d", t)
            f = abs(amount) / 100 if to else 1 + amount / 100
        else:
            return None
        if f is None or not 0 <= f <= 3:
            return None
        return {"name": "weak_arabian_wind", "factor": round(f, 4), **spec}

    if where[0] == "bay" and channel == "t2m" and unit not in ("%", "percent", "per cent"):
        if direction == 0:
            return None
        return {"name": "warm_bay", "dK": 3.0 if amount is None else amount, **spec}

    # everything else is a custom bump: it needs a clear direction, a number and an additive unit
    if channel == "wind" or amount is None or unit in ("%", "percent", "per cent") or direction == 0:
        return None
    if channel == "msl" and unit not in ("hpa", ""):
        return None
    amp = amount * 100.0 if channel == "msl" else amount  # hPa in the sentence, Pa in the spec
    lat, lon, r0 = where[1]
    return {
        "name": "custom",
        "channel": channel,
        "lat": float(lat),
        "lon": float(lon),
        "radius_deg": float(radius or r0 or DEFAULT_RADIUS_DEG),
        "amplitude": float(amp),
        **spec,
    }
