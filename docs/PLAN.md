# Dublin Analysis — Implementation Plan

A web application that maps recorded crime across **Dublin, Kildare and Meath** and
shows **3-bed rental statistics** per area, plus a panel that locates either a full
**Eircode** or an incomplete Daft-style address on the map.

---

## 1. Scope

| # | Feature | Status |
|---|---------|--------|
| F1 | Interactive crime map, 2003–2025 | Done |
| F2 | Heatmap weighted by incident count, filterable by year and offence | Done |
| F3 | Station detail with per-offence split and a full-history trend | Done |
| F4 | **One choropleth area per station** (1:1 with the station points) | Done |
| F5 | Published Garda district choropleth, incl. per-1,000 rates | Done |
| F6 | 3-bed rent statistics per area, display only | Done |
| F7 | Location lookup: full **Eircode** or incomplete address | Done |
| F8 | Daft deep link for live listings | Done |

Out of scope: user accounts, incident-level point data (not public, see §2), automated
scraping of listing sites, predictive modelling.

---

## 2. The constraint that shapes the whole design

**Incident-level coordinates are not public.** An Garda Síochána does not publish
per-incident latitude/longitude from PULSE. The finest *official public* geographic
granularity is the **Garda Station catchment**.

The map therefore offers two area models, and the UI makes the difference explicit:

* **Station areas (catchments)** — derived Voronoi cells, **one area per station**, so
  the number of choropleth areas equals the number of station points. This is the
  default and the closest honest approximation of "where each station takes its records
  from".
* **Districts** — the 96 published Garda polygons, where several stations share one
  area. Coarser, but official, and the only level with a published population, so it is
  the only layer offering per-1,000 rates.

Any claim of "exact place" would be misleading. What is delivered is "which station
area, how much of which offence, in which year".

---

## 3. Verified data sources

Everything below was called and measured during implementation, not assumed.

### 3.1 Crime — CSO PxStat CJA11

| Item | Value |
|------|-------|
| Table | **CJA11**, "Recorded crime incidents (New Garda Operating Model)" |
| CSV | `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/CJA11/CSV/1.0/en` |
| Metadata | `…Cube_API.ReadMetadata/CJA11` |
| Shape | 1 statistic × **23 years** × **564 stations** × **14 offence groups** |
| Rows | **181,608** verified |
| Licence | CC-BY-4.0 |

> The separator after `Cube_API` is a **dot**, not a slash. A slash returns an instant
> `400 "RESTful method not found"` that reads like an outage. The CSV is UTF-8 with a
> BOM, so decode as `utf-8-sig`.

Offence groups (14): `03` assaults/harassment, `04` dangerous acts, `05` kidnapping,
`06` robbery, `07` burglary, `08` theft, `09` fraud, `10` drugs, `11` weapons,
`12` damage to property, `13` public order, `14` road/traffic, `15` against government,
`16` other.

### 3.2 Garda station points — 567

| Item | Value |
|------|-------|
| Layer | Esri Ireland `GardaStations`, layer 0 |
| URL | `https://services6.arcgis.com/MmUrOQU5v1he9gfS/arcgis/rest/services/GardaStations/FeatureServer/0` |
| Count | **567** |
| Fields | `StationName, DIVISION_H, STN_CODE, ADDRESS, COUNTY, LONGITUDE, LATITUDE, …` |

`STN_CODE` is *not* the CSO code (see §5), `COUNTY` is served uppercase, and one
`STN_CODE` is duplicated across two Galway stations.

### 3.3 Garda district polygons — 96

| Item | Value |
|------|-------|
| Layer | Esri Ireland `GardaDistricts`, layer 0 |
| URL | `https://services6.arcgis.com/MmUrOQU5v1he9gfS/arcgis/rest/services/GardaDistricts/FeatureServer/0` |
| Count | **96** |
| Fields | `DistrictName, DistrictCode, Division, County, PopulationbyDistrict, Households, …` |

Supplies `PopulationbyDistrict`, the only free source of a population denominator.

### 3.4 Rent — CSO PxStat RIA02

| Item | Value |
|------|-------|
| Table | **RIA02**, "RTB Average Monthly Rent Report" |
| Bedrooms | `-` all, `01` one, `02` two, **`03` three** ← target, `06/07/08` ranges |
| Property type | `-` all types, `01`–`05` specific |
| Locations | **446**, granular (`145900 Naas, Kildare`, `158100 Navan, Meath`, `123300 Swords, Dublin`) |
| Years | **2008–2025** |

