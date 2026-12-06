"""Shared data-freshness classification.

Used anywhere the platform surfaces a "live / recent / stale / demo"
label next to environmental data, so the freshness rules (and their
thresholds) are defined in exactly one place. See also
frontend/components/features/DataFreshnessIndicator.tsx, which mirrors
these thresholds for client-rendered timestamps (e.g. countdown-style
displays) — if you change the thresholds here, update that file too.
"""

from datetime import UTC, datetime
from enum import Enum


class FreshnessStatus(str, Enum):
    LIVE = "live"
    RECENT = "recent"
    STALE = "stale"
    DEMO = "demo"
    UNAVAILABLE = "unavailable"

    @property
    def is_reliable(self) -> bool:
        return self in (FreshnessStatus.LIVE, FreshnessStatus.RECENT)


_LIVE_THRESHOLD_MINUTES = 10
_STALE_THRESHOLD_MINUTES = 120
_FUTURE_TOLERANCE_MINUTES = 5


def classify_freshness(
    observed_at: datetime | None,
    *,
    is_synthetic: bool = False,
    now: datetime | None = None,
) -> FreshnessStatus:
    if is_synthetic:
        return FreshnessStatus.DEMO
    if observed_at is None:
        return FreshnessStatus.UNAVAILABLE

    now = now or datetime.now(UTC)
    ts = observed_at if observed_at.tzinfo else observed_at.replace(tzinfo=UTC)
    age_minutes = (now - ts).total_seconds() / 60

    if age_minutes < 0:
        if age_minutes < -_FUTURE_TOLERANCE_MINUTES:
            return FreshnessStatus.UNAVAILABLE
        return FreshnessStatus.LIVE
    if age_minutes <= _LIVE_THRESHOLD_MINUTES:
        return FreshnessStatus.LIVE
    if age_minutes <= _STALE_THRESHOLD_MINUTES:
        return FreshnessStatus.RECENT
    return FreshnessStatus.STALE
