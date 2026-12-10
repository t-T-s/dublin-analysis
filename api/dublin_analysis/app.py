"""FastAPI application.

Routers are mounted under /api. The service reads local caches built by
api/scripts; the only outbound calls are the geocoder and the basemap tile proxy.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from dublin_analysis.config import settings
from dublin_analysis.routers import crime, geo, geocode, health, rent

app = FastAPI(
    title="Dublin Analysis API",
    description=(
        "Recorded crime (CSO CJA11) and 3-bed rental statistics (CSO RIA02) for "
        "Dublin, Kildare and Meath, plus address and Eircode geocoding."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(crime.router, prefix="/api/crime", tags=["crime"])
app.include_router(rent.router, prefix="/api/rent", tags=["rent"])
app.include_router(geo.router, prefix="/api/geo", tags=["geo"])
app.include_router(geocode.router, prefix="/api/geocode", tags=["geocode"])