**"3 bed any bath"** = `Bedrooms = 03` with `Property Type = -`. The table has no
bathroom dimension, so "any bath" is satisfied by design.

### 3.5 Geocoding and Eircodes — OpenStreetMap / Nominatim

**A free Eircode lookup is possible, and it is property-precise.** OpenStreetMap
carries Eircode centroids, so Nominatim resolves a full Eircode directly. Measured on
30 real Eircodes taken from OSM within the three counties:

| Outcome | Count |
|---------|-------|
| Resolved inside Dublin/Kildare/Meath | **28 / 30 (93%)** |
| Not found in OSM | 2 |
| Wrong country | 0 |

Two Eircodes sharing a routing key resolve to distinct points, confirming property
rather than district precision:

```text
D01 T9R2 -> 53.350064,-6.252717
D01 F5P2 -> 53.349404,-6.260640
D01 X2P2 -> 53.348622,-6.228265
```

**The `countrycodes=ie` filter is mandatory.** Without it a routing key matches foreign
places: `D02 XY45` resolved to a street in **Barcelona** and `T12 AB12` to a site in
**Indonesia**. Results are additionally bounded to the Dublin/Kildare/Meath box.

**A routing key alone is refused.** `K67` covers a whole postal district, so a centroid
would look precise while being kilometres out.

No free dedicated Eircode service exists (all verified):

| Service | Result |
|---------|--------|
| `api.zippopotam.us/ie/K67` | 404, no Irish data |
| `api.postcodes.io/postcodes/K67AH28` | 404, UK only |
| Official Eircode Address Database | commercially licensed |
| CSO Small Areas 2022 | published but not open-licensed |

**Nominatim policy:** ≤ 1 request/second (enforced server-side), results cached, no bulk
geocoding, visible attribution. The `User-Agent` must be descriptive but must **not**
contain parentheses or look like a browser: both are rejected with HTTP 403, even
though the published policy suggests the parenthesised form.

### 3.6 Daft.ie — compliance decision

`https://www.daft.ie/robots.txt` disallows `/api` (except `/api/sitemap*`), `/offset=`,
`/sort_by=`, `*from_search*`, `/photo_search=` and several bots outright.

**Daft is not scraped.** Area-level rent comes from CSO/RTB, and live listings are
reached by a deep link the user opens. The slug convention is not the obvious
"town-county" one and is pinned by tests, because a wrong slug simply 404s:

```text
'Naas, Kildare'         -> naas-co-kildare
'Dun Laoghaire, Dublin' -> dun-laoghaire-co-dublin
'Dublin 15'             -> dublin-15
'Dublin'                -> dublin
```

---

## 4. Architecture

```mermaid
flowchart LR
  subgraph Sources["External sources (via egress proxy)"]
    CJA11["CSO PxStat CJA11"]
    RIA02["CSO PxStat RIA02"]
    AGOL["Esri Ireland<br/>567 stations + 96 districts"]
    NOM["Nominatim / OSM<br/>address + Eircode"]
  end

  subgraph ETL["api/scripts"]
    S1["fetch_geography.py<br/>stations, districts, catchments"]
    S2["build_data.py<br/>join, filter, validate coverage"]
    S3["build_rent.py<br/>3-bed series per area"]
  end

  subgraph Store["data/"]
    SQL[("cache.sqlite")]
    GEO["stations.geojson<br/>districts.geojson"]
  end

  subgraph API["api/dublin_analysis"]
    R["routers/<br/>crime · rent · geocode · geo"]
    SV["services/<br/>cso · geocoder · rental · aggregate"]
    G["geo/stations.py<br/>match_key · geometry · catchments"]
  end

  subgraph UI["ui/ — React + MapLibre"]
    MAP["MapView"]
    FIL["FilterPanel · LayerControls"]
    PAN["StatsPanel · Legend · LocationSearchPanel"]
  end

  CJA11 --> S2
  RIA02 --> S3
  AGOL --> S1
  S1 --> SQL
  S1 --> GEO
  S2 --> SQL
  S3 --> SQL
  G --> S1
  SQL --> SV
  GEO --> G
  NOM -.-> SV
  SV --> R
  G --> R
  R --> MAP
  R --> FIL
  R --> PAN
```

**Two-process dev layout**

```text
api : uvicorn dublin_analysis.app:app --port 8000
ui  : Vite on :5173, proxying /api to :8000
```

Vite proxies `/api`, so the browser sees a single origin and no CORS setup is needed.

