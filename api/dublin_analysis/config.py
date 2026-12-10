from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", ROOT_DIR / "api" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    data_dir: str = "data"
    db_path: str = "data/processed/cache.sqlite"
    geojson_dir: str = "data/processed"
    tiles_dir: str = "data/tiles"

    cso_pxstat_base: str = "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API"
    crime_table: str = "CJA11"
    rent_table: str = "RIA02"

    # Optional egress proxy. Required on corporate networks with no direct internet
    # route (Intel: http://proxy-ir.intel.com:911). Empty means a direct connection.
    http_proxy: str = ""
    https_proxy: str = ""

    stations_layer: str = (
        "https://services6.arcgis.com/MmUrOQU5v1he9gfS/arcgis/rest/services/"
        "GardaStations/FeatureServer/0"
    )
    districts_layer: str = (
        "https://services6.arcgis.com/MmUrOQU5v1he9gfS/arcgis/rest/services/"
        "GardaDistricts/FeatureServer/0"
    )

    geocoder_enabled: bool = True
    nominatim_base: str = "https://nominatim.openstreetmap.org"
    geocoder_user_agent: str = "dublin-analysis/0.1 - contact: change-me@example.com"
    geocoder_min_interval_seconds: float = 1.1
    geocoder_cache_ttl_days: int = 30

    crime_year_from: int = 2016
    crime_year_to: int = 2025
    default_counties: str = "Dublin,Kildare,Meath"

    rent_bedrooms: str = "03"
    rent_property_type: str = "-"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def county_list(self) -> list[str]:
        return [c.strip() for c in self.default_counties.split(",") if c.strip()]

    @property
    def db_file(self) -> Path:
        return (ROOT_DIR / self.db_path).resolve()

    @property
    def geojson_path(self) -> Path:
        return (ROOT_DIR / self.geojson_dir).resolve()

    @property
    def tiles_path(self) -> Path:
        return (ROOT_DIR / self.tiles_dir).resolve()

    @property
    def proxy_url(self) -> str | None:
        """Single egress proxy URL for httpx, or None for a direct connection."""
        return self.https_proxy or self.http_proxy or None


settings = Settings()
