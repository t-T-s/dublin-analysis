"""Build the rent table from CSO/RTB table RIA02 (average monthly rent).

    python api/scripts/build_rent.py

Defaults to 3-bed, all property types ("3 bed any bath") because the table has no
bathroom dimension. Areas are filtered to Dublin, Kildare and Meath by the county
suffix on the location label, e.g. "Naas, Kildare".
"""

from __future__ import annotations

import pandas as pd

from dublin_analysis import db
from dublin_analysis.config import settings
from dublin_analysis.services import cso
from dublin_analysis.services.rental import area_slug

YEAR = "TLIST(A1)"
BEDROOMS = "C02970V03592"
PROPERTY_TYPE = "C02969V03591"
LOCATION = "C03004V03625"
LOCATION_LABEL = "Location"
VALUE = "VALUE"


def county_of(label: str) -> str | None:
    """'Naas, Kildare' -> 'Kildare'; 'Dublin' -> 'Dublin'; 'Dublin 15' -> 'Dublin'."""
    text = label.strip().lower()
    for county in settings.county_list:
        if text == county.lower() or text.endswith(f", {county.lower()}"):
            return county
    if text.startswith("dublin "):
        return "Dublin"
    return None


def main() -> int:
    db.init_db()

    print(f"Fetching CSO {settings.rent_table} (RTB average monthly rent) ...")
    df = cso.fetch_csv(settings.rent_table)
    print(f"  {len(df):,} rows")

    rent = df[
        (df[BEDROOMS].astype(str).str.strip() == settings.rent_bedrooms)
        & (df[PROPERTY_TYPE].astype(str).str.strip() == settings.rent_property_type)
    ].copy()

    if rent.empty:
        print("ERROR: no rows matched the configured bedrooms and property type.")
        return 1

    rent["county"] = rent[LOCATION_LABEL].map(county_of)
    rent = rent[rent["county"].notna()].copy()
    rent["year"] = rent[YEAR].astype(int)
    rent["avg_monthly_eur"] = pd.to_numeric(rent[VALUE], errors="coerce")

    records = [
        (
            str(row[LOCATION]).strip(),
            str(row[LOCATION_LABEL]).strip(),
            area_slug(str(row[LOCATION_LABEL])),
            row["county"],
            int(row["year"]),
            settings.rent_bedrooms,
            settings.rent_property_type,
            None if pd.isna(row["avg_monthly_eur"]) else float(row["avg_monthly_eur"]),
        )
        for _, row in rent.iterrows()
    ]

    conn = db.connect()
    try:
        conn.execute("DELETE FROM rent")
        conn.executemany(
            "INSERT OR REPLACE INTO rent (location_code, location_label, area_slug, county,"
            " year, bedrooms, property_type, avg_monthly_eur) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            records,
        )
        conn.commit()
    finally:
        conn.close()

    years = sorted({r[4] for r in records})
    areas = len({r[0] for r in records})
    print(f"  {areas} areas in scope across Dublin/Kildare/Meath")
    print(
        f"  Wrote {len(records):,} rent rows (bedrooms={settings.rent_bedrooms}) "
        f"for {years[0]}-{years[-1]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
