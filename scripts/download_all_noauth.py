"""Run every download that needs no account: DEM, WorldCover, OSM, IMD (slowest last).
Run: .venv/bin/python scripts/download_all_noauth.py"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
failed = []
for name in ["download_dem.py", "download_worldcover.py", "download_osm.py", "download_imd.py"]:
    print(f"\n=== {name} ===", flush=True)
    if subprocess.run([sys.executable, str(HERE / name)]).returncode:
        failed.append(name)
print("\nFAILED: " + ", ".join(failed) if failed else "\nall no-auth downloads done")
sys.exit(1 if failed else 0)
