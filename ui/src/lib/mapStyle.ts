/** MapLibre style, geographic constants and colour ramps.
 *
 * Palette follows the Editorial Crimson theme: crimson station areas, and a
 * deliberately darker, violet-leaning burgundy ramp for districts so the two area
 * layers are never confused for one another.
 */

import type { StyleSpecification } from "maplibre-gl";

/** Bounding box of Dublin, Kildare and Meath: [west, south, east, north]. */
export const SCOPE_BOUNDS: [number, number, number, number] = [-7.35, 53.0, -5.95, 53.75];

/** Public tile endpoints, tried in order before falling back to the API proxy. */
const PUBLIC_TILE_URLS = [
  "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
  "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
];

const PROXY_TILE_URL = "/api/geo/tiles/{z}/{x}/{y}.png";

const OSM_ATTRIBUTION =
  '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function styleWithTiles(template: string): StyleSpecification {
  return {
    version: 8,
    glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    sources: {
      basemap: {
        type: "raster",
        tiles: [template],
        tileSize: 256,
        maxzoom: 19,
        attribution: OSM_ATTRIBUTION,
      },
    },
    layers: [
      {
        id: "basemap",
        type: "raster",
        source: "basemap",
        // Kept close to full strength with only a mild desaturation, because the
        // area overlays now sit below 50% opacity and the map has to read clearly
        // through them.
        paint: {
          "raster-opacity": 1,
          "raster-saturation": -0.35,
          "raster-contrast": 0.03,
        },
      },
    ],
  };
}

/** Default style, used until the reachability probe says otherwise. */
export const BASEMAP_STYLE: StyleSpecification = styleWithTiles(PUBLIC_TILE_URLS[0]);

let resolved: StyleSpecification | null = null;

/** Probe tile reachability once, preferring public tiles and falling back to the proxy. */
export async function resolveBasemapStyle(): Promise<StyleSpecification> {
  if (resolved) return resolved;

  const probe = (url: string) =>
    new Promise<boolean>((resolve) => {
      const image = new Image();
      const timer = setTimeout(() => resolve(false), 4000);
      image.onload = () => {
        clearTimeout(timer);
        resolve(true);
      };
      image.onerror = () => {
        clearTimeout(timer);
        resolve(false);
      };
      image.src = url;
    });

  for (const template of PUBLIC_TILE_URLS) {
    const candidate = template.replace("{z}", "9").replace("{x}", "244").replace("{y}", "163");
    if (await probe(candidate)) {
      resolved = styleWithTiles(template);
      return resolved;
    }
  }

  resolved = styleWithTiles(PROXY_TILE_URL);
  return resolved;
}

export const SOURCE_IDS = {
  stations: "stations",
  catchments: "catchments",
  districts: "districts",
  rentAreas: "rent-areas",
  geocode: "geocode-marker",
} as const;

export const LAYER_IDS = {
  heat: "stations-heat",

  // Station areas: one polygon per station
  catchmentFill: "catchments-fill",
  catchmentHover: "catchments-hover",
  catchmentSelected: "catchments-selected",
  catchmentOutline: "catchments-outline",

  // Published districts: several stations each
  districtFill: "districts-fill",
  districtHover: "districts-hover",
  districtSelected: "districts-selected",
  districtOutline: "districts-outline",

  // Station anchors, drawn as an overlay on top of whichever area layer is active
  stationOverlay: "stations-overlay",
  stationOverlayRing: "stations-overlay-ring",

  rentCircles: "rent-circles",
  geocodeHalo: "geocode-halo",
} as const;

/** Every id a click can select an area from. */
export const AREA_LAYER_IDS = [LAYER_IDS.catchmentFill, LAYER_IDS.districtFill] as const;

/** Sequential ramp for station areas: crimson (light to deep). */
export const CATCHMENT_COLOR_RAMP: [number, string][] = [
  [0.0, "#fbe9e5"],
  [0.25, "#f0b3a8"],
  [0.5, "#dc7060"],
  [0.75, "#bb3a2a"],
  [1.0, "#8c1d13"],
];

