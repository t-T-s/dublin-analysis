# Data Sources Reference

Every endpoint here was called during planning and returned HTTP 200 with the
described shape. All are read-only and public.

---

## 1. Crime — CSO PxStat table CJA11

**"Recorded crime incidents (New Garda Operating Model)"**

| Endpoint | URL |
|----------|-----|
| CSV | `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/CJA11/CSV/1.0/en` |
| JSON-stat 2.0 | `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/CJA11/JSON-stat/2.0/en` |
| Metadata | `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadMetadata/CJA11` |

> **Mind the separator: it is a DOT, not a slash,** between `Cube_API` and
> `ReadDataset`/`ReadMetadata`. A slash-separated path returns an instant
> `400 "RESTful method not found"`, which is easy to misread as an outage. The
> base URL lives in `CSO_PXSTAT_BASE` and the suffix is appended in
> `cso_client.py`.
>
> The CSV is served with a UTF-8 BOM, so decode as `utf-8-sig` (Irish station
> names such as `Béal an Mhuirthead` depend on it).

**Cube shape:** `STATISTIC(1) × TLIST(A1) years(23) × C03037V05454 stations(564) × C02480V03003 offences(14)`

* Years: **2003–2025** (annual)
* Verified CSV size: **181,610 lines**
* Licence: CC-BY-4.0. Contact: `crime@cso.ie`
* Metadata `updated`: `2026-10-01T11:00:00Z` — record this and surface it as "data as of".

### CSV header

```text
"STATISTIC","Statistic Label","TLIST(A1)","Year","C03037V05454","Garda Station","C02480V03003","Type of Offence","UNIT","VALUE"
"CJA11C01","Recorded crime incidents","2003","2003","11101","Bailieboro, Louth/Cavan/Monaghan Division (11101)","03","Attempts/threats to murder, assaults, harassments and related offences (03)","Number","28"
```

### Offence groups (`C02480V03003`, 14 values)

`CJA11` uses the coarse groups only. The 89-value detailed classification
(`01`–`16` with sub-codes like `0111 Murder`) exists in `CJA01`/`CJQ01`.

| Code | Label |
|------|-------|
| 03 | Attempts/threats to murder, assaults, harassments and related offences |
| 04 | Dangerous or negligent acts |
| 05 | Kidnapping and related offences |
| 06 | Robbery, extortion and hijacking offences |
| 07 | Burglary and related offences |
| 08 | Theft and related offences |
| 09 | Fraud, deception and related offences |
| 10 | Controlled drug offences |
| 11 | Weapons and explosives offences |
| 12 | Damage to property and to the environment offences |
| 13 | Public order and other social code offences |
| 14 | Road and traffic offences |
| 15 | Offences against government, justice procedures and organisation of crime |
| 16 | Offences not elsewhere classified |

### Divisibility note

`size = [1, 23, 564, 14]` gives 181,608 value cells in row-major order
(`STATION` slowest, `OFFENCE` fastest) — matches the 181,610 CSV lines
(header + 181,609 rows, with one ragged trailing newline).

---

## 2. National / quarterly tables (cross-check only)

| Table | Cadence | Dimensions | Note |
|-------|---------|-----------|------|
| `CJA01` | Annual | `STATISTIC, TLIST(A1), C02480V03003` — `size=[1,23,89]` | National, 89 detailed offences, 2003–2025 |
| `CJQ01` | Quarterly | `STATISTIC, TLIST(Q1), C02480V03003` — `size=[1,94,89]` | National, 2003Q1–2026Q2 |
| `CJQ06` | Quarterly | same, 2003Q1–2025Q4 | National |
| `CJA11` | Annual | `size=[1,23,564,14]` | **Station-level — use this** |
| `RCD05` / `RCD06` | Quarterly/Annual | national | Detection rates |

**No station dimension** in `CJA01`/`CJQ01`/`CJQ06` — verified. They cannot be
mapped and are useful only to reconcile national totals.

### Non-comparability warnings (from CJA11/CJA01 metadata notes)

