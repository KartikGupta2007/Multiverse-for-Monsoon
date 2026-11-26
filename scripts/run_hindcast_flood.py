"""Bengaluru flood hindcast, Sept 2022: real IMD rain -> flood ensemble -> score against BBMP flood spots.

Observed = OpenCity/BBMP flood-prone (70) + flood-vulnerable (200) + low-lying (129) points.
Score = probability of detection (POD) within radius, compared with the chance level: the share of BBMP area
that lies within the same radius of a modelled flood cell (POD must beat that to mean anything).

IMD day D = 24 h ending 08:30 IST on D, so the night storm of 4–5 Sept 2022 is IMD 2022-09-05.
Usage: .venv/bin/python scripts/run_hindcast_flood.py [--days 2022-09-05] [--duration 12]
Writes outputs/hindcast_blr_flood_2022.json and outputs/hindcast_blr_flood_2022.npz (prob, mean_depth).
"""

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio import features
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twin import config, flood, hindcast, land, risk  # noqa: E402

OBS = {
    "flood_prone": "opencity_flood_prone_locations_blr.kml",
    "flood_vulnerable": "opencity_flood_vulnerable_points_blr.kml",
    "low_lying": "opencity_low_lying_areas_blr.kml",
}


def imd_rain_on_city(days, L):
    import imdlib

    years = sorted({pd.Timestamp(d).year for d in days})
    da = imdlib.open_data("rain", years[0], years[-1], "yearwise", str(config.RAW / "imd")).get_xarray()["rain"]
    da = da.where(da >= 0).sel(time=[pd.Timestamp(d) for d in days]).sum("time", min_count=1)
    H, W = L.shape
    lon = L.transform.c + L.transform.a * (np.arange(W) + 0.5)
    lat = L.transform.f + L.transform.e * (np.arange(H) + 0.5)
    grid = da.interp(lat=lat, lon=lon, method="linear")
    grid = grid.fillna(da.interp(lat=lat, lon=lon, method="nearest"))  # edge cells
    cells = da.sel(
        lat=slice(L.transform.f + L.transform.e * H, L.transform.f),
        lon=slice(L.transform.c, L.transform.c + L.transform.a * W),
    )
    return grid.values.astype("float32"), cells


def observed_points():
    frames = []
    for kind, f in OBS.items():
        p = config.need(config.RAW / "opencity" / f, "Download OpenCity BBMP flood maps (DATA_SOURCES.md §3).")
        g = gpd.read_file(p).to_crs("EPSG:4326")
        frames.append(
            gpd.GeoDataFrame({"kind": [kind] * len(g)}, geometry=g.geometry.force_2d().values, crs="EPSG:4326")
        )
    return pd.concat(frames, ignore_index=True)


# Lakes were brim-full before the storm: "torrential rains from August 30 to September 4 were five times the normal
# rainfall, leading to 162 lakes filling up in full capacity" (BBMP chief commissioner, Indian Express live blog,
# 6 Sept 2022, https://indianexpress.com/article/cities/bangalore/bengaluru-karnataka-news-live-updates-rains-waterlogging-traffic-jams-floods-covid-19-weather-cm-bommai-8131512/).
# Set from that report, not tuned on the scores; the empty-lake run is kept for comparison.
LAKE_FILL_SOURCE = (
    "BBMP: Aug 30 - Sep 4 rain 5x normal, 162 lakes full (Indian Express, 6 Sept 2022); "
    "The Hindu 6 Sept 2022: Bellandur and Varthur lakes overflowing"
)
NEWS = "blr_2022_09_affected.csv"  # places reported flooded on 4-6 Sept 2022, one source URL each (flood_events/)
LOCALITY_TAGS = ("place=suburb", "place=quarter", "place=village", "place=town")


def news_points():
    """Reported-flooded places; 'locality' rows (a whole suburb) are scored with a wider radius than named spots."""
    p = config.RAW / "flood_events" / NEWS
    if not p.exists():
        return None
    d = pd.read_csv(p)
    level = np.where(d["geocode_method"].str.contains("|".join(LOCALITY_TAGS)), "locality", "spot")
    return gpd.GeoDataFrame(d.assign(level=level), geometry=gpd.points_from_xy(d["lon"], d["lat"]), crs="EPSG:4326")


def chance_level(flooded, L, radius_m):
    """Share of BBMP ward area within radius_m of a flooded cell."""
    wards = gpd.read_file(config.RAW / "opencity" / land.WARDS_KML).to_crs("EPSG:4326")
    bbmp = features.geometry_mask(wards.geometry, L.shape, L.transform, invert=True)
    r = max(1, int(round(radius_m / np.sqrt(L.cell_area_m2))))
    yy, xx = np.ogrid[-r : r + 1, -r : r + 1]
    near = ndimage.binary_dilation(flooded, structure=(xx**2 + yy**2) <= r**2)
    return float(near[bbmp].mean()), bbmp


