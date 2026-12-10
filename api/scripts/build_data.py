"""Build the crime table from CSO PxStat CJA11 (station-level recorded crime).

    python api/scripts/build_data.py

CJA11 is 1 x 23 years x 564 stations x 14 offence groups (~181,600 rows).

Two things make the join non-obvious, and both are essential:

1. **The station codes differ.** CJA11 uses the CSO numeric code ("63303"); the
   geometry layer uses An Garda Síochána's internal code ("2805C"). The join is
   therefore on a normalised station *name*, not a code.
2. **The county cannot be read off the CSO label.** Inclusion is decided by the
   geometry layer's county, because the CSO division strings mix counties: Laytown
   is filed under Louth/Cavan/Monaghan but sits in Meath.

A row is kept only when its CSO code belongs to an in-scope division *and* its name
matched geometry in an in-scope county. The code check is not redundant: "Blackrock"
is 65101 (Dublin), 31104 (Cork) and 14301 (Louth), and without it the Cork and Louth
rows merge onto the Dublin geometry and inflate Dublin's totals.
"""

from __future__ import annotations

import pandas as pd

from dublin_analysis import db
from dublin_analysis.config import settings
from dublin_analysis.geo import stations as geo
from dublin_analysis.services import cso

MIN_COVERAGE = 0.95

YEAR = "TLIST(A1)"
STATION_CODE = "C03037V05454"
STATION_LABEL = "Garda Station"
OFFENCE_CODE = "C02480V03003"
OFFENCE_LABEL = "Type of Offence"
VALUE = "VALUE"


def main() -> int:
    db.init_db()

    print(f"Fetching CSO {settings.crime_table} (station-level recorded crime) ...")
    meta = cso.fetch_metadata(settings.crime_table)
    df = cso.fetch_csv(settings.crime_table)
    print(f"  {len(df):,} rows")

    conn = db.connect()
    try:
        stations = pd.read_sql(
            "SELECT station_name, match_key, county, division FROM stations", conn
        )
    finally:
        conn.close()

    if stations.empty:
        print("ERROR: stations table is empty. Run fetch_geography.py first.")
        return 1

    # Restrict to our counties BEFORE deduping on match_key. Place names repeat
    # across counties, and deduping first could keep the out-of-scope row and drop
    # the in-scope one. Safe because no two in-scope stations share a match_key.
    geometry = (
        stations[stations["county"].isin(settings.county_list)]
        .drop_duplicates(subset="match_key")[["match_key", "county", "division"]]
    )

    df[YEAR] = df[YEAR].astype(int)
    df[VALUE] = pd.to_numeric(df[VALUE], errors="coerce").fillna(0).astype(int)
    df["station_code"] = df[STATION_CODE].astype(str).str.strip()
    df["offence_code"] = df[OFFENCE_CODE].astype(str).str.strip()
    df["match_key"] = df[STATION_LABEL].map(geo.match_key)
    df["cso_name"] = df[STATION_LABEL].str.split(",").str[0].str.strip()

    merged = df.merge(geometry, on="match_key", how="left")
    in_scope = merged[
        merged["county"].isin(settings.county_list)
        & merged["station_code"].map(geo.expected_in_scope)
    ].copy()

    if in_scope.empty:
        print("ERROR: no stations resolved into the configured counties.")
        return 1

    # Coverage is measured in the direction that matters for the map: how many of
    # our in-scope stations can actually be populated with crime rows. National
    # coverage is not a useful signal because ~475 stations legitimately have no
    # geometry match (the CSO uses Irish names for Gaeltacht stations). It is also
    # wrong in the other direction: several stations sit in a division shared with a
    # neighbouring county (Mullingar, Athlone, Glasson), so they appear in an
    # "in-scope" division but belong to Westmeath or another county entirely.
    crime_keys = set(df["match_key"])
    targets = set(geometry["match_key"])
    covered = targets & crime_keys
    coverage = len(covered) / len(targets) if targets else 0.0

    print(f"  Distinct CJA11 stations nationally: {df['match_key'].nunique()}")
    print(f"  In-scope stations: {len(targets)}")
    print(f"  In-scope coverage: {len(covered)}/{len(targets)} ({coverage:.1%}) have crime rows")

    without_data = sorted(geometry.loc[~geometry["match_key"].isin(covered), "match_key"])
    if without_data:
        listed = ", ".join(without_data)
        print(f"  In-scope stations with no crime rows ({len(without_data)}): {listed}")

    # Informational: stations that sit in an in-scope division but a different county.
    division_keys = set(df.loc[df["station_code"].map(geo.expected_in_scope), "match_key"])
    elsewhere = sorted(division_keys - targets)
    if elsewhere:
        print(f"  Outside the three counties, in a shared division: {len(elsewhere)}")

    if coverage < MIN_COVERAGE:
        print(f"ERROR: coverage {coverage:.1%} is below {MIN_COVERAGE:.0%}.")
        print(f"  Unmatched in-scope stations: {', '.join(without_data[:20])}")
        print("  Add these to STATION_OVERRIDES in dublin_analysis/geo/stations.py.")
        return 1

    print("  Stations per county:")
    for county, count in in_scope.drop_duplicates("match_key")["county"].value_counts().items():
        print(f"    {county}: {count}")

    records = in_scope[
        [
            "station_code",
            "cso_name",
            "match_key",
            "division",
            "county",
            YEAR,
            "offence_code",
            OFFENCE_LABEL,
            VALUE,
        ]
    ].rename(
        columns={
            "cso_name": "station_name",
            YEAR: "year",
            OFFENCE_LABEL: "offence_label",
            VALUE: "incidents",
        }
    )

    conn = db.connect()
    try:
        conn.execute("DELETE FROM crime")
        conn.executemany(
            "INSERT OR REPLACE INTO crime (station_code, station_name, match_key, division,"
            " county, year, offence_code, offence_label, incidents)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            list(records.itertuples(index=False, name=None)),
        )
        db.set_meta(conn, "crime_data_as_of", meta.get("updated", ""))
        db.set_meta(conn, "crime_table", settings.crime_table)
        db.set_meta(conn, "crime_coverage", f"{coverage:.4f}")
        conn.commit()
    finally:
        conn.close()

    years = sorted(records["year"].unique())
    print(f"  Wrote {len(records):,} crime rows for {years[0]}-{years[-1]}")
    print(f"  Data as of: {meta.get('updated', 'unknown')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