* **Fraud (09):** from Q3 2023 onwards reflects only incidents reported directly by
  the public, because of a Financial Institution reporting backlog. Pre/post Q3 2023
  fraud figures **are not comparable**; full-year 2023 is unavailable.
* **`0412_13`:** from Q1 2025 replaces `0412` and `0413` (drink/drug driving) because
  of a recording change; they can no longer be published separately.
* **`0213`:** from Q2 2023 included in `022` due to low numbers.
* Garda Operating Model amalgamated divisions; stations have opened and closed, which
  breaks station-level time series.

---

## 3. Finer crime granularity — SNSA series (optional)

Tables `SNSA31`–`SNSA38` etc. carry a `C03959V04717` **Garda Sub-Districts 2018**
dimension. Example `SNSA32` (Ballymun): Ballymun, Cabra, Coolock, Finglas, Mountjoy.

* Years: **2017–2022 only**
* Partial geographic coverage

Optional "finer detail" layer only; not a foundation for the core product.

---

## 4. Garda station points — 567

| Item | Value |
|------|-------|
| Service | `https://services6.arcgis.com/MmUrOQU5v1he9gfS/arcgis/rest/services/GardaStations/FeatureServer` |
| Layer | `0` |
| Count | **567** |
| Geometry | `esriGeometryPoint` |
| Publisher | Esri Ireland content |

Query:

```text
/0/query?where=COUNTY IN ('Dublin','Kildare','Meath')&outFields=*&returnGeometry=true&outSR=4326&f=geojson
```

Fields: `FID, StationName, DIVISION_H, STN_CODE, ADDRESS, COUNTY, STATION_IN,
IG_EAST, IG_NORTH, ITM_EAST, ITM_NORTH, LONGITUDE, LATITUDE, FULL_TIME_,
AREA_CODE, PhoneNumber, STATION_TY, OBJECTID`

> **`STN_CODE` is NOT the CSO station code.** It is An Garda Síochána's internal
> code (`2805C`), a different system from the CSO's numeric code (`63303`). The
> CJA11 join is done on a normalised station *name*, not on a code. `COUNTY` is
> served uppercase (`DUBLIN`); the ETL canonicalises it to `Dublin`. One code,
> `5240L`, is duplicated across two different Galway stations, so `station_code`
> cannot be a primary key.

**Caveat:** the ~567 points include every facility in the layer, not only full-time
stations. Use `FULL_TIME_` / `STATION_TY` to distinguish, and filter the map to
stations that actually appear in CJA11 (464 station codes appear in the crime data).

---

## 5. Garda district polygons — 96

| Item | Value |
|------|-------|
| Service | `https://services6.arcgis.com/MmUrOQU5v1he9gfS/arcgis/rest/services/GardaDistricts/FeatureServer` |
| Layer | `0` |
| Count | **96** |
| Geometry | `esriGeometryPolygon` |

Fields: `FID, DistrictName, DistrictCode, Division, AreaSqKm, AreaSqMi,
RevisedYesNo, RevisedDate, PopulationbyDistrict, Households, Comments,
StationName, DivisionH, Address, County, ...`

Powers the choropleth mode **and** supplies `PopulationbyDistrict` /
`Households` for per-1,000 normalisation — no second data source needed.

> The layer's `Division` field (`"DMR North Central"`) does **not** correspond to
> `crime.division`, which holds station names such as `"STORE STREET"`, so there is
> no name join. Each station is assigned to the polygon containing it
> (`geodata.station_district_map`), and 73/73 in-scope stations resolve.

---

## 6. Supporting station datasets

| Publisher | URL |
|-----------|-----|
| Dublin City Council (43 DMR stations, lat/long) | `https://data.smartdublin.ie/dataset/87ce5c48-d0de-4968-b596-4002d156105d/resource/ac3ae6b4-716d-4a32-94fd-1523135a055d/download/garda-station-dublin-final.csv` |
| Fingal County Council | `https://data.fingal.ie/api/download/v1/items/eecdadfee1d74650ba9047e77189de9e/geojson?layers=0` |
| Dún Laoghaire–Rathdown | `https://data.smartdublin.ie/dataset/f4742714-ccb5-4676-a3f6-10ec8a0be43c/resource/aa237845-5f00-43f3-a931-f112dafb4c20/download/gardastationsdlrfinal.geojson` |
| Cork City | `https://data.corkcity.ie/dataset/571d0512-0814-449d-b08d-45bf48dc977b/resource/3c31c33f-8599-4fba-8a1a-f39e3cb260a4/download/garda.csv` |

