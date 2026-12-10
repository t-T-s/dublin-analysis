/** Shared API types, mirroring api/dublin_analysis/models.py. */

export type Confidence = "exact" | "street_level" | "locality" | "coarse" | "none";

export interface CrimeMeta {
  years: number[];
  year_from: number;
  year_to: number;
  counties: string[];
  offences: Record<string, string>;
  station_count: number;
  /** Always equal to station_count: the station-area choropleth is 1:1 per station. */
  catchment_count: number;
  /** Coarser than station areas, so fewer of them because stations share a district. */
  district_count: number;
  data_as_of: string | null;
  warnings: string[];
}

export interface OffenceTotal {
  offence_code: string;
  offence_label: string;
  total: number;
}

export interface StationProperties {
  station_code: string;
  station_name: string;
  match_key: string;
  division: string | null;
  county: string;
  address: string | null;
  total: number;
  /** { "2016": 1234, ... } over all available years, not the filtered window. */
  series: Record<string, number>;
  weight: number;
}

/** One choropleth tile per station. */
export interface CatchmentProperties {
  match_key: string;
  station_code: string;
  station_name: string;
  division: string | null;
  county: string;
  district: string | null;
  total: number;
  offences: OffenceTotal[];
  weight: number;
}

export interface DistrictProperties {
  district: string;
  district_code: string | null;
  /** Both area layers carry `match_key`, which is what hover and selection filter on. */
  match_key: string;
  county: string;
  division: string | null;
  population: number | null;
  households: number | null;
  total: number;
  rate_per_1000: number | null;
  station_count: number;
  offences: OffenceTotal[];
  weight: number;
}

interface Feature<G, P> {
  type: "Feature";
  geometry: G;
  properties: P;
}

export type StationFeature = Feature<
  { type: "Point"; coordinates: [number, number] },
  StationProperties
>;
export type CatchmentFeature = Feature<
  { type: "Polygon" | "MultiPolygon"; coordinates: unknown },
  CatchmentProperties
>;
export type DistrictFeature = Feature<
  { type: "Polygon" | "MultiPolygon"; coordinates: unknown },
  DistrictProperties
>;

export interface FeatureCollection<F> {
  type: "FeatureCollection";
  features: F[];
  /** Present only when a station had no geometry and was skipped. */
  stations_without_geometry?: number;
}

export type StationCollection = FeatureCollection<StationFeature>;
export type CatchmentCollection = FeatureCollection<CatchmentFeature>;
export type DistrictCollection = FeatureCollection<DistrictFeature>;

export interface SummaryResponse {
  total_incidents: number;
  top_stations: { station_name: string; county: string; total: number }[];
  top_offences: OffenceTotal[];
  year_totals: Record<string, number>;
}

export interface RentAreaProperties {
  location_code: string;
  location_label: string;
  area_slug: string;
  county: string | null;
  year: number;
  avg_monthly_eur: number | null;
  has_geometry: boolean;
  daft_search_url: string;
}

export interface RentAreaFeature {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] } | null;
  properties: RentAreaProperties;
}

export type RentAreaCollection = FeatureCollection<RentAreaFeature>;

export interface RentSeriesPoint {
  year: number;
  avg_monthly_eur: number | null;
  yoy_pct: number | null;
}

export interface RentSeriesResponse {
  area: string;
  location_label: string;
  county: string | null;
  bedrooms: string;
  property_type: string;
  series: RentSeriesPoint[];
  daft_search_url: string | null;
}

export interface GeocodeCandidate {
  label: string;
  lat: number;
  lon: number;
  confidence: Confidence;
}

export interface GeocodeResponse {
  query: string;
  matched: boolean;
  lat: number | null;
  lon: number | null;
  label: string | null;
  confidence: Confidence;
  /** Whether the input was a bare Eircode (property-precise) or an address. */
  mode: "address" | "eircode";
  eircode: string | null;
  eircode_routing_key: string | null;
  in_scope: boolean | null;
  candidates: GeocodeCandidate[];
  warnings: string[];
}

/** Crime views. Station anchors are an overlay, not a view. */
export type LayerMode = "catchments" | "districts" | "heatmap";

export interface Filters {
  counties: string[];
  yearFrom: number;
  yearTo: number;
  offences: string[];
}

/** What the statistics panel is currently showing. */
export type Selection =
  | { kind: "station-area"; catchment: CatchmentProperties }
  | { kind: "district"; district: DistrictProperties }
  | { kind: "station"; station: StationProperties }
  | null;
