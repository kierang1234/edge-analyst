"""E40b Insider cluster buys on the frozen 346-stock large-cap list (registry amendment 1; my addition)."""
from __future__ import annotations

from .e40_insider_cluster import exits, grid, signals, stops_targets  # noqa: F401  (same rules as E40)

META = {"id": "E40b", "name": "Insider cluster buys (346 large caps)", "brief": "S40", "tier": 2, "tf": "1d", "groups": ["us_large"],
        "max_days": 5, "caveat": "Form 4s by filing date. us_large_frozen = today's members (survivorship). Stock CFD costs."}
