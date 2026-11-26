"""Dashboard settings. Override with environment variables."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the repo root

SERVER_URL = os.environ.get("MONSOON_SERVER", "http://localhost:8000")
DATA_PATH = Path(os.environ.get("MONSOON_DATA", ROOT / "data" / "india_climate_train.nc"))
TIMEOUT_S = float(os.environ.get("MONSOON_TIMEOUT", "60"))
