"""Garda station and district geography, and the station-catchment model.

Two nested areas exist for each station:

* ``district`` — one of the 96 published Garda district polygons. Coarse: several
  stations share one, and a district can straddle a county border.
* ``catchment`` — one Voronoi cell per station, clipped to the outline of the
  districts that contain stations in scope. This is the 1:1 area the choropleth
  uses, so every station maps to exactly one polygon.

Both are derived from the station points, so no extra data source is needed.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union, voronoi_diagram
from tenacity import retry, stop_after_attempt, wait_exponential

from dublin_analysis.config import settings

_TIMEOUT = httpx.Timeout(120.0, connect=20.0)

# CSO station-code prefixes for the Garda divisions covering our counties.
# Inclusion is decided by the geometry layer's county; this only guards against a
# namesake elsewhere (Blackrock is Dublin 65101, Cork 31104 and Louth 14301).
CSO_DIVISION_PREFIXES: dict[str, str] = {
    "61": "DMR South Central (Dublin)",
    "62": "DMR North Central (Dublin)",
    "63": "DMR North (Dublin)",
    "64": "DMR South (Dublin)",
    "65": "DMR Eastern (Dublin)",
    "66": "DMR Western (Dublin)",
    "42": "Meath/Westmeath",
    "44": "Westmeath",
    "45": "Kildare/Carlow",
}

# Names that cannot be matched by normalisation alone. Applied to BOTH sides of the
# join, so an entry may repair either the CSO label or the geometry StationName.
STATION_OVERRIDES: dict[str, str] = {
    # CSO uses the Irish name, the geometry layer the English one.
    # "Baile A tha Bui" is Athboy, not Oldcastle (which is "An Seanchaisteal").
    "baileathabui": "athboy",
    "kellsceanannusmor": "kells",
    "kildaretown": "kildare",
    "muinebheag": "bagenalstown",
    # CSO disambiguates a namesake by appending county or city; the geometry layer
    # does not, so without these the in-scope station loses its name to the namesake.
    "bridewelldublin": "bridewell",
    "dublinairport": "airport",
    # The geometry layer spells Dunshaughlin with an extra "u".
    "dunsaughlin": "dunshaughlin",
    "mountjy": "mountjoy",
    "irishown": "irishtown",
}

COUNTY_CANONICAL = {"DUBLIN": "Dublin", "KILDARE": "Kildare", "MEATH": "Meath"}

_PARENS = re.compile(r"\(([^)]*)\)")


def normalise(name: str) -> str:
    """Reduce a station or place name to a comparison key.

    Strips the division suffix and parentheses, lowercases and drops every
    non-alphanumeric character, so ``"Kells Ceanannus Mor"``, ``"Swords "`` and
    ``"Sundrive Road"`` line up with their geometry counterparts.
    """
    if not name:
        return ""
    name = _PARENS.sub(" ", name)
    name = name.split(",")[0]
    name = name.replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"[^a-z0-9]", "", name.lower())


def match_key(name: str) -> str:
    key = normalise(name)
    return STATION_OVERRIDES.get(key, key)


def canonical_county(raw: str | None) -> str | None:
    """'DUBLIN' -> 'Dublin'. Unknown counties are title-cased, not dropped."""
    if not raw:
        return None
    value = raw.strip()
    return COUNTY_CANONICAL.get(value.upper(), value.title())


def expected_in_scope(station_code: str) -> bool:
    """True when a CJA11 code looks like it belongs to a division covering our counties.

    Needed because ``match_key`` is a normalised name and names repeat nationally:
    "Blackrock" is 65101 (Dublin), 31104 (Cork) and 14301 (Louth), and without this
    check the Cork and Louth rows merge onto the Dublin geometry.
    """
    return str(station_code).strip()[:2] in CSO_DIVISION_PREFIXES


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _query_layer(layer_url: str, where: str = "1=1") -> dict[str, Any]:
    with httpx.Client(
        timeout=_TIMEOUT, follow_redirects=True, proxy=settings.proxy_url
    ) as client:
        resp = client.get(
            f"{layer_url}/query",
            params={
                "where": where,
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "geojson",
            },
        )
        resp.raise_for_status()
        return resp.json()


def fetch_stations() -> dict[str, Any]:
    return _query_layer(settings.stations_layer)


def fetch_districts() -> dict[str, Any]:
    return _query_layer(settings.districts_layer)


def write_geojson(collection: dict[str, Any], filename: str) -> Path:
    settings.geojson_path.mkdir(parents=True, exist_ok=True)
    path = settings.geojson_path / filename
    path.write_text(json.dumps(collection), encoding="utf-8")
    return path


def read_geojson(filename: str) -> dict[str, Any] | None:
    path = settings.geojson_path / filename
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def resolve_station_geometry() -> dict[str, dict[str, Any]]:
    """One geometry per station ``match_key``, preferring in-scope counties.

    A ``match_key`` is a normalised name and names repeat across counties
    (BRIDEWELL exists in Cork and Dublin). Joining crime rows to the raw stations
    table would match two geometry rows and silently double every count for that
    station, so the choice is resolved here once: an in-scope station always wins.
    """
    stations = read_geojson("stations.geojson")
    if not stations:
        return {}

    scope = set(settings.county_list)
    resolved: dict[str, dict[str, Any]] = {}
    for feature in stations["features"]:
        props = feature["properties"]
        key = props.get("MATCH_KEY")
        geometry = feature.get("geometry")
        if not key or not geometry:
            continue
        lon, lat = geometry["coordinates"]
        if not lon or not lat:
            continue  # guard against null-island geometry in the source layer

        candidate = {
            "station_code": props.get("STN_CODE"),
            "station_name": props.get("StationName"),
            "county": props.get("COUNTY"),
            "division": props.get("DIVISION_H"),
            "address": props.get("ADDRESS"),
            "in_scope": props.get("COUNTY") in scope,
            "lat": lat,
            "lon": lon,
        }
        existing = resolved.get(key)
        if existing is None or (candidate["in_scope"] and not existing["in_scope"]):
            resolved[key] = candidate
    return resolved


@lru_cache(maxsize=1)
def station_districts() -> dict[str, dict[str, Any]]:
    """Map each station ``match_key`` to the Garda district polygon containing it.

    The district layer carries no station codes and its ``Division`` values
    ("DMR North Central") do not correspond to ``crime.division``, which holds
    station names ("STORE STREET"), so no field join is possible. Assignment is
    geometric, and iterating ``resolve_station_geometry`` keeps the in-scope
    station for repeated names.
    """
    districts = read_geojson("districts.geojson")
    if not districts:
        return {}

    polygons = [
        (f["properties"], shape(f["geometry"]))
        for f in districts["features"]
        if f.get("geometry")
    ]

    mapping_: dict[str, dict[str, Any]] = {}
    for key, station in resolve_station_geometry().items():
        point = Point(station["lon"], station["lat"])
        for district_props, polygon in polygons:
            if polygon.contains(point):
                mapping_[key] = {
                    "district_name": district_props.get("DistrictName"),
                    "county": canonical_county(district_props.get("County")),
                    "population": district_props.get("PopulationbyDistrict"),
                    "households": district_props.get("Households"),
                }
                break
    return mapping_


@lru_cache(maxsize=1)
def station_catchments() -> dict[str, dict[str, Any]]:
    """One Voronoi catchment polygon per in-scope station, keyed by ``match_key``.

    Gives the choropleth a 1:1 station-to-area mapping. Cells are clipped to the
    union of the district outlines that hold in-scope stations, so the coverage
    matches the published Garda geography instead of sprawling to infinity, and
    every point falls inside exactly one cell.
    """
    districts = read_geojson("districts.geojson")
    if not districts:
        return {}

    stations = {
        key: value
        for key, value in resolve_station_geometry().items()
        if value["in_scope"] and value["county"] in set(settings.county_list)
    }
    if not stations:
        return {}

    # Clip boundary: the districts that actually contain in-scope stations.
    assigned = station_districts()
    wanted = {assigned[key]["district_name"] for key in stations if key in assigned}

    boundaries = []
    for feature in districts["features"]:
        if feature["properties"].get("DistrictName") in wanted and feature.get("geometry"):
            boundaries.append(shape(feature["geometry"]))
    if not boundaries:
        return {}

    clip = unary_union(boundaries)
    points = [Point(v["lon"], v["lat"]) for v in stations.values()]

    # Buffer the point set outward before tessellating, otherwise cells on the
    # convex hull are unbounded and Voronoi cannot close them.
    minx, miny, maxx, maxy = clip.bounds
    pad = 0.35  # degrees, roughly 35 km: enough to close every border cell
    envelope = shape(
        {
            "type": "Polygon",
            "coordinates": [
                [
                    (minx - pad, miny - pad),
                    (maxx + pad, miny - pad),
                    (maxx + pad, maxy + pad),
                    (minx - pad, maxy + pad),
                    (minx - pad, miny - pad),
                ]
            ],
        }
    )

    tessellation = voronoi_diagram(unary_union(points), envelope=envelope)

    # Match each cell back to the point it contains (cells are the Voronoi regions).
    cells: dict[str, Any] = {}
    keys = list(stations.keys())
    point_index = {key: Point(stations[key]["lon"], stations[key]["lat"]) for key in keys}

    for region in tessellation.geoms:
        clipped = region.intersection(clip)
        if clipped.is_empty:
            continue
        for key in keys:
            if key in cells:
                continue
            if clipped.contains(point_index[key]) or clipped.intersects(point_index[key]):
                cells[key] = clipped
                break

    catchments: dict[str, dict[str, Any]] = {}
    for key, polygon in cells.items():
        station = stations[key]
        district = assigned.get(key, {})
        # A district can straddle a county border, so label a catchment by the
        # county most of its stations sit in.
        catchments[key] = {
            "geometry": mapping(polygon),
            "district_name": district.get("district_name"),
            "county": station["county"],
            "station_name": station["station_name"],
            "division": station["division"],
            "lon": station["lon"],
            "lat": station["lat"],
        }
    return catchments
