"""Import Garda geography: 567 station points and 96 district polygons.

    python api/scripts/fetch_geography.py
    # or, for a narrower scope:  python api/scripts/fetch_geography.py Dublin,Meath

Run before build_data.py: the station points are the join target for CJA11 codes.
"""

from __future__ import annotations

from dublin_analysis import db
from dublin_analysis.geo import stations as geo

# Restrict the Voronoi tessellation cost without changing the published data.
ALL_COUNTIES = "Dublin,Kildare,Meath"


def main() -> int:
    db.init_db()

    print("Fetching Garda station points ...")
    stations = geo.fetch_stations()
    # Canonicalise the county in the GeoJSON itself so the file the UI reads and the
    # stations table agree; the layer serves uppercase ("DUBLIN").
    for feature in stations["features"]:
        props = feature["properties"]
        props["COUNTY_RAW"] = props.get("COUNTY")
        props["COUNTY"] = geo.canonical_county(props.get("COUNTY"))
        props["MATCH_KEY"] = geo.match_key(props.get("StationName") or "")
    station_path = geo.write_geojson(stations, "stations.geojson")
    print(f"  {len(stations['features'])} stations -> {station_path}")

    print("Fetching Garda district polygons ...")
    districts = geo.fetch_districts()
    for feature in districts["features"]:
        props = feature["properties"]
        props["COUNTY_RAW"] = props.get("County")
        props["COUNTY"] = geo.canonical_county(props.get("County"))
        props["DISTRICT_KEY"] = geo.match_key(props.get("DistrictName") or "")
    district_path = geo.write_geojson(districts, "districts.geojson")
    print(f"  {len(districts['features'])} districts -> {district_path}")

    rows = []
    for feature in stations["features"]:
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"]
        name = (props.get("StationName") or "").strip()
        rows.append(
            (
                # Garda internal code (e.g. "2805C"), a different system from the
                # CSO's numeric code ("63303"), so the crime join uses match_key.
                str(props.get("STN_CODE") or "").strip(),
                name,
                geo.match_key(name),
                props.get("COUNTY"),
                props.get("DIVISION_H"),
                props.get("ADDRESS"),
                lat,
                lon,
            )
        )

    conn = db.connect()
    try:
        # Full refresh: the surrogate id means INSERT OR REPLACE would accumulate
        # duplicate rows on every rerun.
        conn.execute("DELETE FROM stations")
        conn.executemany(
            "INSERT INTO stations (station_code, station_name, match_key, county,"
            " division, address, lat, lon) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
    finally:
        conn.close()

    print(f"  {len(rows)} stations written to the database")

    catchments = geo.station_catchments()
    print(f"  {len(catchments)} station catchments derived (1 per in-scope station)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
