"""Open-ended what-if: validate edits, apply forcing, run the impact engines, compare runs.

Edits (see CONTRACT.md):
  forcing: {"target": "forcing", "var", "op", "value", "unit"?, "where"?, "when"?: {"days"|"hours"}}
  land:    {"type": <LAND type>, ...}  (twin.land.apply_edits; "where": {"type", "name"} for named places)
  unsupported: {"target": "unsupported", "what": "..."} -> always rejected with a reason.
"""
import copy
import json
import math
import re

import numpy as np
import pandas as pd

FORCING_VARS = {"rain", "tmax", "tmin", "rh", "wind_speed", "wind_dir", "blh", "monsoon_onset", "lake_fill"}
OPS = {"set", "add", "mul", "shift_days"}
TEMP_VARS = {"tmax", "tmin", "rh"}

# type -> {field: (lo, hi, required)}
LAND = {
    "add_impervious": {"pct": (0, 100, True)},
    "build": {"pm25_kg_h": (0, math.inf, False)},
    "remove_lake": {},
    "narrow_drain": {"pct": (0, 100, True)},
    "widen_drain": {"pct": (0, 100, True)},
    "plant_trees": {"ndvi_add": (0, 1, False)},
    "burn": {"area_ha": (0, math.inf, False)},
    "cool_roof": {"albedo_add": (0, 1, True)},
    "scale_fires": {"factor": (0, math.inf, True)},  # parali/fires x factor; handled here, not in land
}
BUILD_KINDS = {"residential", "factory", "road"}
FUELS = {"rice_straw", "forest"}  # twin.smoke.PRESETS keys
NEEDS_PLACE = {"build", "plant_trees", "burn"}
NEEDS_ID = {"remove_lake", "narrow_drain", "widen_drain"}

# Coverage matrix (Readme "What-if"): which land edit types drive which engine.
FLOOD_LAND = {"add_impervious", "build", "remove_lake", "narrow_drain", "widen_drain", "plant_trees", "burn"}
HEAT_LAND = {"add_impervious", "build", "remove_lake", "plant_trees", "burn", "cool_roof"}
VEG_LAND = {"add_impervious", "build", "plant_trees", "burn"}

SCALE_NOTE = ("Itne chhote land badlaav se baarish/temperature input nahi badalta; "
              "asar flood/garmi/hariyali pe dikh raha hai.")


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return None
    return float(x)


def _check(e):
    """Return (clean_edit, None) or (None, reason)."""
    from shapely.geometry import shape
    from shapely.geometry.base import BaseGeometry

    e = {k: v for k, v in e.items() if v is not None and k != "rejected"}
    if e.get("target") == "unsupported":
        return None, f"Ye twin ye model nahi karta: {e.get('what', '?')}"
    if e.get("geom") is not None and not isinstance(e["geom"], BaseGeometry):
        try:
            e["geom"] = shape(e["geom"])
        except Exception:
            return None, "geom samajh nahi aaya (shapely ya GeoJSON chahiye)"

    if e.get("target") == "forcing":
        var, op, v = e.get("var"), e.get("op"), _num(e.get("value"))
        if var not in FORCING_VARS:
            return None, f"Ye twin ye model nahi karta: {var}"
        if op not in OPS:
            return None, f"Operation '{op}' nahi chalega (set/add/mul/shift_days)"
        if v is None:
            return None, f"{var}: value number honi chahiye"
        if (var == "monsoon_onset") != (op == "shift_days"):
            return None, "monsoon_onset sirf shift_days se badlega, aur shift_days sirf monsoon_onset pe"
        if op == "mul" and (var in {"tmax", "tmin", "wind_dir"} or v < 0):
            return None, f"{var} ko {v} se multiply nahi kar sakte; add use karo ya positive factor do"
        if op == "set" and var in {"rain", "wind_speed"} and v < 0:
            return None, f"{var} negative set nahi ho sakta ({v})"
        if op == "set" and var == "rh" and not 0 <= v <= 100:
            return None, f"rh 0–100 % ke beech hona chahiye ({v})"
        if op == "set" and var == "blh" and v <= 0:
            return None, f"blh positive (m) hona chahiye ({v})"
        for k in ("days", "hours"):
            w = (e.get("when") or {}).get(k)
            if w is not None and not (_num(w) or 0) > 0:
                return None, f"when.{k} positive hona chahiye ({w})"
        e["value"] = v
        return e, None

    t = e.get("type")
    if t is None:
        return None, "Edit samajh nahi aaya: 'target' ya 'type' chahiye"
    if t not in LAND:
        return None, f"Ye twin ye model nahi karta: {t}"
    for field, (lo, hi, req) in LAND[t].items():
        if field not in e:
            if req:
                return None, f"{t}: '{field}' chahiye"
            continue
        v = _num(e[field])
        if v is None or not lo <= v <= hi:
            return None, f"{t}: {field} {lo}–{hi} ke beech hona chahiye ({e[field]})"
        e[field] = v
    if t == "build" and e.get("kind") not in BUILD_KINDS:
        return None, f"build: kind residential/factory/road mein se ho ({e.get('kind')})"
    if t == "burn" and "fuel" in e and e["fuel"] not in FUELS:
        return None, f"burn: fuel {sorted(FUELS)} mein se ho ({e['fuel']})"
    has_place = "geom" in e or (e.get("where") or {}).get("name")
    if t in NEEDS_PLACE and not has_place:
        return None, f"{t}: jagah batao — map pe area banao (geom missing)"
    if t == "burn" and "geom" not in e and "area_ha" not in e:  # a named region is not the burnt area
        return None, "burn: kitne hectare jale? area_ha batao (ya map pe area banao)"
    if t in NEEDS_ID and not ("id" in e or "name" in e or (t != "remove_lake" and "geom" in e)):
        return None, f"{t}: kaunsa? id ya name do"
    e.pop("target", None)
    return e, None


