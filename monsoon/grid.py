"""The dataset's grid and channels: the single definition every module imports (team/CONTRACT.md §1).

Runtime-safe: numpy only.
"""

import numpy as np

CHANNELS = ("t2m", "tp", "u10", "v10", "msl", "tcwv")  # order is fixed by the API
NC, NLAT, NLON = len(CHANNELS), 32, 36
LAT = np.arange(6.5, 37.5 + 1e-9, 1.0)  # cell centres, south to north (1 degree)
LON = np.arange(65.5, 100.5 + 1e-9, 1.0)  # cell centres, west to east
HEAVY_RAIN_MM = 10.0  # heavy-rain threshold for the CSI score (scoring.RAIN_THRESH), mm/day