def main(days, duration_h, radius_m, n, lake_fill=1.0, _compare=True):
    L = land.load_city("blr")
    H = flood.prepare(L)
    rain, cells = imd_rain_on_city(days, L)
    print(
        f"IMD rain {days}: city grid min/mean/max {np.nanmin(rain):.0f}/{np.nanmean(rain):.0f}/{np.nanmax(rain):.0f} mm"
    )
    print("IMD 0.25° cells over Bengaluru (mm):\n", np.round(cells.values, 0))
    prob, mean_depth = risk.ensemble(
        flood.run, n=n, layers=L, hydro=H, rain_mm=rain, duration_h=duration_h, lake_fill=lake_fill
    )
    obs = observed_points()
    flooded = mean_depth > flood.HOTSPOT_DEPTH_M
    out = {
        "days": days,
        "duration_h": duration_h,
        "radius_m": radius_m,
        "ensemble_n": n,
        "lake_fill": lake_fill,
        "lake_fill_source": LAKE_FILL_SOURCE if lake_fill > 0 else "lakes assumed empty",
        "imd_rain_city_mean_mm": float(np.nanmean(rain)),
        "imd_rain_city_max_mm": float(np.nanmax(rain)),
    }
    chance, bbmp = chance_level(flooded, L, radius_m)
    out["chance_level"] = chance
    out["flooded_ha_bbmp"] = float((flooded & bbmp).sum() * L.cell_area_m2 / 1e4)
    out["exposure"] = risk.exposure(mean_depth, L)  # people (WorldPop) / buildings (OSM) in cells deeper than 0.3 m
    for kind in ["all", *OBS]:
        sub = obs if kind == "all" else obs[obs["kind"] == kind]
        s = hindcast.flood_skill(mean_depth, L, sub, radius_m=radius_m)
        out[kind] = {"n": s["n_observed"], "hit": s["n_hit"], "pod": s["pod"]}
        print(f"  {kind:17s} POD {s['pod']:.2f} ({s['n_hit']}/{s['n_observed']})")
    print(f"  chance level (BBMP area within {radius_m} m of modelled flooding): {chance:.2f}")
    news = news_points()
    if news is not None:
        out["news_sept2022"], rows = {}, []
        for level, r in [("spot", 300.0), ("locality", 1000.0)]:
            sub = news[news["level"] == level].reset_index(drop=True)
            s = hindcast.flood_skill(mean_depth, L, sub, radius_m=r)
            ch, _ = chance_level(flooded, L, r)
            out["news_sept2022"][level] = {
                "n": s["n_observed"],
                "hit": s["n_hit"],
                "pod": s["pod"],
                "chance": ch,
                "radius_m": r,
            }
            rows += [
                {"locality": a, "lat": la, "lon": lo, "level": level, "hit": h, "source_url": u}
                for a, la, lo, h, u in zip(
                    sub["locality"], sub["lat"], sub["lon"], s["hit"], sub["source_url"], strict=False
                )
            ]
            print(
                f"  news {level:8s} (r={r:.0f} m) POD {s['pod']:.2f} ({s['n_hit']}/{s['n_observed']}) "
                f"vs chance {ch:.2f}"
            )
        out["news_points"] = rows
    print(f"  flooded inside BBMP: {out['flooded_ha_bbmp']:.0f} ha; exposure {out['exposure']}")
    if not _compare:
        return out
    print("--- satellite-only nowcast (NASA IMERG rain instead of IMD gauges, same lakes, same parameters):")
    from twin import outlook

    sat = outlook.city_flood_nowcast(days[-1], L, H, source="imerg", lake_fill=lake_fill, storm_hours=duration_h, n=n)
    sfl = sat["mean_depth"] > flood.HOTSPOT_DEPTH_M
    out["satellite_nowcast"] = {
        "source": sat["source"],
        "rain_city_mean_mm": sat["rain_mean_mm"],
        "exposure": sat["exposure"],
        "news_sept2022": {},
    }
    for level, r in [("spot", 300.0), ("locality", 1000.0)]:
        sub = news[news["level"] == level].reset_index(drop=True)
        s = hindcast.flood_skill(sat["mean_depth"], L, sub, radius_m=r)
        ch, _ = chance_level(sfl, L, r)
        out["satellite_nowcast"]["news_sept2022"][level] = {
            "n": s["n_observed"],
            "hit": s["n_hit"],
            "pod": s["pod"],
            "chance": ch,
            "radius_m": r,
        }
        print(f"  news {level:8s} (r={r:.0f} m) POD {s['pod']:.2f} ({s['n_hit']}/{s['n_observed']}) vs chance {ch:.2f}")
    print("--- same storm if the lakes had been empty (lake_fill=0):")
    dry = main(days, duration_h, radius_m, n, lake_fill=0.0, _compare=False)
    out["if_lakes_empty"] = {
        k: dry[k] for k in ("all", "news_sept2022", "flooded_ha_bbmp", "chance_level", "exposure") if k in dry
    }
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    (config.OUTPUTS / "hindcast_blr_flood_2022.json").write_text(json.dumps(out, indent=2))
    np.savez_compressed(
        config.OUTPUTS / "hindcast_blr_flood_2022.npz",
        prob=prob.astype("float32"),
        mean_depth=mean_depth.astype("float32"),
        rain=rain,
    )
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", nargs="+", default=["2022-09-05"])
    ap.add_argument(
        "--duration", type=float, default=5.0
    )  # measured: IMERG half-hourly puts 80% of the 4–5 Sept 2022 rain in 5 h
    ap.add_argument("--radius", type=float, default=250.0)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--lake-fill", type=float, default=1.0, help="0 empty .. 1 full lakes before the storm")
    a = ap.parse_args()
    main(a.days, a.duration, a.radius, a.n, a.lake_fill)