DCC CSV columns: `Station, Address1, Address2, Address3, Phone, Website, Latitude, Longitude`

Discovery APIs:

* `https://data.gov.ie/api/3/action/package_search?q=<terms>&rows=20`
* `https://data.smartdublin.ie/api/3/action/package_search?q=garda&rows=20`
* ArcGIS Online: `https://www.arcgis.com/sharing/rest/search?f=json&q=<terms>`

---

## 7. Rent — CSO PxStat table RIA02

**"RTB Average Monthly Rent Report"**

| Endpoint | URL |
|----------|-----|
| CSV | `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/RIA02/CSV/1.0/en` |
| Metadata | `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadMetadata/RIA02` |

**Cube shape:** `STATISTIC × TLIST(A1) years(18) × C02970V03592 bedrooms × C02969V03591 property type × C03004V03625 locations(446)`

* Years: **2008–2025**
* Licence: CC-BY-4.0. Contact: `research@rtb.ie`

### Bedrooms (`C02970V03592`)

| Code | Label |
|------|-------|
| `-` | All bedrooms |
| `01` | One bed |
| `02` | Two bed |
| **`03`** | **Three bed** ← F4 target |
| `06` | 1 to 2 bed |
| `07` | 1 to 3 bed |
| `08` | Four plus bed |

### Property type (`C02969V03591`)

`-` All property types, `01` Detached house, `02` Semi detached house,
`03` Terrace house, `04` Apartment, `05` Other flats

### Locations (`C03004V03625`) — 446, granular

**"3 bed any bath"** = `Bedrooms = 03` and `Property Type = -` (all types). The table
has no bathroom dimension, so "any bath" is satisfied by design.

Dublin examples:

```text
120500 Dublin                        130900 The Coombe, Dublin 8
120600 Balbriggan, Dublin            132300 Finglas, Dublin 11
122100 Malahide, Dublin              134900 Rathfarnham, Dublin 14
123300 Swords, Dublin                135200 Blanchardstown, Dublin 15
127500 Raheny, Dublin 5              140100 Tallaght, Dublin 24
128300 Rathmines, Dublin 6           139400 Clondalkin, Dublin 22
```

Kildare examples:

```text
144600 Kildare          145000 Clane, Kildare        145900 Naas, Kildare
144700 Athy, Kildare    145300 Kilcullen, Kildare    146000 Newbridge, Kildare
144900 Celbridge, Kildare 145600 Leixlip, Kildare     146300 Sallins, Kildare
```

Meath examples:

```text
156600 Meath            157400 Dunboyne, Meath       157800 Laytown, Meath
156700 Ashbourne, Meath 157500 Dunshaughlin, Meath   158100 Navan, Meath
157000 Bettystown, Meath 157600 Enfield, Meath       158300 Ratoath, Meath
157700 Kells, Meath     158700 Trim, Meath
```

Sibling tables: `RIH02` (same report, coarser geography — fallback only),
`RIA02` is the area-detail one.

---

## 8. Geocoding — Nominatim

```text
https://nominatim.openstreetmap.org/search?q=<address>&format=json&limit=5&addressdetails=1
```

Verified: `"Main Street, Swords, Co. Dublin, Ireland"` → `53.4572670,-6.2210316`,
`"Main Street, Swords Village DED 1986, Swords, Fingal, County Dublin, ..., K67 AH28"`.

### Eircode lookup — what actually works

**Yes, it is possible with a free API**, but not through a dedicated Eircode service.
OpenStreetMap carries Eircode centroids, so Nominatim resolves a full Eircode
directly. This was measured, not assumed.

Tested against 30 real Eircodes harvested from OSM `addr:postcode` within the three
counties:

