#!/usr/bin/env bash
# Show download progress. Use: watch -n 10 scripts/progress.sh   (from the repo root)
cd "$(dirname "$0")/.." || exit 1
echo "== IMERG (daily: 365/366 per year, halfhourly: 816)"
for d in data/raw/imerg/daily/* data/raw/imerg/halfhourly/*; do
  [ -d "$d" ] && printf '  %-34s %s files\n' "${d#data/raw/imerg/}" "$(ls "$d" | wc -l)"
done
tail -n 1 data/imerg.log | cut -c1-110
echo; echo "== ERA5 via Open-Meteo (3 files)"
ls data/raw/era5 2>/dev/null | grep -c '^openmeteo_era5_.*\.nc$' | sed 's/^/  done: /'
tail -n 1 data/openmeteo.log | cut -c1-110
echo; echo "== MODIS (AppEEARS)"
tail -n 1 data/modis.log | cut -c1-110
echo; du -sh data/raw 2>/dev/null
