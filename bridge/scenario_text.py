"""Decision lab "Describe in words": an English sentence -> city edits, rain and duration for /api/scenario/run.

Offline regex rules ported from our India Climate Twin (twin/scenario.py parse_rules, same hackathon). Its language
model path is not ported: it needed internet (D26). The sentence is split into clauses (and / then / commas), and
each clause is read on its own, so a word in one clause ("less", "early", "10 days") never changes another.

rules(text)       -> edits in the earlier twin's format (land edits, {"target": "forcing"}, {"target": "unsupported"})
to_lab(edits, ..) -> {"edits", "labels", "rain_mm", "duration_h", "rejected"}: what the Lab can run, and a plain
                     English reason for everything it cannot (it asks instead of guessing).
"""

import re
from collections.abc import Callable

from bridge.engines.config import BBOX

_NUMRX = r"(\d+(?:\.\d+)?)"
_UNSUPPORTED = {
    "earthquake": r"\bearthquake",
    "tsunami": r"\btsunami",
    "volcano": r"\bvolcan",
    "cloud seeding": r"\bcloud\s*seed",
    "landslide prediction": r"\blandslide",
}
_CLAUSE = re.compile(r"\b(?:and|then|plus|also|but)\b|[,;!?]|\.(?!\d)")
_STOP = {
    "if",
    "what",
    "we",
    "the",
    "a",
    "an",
    "fill",
    "filled",
    "remove",
    "removed",
    "do",
    "all",
    "is",
    "this",
    "that",
    "in",
    "on",
    "at",
    "near",
    "plant",
    "trees",
    "tree",
    "build",
    "factory",
    "new",
    "already",
    "city",
    "area",
    "here",
    "lake",
    "to",
    "of",
    "with",
    "over",
    "by",
    "narrow",
    "narrower",
    "widen",
    "wider",
    "make",
    "raise",
    "lower",
    "add",
    "drain",
    "drains",
}
_LAKE = r"(?:lakes?|tanks?)"
_DRAIN = r"(?:drains?|storm[\s-]*water\s+drains?|swd)"

# Ranges the Lab accepts (dashboard Scenario model and the land edits)
RAIN_MAX_MM, HOURS_MIN, HOURS_MAX = 1000.0, 1.0, 240.0
RANGES = {"pct": (0, 100), "ndvi_add": (0, 1), "albedo_add": (0, 1), "area_ha": (0, float("inf"))}
WEATHER_HINT = "The lab changes the city, not the weather. Use the what-if box on the Twin page for this"
SMOKE_HINT = "Fires outside Bengaluru are on the Smoke page; in the lab, draw the burned area on the map"


def _name(words: str) -> str | None:
    """Clean a captured place name: drop verbs/fillers, keep at most 3 words."""
    w = [x for x in re.findall(r"[a-z][a-z.'-]*", words) if x not in _STOP]
    return " ".join(w[-3:]).title() if w else None


def _place(c: str) -> str | None:
    m = re.search(r"\b(?:in|at|near)\s+((?:[a-z][a-z.'-]*\s*){1,3})", c)
    return _name(m.group(1)) if m else None


def city_box() -> dict:
    """The Bengaluru box as a GeoJSON polygon ("all drains", "citywide")."""
    x0, y0, x1, y1 = BBOX["blr"]
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


