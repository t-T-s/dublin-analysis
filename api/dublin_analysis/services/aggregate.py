"""Filter and aggregation helpers shared by the crime endpoints."""

from __future__ import annotations

from typing import Any

from dublin_analysis import db

# Column aliases used by the two aggregation targets.
COUNTY = "county"


def _placeholders(n: int) -> str:
    return ",".join("?" * n)


def build_where(
    counties: list[str] | None,
    year_from: int | None,
    year_to: int | None,
    offences: list[str] | None,
    *,
    prefix: str = "",
) -> tuple[str, list[Any]]:
    """Build a parameterised WHERE clause.

    The bounds are inclusive, and every user value is bound rather than
    interpolated.
    """
    c = f"{prefix}." if prefix else ""
    clauses: list[str] = []
    params: list[Any] = []

    if counties:
        clauses.append(f"{c}county IN ({_placeholders(len(counties))})")
        params.extend(counties)
    if year_from is not None:
        clauses.append(f"{c}year >= ?")
        params.append(year_from)
    if year_to is not None:
        clauses.append(f"{c}year <= ?")
        params.append(year_to)
    if offences:
        clauses.append(f"{c}offence_code IN ({_placeholders(len(offences))})")
        params.extend(offences)

    return (" AND ".join(clauses) if clauses else "1=1"), params


def offence_totals_by_key(
    where: str, params: list[Any], key_column: str
) -> dict[str, list[dict[str, Any]]]:
    """Offence split per station, keyed by ``key_column``, largest first."""
    with db.cursor() as cur:
        rows = cur.execute(
            f"SELECT {key_column} AS k, offence_code, offence_label,"
            f" SUM(incidents) AS total FROM crime WHERE {where}"
            f" GROUP BY {key_column}, offence_code",
            params,
        ).fetchall()

    out: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        out.setdefault(row["k"], []).append(
            {
                "offence_code": row["offence_code"],
                "offence_label": row["offence_label"],
                "total": row["total"],
            }
        )
    for items in out.values():
        items.sort(key=lambda item: -item["total"])
    return out
