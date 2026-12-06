from datetime import date

from sqlalchemy import Date, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class CityWaterResource(BaseModel):
    __tablename__ = "city_water_resources"

    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    reservoir_level_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    water_consumption_mld: Mapped[float | None] = mapped_column(
        Float, nullable=True, doc="Million litres per day"
    )
    groundwater_level_m: Mapped[float | None] = mapped_column(
        Float, nullable=True, doc="Depth to groundwater, metres below ground level"
    )
    data_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        doc="Citation for where this figure came from, e.g. 'PMC Water Supply Dept. weekly reservoir bulletin'",
    )