def _clause_edits(c: str) -> list[dict]:
    out = []
    num = lambda pat: re.search(pat, c)  # noqa: E731
    lake = re.search(r"((?:[a-z][a-z.'-]*\s+){0,3})" + _LAKE + r"\b", c)
    lake_full = re.search(_LAKE + r"[^.]{0,25}?\b(?:already\s+full|full\b|overflow\w*)", c)
    factory = re.search(r"\b(?:factory|factories)\b", c)
    if lake_full:
        out.append({"target": "forcing", "var": "lake_fill", "op": "set", "value": 1.0})
    elif factory:
        e = {"type": "build", "kind": "factory"}
        if lake and _name(lake.group(1)):
            e["where"] = {"type": "lake", "name": _name(lake.group(1))}
        elif _place(c):
            e["where"] = {"type": "ward", "name": _place(c)}
        out.append(e)
    elif lake and re.search(r"\b(?:fill\w*|remove\w*|encroach\w*|build\w*|concrete)\b", c):
        name = _name(lake.group(1)) or _name(c[lake.end() : lake.end() + 30])
        if name:
            out.append({"type": "remove_lake", "name": name, "replace_with": "built"})
    d = re.search(_DRAIN, c)
    pct = num(_NUMRX + r"\s*(?:%|percent)")
    if d and pct:
        kind = "widen_drain" if re.search(r"\b(?:widen\w*|wider)\b", c) else "narrow_drain"
        e = {"type": kind, "pct": float(pct.group(1))}
        named = _name(c[: d.start()])
        if re.search(r"\b(?:all|every|citywide|city\s*wide)\b", c):
            e["geom"] = city_box()
        elif named:
            e["name"] = named
        out.append(e)  # no name, no "all": to_lab asks which drain
    conc = num(_NUMRX + r"\s*%\s*(?:extra\s+|more\s+)?(?:concrete|imperv\w*|built|cement)\b")
    if conc and not d:
        out.append({"type": "add_impervious", "pct": float(conc.group(1))})
    if re.search(r"\b(?:trees?|greenery|plantation)\b", c) and re.search(r"\b(?:plant\w*|add\w*)\b", c):
        e = {"type": "plant_trees", "ndvi_add": 0.3}
        if _place(c):
            e["where"] = {"type": "ward", "name": _place(c)}
        out.append(e)
    if re.search(r"\b(?:cool\s*roofs?|white\s*roofs?)\b", c):
        out.append({"type": "cool_roof", "albedo_add": 0.3})
    r = num(_NUMRX + r"\s*mm\b")
    if r and not re.search(r"\bmonsoon\b", c):
        e = {"target": "forcing", "var": "rain", "op": "set", "value": float(r.group(1))}
        days = num(_NUMRX + r"\s*days?\b")
        hours = num(_NUMRX + r"\s*(?:hours?|hrs?|h)\b")
        if days:
            e["when"] = {"days": float(days.group(1))}
            if re.search(r"(?:per\s*day|daily|/\s*day|mm/day)", c):
                e["unit"] = "mm/day"
        elif hours:
            e["when"] = {"hours": float(hours.group(1))}
        out.append(e)
    t = re.search(r"\b(?:temperature|temp)\b", c)
    deg = num(r"([+-]?\d+(?:\.\d+)?)\s*(?:degree|deg|°|c\b)")
    if t and deg:
        v = float(deg.group(1))
        if v > 0 and re.search(r"\b(?:decrease\w*|reduce\w*|lower\w*|cool\w*|less)\b", c):
            v = -v
        out.append({"target": "forcing", "var": "tmax", "op": "add", "value": v})
    m = re.search(r"\bmonsoon\b", c) and num(_NUMRX + r"\s*(days?|weeks?)\b")
    if m:
        k = float(m.group(1)) * (7 if m.group(2).startswith("week") else 1)
        early = re.search(r"\b(?:early|earlier)\b", c)
        out.append({"target": "forcing", "var": "monsoon_onset", "op": "shift_days", "value": -k if early else k})
    ha = num(_NUMRX + r"\s*(?:hectare|hectares|ha)\b")
    if re.search(r"\b(?:stubble|crop[\s-]*(?:residue|fires?|burn\w*))\b", c):
        chg = num(_NUMRX + r"\s*%\s*(less|fewer|reduce\w*|more|increase\w*)")
        if chg:
            sign = -1 if re.match(r"less|fewer|reduce", chg.group(2)) else 1
            out.append({"type": "scale_fires", "factor": max(0.0, 1 + sign * float(chg.group(1)) / 100)})
        else:
            e = {"type": "burn", "fuel": "rice_straw", "where": {"type": "state", "name": _place(c) or "Punjab"}}
            if ha:
                e["area_ha"] = float(ha.group(1))
            out.append(e)
    elif re.search(r"\b(?:forest|jungle)\b", c) and re.search(r"\b(?:fires?|burn\w*)\b", c):
        e = {"type": "burn", "fuel": "forest", "where": {"type": "state", "name": _place(c) or "Uttarakhand"}}
        if ha:
            e["area_ha"] = float(ha.group(1))
        out.append(e)
    return out


