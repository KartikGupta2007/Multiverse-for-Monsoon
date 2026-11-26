"""Paths, regions, grids, credentials. Single source of truth for the whole project."""

import os
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
MODELS = ROOT / "models"
OUTPUTS = ROOT / "outputs"

# (lon_min, lat_min, lon_max, lat_max)
BBOX = {
    "india": (66.5, 6.5, 100.0, 38.5),
    "blr": (77.30, 12.70, 77.90, 13.25),
    "punjab_delhi": (73.5, 28.0, 78.0, 33.0),
    "uttarakhand": (77.5, 28.7, 81.1, 31.5),
}

EVENTS = {
    "blr_flood_2022": {"region": "blr", "start": "2022-08-25", "end": "2022-09-10"},
    "delhi_smog_2024": {"region": "punjab_delhi", "start": "2024-10-15", "end": "2024-11-30"},
    "uk_fire_2024": {"region": "uttarakhand", "start": "2024-04-01", "end": "2024-05-31"},
}

# National grid = IMD 0.25° rain grid: 129 lat x 135 lon.
NAT_LAT = np.round(np.arange(6.5, 38.5 + 1e-6, 0.25), 2)
NAT_LON = np.round(np.arange(66.5, 100.0 + 1e-6, 0.25), 2)

TRAIN_YEARS = (1990, 2018)
VAL_YEARS = (2019, 2020)
TEST_YEARS = (2021, 2024)


def env(name: str) -> str:
    """Read a credential from .env; fail loudly instead of guessing."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} missing in .env (see .env.example and DATA_SOURCES.md §0a)")
    return value


def need(path: Path, hint: str) -> Path:
    """Return path if it exists, else raise with instructions. Never fall back to fake data."""
    if not Path(path).exists():
        raise FileNotFoundError(f"Missing {path}. {hint}")
    return Path(path)