| Result | Count |
|--------|-------|
| Resolved, inside Dublin/Kildare/Meath | **28 / 30 (93%)** |
| Not found (missing from OSM) | 2 |
| Wrong country or out of area | 0 |

**Precision is property-level.** Eircodes sharing a routing key resolve to distinct
points, e.g. within `D01`:

```text
D01 T9R2 -> 53.350064,-6.252717
D01 F5P2 -> 53.349404,-6.260640
D01 X2P2 -> 53.348622,-6.228265
```

**The `countrycodes=ie` filter is mandatory, not cosmetic.** Without it a routing key
can collide with a foreign postal code:

```text
q=D02 XY45  ->  Barcelona, Spain       (Camí de Can Castellví -> "08196")
q=T12 AB12  ->  Indonesia              (lat -6.53, lon 106.77)
q=D02 XY45  + countrycodes=ie -> not found
```

So every search is sent with `countrycodes=ie`, and results are additionally checked
against a Dublin/Kildare/Meath bounding box. Both guards are cheap; the wrong-country
case is silent and would otherwise place a marker in Spain.

**Routing keys alone are deliberately not used.** `K67` on its own covers an entire
postal district, so a lookup would appear precise while being kilometres out. If the
full code is unknown, the address path gives a better answer; this is enforced in
`is_eircode_only`, which requires the 4-character unique identifier.

**No free dedicated Eircode API exists.** All confirmed by request:

| Service | Result |
|---------|--------|
| `api.zippopotam.us/ie/K67` | **404** — no Irish data at all |
| `api.postcodes.io/postcodes/K67AH28` | **404** — UK only |
| Official Eircode Address Database | commercially licensed, no public API |
| CSO Small Areas (2022 boundaries) | published but **not open-licensed** (`isopen: false`), so unusable as a free join |

### Usage policy requirements (all verified against the live service)

* **Maximum 1 request per second** — enforced server-side in `geocoder._throttle`.
* **A descriptive `User-Agent`, but not the parenthesised form.** The published
  policy suggests `app/1.0 (+https://…; contact@…)`, yet requests containing
  parentheses or a browser UA are rejected with **HTTP 403 "Access denied"**. A UA
  of the form `dublin-analysis/0.1 - contact: you@example.com` works.
* Cache results; do not bulk-geocode.
* Visible OpenStreetMap attribution.

### Address handling for incomplete inputs

* An **Eircode embedded in an address** is stripped before searching, because it
  adds nothing to a street-level query. The routing key is reported as a sanity check.
* **Listing wording is removed** (`3 bed semi`, `2 bedroom apartment`, `detached`,
  `spacious`), with one retry on the fuller original if stripping was too aggressive.
* Confidence bands: `exact` (Eircode or house number), `street_level`, `locality`,
  `coarse`. Anything below `exact` carries a warning so an approximate match is never
  presented as precise.

---

## 9. Daft.ie — policy summary

`https://www.daft.ie/robots.txt` (HTTP 200) disallows:

```text
User-agent: *
Disallow: /api                     # only /api/sitemap* allowed
Disallow: /offset=       /sort_by=       /mediaTypes=       /leaseLength_to=
Disallow: *from_search*  *print=*        *fr=online*        *add_to*   *debug=1*
Disallow: /photo_search= /largemap.daft  /searchsale.daft   /undefined  /[  /]
User-Agent: OmniExplorer_Bot | PropBot | oodlebot | Globrixbot | ProperazziBot | trovitBot | Baiduspider
Disallow: /
```

**Do not scrape.** Automated pagination and their API are disallowed. Rent figures
therefore come from CSO/RTB (`RIA02`), and the UI offers a plain deep-link to a Daft
search URL opened by the user. Live Daft figures would require a written partner
agreement with Distilled.

---

## 10. Population denominators

| Source | Use |
|--------|-----|
| `GardaDistricts.PopulationbyDistrict` / `Households` | **Used.** District-level per-1,000 rates |
| CSO Census 2022 Small Area population | Not used: the 2022 Small Area boundaries are published but **not open-licensed** (`isopen: false`, null licence), so they cannot be joined for free |

