"""Station name to geometry join.

The CSO and An Garda Síochána use different station code systems (numeric "63303"
vs internal "2805C"), so the join is on a normalised name. These cases are the ones
that silently drop or misattribute stations if normalisation is trusted blindly; the
tests pin them so a future regex change cannot regress them.
"""

from __future__ import annotations

import pytest

from dublin_analysis.geo.stations import (
    canonical_county,
    expected_in_scope,
    match_key,
    normalise,
)


@pytest.mark.parametrize(
    ("cso_label", "expected_key"),
    [
        # Plain labels: strip the division suffix and the parenthesised code.
        ("Swords, D.M.R. North Division (63303)", "swords"),
        ("Tallaght, D.M.R. South Division (64202)", "tallaght"),
        ("Naas, Kildare/Carlow Division (45305)", "naas"),
        ("Navan, Meath/Westmeath Division (42301)", "navan"),
        # Trailing spaces appear in several stations.
        ("Swords , D.M.R. North Division (63303)", "swords"),
        ("Coolock , D.M.R. North Division (63301)", "coolock"),
        ("Rathmines , D.M.R. South Division (64301)", "rathmines"),
        # Irish-language CSO labels must map onto the English geometry name.
        ("Baile A tha Bui, Meath/Westmeath Division (42201)", "athboy"),
        ("Kells Ceanannus Mor, Meath/Westmeath Division (42203)", "kells"),
        ("Kildare Town, Kildare/Carlow Division (45104)", "kildare"),
        ("Muine Bheag, Kildare/Carlow Division (53106)", "bagenalstown"),
    ],
)
def test_match_key_cso_side(cso_label: str, expected_key: str) -> None:
    assert match_key(cso_label) == expected_key


def test_athboy_and_oldcastle_stay_distinct() -> None:
    """Regression: 'Baile A tha Bui' is Athboy. Mapping it to Oldcastle collapsed two
    separate stations (CSO codes 42201 and 42204) onto one geometry row."""
    athboy = match_key("Baile A tha Bui, Meath/Westmeath Division (42201)")
    oldcastle = match_key("Oldcastle, Meath/Westmeath Division (42204)")
    assert athboy == "athboy" == match_key("ATHBOY")
    assert oldcastle == "oldcastle" == match_key("OLDCASTLE")
    assert athboy != oldcastle


def test_cso_county_qualifier_maps_to_plain_geometry_name() -> None:
    """Regression: CSO disambiguates 'Bridewell Dublin' from the Cork Bridewell while
    the geometry layer just says BRIDEWELL. Without the override the Dublin station is
    dropped and the Cork one wins the dedup."""
    assert match_key("Bridewell Dublin, D.M.R. North Central Division (62101)") == "bridewell"
    assert match_key("Bridewell Dublin, D.M.R. North Central Division (62101)") == match_key(
        "BRIDEWELL"
    )


def test_geometry_typo_aligns_with_cso_spelling() -> None:
    """The layer spells it 'DUNSAUGHLIN' with an extra u."""
    assert match_key("DUNSAUGHLIN") == match_key("Dunshaughlin, Meath/Westmeath Division (42104)")
    assert match_key("DUNSAUGHLIN") == "dunshaughlin"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("DUBLIN", "Dublin"),
        ("KILDARE", "Kildare"),
        ("MEATH", "Meath"),
        ("CORK", "Cork"),  # unknown counties are title-cased, not dropped
        (None, None),
    ],
)
def test_canonical_county(raw: str | None, expected: str | None) -> None:
    assert canonical_county(raw) == expected


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("63303", True),  # DMR North
        ("62101", True),  # DMR North Central
        ("45305", True),  # Kildare/Carlow
        ("42301", True),  # Meath/Westmeath
        ("31104", False),  # Cork
        ("14301", False),  # Louth
        ("", False),
    ],
)
def test_expected_in_scope(code: str, expected: bool) -> None:
    """Guards the Blackrock collision: only the Dublin code may be in scope."""
    assert expected_in_scope(code) is expected


def test_duplicate_place_names_do_not_collide_by_name_alone() -> None:
    """Blackrock exists in Dublin, Cork and Louth. Normalisation cannot separate them,
    which is why the code check and scoped dedup both exist."""
    assert normalise("Blackrock, Co Dublin") == normalise("Blackrock, Co Cork") == "blackrock"


def test_normalise_strips_unicode_dashes() -> None:
    assert normalise("Rathcoole \u2013 Main Street") == normalise("Rathcoole - Main Street")


def test_normalise_handles_irish_accents() -> None:
    """Must reduce to ASCII so it cannot raise in a key lookup."""
    assert normalise("B\u00e9al an Mhuirthead") == "balanmhuirthead"
