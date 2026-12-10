"""Address and Eircode lookup for the location panel.

The only endpoint that makes outbound requests on the user's behalf.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from dublin_analysis import db
from dublin_analysis.config import settings
from dublin_analysis.models import GeocodeRequest, GeocodeResult
from dublin_analysis.services import geocoder

router = APIRouter()


@router.post("", response_model=GeocodeResult)
def geocode(req: GeocodeRequest) -> GeocodeResult:
    """Resolve an address or an Eircode to a map location.

    A full Eircode is resolved directly, which is property-level precise. An address
    has any embedded Eircode stripped and is then geocoded on street and town.
    """
    if not settings.geocoder_enabled:
        raise HTTPException(503, "Geocoding is disabled (GEOCODER_ENABLED=false).")

    query = req.query.strip()
    if len(query) < 3:
        raise HTTPException(400, "Input is too short to look up.")
    if len(query) > 300:
        raise HTTPException(400, "Input is too long (max 300 characters).")

    result = geocoder.geocode_address(query)
    result["mode"] = "eircode" if geocoder.is_eircode_only(query) else "address"
    return GeocodeResult(**result)


@router.get("/suggest")
def suggest(q: str = Query(..., min_length=2), limit: int = Query(8, le=20)) -> dict:
    """Typeahead over local station and rent-area names. No external calls.

    Guides the user towards a name the data covers before spending a lookup request.
    """
    pattern = f"%{q.lower()}%"
    with db.cursor() as cur:
        stations = [
            dict(r)
            for r in cur.execute(
                "SELECT station_name AS label, county, lat, lon, 'station' AS kind"
                " FROM stations WHERE LOWER(station_name) LIKE ?"
                " AND county IN ('Dublin','Kildare','Meath') ORDER BY station_name LIMIT ?",
                (pattern, limit),
            )
        ]
        areas = [
            dict(r)
            for r in cur.execute(
                "SELECT location_label AS label, county, NULL AS lat, NULL AS lon,"
                " 'rent_area' AS kind, location_code, area_slug FROM rent"
                " WHERE LOWER(location_label) LIKE ? GROUP BY location_code"
                " ORDER BY location_label LIMIT ?",
                (pattern, limit),
            )
        ]

    return {"query": q, "results": (stations + areas)[:limit]}
