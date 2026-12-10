# dublin-analysis

Crime and rental analysis for Dublin, Kildare and Meath — FastAPI backend, React +
MapLibre frontend.

## What it does

* Maps **recorded crime** for Dublin, Kildare and Meath from CSO PxStat `CJA11`
  (2003–2025) in three views: a **station-area choropleth with one tile per station**
  (crimson), the published **Garda districts** (burgundy), and a weighted heatmap. The
  station points render as an overlay on top of whichever area layer is showing.
* Shows **3-bed rental statistics** per area from CSO/RTB `RIA02` (2008–2025) and links
  out to Daft.ie for live listings.
* **Locates a full Eircode or an incomplete address** on the map, with a confidence band
  so an approximate address match is never shown as exact.

The theme is "Editorial Crimson": a warm-paper print-atlas look with crimson station
areas and burgundy districts. Map tiles behave like buttons — hover deepens the shade,
click locks it.

Read [docs/PLAN.md](docs/PLAN.md) first. It explains the data granularity constraint
(incident-level coordinates are not public), how station areas are derived, and the
Daft.ie compliance decision.

## Layout

```text
run.bat   One-command launcher (Windows)
api/      FastAPI service (api/dublin_analysis) + ETL scripts (api/scripts)
ui/       React + Vite + MapLibre frontend
data/     raw downloads, tile cache and processed SQLite/GeoJSON (gitignored)
docs/     PLAN.md, DATA_SOURCES.md
```

## Setup

### One command (Windows)

```powershell
run.bat              # start everything
run.bat --build      # rebuild the data from source first
run.bat --setup      # refresh dependencies first
```

`run.bat` creates the venv and installs dependencies on first run, builds the data if
the cache is missing, starts the API and the UI in two minimised windows, waits for
the API to answer, then opens the browser. **It picks a free port automatically** if
`8000` or `5173` is already taken, so it coexists with other local services.

### Manual setup

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r api\requirements-dev.txt
pip install -e .            # makes dublin_analysis importable for scripts and tests
```

Copy the config and edit it:

```powershell
Copy-Item .env.example .env
Copy-Item .env.example api\.env
```

* **`HTTPS_PROXY`** — required on a corporate network with no direct internet route
  (Intel: `http://proxy-ir.intel.com:911`). Without it, CSO and OpenStreetMap requests
  hang until they time out while GeoJSON from ArcGIS still works.
* **`GEOCODER_USER_AGENT`** — a descriptive UA in the form
  `name/version - contact: you@example.com`. Do **not** use parentheses or a browser UA;
  Nominatim returns HTTP 403 for both.

Build the data (required before the API returns anything):

```powershell
python api\scripts\fetch_geography.py   # 567 stations, 96 districts, 73 catchments
python api\scripts\build_data.py        # ~181k crime rows -> 72 stations in scope
python api\scripts\build_rent.py        # ~1,400 3-bed rent rows
```

`build_data.py` fails below 95% in-scope coverage, so a name-matching regression surfaces
immediately. It reports coverage in-scope only; roughly 475 of 560 national stations
legitimately do not match, because the CSO uses Irish names for Gaeltacht stations while
the geometry layer uses English ones.

Run the two processes:

```powershell
cd api
..\.venv\Scripts\python.exe -m uvicorn dublin_analysis.app:app --reload --port 8000

cd ui
npm install
npm run dev
```

The UI dev server proxies `/api` to the backend, so no CORS setup is needed, and
basemap tiles fall back to the backend proxy when the browser has no direct route.

## Verified output

With the default filters (Dublin, Kildare, Meath; 2016–2025) the crime views agree
exactly, and the station-area choropleth is 1:1 with the station points:

```text
station points  : 1,352,921 incidents   (72 points, shown as an overlay)
station areas   : 1,352,921 incidents   (72 crimson tiles, 1 per station)
summary         : 1,352,921 incidents
districts       : 25 polygons           (burgundy; several stations each)
```

Busiest stations: Store Street 111,913 · Pearse Street 104,481 · Bridewell 77,014.
Top offence group: theft (08), 388,790. 3-bed rent: Naas €2,042/month (+8.1% YoY),
Blackrock €3,091.

Eircode lookup, measured on 30 real Eircodes from OpenStreetMap: **93% resolve**, each to
a property-precise point. Example: `K67 AH28` → 53.45760, -6.22102.

## Tests and checks

```powershell
.\.venv\Scripts\python.exe -m pytest          # 70 tests
.\.venv\Scripts\python.exe -m ruff check api
cd ui; node_modules\.bin\tsc.cmd -p tsconfig.json --noEmit
cd ui; node_modules\.bin\tsc.cmd -p tsconfig.node.json --noEmit
cd ui; npm run build
```

## Data sources

All public, CC-BY-4.0 or ODbL. See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) for exact
endpoints, fields and gotchas.

| Source | Used for |
|--------|----------|
| CSO PxStat `CJA11` | Recorded crime incidents per Garda station, 2003–2025 |
| CSO PxStat `RIA02` | RTB average monthly rent by bedrooms and area, 2008–2025 |
| Esri Ireland `GardaStations` | 567 station points with county and division |
| Esri Ireland `GardaDistricts` | 96 district polygons with population |
| OpenStreetMap / Nominatim | Basemap, address and Eircode lookup |

## Notes on data quality

* **The joins are not field joins.** The CSO and An Garda Síochána use different station
  code systems, so stations are matched by normalised name, and districts are assigned
  geometrically. Repeat names such as `Blackrock` (Dublin/Cork/Louth) and `Bridewell`
  (Dublin/Cork) are resolved by preferring the in-scope station — without that, Dublin's
  Bridewell total doubled.
* **Station-area boundaries are derived, not official.** A Voronoi tessellation of the
  station points, clipped to the Garda district outline. A point near an area edge may be
  recorded under the neighbouring station; a station's own figures are exact.
* **Per-1,000 rates are district-level only.** Population is published per Garda
  district, never per station, so attributing it across stations would invent data.
* **Eircodes are resolved through OpenStreetMap**, so coverage is ~93% rather than
  complete, and every query is pinned to Ireland because routing keys collide with
  foreign postal codes.
* **Fraud (offence 09) is not comparable before and after Q3 2023**, and the Garda
  Operating Model amalgamated divisions. Both caveats are surfaced in the UI.

## Attribution

Crime and rent data (c) Central Statistics Office, Ireland (CC-BY-4.0).
Station and district geometry (c) Esri Ireland / An Garda Síochána.
Basemap, address and Eircode lookup (c) OpenStreetMap contributors (ODbL).

**Granularity note:** these are Garda station catchment figures. An Garda Síochána does
not publish incident-level coordinates, so the map shows station-area density, not points
of crime.