**Why a pre-built SQLite + GeoJSON cache:** CJA11 is ~50 MB of CSV. ETL runs on demand,
the API reads only local files, and page loads never touch CSO. Outbound calls happen in
exactly three places: the geocoder, the basemap tile proxy, and manual ETL reruns.

**Egress proxy.** On a network with no direct internet route, set `HTTPS_PROXY` (Intel:
`http://proxy-ir.intel.com:911`). Symptom if unset: CSO and OSM hang until timeout while
ArcGIS succeeds. For the same reason basemap tiles are served through
`/api/geo/tiles/...`, with a one-time frontend probe that falls back to the proxy.

---

## 5. Data model and the join

```sql
crime(station_code, station_name, match_key, division, county,
      year, offence_code, offence_label, incidents)
  PRIMARY KEY (station_code, year, offence_code)

stations(id, station_code, station_name, match_key, county, division, address, lat, lon)
  -- surrogate id: one STN_CODE is duplicated in the source layer

rent(location_code, location_label, area_slug, county, year,
     bedrooms, property_type, avg_monthly_eur)
  PRIMARY KEY (location_code, year, bedrooms, property_type)

geocode_cache(query_hash, query, response, created_at)
meta(key, value)
```

### The join, and the four traps in it

1. **The code systems are incompatible.** CJA11 uses the CSO numeric code (`63303`);
   the geometry layer's `STN_CODE` is An Garda Síochána's internal code (`2805C`). A code
   join matches nothing, so the join is on a normalised name.
2. **`COUNTY` is uppercase** (`DUBLIN`) and is canonicalised on ingest so the GeoJSON and
   the table agree.
3. **The name join double-counts.** `match_key` is a normalised name and names repeat
   nationally: `Blackrock` is `65101` (Dublin), `31104` (Cork) *and* `14301` (Louth);
   `Bridewell` exists in Dublin and Cork. Joining crime rows to every matching geometry
   row credited Cork's and Louth's incidents to Dublin — Bridewell read **154,028 instead
   of 77,014**. Two fixes together: filter on the CSO code prefix
   (`geo.expected_in_scope`) **and** resolve one geometry per key
   (`geo.resolve_station_geometry`).
4. **Districts have no name join.** The district layer's `Division` is
   `"DMR North Central"` while `crime.division` holds station names such as
   `"STORE STREET"`, so a name join yields zero rows. Stations are assigned to districts
   geometrically instead (`geo.station_districts`, Shapely `contains`).

Also handled: Irish-language CSO labels (`Baile A tha Bui` → **Athboy**, not Oldcastle,
which is `An Seanchaisteal`; `Kells Ceanannus Mor` → Kells), the geometry typo
`DUNSAUGHLIN`, CSO county qualifiers (`Bridewell Dublin`), and trailing spaces.

**Coverage is asserted in the direction that matters** — how many in-scope stations can
be populated with crime rows — not nationally. The national figure is a poor signal
because ~475 stations legitimately have no geometry match (CSO uses Irish names for
Gaeltacht stations). Measured: **72 of 73 in-scope stations have crime data** (only
`stepaside` has none), and the 13 stations that look missing sit in a division shared
with Westmeath (Mullingar, Athlone, Glasson) so they are correctly excluded.

### Station catchments

`geo.station_catchments` derives one area per station: Voronoi tessellation of the
in-scope points, clipped to the union of the district outlines containing them. Verified:
73 cells for 73 stations, every station inside its own cell, and
`sum(cell areas) / union area = 1.0000`, i.e. no overlap and no gaps.

---

## 6. API contract

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | liveness, row counts, catchment count |
| GET | `/api/crime/meta` | years, offences, counties, station/catchment/district counts, caveats |
| GET | `/api/crime/stations` | station points with `total` and full `series` |
| GET | `/api/crime/catchments` | **one polygon per station** (the 1:1 choropleth) |
| GET | `/api/crime/districts` | published districts, incl. `rate_per_1000`, `population` |
| GET | `/api/crime/series` | per-year series for a station or county |
| GET | `/api/crime/summary` | totals, top stations, top offences |
| GET | `/api/rent/meta` · `/series` · `/areas` | 3-bed series, YoY, Daft deep link |
| GET | `/api/geo/tiles/{z}/{x}/{y}.png` | caching basemap tile proxy |
| POST | `/api/geocode` | Eircode **or** address → coordinates + confidence band |
| GET | `/api/geocode/suggest` | typeahead over local names, no external calls |

