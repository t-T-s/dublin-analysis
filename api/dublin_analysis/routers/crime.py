"""Crime endpoints: map layers, per-entity series and filter summaries.

Three map views are offered. Two of them use a 1:1 station-to-area mapping:

* ``/stations``    one point per station
* ``/catchments``  one Voronoi polygon per station (the default choropleth)
* ``/districts``   one polygon per published Garda district, so several stations
                   share an area and a district may straddle a county border
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from dublin_analysis import db
from dublin_analysis.config import settings
from dublin_analysis.geo import stations as geo
from dublin_analysis.models import CrimeMeta, SeriesResponse, SummaryResponse
from dublin_analysis.services import aggregate

router = APIRouter()

# Repeated filter parameter. FastAPI needs a callable default, so it is declared once
# as an annotated dependency rather than inline in every signature.
OffenceFilter = Annotated[list[str] | None, Query()]

WARNINGS = [
    "Fraud (offence 09) is not comparable before and after Q3 2023: from Q3 2023 it "
    "reflects only incidents reported directly by the public.",
    "The Garda Operating Model amalgamated divisions and stations opened and closed "
    "over the period, so station-level series can have discontinuities.",
    "Figures are recorded incidents per Garda station catchment. An Garda SÃ­ochÃ¡na "
    "does not publish incident-level coordinates, so this is area density rather than "
    "points of crime.",
    "Per-1,000 rates are available for districts only. Population is published per "
    "Garda district, and apportioning it across stations would invent data.",
]


def _counties(county: str | None) -> list[str]:
    if not county:
        return settings.county_list
    requested = [c.strip() for c in county.split(",") if c.strip()]
    unknown = [c for c in requested if c not in settings.county_list]
    if unknown:
        raise HTTPException(400, f"Unknown county: {', '.join(unknown)}")
    return requested


def _series_by_key(where: str, params: list[Any]) -> dict[str, dict[str, int]]:
    """Per-year totals by ``match_key``, used for the popup trend."""
    with db.cursor() as cur:
        rows = cur.execute(
            f"SELECT match_key, year, SUM(incidents) AS total FROM crime"
            f" WHERE {where} GROUP BY match_key, year",
            params,
        ).fetchall()
    series: dict[str, dict[str, int]] = {}
    for row in rows:
        series.setdefault(row["match_key"], {})[row["year"]] = row["total"]
    return series


def _station_rows(counties: list[str], year_from, year_to, offences) -> list[dict]:
    where, params = aggregate.build_where(counties, year_from, year_to, offences)
    with db.cursor() as cur:
        return [
            dict(row)
            for row in cur.execute(
                f"SELECT station_code, station_name, match_key, division, county,"
                f" SUM(incidents) AS total FROM crime WHERE {where}"
                f" GROUP BY station_code, station_name, match_key, division, county"
                f" ORDER BY total DESC",
                params,
            )
        ]


@router.get("/meta", response_model=CrimeMeta)
def meta() -> CrimeMeta:
    """Available years, counties, offences and counts, for the filter UI.

    ``station_count`` and ``catchment_count`` are deliberately computed from the same
    source (the crime table) so they are always equal: the catchment choropleth is a
    1:1 area per station. Districts are coarser, so there are fewer of them.
    """
    with db.cursor() as cur:
        years = [r["year"] for r in cur.execute("SELECT DISTINCT year FROM crime ORDER BY year")]
        offences = {
            r["offence_code"]: r["offence_label"]
            for r in cur.execute(
                "SELECT offence_code, offence_label FROM crime"
                " GROUP BY offence_code ORDER BY offence_code"
            )
        }
        counties = [
            r["county"] for r in cur.execute("SELECT DISTINCT county FROM crime ORDER BY county")
        ]
        station_count = cur.execute("SELECT COUNT(DISTINCT station_code) FROM crime").fetchone()[0]
        catchment_count = cur.execute("SELECT COUNT(DISTINCT match_key) FROM crime").fetchone()[0]
        keys_with_data = {
            r["match_key"] for r in cur.execute("SELECT DISTINCT match_key FROM crime")
        }

    assigned = geo.station_districts()
    district_count = len(
        {assigned[key]["district_name"] for key in keys_with_data if key in assigned}
    )

    return CrimeMeta(
        years=years,
        year_from=min(years) if years else settings.crime_year_from,
        year_to=max(years) if years else settings.crime_year_to,
        counties=counties,
        offences=offences,
        station_count=station_count,
        catchment_count=catchment_count,
        district_count=district_count,
        data_as_of=db.get_meta("crime_data_as_of"),
        warnings=WARNINGS,
    )


@router.get("/stations")
def stations(
    county: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    offence: OffenceFilter = None,
) -> dict[str, Any]:
    """Station points as GeoJSON with raw incident counts.

    Coordinates come from a resolved, single-valued map rather than a SQL join: a
    ``match_key`` can exist in more than one county (BRIDEWELL in Cork and Dublin),
    and joining would match both rows and double every count.
    """
    counties = _counties(county)
    rows = _station_rows(counties, year_from, year_to, offence)

    # The trend always shows the full range, so build it without the year bound.
    series_where, series_params = aggregate.build_where(counties, None, None, offence)
    series = _series_by_key(series_where, series_params)

    geometry = geo.resolve_station_geometry()
    features = []
    missing = 0
    for row in rows:
        station = geometry.get(row["match_key"])
        if not station:
            missing += 1
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [station["lon"], station["lat"]],
                },
                "properties": {
                    "station_code": row["station_code"],
                    "station_name": row["station_name"],
                    "match_key": row["match_key"],
                    "division": row["division"],
                    "county": row["county"],
                    "address": station["address"],
                    "total": row["total"],
                    "series": {
                        str(y): v for y, v in sorted(series.get(row["match_key"], {}).items())
                    },
                    "weight": row["total"],
                },
            }
        )

    payload: dict[str, Any] = {"type": "FeatureCollection", "features": features}
    if missing:
        payload["stations_without_geometry"] = missing
    return payload


@router.get("/catchments")
def catchments(
    county: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    offence: OffenceFilter = None,
) -> dict[str, Any]:
    """One Voronoi catchment polygon per station, in the same order as ``/stations``.

    This is the 1:1 area view: the feature count equals the station count, so each
    area's figure belongs to exactly one station.
    """
    counties = _counties(county)
    county_where, county_params = aggregate.build_where(counties, year_from, year_to, offence)
    rows = _station_rows(counties, year_from, year_to, offence)
    by_key = {row["match_key"]: row for row in rows}
    offences_by_key = aggregate.offence_totals_by_key(county_where, county_params, "match_key")

    cells = geo.station_catchments()
    features = []
    for key, cell in cells.items():
        if key not in by_key:
            continue  # station outside the selected counties or offence filter
        row = by_key[key]
        features.append(
            {
                "type": "Feature",
                "geometry": cell["geometry"],
                "properties": {
                    "match_key": key,
                    "station_code": row["station_code"],
                    "station_name": row["station_name"],
                    "division": row["division"],
                    "county": row["county"],
                    "district": cell["district_name"],
                    "total": row["total"],
                    "offences": offences_by_key.get(key, []),
                    "weight": row["total"],
                },
            }
        )

    if len(features) != len(rows):
        # Should not happen; surface it rather than silently dropping areas.
        raise HTTPException(
            500,
            f"Catchment/station mismatch: {len(features)} areas for {len(rows)} stations.",
        )

    return {"type": "FeatureCollection", "features": features}


@router.get("/districts")
def districts(
    county: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    offence: OffenceFilter = None,
    normalise: str = "raw",
) -> dict[str, Any]:
    """Published Garda district polygons, coarser than catchments.

    Several stations share a district, and a district can straddle a county border,
    so its figures cover only the stations inside the selected counties while the
    polygon extends further. Districts carry ``PopulationbyDistrict``, which is the
    only level at which per-1,000 rates can be computed.
    """
    districts_geo = geo.read_geojson("districts.geojson")
    if not districts_geo:
        raise HTTPException(503, "districts.geojson missing. Run scripts/fetch_geography.py.")

    counties = _counties(county)
    where, params = aggregate.build_where(counties, year_from, year_to, offence)
    rows = _station_rows(counties, year_from, year_to, offence)
    offences_by_key = aggregate.offence_totals_by_key(where, params, "match_key")
    assigned = geo.station_districts()

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        info = assigned.get(row["match_key"])
        if not info or info["county"] not in counties:
            continue
        entry = grouped.setdefault(
            info["district_name"],
            {"total": 0, "offences": {}, "population": info["population"], "stations": 0},
        )
        entry["total"] += row["total"]
        entry["stations"] += 1
        for item in offences_by_key.get(row["match_key"], []):
            bucket = entry["offences"].setdefault(
                item["offence_code"], dict(item, total=0)
            )
            bucket["total"] += item["total"]

    features = []
    for feature in districts_geo["features"]:
        src = feature["properties"]
        entry = grouped.get(src.get("DistrictName"))
        if not entry:
            continue  # district holds no in-scope station, so it would render as zero
        total = entry["total"]
        population = entry["population"] or src.get("PopulationbyDistrict")
        rate = round(total / population * 1000, 2) if population else None
        features.append(
            {
                "type": "Feature",
                "geometry": feature["geometry"],
                "properties": {
                    # match_key lets the map treat districts and station areas
                    # identically for hover and selection filtering.
                    "match_key": src.get("DISTRICT_KEY")
                    or geo.match_key(src.get("DistrictName") or ""),
                    "district": src.get("DistrictName"),
                    "district_code": src.get("DistrictCode"),
                    "county": geo.canonical_county(src.get("County")),
                    "division": src.get("Division"),
                    "population": population,
                    "households": src.get("Households"),
                    "total": total,
                    "rate_per_1000": rate,
                    "station_count": entry["stations"],
                    "offences": sorted(entry["offences"].values(), key=lambda o: -o["total"]),
                    "weight": rate if normalise == "per_1000" and rate is not None else total,
                },
            }
        )

    return {"type": "FeatureCollection", "features": features}


@router.get("/series", response_model=SeriesResponse)
def series(
    station_name: str | None = None,
    county: str | None = None,
    offence: OffenceFilter = None,
    year_from: int | None = None,
    year_to: int | None = None,
) -> SeriesResponse:
    """Per-year series for one station (by name) or for a whole county."""
    if not station_name and not county:
        raise HTTPException(400, "Provide station_name or county.")

    clauses: list[str] = []
    params: list[Any] = []
    label = ""

    if station_name:
        clauses.append("match_key = ?")
        params.append(geo.match_key(station_name))
        label = station_name
    else:
        counties = _counties(county)
        clauses.append(f"county IN ({','.join('?' * len(counties))})")
        params.extend(counties)
        label = county or ""

    if year_from:
        clauses.append("year >= ?")
        params.append(year_from)
    if year_to:
        clauses.append("year <= ?")
        params.append(year_to)
    if offence:
        clauses.append(f"offence_code IN ({','.join('?' * len(offence))})")
        params.extend(offence)

    where = " AND ".join(clauses)
    with db.cursor() as cur:
        rows = cur.execute(
            f"SELECT year, offence_code, SUM(incidents) AS total FROM crime"
            f" WHERE {where} GROUP BY year, offence_code ORDER BY year",
            params,
        ).fetchall()
        name_row = cur.execute(
            f"SELECT station_name FROM crime WHERE {where} LIMIT 1", params
        ).fetchone()

    if not rows:
        raise HTTPException(404, f"No crime rows for {label or 'the given filters'}.")
    if station_name and name_row:
        label = name_row["station_name"]

    offence_totals: dict[str, int] = {}
    year_totals: dict[int, int] = {}
    for row in rows:
        offence_totals[row["offence_code"]] = (
            offence_totals.get(row["offence_code"], 0) + row["total"]
        )
        year_totals[row["year"]] = year_totals.get(row["year"], 0) + row["total"]

    return SeriesResponse(
        entity=station_name or county or "",
        label=label,
        offence_totals=offence_totals,
        series=[{"year": y, "incidents": t} for y, t in sorted(year_totals.items())],
    )


@router.get("/summary", response_model=SummaryResponse)
def summary(
    county: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    offence: OffenceFilter = None,
) -> SummaryResponse:
    """Filter-scoped totals for the header chips."""
    counties = _counties(county)
    where, params = aggregate.build_where(counties, year_from, year_to, offence)

    with db.cursor() as cur:
        total = cur.execute(
            f"SELECT COALESCE(SUM(incidents), 0) AS t FROM crime WHERE {where}", params
        ).fetchone()["t"]
        top_stations = [
            dict(r)
            for r in cur.execute(
                f"SELECT station_name, county, SUM(incidents) AS total FROM crime"
                f" WHERE {where} GROUP BY station_code ORDER BY total DESC LIMIT 5",
                params,
            )
        ]
        top_offences = [
            dict(r)
            for r in cur.execute(
                f"SELECT offence_code, offence_label, SUM(incidents) AS total FROM crime"
                f" WHERE {where} GROUP BY offence_code ORDER BY total DESC LIMIT 5",
                params,
            )
        ]
        year_totals = {
            r["year"]: r["total"]
            for r in cur.execute(
                f"SELECT year, SUM(incidents) AS total FROM crime WHERE {where}"
                " GROUP BY year ORDER BY year",
                params,
            )
        }

    return SummaryResponse(
        total_incidents=total,
        top_stations=top_stations,
        top_offences=top_offences,
        year_totals=year_totals,
    )
