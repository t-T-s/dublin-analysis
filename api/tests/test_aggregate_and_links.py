"""Filter query building and Daft deep-link construction."""

from __future__ import annotations

import pytest

from dublin_analysis.services.aggregate import build_where
from dublin_analysis.services.rental import daft_area_slug, daft_search_url


def test_no_filters_is_always_true() -> None:
    where, params = build_where(None, None, None, None)
    assert where == "1=1"
    assert params == []


def test_county_and_year_range() -> None:
    where, params = build_where(["Dublin", "Meath"], 2016, 2025, None)
    assert where == "county IN (?,?) AND year >= ? AND year <= ?"
    assert params == ["Dublin", "Meath", 2016, 2025]


def test_offence_filter_is_parameterised() -> None:
    where, params = build_where(["Kildare"], 2020, 2020, ["07", "08", "13"])
    assert where == "county IN (?) AND year >= ? AND year <= ? AND offence_code IN (?,?,?)"
    assert params == ["Kildare", 2020, 2020, "07", "08", "13"]


def test_bounds_are_inclusive() -> None:
    where, params = build_where(None, 2016, 2025, None)
    assert "year >= ?" in where and "year <= ?" in where
    assert params == [2016, 2025]


def test_prefix_qualifies_columns_for_joins() -> None:
    where, params = build_where(["Dublin"], 2016, 2025, None, prefix="c")
    assert where == "c.county IN (?) AND c.year >= ? AND c.year <= ?"
    assert params == ["Dublin", 2016, 2025]


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Naas, Kildare", "naas-co-kildare"),
        ("Trim, Meath", "trim-co-meath"),
        ("Dun Laoghaire, Dublin", "dun-laoghaire-co-dublin"),
        ("Dublin 15", "dublin-15"),
        ("Dublin 6W", "dublin-6w"),
        ("Dublin", "dublin"),
        ("Kildare", "kildare"),
    ],
)
def test_daft_area_slug(label: str, expected: str) -> None:
    assert daft_area_slug(label) == expected


def test_daft_search_url_pins_bedrooms_and_avoids_crawler_params() -> None:
    url = daft_search_url("Naas, Kildare", bedrooms=3)
    assert url.startswith("https://www.daft.ie/property-for-rent/naas-co-kildare?")
    assert "numBeds_from=3" in url and "numBeds_to=3" in url
    # No offset or sort_by: those are disallowed for automated access.
    assert "offset" not in url and "sort_by" not in url