Shared filter params: `county`, `year_from`, `year_to`, `offence` (repeatable).

**Measured reconciliation** (2016–2025, three counties): stations **1,352,921** =
catchments **1,352,921** = summary **1,352,921**, over **72 station points and 72
catchment areas**. Any change that breaks this is a bug, not rounding.

Geocode response:

```json
{
  "query": "K67 AH28",
  "matched": true,
  "lat": 53.4575968, "lon": -6.2210221,
  "label": "K67 AH28, Swords Village DED 1986, Swords, Fingal, County Dublin",
  "confidence": "exact",
  "mode": "eircode",
  "eircode": "K67 AH28",
  "eircode_routing_key": "K67",
  "in_scope": true,
  "candidates": [],
  "warnings": []
}
```

`confidence` ∈ `{exact, street_level, locality, coarse, none}`; `mode` ∈
`{eircode, address}`. Both are rendered as badges so an approximate address match can
never be mistaken for an exact Eircode hit.

---

## 7. Frontend

React 19 · Vite 8 · TypeScript 5.9 · MapLibre GL 6 · TanStack Query 5 · Recharts 3.

**Theme: "Editorial Crimson."** A light, warm-paper print-atlas aesthetic — Fraunces
display serif against Work Sans body text, double rules, and a committed red palette.
The basemap is desaturated so the data reads as the subject.

**Colour semantics** are deliberate and non-overlapping:

| Layer | Ramp | Why |
|-------|------|-----|
| Station areas (one per station) | **Crimson** (`#fbe9e5` → `#8c1d13`) | The primary, finest-grain view |
| Districts (several stations each) | **Burgundy** (`#f2e3e2` → `#4d1119`) | Deeper and violet-leaning, so it is never confused with crimson |
| Heatmap | crimson → burgundy | Sequential, transparent at zero |

Tiles behave like buttons: hover deepens the shade and thickens the outline, and
clicking **locks** a dark selected shade that persists after the pointer leaves.

**Station points are an overlay, not a view.** They render as white anchors on top of
whichever area layer is active (or alone on the heatmap), so areas and points are
readable together. The overlay has its own toggle, and hovering an anchor highlights
the area that owns it.

```text
┌───────────────────────────────────────────────────────────────┐
│ Header — title · counts · data-as-of · caveats                 │
├──────────────┬──────────────────────────────┬─────────────────┤
│ FilterPanel  │          MapView             │ StatsPanel      │
│ counties     │  Station areas (crimson)     │  totals         │
│ year range   │  Districts (burgundy)        │  tile detail    │
│ offences     │  Heatmap                     │  rent 3-bed     │
│              │  + station anchors overlay   ├─────────────────┤
│              │  + rent points + marker      │ LocationSearch  │
├──────────────┴──────────────────────────────┴─────────────────┤
│ Legend · scale · attribution (CSO / Esri / OSM)                │
└───────────────────────────────────────────────────────────────┘
```

**Components:** `MapView`, `LayerControls`, `FilterPanel`, `StatsPanel`, `Legend`,
`LocationSearchPanel`. **Hooks:** `useFilterState` (mirrored into the URL),
`useCrimeData` (debounced server state). An area layer is fetched only when displayed.

Colour ramps are quantile-scaled to the actual values: the ramp fractions are
relative, so using them as literal stops against six-figure counts collapsed every
area onto the final colour.

---

## 8. Delivery status

| Phase | Deliverable | Status |
|-------|-------------|--------|
| P0 | venv, package layout, plan, `.env.example` | Done |
| P1 | Geography ETL, catchments, in-scope coverage asserted | Done |
| P2 | Crime API + map, station detail | Done |
| P3 | 1:1 station-area choropleth, district choropleth + per-1,000 | Done |
| P4 | Rent ETL, series API, rent panel, Daft deep link | Done |
| P5 | Eircode + address lookup with confidence bands | Done |
| P6 | Legend, caveats, empty states, responsive layout, static build | Done |
| P7 | Editorial Crimson theme; tiles as buttons; station overlay; `run.bat` | Done |
| P8 | CI, vitest, self-hosted tiles | Not started |

**Verification:** 70 API tests, `ruff` clean, `tsc --noEmit` clean on both configs,
`vite build` succeeds, and the three crime views reconcile to 1,352,921. Heatmap,
station areas, districts, rent, both lookup modes, tile hover/selection and the
`run.bat` launcher were all exercised in the browser at desktop and phone widths.

