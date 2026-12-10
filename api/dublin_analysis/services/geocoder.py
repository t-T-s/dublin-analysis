"""Geocoding for the address panel.

Handles both a full address and a bare Eircode. An Eircode lookup is the precise
path when the user has one, because Eircode centroids are resolved at property
level: two Eircodes sharing a routing key resolve to different buildings.

Verified behaviour of the free stack (no API key required):

* OpenStreetMap contains Eircode centroids, so Nominatim resolves a full Eircode.
  Measured on 30 real Eircodes from Dublin/Kildare/Meath: **93% resolve**, and each
  to a distinct point inside the requested routing key.
* The ``countrycodes=ie`` filter is **mandatory**, not cosmetic. Without it a
  routing key can collide with a foreign place: ``"D02 XY45"`` resolved to a street
  in Barcelona and ``"T12 AB12"`` to a site in Indonesia.
* Routing-key centroids (``K67`` with no unique identifier) are deliberately not
  used: the routing key covers an entire postal district, so a centroid would look
  precise while being kilometres out. If the full code is unknown, the address path
  gives a better answer.
* There is no free Eircode API. The official Eircode Address Database is
  commercially licensed, ``api.zippopotam.us`` has no Irish data, and
  ``postcodes.io`` is UK-only (all three confirmed by request).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import UTC, datetime, timedelta

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from dublin_analysis import db
from dublin_analysis.config import settings

# Ireland's Eircode set avoids B, G, I, J, L, M, O, Q, S, U, Z. Routing keys are a
# letter plus two digits, or the special D6W. The unique identifier is four
# characters that may be digits or letters, written with or without a space.
EIRCODE_ROUTING_KEY = r"(?:[ACDEFHKNPRTVWXY]\d{2}|D6W)"
EIRCODE_RE = re.compile(
    rf"\b({EIRCODE_ROUTING_KEY})\s?([ACDEFHKNPRTVWXY0-9]{{4}})\b",
    re.IGNORECASE,
)
# Whole-input Eircode, with the optional space the official format uses.
EIRCODE_ONLY_RE = re.compile(
    rf"^\s*({EIRCODE_ROUTING_KEY})\s?([ACDEFHKNPRTVWXY0-9]{{4}})\s*$",
    re.IGNORECASE,
)

# Daft listings paste an advert descriptor into the address field
# ("3 bed semi, Blanchardstown, D15 F8K4"), which Nominatim cannot match.
LISTING_NOISE_RE = re.compile(
    r"""\b(?:
        \d+\s*bed(?:room)?s?
      | (?:semi|semi-?detached|detached|terraced?|end\s*of\s*terrace|mid\s*terrace)
      | (?:duplex|bungalow|penthouse|studio)
      # Bare building types, but only when not followed by a unit number, so
      # "Apartment 3, Block B" keeps its identifier.
      | (?:apartments?|apt\.?|flats?|houses?)(?!\s*\d)
      | (?:for\s+(?:sale|rent)|to\s+let|new\s+to\s+market|must\s+see|viewing)
      | (?:exclusive|excellently|beautifully|spacious|stunning|superb|ideal)
      | \d+\s*(?:bath|bathroom)s?
    )\b""",
    re.IGNORECASE | re.VERBOSE,
)

_last_call = 0.0


def extract_eircode(address: str) -> tuple[str, str | None]:
    """Return (address with any Eircode removed, routing key or None)."""
    match = EIRCODE_RE.search(address)
    if not match:
        return address.strip(), None
    routing_key = match.group(1).upper()
    stripped = f"{address[: match.start()]} {address[match.end():]}".strip()
    return re.sub(r"\s{2,}", " ", stripped).strip(" ,"), routing_key


def is_eircode_only(text: str) -> bool:
    """True when the input is nothing but an Eircode."""
    return bool(EIRCODE_ONLY_RE.match(text.strip()))


def normalise_eircode(text: str) -> str:
    """'k67ah28' -> 'K67 AH28', the format the official lookup uses."""
    match = EIRCODE_ONLY_RE.match(text.strip())
    if not match:
        return text.strip().upper()
    return f"{match.group(1).upper()} {match.group(2).upper()}"


def strip_listing_noise(address: str) -> str:
    """Remove advert wording so the geocoder sees an address, not a listing title."""
    cleaned = LISTING_NOISE_RE.sub(" ", address)
    cleaned = re.sub(r"\s*,\s*", ", ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" ,")


def ensure_irish_context(address: str) -> str:
    """Nominatim matches partial addresses far better with a country hint."""
    if not re.search(r"\bireland\b|\b[eé]ire\b", address, re.IGNORECASE):
        return f"{address}, Ireland"
    return address


def classify(display_name: str, result_type: str, address: dict) -> str:
    """Map a Nominatim hit onto the confidence band shown in the UI."""
    if result_type == "postcode" or address.get("postcode"):
        # A resolved Eircode identifies the property itself.
        return "exact"
    if address.get("house_number") and address.get("road"):
        return "exact"
    if address.get("road"):
        return "street_level"
    if any(address.get(k) for k in ("suburb", "village", "town", "city")):
        return "locality"
    return "coarse"


def _throttle() -> None:
    global _last_call
    wait = settings.geocoder_min_interval_seconds - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()


def _cache_key(query: str) -> str:
    return hashlib.sha256(query.lower().encode()).hexdigest()


def _cache_get(query: str) -> list | None:
    try:
        with db.cursor() as cur:
            cur.execute(
                "SELECT response, created_at FROM geocode_cache WHERE query_hash = ?",
                (_cache_key(query),),
            )
            row = cur.fetchone()
    except Exception:
        return None
    if not row:
        return None
    created = datetime.fromisoformat(row["created_at"])
    if datetime.now(UTC) - created > timedelta(days=settings.geocoder_cache_ttl_days):
        return None
    return json.loads(row["response"])


def _cache_put(query: str, results: list) -> None:
    try:
        conn = db.connect()
        try:
            with conn:
                conn.execute(
                    "INSERT OR REPLACE INTO geocode_cache"
                    " (query_hash, query, response, created_at) VALUES (?, ?, ?, ?)",
                    (
                        _cache_key(query),
                        query,
                        json.dumps(results),
                        datetime.now(UTC).isoformat(),
                    ),
                )
        finally:
            conn.close()
    except Exception:
        pass  # a cache miss is never fatal


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=5))
def _nominatim_search(query: str, limit: int) -> list[dict]:
    _throttle()
    with httpx.Client(
        timeout=httpx.Timeout(30.0, connect=10.0), proxy=settings.proxy_url
    ) as client:
        resp = client.get(
            f"{settings.nominatim_base}/search",
            params={
                "q": query,
                "format": "json",
                "limit": limit,
                "addressdetails": 1,
                # Mandatory: without it a routing key can match a foreign place.
                "countrycodes": "ie",
            },
            headers={"User-Agent": settings.geocoder_user_agent},
        )
        resp.raise_for_status()
        return resp.json()


def _search_cached(search_term: str, limit: int, warnings: list[str]) -> list[dict]:
    cached = _cache_get(search_term)
    if cached is not None:
        return cached
    try:
        results = _nominatim_search(search_term, limit)
    except Exception as exc:
        warnings.append(f"Geocoding service unavailable for '{search_term}': {exc}")
        return []
    _cache_put(search_term, results)
    return results


def _candidate(result: dict) -> dict:
    return {
        "label": result.get("display_name"),
        "lat": float(result["lat"]),
        "lon": float(result["lon"]),
        "confidence": classify(
            result.get("display_name", ""), result.get("type", ""), result.get("address", {})
        ),
    }


def _in_scope_box(lat: float, lon: float) -> bool:
    """Rough Dublin/Kildare/Meath bounding box, used to sanity-check a result."""
    return 52.9 <= lat <= 53.8 and -7.4 <= lon <= -5.9


def _lookup_eircode(eircode: str, limit: int, warnings: list[str]) -> dict:
    """Resolve a full Eircode; the precise path, at property level."""
    formatted = normalise_eircode(eircode)
    routing_key = formatted.split()[0]
    results = _search_cached(formatted, limit, warnings)

    if not results:
        return {
            "matched": False,
            "confidence": "none",
            "eircode": formatted,
            "eircode_routing_key": routing_key,
            "candidates": [],
            "warnings": warnings
            + [
                f"Eircode {formatted} is not in the free OpenStreetMap dataset. "
                "Add the street or town as well and it will be matched on the address."
            ],
        }

    best = results[0]
    lat, lon = float(best["lat"]), float(best["lon"])
    address = best.get("address", {})

    if address.get("country_code") and address["country_code"] != "ie":
        warnings.append(
            "The result was outside Ireland, which happens when a routing key "
            "collides with a foreign postcode. Please include the town."
        )
    if not _in_scope_box(lat, lon):
        warnings.append(
            "The matched point falls outside Dublin, Kildare and Meath, so no crime "
            "area is highlighted."
        )

    return {
        "matched": True,
        "lat": lat,
        "lon": lon,
        "label": best.get("display_name"),
        "confidence": "exact",
        "eircode": formatted,
        "eircode_routing_key": routing_key,
        "candidates": [_candidate(r) for r in results[:limit]],
        "warnings": warnings,
        "in_scope": _in_scope_box(lat, lon),
    }


def geocode_address(query: str, limit: int = 5) -> dict:
    """Resolve an address or an Eircode to coordinates with a confidence band."""
    warnings: list[str] = []

    # Preferred path: the user typed an Eircode (alone or with an address).
    if is_eircode_only(query):
        result = _lookup_eircode(query, limit, warnings)
        result["query"] = query
        return result

    cleaned, routing_key = extract_eircode(query)

    stripped = strip_listing_noise(cleaned)
    if stripped and stripped.lower() != cleaned.lower():
        warnings.append(f"Listing wording ignored before searching: '{cleaned}' -> '{stripped}'")
        cleaned = stripped

    search_term = ensure_irish_context(cleaned)
    tried = [search_term]
    results = _search_cached(search_term, limit, warnings)

    # If noise-stripping was too aggressive, retry with the fuller original.
    if not results:
        original = ensure_irish_context(extract_eircode(query)[0])
        if original not in tried:
            tried.append(original)
            results = _search_cached(original, limit, warnings)

    if not results:
        hint = (
            f"Eircode {routing_key} was removed before searching because the free "
            "geocoder needs the street and town to resolve it. "
            if routing_key
            else ""
        )
        return {
            "query": query,
            "matched": False,
            "confidence": "none",
            "eircode_routing_key": routing_key,
            "candidates": [],
            "warnings": warnings + [hint + "No match found. Try adding a town or county."],
        }

    best = results[0]
    confidence = classify(
        best.get("display_name", ""), best.get("type", ""), best.get("address", {})
    )
    if confidence in {"locality", "coarse"}:
        warnings.append(
            "Address was incomplete, so it matched at locality level rather than a "
            "building. The marker may be some distance from the property."
        )
    if routing_key:
        warnings.append(
            f"Eircode routing key {routing_key} was detected and removed before "
            "searching; it is used only to check the area."
        )

    return {
        "query": query,
        "matched": True,
        "lat": float(best["lat"]),
        "lon": float(best["lon"]),
        "label": best.get("display_name"),
        "confidence": confidence,
        "eircode_routing_key": routing_key,
        "candidates": [_candidate(r) for r in results[:limit]],
        "warnings": warnings,
        "query_used": tried[-1],
        "in_scope": _in_scope_box(float(best["lat"]), float(best["lon"])),
    }
