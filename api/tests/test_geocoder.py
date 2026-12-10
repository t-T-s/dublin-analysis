"""Address and Eircode handling for the location panel.

The Eircode regex and the ``countrycodes=ie`` guard are the load-bearing parts: a
routing key can collide with a foreign postcode, and an over-eager regex would eat
parts of an ordinary Irish address.
"""

from __future__ import annotations

import pytest

from dublin_analysis.services.geocoder import (
    classify,
    ensure_irish_context,
    extract_eircode,
    is_eircode_only,
    normalise_eircode,
    strip_listing_noise,
)


@pytest.mark.parametrize(
    ("raw", "expected_address", "expected_key"),
    [
        (
            "12 Main Street, Swords, Co. Dublin, K67 AH28",
            "12 Main Street, Swords, Co. Dublin,",
            "K67",
        ),
        ("K67 AH28", "", "K67"),
        (
            "Apartment 3, Block B, Naas, Co. Kildare, W91 X4T2",
            "Apartment 3, Block B, Naas, Co. Kildare,",
            "W91",
        ),
        ("D6W F123, Terenure, Dublin 6W", "Terenure, Dublin 6W", "D6W"),
        # A Dublin postal district is not an Eircode and must survive untouched.
        ("Rathfarnham, Dublin 14", "Rathfarnham, Dublin 14", None),
        ("3 bed semi, Rathfarnham, Dublin 6", "3 bed semi, Rathfarnham, Dublin 6", None),
    ],
)
def test_extract_eircode(raw: str, expected_address: str, expected_key: str | None) -> None:
    address, key = extract_eircode(raw)
    assert key == expected_key
    assert address.rstrip(" ,") == expected_address.rstrip(" ,")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("K67 AH28", True),
        ("k67ah28", True),
        ("D6W F123", True),
        ("K67", False),  # a routing key alone is not a full Eircode
        ("Rathfarnham, Dublin 14", False),
        ("", False),
    ],
)
def test_is_eircode_only(raw: str, expected: bool) -> None:
    assert is_eircode_only(raw) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("k67ah28", "K67 AH28"),
        ("K67 AH28", "K67 AH28"),
        ("d6wf123", "D6W F123"),
    ],
)
def test_normalise_eircode(raw: str, expected: str) -> None:
    assert normalise_eircode(raw) == expected


def test_ensure_irish_context_added_when_missing() -> None:
    assert ensure_irish_context("12 Main Street, Swords") == "12 Main Street, Swords, Ireland"


def test_ensure_irish_context_not_duplicated() -> None:
    assert ensure_irish_context("Swords, Ireland") == "Swords, Ireland"


@pytest.mark.parametrize(
    ("raw", "must_contain", "must_not_contain"),
    [
        (
            "3 bed semi, Blanchardstown, Dublin 15",
            ["Blanchardstown", "Dublin 15"],
            ["3 bed", "semi"],
        ),
        (
            "2 bedroom apartment, Naas, Co. Kildare",
            ["Naas", "Co. Kildare"],
            ["2 bedroom", "apartment"],
        ),
        ("Spacious 4 bed detached, Swords", ["Swords"], ["Spacious", "4 bed", "detached"]),
        # A real unit identifier must survive: only descriptor phrases are dropped.
        ("Apartment 3, Block B, Naas, Co. Kildare", ["Apartment 3", "Block B", "Naas"], []),
        # Place names must not be damaged by the building-type patterns.
        ("Blackrock, Co. Dublin", ["Blackrock", "Co. Dublin"], []),
    ],
)
def test_strip_listing_noise(
    raw: str, must_contain: list[str], must_not_contain: list[str]
) -> None:
    out = strip_listing_noise(raw)
    for token in must_contain:
        assert token in out, f"{token!r} missing from {out!r}"
    for token in must_not_contain:
        assert token not in out, f"{token!r} should have been dropped from {out!r}"


def test_strip_listing_noise_is_noop_on_plain_address() -> None:
    assert strip_listing_noise("12 Main Street, Swords") == "12 Main Street, Swords"


@pytest.mark.parametrize(
    ("result_type", "address", "expected"),
    [
        # A resolved Eircode identifies the property itself.
        ("postcode", {"postcode": "K67 AH28"}, "exact"),
        ("house", {"house_number": "12", "road": "Main Street"}, "exact"),
        ("secondary", {"road": "Main Street"}, "street_level"),
        ("village", {"village": "Swords", "county": "County Dublin"}, "locality"),
        ("administrative", {"county": "County Dublin"}, "coarse"),
    ],
)
def test_classify_confidence(result_type: str, address: dict, expected: str) -> None:
    assert classify("display name", result_type, address) == expected