def validate(edits):
    """-> (ok edits with shapely geoms, [(edit, reason)])."""
    ok, rejected = [], []
    for e in edits:
        clean, reason = _check(e) if isinstance(e, dict) else (None, "Edit dict hona chahiye")
        if clean is None:
            rejected.append((e, reason))
        else:
            ok.append(clean)
    return ok, rejected


def _op(x, op, v):
    return v if op == "set" else x + v if op == "add" else x * v


def apply_forcing(edits, forcing: dict) -> dict:
    """Apply validated forcing edits to a copy of `forcing`. Problems go to out["notes"]."""
    out = copy.deepcopy(forcing)
    notes = out.setdefault("notes", [])
    season = out.get("season")  # optional daily series for crops: rain, tmax, tmin arrays
    for e in edits:
        var, op, v, when = e["var"], e["op"], e["value"], e.get("when") or {}
        if e.get("where"):
            # shortcut: city forcing is one value for the whole area; upgrade when forcing becomes gridded
            notes.append(f"{var}: 'where' {e['where']} poore area pe lagaya (forcing ek hi value hai)")
        if var == "monsoon_onset":
            k = int(round(v))
            out["monsoon_onset_shift_days"] = out.get("monsoon_onset_shift_days", 0) + k
            if season is not None and k:
                r = np.asarray(season["rain"], float)
                k = max(-len(r), min(k, len(r)))
                season["rain"] = (np.concatenate([np.zeros(k), r[:len(r) - k]]) if k > 0
                                  else np.concatenate([r[-k:], np.zeros(-k)]))
            continue
        if var == "rain":
            days = when.get("days")
            if when.get("hours") or days:
                out["duration_h"] = float(when.get("hours") or days * 24)
            if op == "set" and e.get("unit") == "mm/day" and days:
                v = v * days  # rain_mm is the event total
        if var in {"wind_speed", "wind_dir"}:
            wind = out.get("wind")
            if not isinstance(wind, dict):
                # shortcut: edits only on {"speed","dir_deg"} wind; add u10/v10 Dataset support if needed
                notes.append(f"{var}: wind dict {{speed, dir_deg}} chahiye, edit nahi laga")
                continue
            key = "speed" if var == "wind_speed" else "dir_deg"
            if op != "set" and key not in wind:
                notes.append(f"{var}: base value nahi hai, {op} nahi laga")
                continue
            wind[key] = _op(wind.get(key), op, v)
            wind[key] = wind[key] % 360 if key == "dir_deg" else max(wind[key], 0.0)
            continue
        key = {"rain": "rain_mm"}.get(var, var)
        if op != "set" and key not in out:
            notes.append(f"{var}: base value nahi hai, {op} nahi laga")
            continue
        lo, hi = {"rain": (0, np.inf), "rh": (0, 100), "blh": (10, np.inf), "lake_fill": (0, 1)}.get(var, (-np.inf, np.inf))
        val = np.clip(_op(np.asarray(out.get(key, 0.0), float), op, v), lo, hi)
        out[key] = float(val) if np.ndim(val) == 0 else val
        if season is not None and var in season and not (var == "rain" and op in ("set", "add")):  # rain set/add = event total; only "mul" rescales the season
            arr = np.asarray(season[var], float)
            season[var] = np.clip(np.broadcast_to(_op(arr, op, v), arr.shape).astype(float), lo, hi)
    return out


