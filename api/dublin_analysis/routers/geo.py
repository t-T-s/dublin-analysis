"""Caching basemap tile proxy.

This development network has no direct route to the public internet, and the backend
already reaches OpenStreetMap through the configured egress proxy, so the browser
loads tiles from the same origin. Tiles are cached on disk so panning does not
re-fetch.

For a real deployment, point the frontend at a tile provider or a self-hosted tile
server via ``VITE_TILE_URL_TEMPLATE`` instead of proxying through the Python process.
"""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Response

from dublin_analysis.config import settings

router = APIRouter()

OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
MIN_ZOOM = 6
MAX_ZOOM = 19
TILE_TTL_SECONDS = 14 * 86400


def _cache_path(z: int, x: int, y: int) -> Path:
    return settings.tiles_path / str(z) / str(x) / f"{y}.png"


@router.get("/tiles/{z}/{x}/{y}.png")
def tile(z: int, x: int, y: int) -> Response:
    """Proxy one raster basemap tile, caching it on disk.

    A descriptive User-Agent and an on-disk cache are both expected by the
    OpenStreetMap tile usage policy; this route is for light interactive use only.
    """
    if not (MIN_ZOOM <= z <= MAX_ZOOM):
        raise HTTPException(400, f"Zoom {z} is outside {MIN_ZOOM}-{MAX_ZOOM}.")
    if not (0 <= x < 2**z) or not (0 <= y < 2**z):
        raise HTTPException(400, "Tile coordinates are out of range for this zoom.")

    cache_path = _cache_path(z, x, y)
    if cache_path.exists():
        return Response(
            content=cache_path.read_bytes(),
            media_type="image/png",
            headers={"Cache-Control": f"public, max-age={TILE_TTL_SECONDS}"},
        )

    try:
        with httpx.Client(
            timeout=httpx.Timeout(30.0, connect=15.0), proxy=settings.proxy_url
        ) as client:
            upstream = client.get(
                OSM_TILE_URL.format(z=z, x=x, y=y),
                headers={"User-Agent": settings.geocoder_user_agent},
            )
            upstream.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Basemap tile unavailable: {exc}") from exc

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_bytes(upstream.content)

    return Response(
        content=upstream.content,
        media_type="image/png",
        headers={"Cache-Control": f"public, max-age={TILE_TTL_SECONDS}"},
    )
