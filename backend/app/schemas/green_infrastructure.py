from datetime import datetime

from app.schemas.base import BaseSchema


class GreenInfrastructureScoreResponse(BaseSchema):
    station_id: str | None
    station_code: str
    station_name: str
    operator: str | None
    area: str
    latitude: float | None
    longitude: float | None

    aqi: int | None
    pollution_risk: str | None
    exposure_level: str
    traffic_level: str | None
    is_traffic_data_configured: bool
    green_cover_pct: float | None
    is_green_cover_configured: bool

    priority: str | None
    priority_score: int | None
    recommended_intervention: str | None
    rationale: list[str]

    reading_timestamp: datetime | None
    data_source: str
    is_live: bool
    is_synthetic: bool
    status: str


class GreenInfrastructureReportResponse(BaseSchema):
    city: str
    scores: list[GreenInfrastructureScoreResponse]
    methodology: str
    impact_disclaimer: str
    stations_missing_green_cover_data: list[str]
    unavailable_stations: list[str]