def _burn_sources(burns, notes):
    """Burn edits (polygon + fuel) -> smoke sources at the polygon centroid. land.apply_edits adds only factory sources."""
    import geopandas as gpd

    from twin import smoke

    out = []
    for e in burns:
        if "fuel" not in e:
            notes.append("burn: smoke ke liye fuel batao (rice_straw/forest)")
            continue
        area = e.get("area_ha")
        if area is None:
            g = gpd.GeoSeries([e["geom"]], crs="EPSG:4326")
            area = float(g.to_crs(g.estimate_utm_crs()).area.iloc[0]) / 1e4
        total = smoke.fire_emission_kg(area, **smoke.PRESETS[e["fuel"]])
        pts = _spread_points(e["geom"])
        out += [{"lon": x, "lat": y, "pm25_kg": total / len(pts), "start_h": 0, "duration_h": 1} for x, y in pts]
    return out


def _site(geom, area_ha):
    """Square of `area_ha` centred on a point guaranteed inside `geom` (lat/lon degrees, local metres scale)."""
    from shapely.geometry import box

    p = geom.representative_point()
    half = math.sqrt(area_ha * 1e4) / 2
    dx, dy = half / (111_320 * math.cos(math.radians(p.y))), half / 110_574
    return box(p.x - dx, p.y - dy, p.x + dx, p.y + dy)


def _spread_points(geom, step_deg=0.1):
    """Centroid for small areas; a regular 0.1° grid inside big ones (e.g. a whole state).

    shortcut: uniform spread over the polygon; use FIRMS points (scale_fires) for real fire locations.
    """
    from shapely.geometry import Point

    x0, y0, x1, y1 = geom.bounds
    if max(x1 - x0, y1 - y0) < 2 * step_deg:
        c = geom.centroid
        return [(c.x, c.y)]
    pts = [(x, y) for x in np.arange(x0 + step_deg / 2, x1, step_deg) for y in np.arange(y0 + step_deg / 2, y1, step_deg)
           if geom.contains(Point(x, y))]
    return pts or [(geom.centroid.x, geom.centroid.y)]


def run(edits, base: dict) -> dict:
    """Validate -> forcing + land edits -> engines per coverage matrix.

    base = {"layers": Layers, "hydro": Hydro|None, "forcing": dict, "fires": list|None,
            optional "bbox" (smoke domain, default = layers extent), "ensemble_n" (default 30)}.
    Empty edits = baseline: flood runs if forcing has rain, smoke if fires are given.
    """
    from twin import land

    ok, rejected = validate(edits)
    f_edits = [e for e in ok if e.get("target") == "forcing"]
    l_edits = [e for e in ok if "type" in e]
    notes = []
    for e in [e for e in l_edits if e["type"] in NEEDS_PLACE and "geom" not in e]:
        name = e["where"]["name"]
        geom, src = land.resolve_place(name, base.get("layers"), kind=e["where"].get("type"))
        if geom is None:
            notes.append(f"{e['type']} '{name}': ye jagah nahi mili — map pe polygon banao")
            l_edits.remove(e)
            continue
        if e["type"] == "build":  # a named place is a ward or a lake, not a building: put a ~2 ha site in it
            geom = _site(geom, 2.0)
            src += " (2 ha site inside it)"
        e["geom"] = geom
        notes.append(f"'{name}' → {src}")
    fvars = {e["var"] for e in f_edits}
    ltypes = {e["type"] for e in l_edits}

    forcing = apply_forcing(f_edits, base.get("forcing") or {})
    notes += forcing.pop("notes")
    before = base["layers"]
    to_land = [e for e in l_edits if e["type"] != "scale_fires"]
    after = before
    for e in to_land:  # one bad edit (e.g. a lake name that does not exist) is rejected, not fatal
        try:
            after, land_notes = land.apply_edits(after, [e])
            notes += list(land_notes)
        except ValueError as err:
            rejected.append((e, str(err)))
            l_edits.remove(e)
    if l_edits and not f_edits:
        notes.append(SCALE_NOTE)

    res = {"layers": after, "forcing": forcing, "notes": notes, "rejected": rejected, "engines_run": [],
           "flood": None, "smoke": None, "heat": None, "vegetation": None}
    baseline = not ok

    if baseline or fvars & {"rain", "monsoon_onset", "lake_fill"} or ltypes & FLOOD_LAND:
        if "rain_mm" in forcing and "duration_h" in forcing:
            res["flood"] = _flood(after, base, forcing)
            res["engines_run"].append("flood")
        elif not baseline:
            notes.append("Baarish (rain_mm, duration_h) input nahi hai; flood nahi chala")

    fires = list(base.get("fires") or [])
    factory = any(e["type"] == "build" and e["kind"] == "factory" for e in l_edits)
    if fires or factory or fvars & {"wind_speed", "wind_dir", "blh"} or ltypes & {"burn", "scale_fires"}:
        res["smoke"] = _smoke(after, base, forcing, l_edits, fires, notes)
        if res["smoke"] is not None:
            res["engines_run"].append("smoke")

    if fvars & (TEMP_VARS | {"monsoon_onset"}) or ltypes & HEAT_LAND:
        res["heat"] = _heat(before, after, forcing, bool(ltypes & HEAT_LAND))
        res["engines_run"].append("heat")

    if fvars & (TEMP_VARS | {"rain", "monsoon_onset"}) or ltypes & VEG_LAND:
        res["vegetation"] = _vegetation(before, after, forcing, bool(ltypes & VEG_LAND))
        res["engines_run"].append("vegetation")
    return res