This is why **per-1,000 rates exist only for districts**. Population is published per
Garda district, never per station, so attributing a district's population across its
stations would invent data. The stations and catchments endpoints therefore expose raw
counts only, and the UI says so.

---

## 11. Station catchments — the 1:1 area model

The published Garda geography is too coarse for a per-station view: 96 district
polygons cover 73 in-scope stations, so several stations share one area and a district
can straddle a county border. To get **one area per station**, catchments are derived
geometrically from the station points (no extra data source needed):

1. Take the in-scope station points.
2. Build a Voronoi tessellation of the point set.
3. Clip the result to the union of the district outlines that contain an in-scope
   station, so coverage matches the published Garda footprint instead of extending to
   infinity.

Verified properties of the result (`geo/stations.station_catchments`):

```text
stations in scope : 73
catchments        : 73        (1:1, keyed by the same match_key)
every station inside its own cell : yes
sum of cell areas vs union area   : 0.6763 / 0.6763 deg^2  (ratio 1.0000 = no overlap, no gaps)
cell area deg^2   : min 0.00029  median 0.00650  max 0.03409
```

Because the cells partition the area exactly, the choropleth has as many areas as
there are station points, and the areas sum to the same total as the station layer and
the summary endpoint.

**These boundaries are derived, not official.** A point near a catchment edge may be
recorded under the neighbouring station; a station's own figures are exact, but the
boundary between two stations is an approximation. The UI states this.

---

## 12. Quirks that will bite the join

Confirmed against the live sources while implementing the ETL:

1. **The station code systems are incompatible.** CJA11 uses the CSO numeric code
   (`63303`); the geometry layer's `STN_CODE` is An Garda Síochána's internal code
   (`2805C`). A code join matches nothing, so the join must be on a normalised name.
2. **`COUNTY` is uppercase** in the layer (`DUBLIN`). Canonicalise on ingest so the
   GeoJSON and the SQLite table agree.
3. **Names repeat across counties.** `Blackrock` = `65101` (Dublin), `31104` (Cork),
   `14301` (Louth); `Bridewell` exists in both Dublin and Cork. Joining crime rows to
   every matching geometry row **double-counts** — Bridewell read 154,028 instead of
   77,014. Fix: filter on the CSO code prefix *and* resolve one geometry per key.
4. **CSO disambiguates by appending a county or city** (`Bridewell Dublin`,
   `Blackrock, Co Louth`) where the geometry layer does not. Without an override the
   in-scope station is dropped in favour of its namesake.
5. **Irish-language CSO labels need English geometry names:**
   `Baile A tha Bui` → Athboy (**not** Oldcastle, which is `An Seanchaisteal`),
   `Kells Ceanannus Mor` → Kells, `Kildare Town` → Kildare,
   `Muine Bheag` → Bagenalstown.
6. **A geometry typo:** the layer spells it `DUNSAUGHLIN` (extra "u"); the CSO
   spells it `Dunshaughlin`.
7. **Duplicate `STN_CODE` in the layer:** `5240L` is shared by two different Galway
   stations, so `station_code` cannot be the primary key of `stations`.
8. **Trailing spaces** in station names (`"Swords "`, `"Coolock "`, `"Rathmines "`).
9. **County drift** — `Laytown` sits in Meath but is filed under
   `Louth/Cavan/Monaghan (42105)`; `Athlone`, `Mullingar` and `Kilbeggan` are grouped
   under `Meath/Westmeath` but are Westmeath. Filter inclusion on the geometry
   `COUNTY`, never on the CSO division string.
10. **No name join exists for districts.** The district layer's `Division` is
    `"DMR North Central"` while `crime.division` holds station names such as
    `"STORE STREET"`, so a name join returns zero matches. Assign stations to
    districts geometrically (point in polygon) instead.
11. **Coverage is in-scope, not national.** About 475 of 560 CJA11 stations do not
    match the geometry, all of them outside Dublin/Kildare/Meath (CSO uses the Irish
    name for Gaeltacht stations). In-scope coverage is 100% — 83/83 candidate
    stations resolve — and that is what the ETL asserts.
12. **Some districts straddle county borders**, so a district's polygon extends
    beyond the stations counted inside the selected counties.