---

## 9. Compliance, correctness and attribution

* **Attribution** always visible: crime and rent **CSO (CC-BY-4.0)**; geometry
  **Esri Ireland / An Garda Síochána**; basemap, address and Eircode lookup
  **OpenStreetMap contributors (ODbL)**.
* **Never scrape Daft.ie.** Deep links only, built with their slug rules.
* **Nominatim:** ≤ 1 req/s, cached, no bulk geocoding, non-parenthesised descriptive UA.
* **Eircodes:** every query pinned with `countrycodes=ie` and bounding-box checked;
  routing keys alone refused.
* **Granularity caveat** next to the map at all times: station-catchment density is not
  point-of-crime data. Catchment boundaries are derived, not official.
* **Non-comparability warnings** surfaced in the UI: fraud (09) before/after Q3 2023, and
  the Garda Operating Model amalgamations.
* **Per-1,000 rates are district-level only**, because population is published per
  district. Stations and catchments expose raw counts, and the UI says why.
* **Privacy:** aggregate published statistics only; geocoded inputs cached briefly and
  never joined to individuals.

---

## 10. Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Station name↔geometry join failures | Missing map points | `match_key` + overrides; ETL asserts in-scope coverage and fails below 95% |
| Repeat place names | Silent double-counting | CSO code-prefix check + single-valued geometry resolution |
| No public incident coordinates | "Exact place" expectation unmet | Catchment overlay, explicit caveat, area/vs-station panel wording |
| Derived catchment boundaries | Edge points attributed to a neighbour | Stated in UI; district layer kept for the official view |
| Eircode misses (7% of sample) | Lookup fails for some codes | Clear "not in OSM" warning; falls back to the address path |
| Eircode false positives abroad | Marker in another country | `countrycodes=ie` + bounding-box guard |
| Nominatim 1 req/s | Slow panel under load | Server-side throttle, SQLite cache, local typeahead first |
| CJA11 revision/re-basing | Silent history changes | Store the CSO `updated` stamp; show "data as of"; rerun ETL on demand |

---

## 11. Folder structure

```text
dublin-analysis/
├─ run.bat                           # one-command launcher (auto-picks a free port)
├─ pyproject.toml                    # pytest + ruff config, editable-install metadata
├─ README.md  .env.example  .gitignore
├─ docs/
│  ├─ PLAN.md                        # this file
│  └─ DATA_SOURCES.md                # endpoint, field and Eircode reference
├─ api/
│  ├─ requirements.txt  requirements-dev.txt
│  ├─ dublin_analysis/
│  │  ├─ app.py                      # FastAPI app, router mounts, CORS
│  │  ├─ config.py                   # settings incl. egress proxy
│  │  ├─ db.py                       # schema, connection, meta helpers
│  │  ├─ models.py                   # request/response schemas
│  │  ├─ geo/stations.py             # match_key, geometry, districts, catchments
│  │  ├─ routers/
│  │  │  ├─ health.py  crime.py  rent.py  geo.py  geocode.py
│  │  └─ services/
│  │     ├─ cso.py                   # PxStat fetch/parse
│  │     ├─ geocoder.py              # Eircode + address lookup
│  │     ├─ rental.py                # RIA02 series + Daft links
│  │     └─ aggregate.py             # query building
│  ├─ scripts/
│  │  ├─ fetch_geography.py          # stations, districts, catchments
│  │  ├─ build_data.py               # CJA11 -> crime table
│  │  └─ build_rent.py               # RIA02 -> rent table
│  └─ tests/
│     ├─ test_station_join.py        # name join, overrides, collisions
│     ├─ test_geocoder.py            # Eircode regex, noise, confidence
│     └─ test_aggregate_and_links.py # filters + Daft slugs
├─ ui/
│  ├─ index.html  package.json  vite.config.ts   # ports from DUBLIN_API_PORT / UI_
│  ├─ tsconfig.json                  # src (DOM)
│  └─ tsconfig.node.json             # vite.config.ts (Node)
└─ data/
   ├─ raw/  tiles/                   # gitignored
   └─ processed/
      ├─ cache.sqlite
      ├─ stations.geojson
      └─ districts.geojson
```

**TypeScript config note:** `baseUrl` is deprecated in TypeScript 5.9 and was the source
of the editor squiggle. It has been removed; `paths` resolves correctly without it
because every mapping starts with `./`. `vite.config.ts` has its own config so Node types
do not leak into `src/`.