def _flood(layers, base, forcing):
    from twin import flood, risk

    hydro = base.get("hydro") or flood.prepare(layers)
    rain, dur = forcing["rain_mm"], forcing["duration_h"]
    fill = float(forcing.get("lake_fill", 0.0))
    depth = flood.run(layers, hydro, rain, dur, lake_fill=fill)
    prob, mean = risk.ensemble(flood.run, n=base.get("ensemble_n", 30), layers=layers, hydro=hydro,
                               rain_mm=rain, duration_h=dur, lake_fill=fill)
    hot = risk.hotspot_clusters(prob, layers)
    return {"depth": depth, "prob": prob, "mean_depth": mean,
            "assets": risk.assets_at_risk(prob, depth, layers), "hotspots": hot,
            "flooded_ha": float(np.nansum(depth > flood.HOTSPOT_DEPTH_M)) * layers.cell_area_m2 / 1e4,
            "exposure": risk.exposure(mean, layers, prob=prob),
            "rain_mm": rain, "duration_h": dur, "lake_fill": fill}


def _smoke(layers, base, forcing, l_edits, fires, notes):
    from rasterio.transform import array_bounds

    from twin import smoke

    for e in l_edits:
        if e["type"] == "scale_fires":
            fires = [{**s, **{k: s[k] * e["factor"] for k in ("pm25_kg", "pm25_kg_h") if k in s}} for s in fires]
    sources = fires + list(layers.sources or []) + _burn_sources([e for e in l_edits if e["type"] == "burn"], notes)
    if not sources:
        notes.append("Koi aag/factory source nahi; smoke nahi chala")
        return None
    if forcing.get("wind") is None or forcing.get("blh") is None:
        notes.append("Hawa (wind) / BLH input nahi; smoke nahi chala")
        return None
    h, w = layers.dem.shape
    bbox = base.get("bbox") or array_bounds(h, w, layers.transform)
    pm = smoke.run(sources, forcing["wind"], forcing["blh"], bbox)
    return {"pm25": pm, "max_pm25": float(pm.max()), "sources": sources}


def _heat(before, after, forcing, land_changed):
    from twin import heat

    out = {}
    air = 0.0
    if land_changed:
        out["lst_delta"] = heat.lst_delta(before, after, heat.current_coefs())
        out["air_delta"] = air = heat.air_delta(out["lst_delta"], math.sqrt(after.cell_area_m2))
    if "tmax" in forcing:
        t = forcing["tmax"] + air
        if "rh" in forcing:
            out["heat_index"] = heat.heat_index(t, forcing["rh"])
        if "tmax_normal" in forcing:
            out["heatwave"] = heat.heatwave(t, forcing["tmax_normal"])
    return out


def _vegetation(before, after, forcing, land_changed):
    from twin import vegetation

    out = {}
    if land_changed:
        out["ndvi_delta"] = after.ndvi - before.ndvi
    if "rh" in forcing and "tmax" in forcing:
        out["fire_danger"] = vegetation.angstrom_index(forcing["rh"], forcing["tmax"])
    if "season" in forcing:  # {"rain","tmax","tmin","lat_deg","doy0","crop"} daily series
        out["crop"] = vegetation.crop_season(**forcing["season"])
    return out


