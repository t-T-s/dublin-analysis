"""Rental statistics (3-bed, any bath) and the Daft deep link.

Daft.ie is not scraped; see services/rental.py.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from dublin_analysis import db
from dublin_analysis.config import settings
from dublin_analysis.geo import stations as geo
from dublin_analysis.models import RentMeta, RentSeriesResponse
from dublin_analysis.services import rental

router = APIRouter()


@router.get("/meta", response_model=RentMeta)
def meta(
    bedrooms: str = Query(settings.rent_bedrooms),
    property_type: str = Query(settings.rent_property_type),
) -> RentMeta:
    """Rent areas and available years for the area picker."""
    with db.cursor() as cur:
        years = [
            r["year"]
            for r in cur.execute(
                "SELECT DISTINCT year FROM rent WHERE bedrooms = ? AND property_type = ?"
                " ORDER BY year",
                (bedrooms, property_type),
            )
        ]
        areas = [
            dict(r)
            for r in cur.execute(
                "SELECT location_code, location_label, area_slug, county,"
                " COUNT(*) AS year_count, MAX(year) AS latest_year FROM rent"
                " WHERE bedrooms = ? AND property_type = ?"
                " GROUP BY location_code ORDER BY location_label",
                (bedrooms, property_type),
            )
        ]
    return RentMeta(years=years, areas=areas, bedrooms=bedrooms, property_type=property_type)


@router.get("/series", response_model=RentSeriesResponse)
def series(
    area: str = Query(..., description="location_code or area_slug"),
    bedrooms: str = Query(settings.rent_bedrooms),
    property_type: str = Query(settings.rent_property_type),
    year_from: int | None = None,
    year_to: int | None = None,
) -> RentSeriesResponse:
    """Average monthly rent series for one area."""
    with db.cursor() as cur:
        row = cur.execute(
            "SELECT location_code, location_label, county FROM rent"
            " WHERE (location_code = ? OR area_slug = ?) AND bedrooms = ? AND property_type = ?"
            " LIMIT 1",
            (area, area, bedrooms, property_type),
        ).fetchone()

    if not row:
        raise HTTPException(404, f"No rent data for area '{area}' (bedrooms={bedrooms}).")

    points = rental.rent_series(row["location_code"], bedrooms, property_type)
    if year_from:
        points = [p for p in points if p["year"] >= year_from]
    if year_to:
        points = [p for p in points if p["year"] <= year_to]

    return RentSeriesResponse(
        area=row["location_code"],
        location_label=row["location_label"],
        county=row["county"],
        bedrooms=bedrooms,
        property_type=property_type,
        series=[
            {"year": p["year"], "avg_monthly_eur": p["avg_monthly_eur"], "yoy_pct": p["yoy_pct"]}
            for p in points
        ],
        daft_search_url=rental.daft_search_url(row["location_label"]),
    )


@router.get("/areas")
def areas(
    bedrooms: str = Query(settings.rent_bedrooms),
    property_type: str = Query(settings.rent_property_type),
) -> dict[str, Any]:
    """Rent areas with their latest 3-bed average, matched to station geometry.

    RIA02 publishes no coordinates. Each area is matched to the station of the same
    name where one exists; the rest are returned without geometry rather than being
    placed at a guess.
    """
    with db.cursor() as cur:
        rows = [
            dict(row)
            for row in cur.execute(
                "SELECT location_code, location_label, area_slug, county, year,"
                " avg_monthly_eur FROM rent WHERE bedrooms = ? AND property_type = ?"
                " ORDER BY location_label, year",
                (bedrooms, property_type),
            )
        ]
        coordinates = {
            row["match_key"]: (row["lat"], row["lon"])
            for row in cur.execute(
                "SELECT match_key, lat, lon FROM stations WHERE county IN"
                " ('Dublin','Kildare','Meath')"
            )
        }

    # Latest year that actually has a figure: RIA02 leaves gaps for small areas, and
    # a blank latest year would otherwise show as an empty panel.
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["avg_monthly_eur"] is None:
            continue
        current = latest.get(row["location_code"])
        if not current or row["year"] > current["year"]:
            latest[row["location_code"]] = row

    features = []
    for row in latest.values():
        # 'Naas, Kildare' -> 'naas'; 'Dublin 15' stays as-is.
        coords = coordinates.get(geo.match_key(str(row["location_label"]).split(",")[0]))
        features.append(
            {
                "type": "Feature",
                "geometry": (
                    {"type": "Point", "coordinates": [coords[1], coords[0]]} if coords else None
                ),
                "properties": {
                    "location_code": row["location_code"],
                    "location_label": row["location_label"],
                    "area_slug": row["area_slug"],
                    "county": row["county"],
                    "year": row["year"],
                    "avg_monthly_eur": row["avg_monthly_eur"],
                    "has_geometry": coords is not None,
                    "daft_search_url": rental.daft_search_url(row["location_label"]),
                },
            }
        )

    return {"type": "FeatureCollection", "features": features}
