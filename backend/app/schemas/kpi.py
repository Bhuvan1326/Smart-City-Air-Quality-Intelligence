from datetime import datetime
from typing import Literal

from app.schemas.base import BaseSchema


class DataFreshnessKPI(BaseSchema):
    """K1 (docs/week-1/kpi-definitions.md): share of active stations whose latest
    NON-synthetic reading is within the freshness threshold."""

    city: str
    as_of: datetime
    threshold_minutes: int
    live_threshold_minutes: int
    stations_total: int
    stations_live: int
    stations_recent: int
    stations_stale: int
    stations_unavailable: int
    stations_synthetic_only: int
    fresh_pct: float | None
    median_age_minutes: float | None
    status: Literal["ok", "no_stations", "no_live_data"]
    definition: str
    caveats: list[str]