/** Sequential ramp for districts: burgundy, deeper and cooler than the crimson. */
export const DISTRICT_COLOR_RAMP: [number, string][] = [
  [0.0, "#f2e3e2"],
  [0.25, "#cfa5a4"],
  [0.5, "#a86a6c"],
  [0.75, "#7e343c"],
  [1.0, "#4d1119"],
];

/** Hover and selection shades, shared by both area layers. */
export const AREA_HOVER_COLOR = "#2b0f10";
export const AREA_SELECTED_COLOR = "#17120f";

/** Station anchor colours. */
export const STATION_ANCHOR_COLOR = "#fffdfa";
export const STATION_ANCHOR_STROKE = "#17120f";

/**
 * Overlay opacities, kept in one place so the whole stack can be re-tuned together.
 *
 * Everything that covers the basemap sits below 50%: at higher values the tiles hid
 * the streets and townland names underneath, which made the map hard to read while
 * still being the layer people were trying to orient themselves in. Boundaries
 * (outlines, strokes, the selection edge) stay deliberately stronger than fills,
 * because they carry the shape without blocking what is behind them.
 */
export const OVERLAY_OPACITY = {
  /** Station-area and district fills. */
  areaFill: 0.38,
  /** Tile borders: stronger than the fill so shapes stay legible. */
  areaOutline: 0.6,
  areaHover: 0.2,
  areaSelected: 0.26,
  areaSelectedEdge: 0.85,
  heatmap: 0.42,
  stationRing: 0.16,
  /**
   * Station anchors are the overlay on all three views, so their fill is under 50%
   * as well. The marker stays findable because the dark outline carries it: a thin
   * stroke reads as a shape without covering the map the way a solid disc does.
   */
  stationFill: 0.45,
  stationStroke: 0.95,
  rentFill: 0.45,
  rentStroke: 0.95,
} as const;

/**
 * Heat colour expression: density to colour, with a transparent first stop.
 * MapLibre requires an even number of stop/colour pairs in an interpolate.
 */
export const HEAT_COLOR_EXPRESSION = [
  "interpolate",
  ["linear"],
  ["heatmap-density"],
  0,
  "rgba(0,0,0,0)",
  0.15,
  "#f0b3a8",
  0.4,
  "#dc7060",
  0.6,
  "#bb3a2a",
  0.8,
  "#8c1d13",
  1,
  "#4d1119",
] as const;

/** Heatmap weight curve: station totals span a few hundred to over 100,000. */
export const HEAT_WEIGHT_EXPRESSION = [
  "interpolate",
  ["linear"],
  ["get", "weight"],
  0,
  0,
  2000,
  0.18,
  10000,
  0.38,
  30000,
  0.6,
  60000,
  0.82,
  100000,
  1,
] as const;

/**
 * Build a sequential fill expression from real data values.
 *
 * The ramp fractions are relative, so they cannot be used as literal stops against
 * absolute counts: totals run to six figures, and every value above 1 would collapse
 * onto the final colour. This maps the fractions onto the actual range using
 * quantiles, so a few outliers do not flatten the rest.
 */
export function dataDrivenFillExpression(values: number[], ramp: [number, string][]): unknown[] {
  const usable = values.filter((v) => Number.isFinite(v) && v > 0).sort((a, b) => a - b);
  if (usable.length < 2) {
    return ["case", [">", ["get", "weight"], 0], ramp[ramp.length - 1][1], ramp[0][1]];
  }

  const breaks = [0, 1, 2, 3, 4].map((index) => {
    const position = (index / 4) * (usable.length - 1);
    return usable[Math.round(position)];
  });

  // A zero-value area should read as "low", not as the middle of the ramp.
  const stops: (number | string)[] = [0, ramp[0][1]];
  breaks.forEach((value, index) => {
    stops.push(value, ramp[Math.min(index, ramp.length - 1)][1]);
  });

  return ["interpolate", ["linear"], ["get", "weight"], ...stops];
}
