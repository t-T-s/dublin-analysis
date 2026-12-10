"""CSO PxStat access. CJA11 (crime, station level) and RIA02 (rent, area level).

Both tables are served from the same ``ReadDataset`` pattern. Note the **dot**
after ``Cube_API`` — a slash-separated path returns an instant
``400 "RESTful method not found"`` which reads like an outage.
"""

from __future__ import annotations

import io
from typing import Any

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from dublin_analysis.config import settings

_TIMEOUT = httpx.Timeout(180.0, connect=20.0)
# CJA11 is roughly 50 MB of CSV, so downloads get their own generous budget.
_DOWNLOAD_TIMEOUT = httpx.Timeout(600.0, connect=30.0, read=300.0)


def csv_url(table: str) -> str:
    return f"{settings.cso_pxstat_base}.ReadDataset/{table}/CSV/1.0/en"


def metadata_url(table: str) -> str:
    return f"{settings.cso_pxstat_base}.ReadMetadata/{table}"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def fetch_metadata(table: str) -> dict[str, Any]:
    with httpx.Client(
        timeout=_TIMEOUT, follow_redirects=True, proxy=settings.proxy_url
    ) as client:
        resp = client.get(metadata_url(table))
        resp.raise_for_status()
        return resp.json()


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def fetch_csv(table: str) -> pd.DataFrame:
    """Download a PxStat table as a DataFrame. Served with a UTF-8 BOM."""
    with httpx.Client(
        timeout=_DOWNLOAD_TIMEOUT, follow_redirects=True, proxy=settings.proxy_url
    ) as client:
        resp = client.get(csv_url(table))
        resp.raise_for_status()
        text = resp.content.decode("utf-8-sig")
    return pd.read_csv(io.StringIO(text), dtype=str)