def _metrics(r):
    fl, sm, ht = r.get("flood") or {}, r.get("smoke") or {}, r.get("heat") or {}
    lst = ht.get("lst_delta")
    return {"flooded_ha": fl.get("flooded_ha", np.nan),
            "hotspots": len(fl["hotspots"]) if "hotspots" in fl else np.nan,
            "mean_lst_delta_c": float(np.nanmean(lst)) if lst is not None else np.nan,
            "max_pm25": sm.get("max_pm25", np.nan)}


def compare(run_a, run_b) -> dict:
    """B minus A: diff maps (where both runs have the layer) + summary table."""
    maps = {}
    for eng, key in [("flood", "depth"), ("flood", "prob"), ("heat", "lst_delta"),
                     ("vegetation", "ndvi_delta"), ("smoke", "pm25")]:
        a, b = (run_a.get(eng) or {}).get(key), (run_b.get(eng) or {}).get(key)
        if key == "pm25" and a is not None and b is not None:
            a, b = np.asarray(a.max("time")), np.asarray(b.max("time"))
        if key in ("lst_delta", "ndvi_delta"):  # deltas vs own baseline; missing = no change
            a = np.zeros_like(b) if a is None and b is not None else a
            b = np.zeros_like(a) if b is None and a is not None else b
        if a is not None and b is not None and np.shape(a) == np.shape(b):
            maps[f"{eng}_{key}"] = np.asarray(b, float) - np.asarray(a, float)
    ma, mb = _metrics(run_a), _metrics(run_b)
    table = pd.DataFrame({"A": ma, "B": mb})
    table["delta"] = table["B"] - table["A"]
    return {"maps": maps, "table": table.rename_axis("metric").reset_index()}


# ---------------- natural language -> edits (LLM translates only) ----------------

# Model routing (cost): a one-change sentence goes to Haiku; several changes, long text, or a Haiku answer that
# fails validation goes to Opus. Typical cost per call: Haiku ~$0.001, Opus ~$0.02-0.04.
MODEL_SIMPLE = "claude-haiku-5-5"
MODEL_COMPLEX = "claude-opus-5-5"
MODEL = MODEL_COMPLEX  # kept for callers that read it
_JOINERS = re.compile(r"\b(aur|and|phir|then|saath|plus|also|bhi|agar|if|jab|when|but|lekin)\b|[,;]", re.IGNORECASE)
# rejections that mean "ask the user", not "the model misread": no escalation for these
_ASK_USER = ("geom missing", "kaunsa?", "model nahi karta")


def _null(s):
    return {"anyOf": [s, {"type": "null"}]}


_NUM, _STR = _null({"type": "number"}), _null({"type": "string"})
EDIT_SCHEMA = {
    "type": "object",
    "properties": {"edits": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "target": {"type": "string", "enum": ["forcing", "land", "unsupported"]},
            "var": _null({"type": "string", "enum": sorted(FORCING_VARS)}),
            "op": _null({"type": "string", "enum": sorted(OPS)}),
            "value": _NUM,
            "unit": _null({"type": "string", "enum": ["mm", "mm/day"]}),
            "type": _null({"type": "string", "enum": sorted(LAND)}),
            "kind": _null({"type": "string", "enum": sorted(BUILD_KINDS)}),
            "id": _null({"type": "integer"}),
            "name": _STR,
            "replace_with": _STR,
            "fuel": _null({"type": "string", "enum": sorted(FUELS)}),
            **{k: _NUM for k in ("pct", "ndvi_add", "albedo_add", "pm25_kg_h", "area_ha", "factor")},
            "where": _null({"type": "object", "properties": {"type": _STR, "name": _STR},
                            "required": ["type", "name"], "additionalProperties": False}),
            "when": _null({"type": "object", "properties": {"days": _NUM, "hours": _NUM},
                           "required": ["days", "hours"], "additionalProperties": False}),
            "what": _STR,
            "geom": {"type": "null"},
        },
        "required": ["target", "var", "op", "value", "unit", "type", "kind", "id", "name", "replace_with", "fuel",
                     "pct", "ndvi_add", "albedo_add", "pm25_kg_h", "area_ha", "factor", "where", "when", "what",
                     "geom"],
        "additionalProperties": False,
    }}},
    "required": ["edits"],
    "additionalProperties": False,
}

