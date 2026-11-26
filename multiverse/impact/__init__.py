"""National impact modules (numpy only), driven by /simulate outputs in physical units. team/CONTRACT.md §3."""
from .crop import crop_water_stress
from .heat import heat_stress
from .rain import heavy_rain

__all__ = ["heat_stress", "heavy_rain", "crop_water_stress"]