def rules(text: str) -> list[dict]:
    """English what-if -> edits (the earlier twin's format). Offline, regex only."""
    t = " " + text.lower().replace("°", " degree ") + " "
    edits = [{"target": "unsupported", "what": what} for what, pat in _UNSUPPORTED.items() if re.search(pat, t)]
    for c in _CLAUSE.split(t):
        if c and c.strip():
            edits += _clause_edits(" " + c.strip() + " ")
    return edits


def _label(e: dict, place: str | None) -> str:
    t, at = e["type"], f" in {place}" if place else ""
    if t == "remove_lake":
        return f"Fill {e['name']} lake"
    if t in ("narrow_drain", "widen_drain"):
        which = e.get("name") or "all drains"
        return f"{which.title() if e.get('name') else 'All drains'}: {e['pct']:g}% {t.split('_')[0]}er"
    if t == "add_impervious":
        return f"{e['pct']:g}% more concrete on open ground"
    if t == "plant_trees":
        return f"Trees{at}, greenness +{e['ndvi_add']:g}"
    if t == "cool_roof":
        return f"Cool roofs, albedo +{e['albedo_add']:g}"
    if t == "build":
        return f"{e['kind'].title()}{at}"
    return f"Fire{at}"


def to_lab(edits: list[dict], named: Callable[[str, str], bool], place: Callable[[str], dict | None]) -> dict:
    """Edits from rules() -> what the Lab runs. named(kind, name): is there a lake/drain with that name.
    place(name): a GeoJSON geometry for a place in the city, or None. Never guesses: anything unclear is rejected
    with the question to ask."""
    out = {"edits": [], "labels": [], "rain_mm": None, "duration_h": None, "rejected": []}

    def no(e, why):
        out["rejected"].append({"edit": e, "reason": why})

    for e in edits:
        if e.get("target") == "unsupported":
            no(e, f"This twin does not model: {e['what']}")
            continue
        if e.get("target") == "forcing":
            if e["var"] == "rain":
                when = e.get("when") or {}
                days, hours = when.get("days"), when.get("hours")
                total = e["value"] * days if days and e.get("unit") == "mm/day" else e["value"]
                dur = days * 24 if days else hours
                if not 0 <= total <= RAIN_MAX_MM or (dur is not None and not HOURS_MIN <= dur <= HOURS_MAX):
                    no(e, f"Rain must be 0-{RAIN_MAX_MM:g} mm over {HOURS_MIN:g}-{HOURS_MAX:g} hours")
                    continue
                out["rain_mm"], out["duration_h"] = total, dur if dur is not None else out["duration_h"]
            elif e["var"] == "lake_fill":
                no(e, "Lake level is a setting on the Flood page; the lab starts from today's lakes")
            else:
                no(e, WEATHER_HINT)
            continue
        t = e["type"]
        bad = [k for k, (lo, hi) in RANGES.items() if k in e and not lo <= e[k] <= hi]
        if bad:
            no(e, f"{bad[0]} must be between {RANGES[bad[0]][0]} and {RANGES[bad[0]][1]}")
            continue
        if t == "scale_fires":
            no(e, SMOKE_HINT)
            continue
        if t == "remove_lake" and not named("lake", e["name"]):
            no(e, f"No lake called '{e['name']}' in the city layers; click the lake on the map")
            continue
        if t in ("narrow_drain", "widen_drain") and "geom" not in e:
            if not e.get("name"):
                no(e, "Which drain? Click it on the map, or say 'all drains'")
                continue
            if not named("drain", e["name"]):
                no(e, f"No drain called '{e['name']}'; click it on the map")
                continue
        where = (e.get("where") or {}).get("name")
        if t in ("build", "plant_trees", "burn"):
            geom = place(where) if where else None
            if geom is None:
                hint = SMOKE_HINT if t == "burn" else "Draw the area on the map"
                no(e, f"Could not find '{where}' in the city. {hint}" if where else f"Where? {hint}")
                continue
            e = {k: v for k, v in e.items() if k != "where"} | {"geom": geom}
        out["edits"].append({k: v for k, v in e.items() if k != "target"})
        out["labels"].append(_label(e, where))
    return out