SYSTEM = """You translate a what-if request (Hinglish or English) for an India climate digital twin into structured edits.
You only translate. Never compute, estimate or invent numbers: copy numbers the user said; leave a field null if the user gave none.
Leave every field that does not apply as null. geom is always null: the map UI supplies geometry.

Edit kinds:
- target "forcing": weather input. var one of rain (mm), tmax/tmin (°C), rh (%), wind_speed (m/s), wind_dir (deg, from),
  blh (m), monsoon_onset. op: set (=), add (+/-), mul (x factor; "50% zyada" = mul 1.5), shift_days (monsoon_onset only;
  late = positive days). when: {"days"} or {"hours"} for duration. unit "mm/day" only if the user said per day / roz.
  Place names go in where {"type": "district"|"state"|"city"|"ward"|..., "name": ...}.
- target "land": type is one of
  add_impervious {pct}; build {kind residential|factory|road, pm25_kg_h for factory}; remove_lake {name or id, replace_with};
  narrow_drain / widen_drain {name or id, pct}; plant_trees {ndvi_add}; burn {area_ha, fuel rice_straw|forest};
  cool_roof {albedo_add}; scale_fires {factor} (all existing fires x factor, e.g. "parali 50% kam" = 0.5).
  Lake/drain names go in name; other places in where {"type", "name"}. Unknown place ("is area", "yahan") -> where null.
- target "unsupported": anything no engine models (earthquake, cloud seeding, tsunami...) -> what = short description.

Examples:
"Bellandur jheel bhar do aur 3 din 150 mm baarish" ->
  {target land, type remove_lake, name "Bellandur", replace_with "built"},
  {target forcing, var rain, op set, value 150, when {days 3}}
"naala 30% patla karo" -> {target land, type narrow_drain, pct 30} (name null: UI will ask which drain)
"Punjab mein 10000 hectare parali jalao" -> {target land, type burn, area_ha 10000, fuel rice_straw, where {type state, name "Punjab"}}
"is area mein ped lagao" -> {target land, type plant_trees, where null}
"temperature 2 degree badhao" -> {target forcing, var tmax, op add, value 2}
"monsoon 2 hafte late" -> {target forcing, var monsoon_onset, op shift_days, value 14}
"bhukamp aaye to?" -> {target unsupported, what "earthquake"}"""


def _drop_nulls(d):
    out = {}
    for k, v in d.items():
        v = _drop_nulls(v) if isinstance(v, dict) else v
        if v is not None and v != {}:
            out[k] = v
    return out


def is_complex(text: str) -> bool:
    """Several clauses or long text -> the bigger model straight away."""
    return len(text) > 160 or len(_JOINERS.findall(text)) >= 2


