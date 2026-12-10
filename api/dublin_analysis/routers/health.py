"""Liveness and data-build status."""

from fastapi import APIRouter

from dublin_analysis import db
from dublin_analysis.models import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    if not db.is_built():
        return HealthResponse(
            status="degraded",
            data_built=False,
            detail="Data cache missing. Run the api/scripts build steps (see README).",
        )

    with db.cursor() as cur:
        crime_rows = cur.execute("SELECT COUNT(*) FROM crime").fetchone()[0]
        rent_rows = cur.execute("SELECT COUNT(*) FROM rent").fetchone()[0]
        station_count = cur.execute("SELECT COUNT(DISTINCT station_code) FROM crime").fetchone()[0]

    return HealthResponse(
        status="ok",
        data_built=True,
        crime_rows=crime_rows,
        rent_rows=rent_rows,
        station_count=station_count,
        catchment_count=station_count,  # 1:1 with stations by construction
        data_as_of=db.get_meta("crime_data_as_of"),
    )
