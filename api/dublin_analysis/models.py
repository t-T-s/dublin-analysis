"""Request and response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Confidence = Literal["exact", "street_level", "locality", "coarse", "none"]
Normalise = Literal["raw", "per_1000"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    data_built: bool
    crime_rows: int = 0
    rent_rows: int = 0
    station_count: int = 0
    catchment_count: int = 0
    data_as_of: str | None = None
    detail: str | None = None


class CrimeMeta(BaseModel):
    years: list[int]
    year_from: int
    year_to: int
    counties: list[str]
    offences: dict[str, str]
    station_count: int
    catchment_count: int
    district_count: int
    data_as_of: str | None = None
    warnings: list[str] = Field(default_factory=list)


class SummaryResponse(BaseModel):
    total_incidents: int
    top_stations: list[dict]
    top_offences: list[dict]
    year_totals: dict[int, int]


class SeriesPoint(BaseModel):
    year: int
    incidents: int


class SeriesResponse(BaseModel):
    entity: str
    label: str
    offence_totals: dict[str, int]
    series: list[SeriesPoint]


class RentMeta(BaseModel):
    years: list[int]
    areas: list[dict]
    bedrooms: str = "03"
    property_type: str = "-"


class RentPoint(BaseModel):
    year: int
    avg_monthly_eur: float | None
    yoy_pct: float | None = None


class RentSeriesResponse(BaseModel):
    area: str
    location_label: str
    county: str | None
    bedrooms: str
    property_type: str
    series: list[RentPoint]
    daft_search_url: str | None = None


class GeocodeRequest(BaseModel):
    query: str


class GeocodeResult(BaseModel):
    query: str
    matched: bool
    lat: float | None = None
    lon: float | None = None
    label: str | None = None
    confidence: Confidence = "none"
    mode: Literal["address", "eircode"] = "address"
    eircode: str | None = None
    eircode_routing_key: str | None = None
    in_scope: bool | None = None
    candidates: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
