"""3-bed rental statistics from CSO/RTB table RIA02, and Daft deep links.

Daft.ie is not scraped (their robots.txt disallows pagination and their API), so
area-level figures come from the official RTB report and the link is opened by the
user. The slug rules matter because Daft's convention is not the obvious
"town-county" one and a wrong path simply 404s.
"""

from __future__ import annotations

import re
import urllib.parse

from dublin_analysis import db

# RIA02 has no bathroom dimension, so "3 bed any bath" is bedrooms '03' with
# property type '-' (all types).
BEDROOMS_THREE = "03"
ALL_PROPERTY_TYPES = "-"


def area_slug(label: str) -> str:
    """'Naas, Kildare' -> 'naas-kildare'. Used as our own area identifier."""
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def daft_area_slug(label: str) -> str:
    """Build the area path segment Daft uses in its rental search URLs.

    Daft spells a town in a county as ``naas-co-kildare`` and a Dublin postal
    district as ``dublin-15``; bare county names stay bare.

    Examples:
        'Naas, Kildare'        -> 'naas-co-kildare'
        'Dun Laoghaire, Dublin'-> 'dun-laoghaire-co-dublin'
        'Dublin 15'            -> 'dublin-15'
        'Dublin'               -> 'dublin'
    """
    parts = [p.strip() for p in label.split(",") if p.strip()]
    place = parts[0]
    county = parts[1] if len(parts) > 1 else ""

    def slugify(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")

    slug = slugify(place)
    if county and slugify(county) not in slug:
        slug = f"{slug}-co-{slugify(county)}"
    return slug


def daft_search_url(area_label: str, bedrooms: int = 3) -> str:
    """Deep link to a Daft rental search, pinned to one bedroom count.

    Opened by the user in a new tab; never fetched by this service.
    """
    query = urllib.parse.urlencode(
        {"numBeds_from": bedrooms, "numBeds_to": bedrooms, "s": "listed"}
    )
    return f"https://www.daft.ie/property-for-rent/{daft_area_slug(area_label)}?{query}"


def rent_series(
    location_code: str,
    bedrooms: str = BEDROOMS_THREE,
    property_type: str = ALL_PROPERTY_TYPES,
) -> list[dict]:
    """Average monthly rent per year with year-on-year change."""
    with db.cursor() as cur:
        rows = [
            dict(row)
            for row in cur.execute(
                "SELECT year, avg_monthly_eur FROM rent"
                " WHERE location_code = ? AND bedrooms = ? AND property_type = ?"
                " ORDER BY year",
                (location_code, bedrooms, property_type),
            )
        ]

    previous: float | None = None
    for row in rows:
        value = row["avg_monthly_eur"]
        row["yoy_pct"] = (
            round((value - previous) / previous * 100, 1)
            if previous and value is not None
            else None
        )
        previous = value
    return rows