def _ask(client, model, text):
    """One structured-output call. Returns parsed edit dicts, or None if the model refused / ran out / broke JSON."""
    kw = dict(model=model, max_tokens=16000, system=SYSTEM, messages=[{"role": "user", "content": text}],
              output_config={"effort": "low" if model == MODEL_SIMPLE else "medium",
                             "format": {"type": "json_schema", "schema": EDIT_SCHEMA}})
    if model == MODEL_COMPLEX:  # server-side refusal fallback exists for Opus; Haiku escalates to Opus instead
        resp = client.beta.messages.create(**kw, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    else:
        resp = client.messages.create(**kw)
    if resp.stop_reason in ("refusal", "max_tokens"):
        return None
    try:
        raw = json.loads(next(b.text for b in resp.content if b.type == "text"))["edits"]
    except (StopIteration, json.JSONDecodeError, KeyError, TypeError):
        return None
    edits = [_drop_nulls(e) for e in raw]
    for e in edits:
        if e.get("target") == "land":
            e.pop("target")
    return edits


_NUMRX = r"(\d+(?:\.\d+)?)"
_UNSUPPORTED = {"earthquake": r"\b(?:earthquake|bhukamp|bhookamp)", "tsunami": r"\btsunami", "volcano": r"\b(?:volcan|jwalamukhi)",
                "cloud seeding": r"\bcloud\s*seed", "landslide prediction": r"\b(?:landslide|bhuskhalan)"}
_CLAUSE = re.compile(r"\b(?:aur|and|phir|then|plus|also|but|lekin|tatha|saath\s+hi)\b|[,;!?]|\.(?!\d)")
_STOP = {"agar", "if", "what", "we", "the", "a", "an", "fill", "remove", "do", "karo", "kar", "bhar", "hatao", "hata",
         "saari", "saare", "sab", "all", "is", "us", "yeh", "ye", "woh", "wo", "pe", "par", "mein", "me", "in", "on",
         "plant", "trees", "tree", "ped", "lagao", "build", "bana", "banao", "factory", "ek", "nayi", "naya", "new",
         "pehle", "se", "already", "city", "shehar", "area", "yahan", "lake", "jheel", "kere", "to", "of"}
_LAKE = r"(?:jheel\w*|lakes?|kere|talab\w*|talaab\w*)"
_DRAIN = r"(?:naal[aeiy]\w*|nala|nale|drains?|rajakaluve\w*|swd)"


def _name(words: str) -> str | None:
    """Clean a captured place name: drop verbs/fillers, keep at most 3 words."""
    w = [x for x in re.findall(r"[a-z][a-z.'-]*", words) if x not in _STOP]
    return " ".join(w[-3:]).title() if w else None


def _place(c: str) -> str | None:
    m = re.search(r"((?:[a-z][a-z.'-]*\s+){0,2}[a-z][a-z.'-]*)\s+(?:mein|me|main)\b", c) or \
        re.search(r"\b(?:in|at|near)\s+((?:[a-z][a-z.'-]*\s*){1,3})", c)
    return _name(m.group(1)) if m else None


def _city_box():
    from shapely.geometry import box, mapping

    from twin.config import BBOX
    return mapping(box(*BBOX["blr"]))


def _clause_edits(c: str) -> list[dict]:
    out = []
    num = lambda pat: re.search(pat, c)  # noqa: E731
    lake = re.search(r"((?:[a-z][a-z.'-]*\s+){0,3})" + _LAKE + r"\b", c)
    lake_full = re.search(_LAKE + r"[^.]{0,25}?\b(?:pehle\s+se\s+bhar\w*|bhar[ie]\b|already\s+full|full\b|overflow\w*)", c)
    factory = re.search(r"\b(?:factory|factories|udyog|plant\s+lagao)\b", c)
    if lake_full:
        out.append({"target": "forcing", "var": "lake_fill", "op": "set", "value": 1.0})
    elif factory:
        e = {"type": "build", "kind": "factory"}
        if lake and _name(lake.group(1)):
            e["where"] = {"type": "lake", "name": _name(lake.group(1))}
        elif _place(c):
            e["where"] = {"type": "ward", "name": _place(c)}
        out.append(e)
    elif lake and re.search(r"\b(?:bhar\s*do|bharo|bhar\s*ke|bhar\s*diya|fill\w*|hata\w*|remove\w*|khatam|encroach\w*|"
                            r"ghar\s+bana\w*|build\w*|pakka|concrete)\b", c):
        name = _name(lake.group(1)) or _name(c[lake.end():lake.end() + 30])
        if name:
            out.append({"type": "remove_lake", "name": name, "replace_with": "built"})
    d = re.search(_DRAIN, c)
    pct = num(_NUMRX + r"\s*(?:%|percent|pratishat)")
    if d and pct:
        kind = "widen_drain" if re.search(r"\b(?:chaud\w*|widen\w*|wider)\b", c) else "narrow_drain"
        e = {"type": kind, "pct": float(pct.group(1))}
        named = _name(c[:d.start()])
        if re.search(r"\b(?:saare|saari|sab|all|every|sabhi|poore|citywide|city\s*wide)\b", c):
            e["geom"] = _city_box()
        elif named:
            e["name"] = named
        out.append(e)  # no name, no "all": validate() asks which drain
    conc = num(_NUMRX + r"\s*%\s*(?:extra\s+|zyada\s+|more\s+)?(?:concrete|imperv\w*|built|pakka|cement)\b")
    if conc and not d:
        out.append({"type": "add_impervious", "pct": float(conc.group(1))})
    if re.search(r"\b(?:ped|trees?|hariyali|greenery|plantation)\b", c) and \
            re.search(r"\b(?:lagao|laga\s*do|lagaye|plant\w*|badhao|add)\b", c):
        e = {"type": "plant_trees", "ndvi_add": 0.3}
        if _place(c):
            e["where"] = {"type": "ward", "name": _place(c)}
        out.append(e)
    if re.search(r"\b(?:cool\s*roofs?|safed\s*chhat\w*|white\s*roofs?)\b", c):
        out.append({"type": "cool_roof", "albedo_add": 0.3})
    r = num(_NUMRX + r"\s*mm\b")
    if r and not re.search(r"\bmonsoon\b", c):
        e = {"target": "forcing", "var": "rain", "op": "set", "value": float(r.group(1))}
        days = num(_NUMRX + r"\s*(?:din|days?)\b")
        hours = num(_NUMRX + r"\s*(?:ghante|ghanta|hours?|hrs?|h)\b")
        if days:
            e["when"] = {"days": float(days.group(1))}
            if re.search(r"(?:per\s*day|\broz\b|daily|/\s*day|mm/day|prati\s*din)", c):
                e["unit"] = "mm/day"
        elif hours:
            e["when"] = {"hours": float(hours.group(1))}
        out.append(e)
    t = re.search(r"\b(?:temperature|temp|garmi|tapmaan|tapman)\b", c)
    deg = num(r"([+-]?\d+(?:\.\d+)?)\s*(?:degree|deg|°|c\b)")
    if t and deg:
        v = float(deg.group(1))
        if v > 0 and re.search(r"\b(?:ghata\w*|kam|decrease\w*|reduce\w*|lower\w*|thanda)\b", c):
            v = -v
        out.append({"target": "forcing", "var": "tmax", "op": "add", "value": v})
    m = re.search(r"\bmonsoon\b", c) and num(_NUMRX + r"\s*(din|days?|hafte|haft[ae]|weeks?)\b")
    if m:
        k = float(m.group(1)) * (7 if m.group(2).startswith(("haft", "week")) else 1)
        early = re.search(r"\b(?:jaldi|early)\b|pehle\s+aa", c)
        out.append({"target": "forcing", "var": "monsoon_onset", "op": "shift_days", "value": -k if early else k})
    ha = num(_NUMRX + r"\s*(?:hectare|hectares|ha)\b")
    if re.search(r"\b(?:parali|stubble|crop\s*(?:fire|burn\w*))\b", c):
        chg = num(_NUMRX + r"\s*%\s*(kam|less|reduce\w*|ghata\w*|zyada|more|increase\w*|badha\w*)")
        if chg:
            sign = -1 if re.match(r"kam|less|reduce|ghata", chg.group(2)) else 1
            out.append({"type": "scale_fires", "factor": max(0.0, 1 + sign * float(chg.group(1)) / 100)})
        else:
            e = {"type": "burn", "fuel": "rice_straw", "where": {"type": "state", "name": _place(c) or "Punjab"}}
            if ha:
                e["area_ha"] = float(ha.group(1))
            out.append(e)  # without hectares validate() asks for the area
    elif re.search(r"\b(?:jungle|forest|van)\b", c) and re.search(r"\b(?:aag|fire|jal\w*|burn\w*)\b", c):
        e = {"type": "burn", "fuel": "forest", "where": {"type": "state", "name": _place(c) or "Uttarakhand"}}
        if ha:
            e["area_ha"] = float(ha.group(1))
        out.append(e)
    return out


def parse_rules(text: str) -> list[dict]:
    """Offline fallback for parse_text: regex rules for the common Hinglish / English what-ifs.

    The sentence is split into clauses (aur / and / then / commas) and each clause is read on its own, so a word in
    one clause ("kam", "pehle", "10 din") never changes another. Same edit format as the LLM.
    """
    t = " " + text.lower().replace("°", " degree ") + " "
    edits = [{"target": "unsupported", "what": what} for what, pat in _UNSUPPORTED.items() if re.search(pat, t)]
    for c in _CLAUSE.split(t):
        if c and c.strip():
            edits += _clause_edits(" " + c.strip() + " ")
    return edits


def parse_text(text) -> list[dict]:
    """Natural language -> edits via Claude (structured output), then validate.

    Routing: simple sentence -> Haiku (low effort); complex sentence, or Haiku result that is empty /
    unparseable / rejected for a reason other than "ask the user" -> Opus. Without a working API key or network,
    the offline regex rules (parse_rules) are used. parse_text.last_model says which ran.
    Returns valid edits plus rejected ones marked {"rejected": reason, ...} so the UI can show them and ask.
    """
    edits = None
    try:
        edits, model = _parse_llm(text)
    except Exception as err:  # no key, invalid key, network down: the demo must keep working
        model = f"rules (offline; {type(err).__name__})"
    if edits is None:
        edits = parse_rules(text)
        model = model if model.startswith("rules") else "rules (offline)"
        if not edits:
            raise RuntimeError("Ye sentence samajh nahi aaya; sliders/map use karo")
    parse_text.last_model = model
    ok, rejected = validate(edits)
    return ok + [{**e, "rejected": reason} for e, reason in rejected]


def _parse_llm(text):
    import anthropic

    from twin.config import env

    client = anthropic.Anthropic(api_key=env("ANTHROPIC_API_KEY"))
    model = MODEL_COMPLEX if is_complex(text) else MODEL_SIMPLE
    edits = _ask(client, model, text)
    if model == MODEL_SIMPLE:
        ok, rejected = validate(edits or [])
        misread = [r for _, r in rejected if not any(a in r for a in _ASK_USER)]
        if not edits or misread:
            model = MODEL_COMPLEX
            edits = _ask(client, model, text)
    return edits, model


parse_text.last_model = None
