/** MapLibre map.
 *
 * Three crime views, plus the station anchors as an independent overlay:
 *
 *   Station areas  â€” one polygon per station (the 1:1 choropleth)
 *   Districts      â€” the published Garda districts (several stations each)
 *   Heatmap        â€” weighted density
 *
 * The station points are no longer a view of their own: they render on top of
 * either area layer as focusable anchors, so the areas and the points are visible
 * at the same time.
 *
 * Areas behave like buttons: hovering deepens the shade, and clicking locks a
 * selected shade that persists after the pointer leaves.
 */

import {
  Map as MapLibreMap,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type FilterSpecification,
  type GeoJSONSource,
  type LngLatBoundsLike,
  type Map,
  type MapLayerMouseEvent,
  type MapMouseEvent,
} from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

// MapLibre spawns its tile worker from a URL derived relative to its own module.
// Once Vite pre-bundles the dependency that path no longer resolves, so the worker
// must be pointed at an explicitly served URL or the map renders nothing.
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

import {
  AREA_HOVER_COLOR,
  AREA_LAYER_IDS,
  AREA_SELECTED_COLOR,
  CATCHMENT_COLOR_RAMP,
  DISTRICT_COLOR_RAMP,
  HEAT_COLOR_EXPRESSION,
  HEAT_WEIGHT_EXPRESSION,
  LAYER_IDS,
  OVERLAY_OPACITY,
  SCOPE_BOUNDS,
  SOURCE_IDS,
  STATION_ANCHOR_COLOR,
  STATION_ANCHOR_STROKE,
  dataDrivenFillExpression,
  resolveBasemapStyle,
} from "@/lib/mapStyle";
import type {
  CatchmentCollection,
  DistrictCollection,
  GeocodeResponse,
  LayerMode,
  RentAreaCollection,
  StationCollection,
} from "@/types";

setWorkerUrl(maplibreWorkerUrl);

const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

/** Sentinel used to filter every feature out. */
const NOTHING: FilterSpecification = ["==", ["get", "match_key"], "__none__"];

const AREA_GROUPS = ["catchment", "district"] as const;

interface Props {
  stations?: StationCollection;
  catchments?: CatchmentCollection;
  districts?: DistrictCollection;
  rentAreas?: RentAreaCollection;
  geocode?: GeocodeResponse | null;
  mode: LayerMode;
  showStations: boolean;
  showRent: boolean;
  /** match_key of the selected area, so the locked shade survives re-renders. */
  selectedKey: string | null;
  onSelectArea?: (properties: Record<string, unknown>) => void;
  onSelectStation?: (properties: Record<string, unknown>) => void;
}

function setData(map: Map, id: string, data: object) {
  const source = map.getSource(id) as GeoJSONSource | undefined;
  if (source) source.setData(data as never);
}

export function MapView({
  stations,
  catchments,
  districts,
  rentAreas,
  geocode,
  mode,
  showStations,
  showRent,
  selectedKey,
  onSelectArea,
  onSelectStation,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<Map | null>(null);
  const [ready, setReady] = useState(false);

  // Keeps the latest callbacks reachable from listeners bound once on style load.
  const handlers = useRef({ onSelectArea, onSelectStation });
  handlers.current = { onSelectArea, onSelectStation };

  // Create the map once. Layer visibility below only changes layout properties, so
  // the viewport is never reset by data arriving.
  useEffect(() => {
    if (!container.current || map.current) return;

    let instance: Map | null = null;
    let cancelled = false;

    void (async () => {
      const style = await resolveBasemapStyle();
      if (cancelled || !container.current) return;

      const created = new MapLibreMap({
        container: container.current,
        style,
        bounds: SCOPE_BOUNDS as LngLatBoundsLike,
        fitBoundsOptions: { padding: 24 },
        attributionControl: { compact: true },
      });
      instance = created;
      created.addControl(new NavigationControl({ showCompass: false }), "top-right");
      created.addControl(new ScaleControl({ unit: "metric" }), "bottom-right");
      map.current = created;

      created.on("load", () => {
        for (const id of Object.values(SOURCE_IDS)) {
          if (!created.getSource(id)) {
            created.addSource(id, { type: "geojson", data: EMPTY as never });
          }
        }

        /** Declare one area group: fill, outline, hover highlight and locked selection. */
        const addAreaGroup = (
          group: (typeof AREA_GROUPS)[number],
          source: string,
          ramp: [number, string][],
        ) => {
          const fill = LAYER_IDS[`${group}Fill`];
          const hover = LAYER_IDS[`${group}Hover`];
          const selected = LAYER_IDS[`${group}Selected`];

          created.addLayer({
            id: fill,
            type: "fill",
            source,
            paint: {
              // Placeholder stops; rescaled to the data by the effect below.
              "fill-color": [
                "interpolate",
                ["linear"],
                ["get", "weight"],
                0,
                ramp[0][1],
                1,
                ramp[ramp.length - 1][1],
              ],
              // Below 50% so the basemap stays readable through the tiles.
              "fill-opacity": OVERLAY_OPACITY.areaFill,
              // Smooth shade change so the tile reads as pressable.
              "fill-color-transition": { duration: 140, delay: 0 },
            },
          });

          created.addLayer({
            id: LAYER_IDS[`${group}Outline`],
            type: "line",
            source,
            paint: {
              "line-color": "#fffdfa",
              "line-width": 1.4,
              "line-opacity": OVERLAY_OPACITY.areaOutline,
            },
          });

          // Hover: a filtered copy of the same source, shown only for the hovered tile.
          created.addLayer({
            id: hover,
            type: "fill",
            source,
            filter: NOTHING,
            paint: { "fill-color": AREA_HOVER_COLOR, "fill-opacity": OVERLAY_OPACITY.areaHover },
          });

          // Selected: the locked shade, held until another tile is clicked.
          created.addLayer({
            id: selected,
            type: "fill",
            source,
            filter: NOTHING,
            paint: {
              "fill-color": AREA_SELECTED_COLOR,
              "fill-opacity": OVERLAY_OPACITY.areaSelected,
            },
          });
          created.addLayer({
            id: `${selected}-edge`,
            type: "line",
            source,
            filter: NOTHING,
            paint: {
              "line-color": AREA_SELECTED_COLOR,
              "line-width": 3,
              "line-opacity": OVERLAY_OPACITY.areaSelectedEdge,
            },
          });

          created.on("mousemove", fill, (event: MapLayerMouseEvent) => {
            const key = event.features?.[0]?.properties?.match_key;
            created.getCanvas().style.cursor = "pointer";
            if (key !== undefined) {
              created.setFilter(hover, ["==", ["get", "match_key"], key]);
            }
          });
          created.on("mouseleave", fill, () => {
            created.getCanvas().style.cursor = "";
            created.setFilter(hover, NOTHING);
          });
          created.on("click", fill, (event: MapLayerMouseEvent) => {
            const properties = event.features?.[0]?.properties;
            if (properties) handlers.current.onSelectArea?.(properties as Record<string, unknown>);
          });
        };

        // Districts first, so the station areas draw over them.
        addAreaGroup("district", SOURCE_IDS.districts, DISTRICT_COLOR_RAMP);
        addAreaGroup("catchment", SOURCE_IDS.catchments, CATCHMENT_COLOR_RAMP);

        created.addLayer({
          id: LAYER_IDS.heat,
          type: "heatmap",
          source: SOURCE_IDS.stations,
          paint: {
            "heatmap-weight": HEAT_WEIGHT_EXPRESSION as unknown as ExpressionSpecification,
            "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 7, 1.1, 13, 2.2],
            "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 7, 26, 10, 44, 14, 74],
            "heatmap-color": HEAT_COLOR_EXPRESSION as unknown as ExpressionSpecification,
            "heatmap-opacity": OVERLAY_OPACITY.heatmap,
          },
        });

        // Station anchors, on top of either area layer.
        created.addLayer({
          id: LAYER_IDS.stationOverlayRing,
          type: "circle",
          source: SOURCE_IDS.stations,
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 4, 11, 7, 14, 10],
            "circle-color": STATION_ANCHOR_STROKE,
            "circle-opacity": OVERLAY_OPACITY.stationRing,
          },
        });
        created.addLayer({
          id: LAYER_IDS.stationOverlay,
          type: "circle",
          source: SOURCE_IDS.stations,
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 2.6, 11, 4.6, 14, 6.6],
            "circle-color": STATION_ANCHOR_COLOR,
            "circle-opacity": OVERLAY_OPACITY.stationFill,
            "circle-stroke-color": STATION_ANCHOR_STROKE,
            // A slightly heavier stroke keeps the marker readable now that the
            // fill is under 50%.
            "circle-stroke-width": 1.8,
            "circle-stroke-opacity": OVERLAY_OPACITY.stationStroke,
          },
        });

        /** Highlight the area belonging to a hovered or clicked station anchor. */
        const highlightKey = (key: string | undefined) => {
          for (const group of AREA_GROUPS) {
            const filter: FilterSpecification =
              key === undefined ? NOTHING : ["==", ["get", "match_key"], key];
            if (created.getLayer(LAYER_IDS[`${group}Hover`])) {
              created.setFilter(LAYER_IDS[`${group}Hover`], filter);
            }
          }
        };

        for (const layer of [LAYER_IDS.stationOverlay, LAYER_IDS.stationOverlayRing]) {
          created.on("mousemove", layer, (event: MapLayerMouseEvent) => {
            created.getCanvas().style.cursor = "pointer";
            highlightKey(event.features?.[0]?.properties?.match_key as string | undefined);
          });
          created.on("mouseleave", layer, () => {
            created.getCanvas().style.cursor = "";
            highlightKey(undefined);
          });
          created.on("click", layer, (event: MapLayerMouseEvent) => {
            const properties = event.features?.[0]?.properties;
            if (properties) {
              highlightKey(undefined);
              handlers.current.onSelectStation?.(properties as Record<string, unknown>);
            }
          });
        }

        created.addLayer({
          id: LAYER_IDS.rentCircles,
          type: "circle",
          source: SOURCE_IDS.rentAreas,
          filter: ["==", ["get", "has_geometry"], true],
          paint: {
            "circle-radius": 6,
            "circle-color": "#fffdfa",
            "circle-opacity": OVERLAY_OPACITY.rentFill,
            "circle-stroke-color": "#7d2129",
            "circle-stroke-width": 2,
            "circle-stroke-opacity": OVERLAY_OPACITY.rentStroke,
          },
        });

        created.addLayer({
          id: LAYER_IDS.geocodeHalo,
          type: "circle",
          source: SOURCE_IDS.geocode,
          paint: {
            "circle-radius": 16,
            "circle-color": "#a32118",
            "circle-opacity": 0.14,
            "circle-stroke-color": "#a32118",
            "circle-stroke-width": 2.5,
          },
        });

        // Data effects below wait on this flag; without it they run while the map is
        // still being created and the geometry never reaches the sources.
        setReady(true);
      });
    })();

    return () => {
      cancelled = true;
      setReady(false);
      instance?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    setData(instance, SOURCE_IDS.stations, stations ?? EMPTY);
  }, [stations, ready]);

  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    setData(instance, SOURCE_IDS.rentAreas, rentAreas ?? EMPTY);
  }, [rentAreas, ready]);

  // Catchment fill rescales to the real value range.
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    setData(instance, SOURCE_IDS.catchments, catchments ?? EMPTY);
    if (instance.getLayer(LAYER_IDS.catchmentFill)) {
      const values = (catchments?.features ?? []).map((f) => Number(f.properties.weight));
      instance.setPaintProperty(
        LAYER_IDS.catchmentFill,
        "fill-color",
        dataDrivenFillExpression(values, CATCHMENT_COLOR_RAMP) as never,
      );
    }
  }, [catchments, ready]);

  // District fill rescales to the real value range.
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    setData(instance, SOURCE_IDS.districts, districts ?? EMPTY);
    if (instance.getLayer(LAYER_IDS.districtFill)) {
      const values = (districts?.features ?? []).map((f) => Number(f.properties.weight));
      instance.setPaintProperty(
        LAYER_IDS.districtFill,
        "fill-color",
        dataDrivenFillExpression(values, DISTRICT_COLOR_RAMP) as never,
      );
    }
  }, [districts, ready]);

  // Locked selection: the shade persists after the pointer leaves.
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    const filter: FilterSpecification = selectedKey
      ? ["==", ["get", "match_key"], selectedKey]
      : NOTHING;

    for (const group of AREA_GROUPS) {
      if (instance.getLayer(LAYER_IDS[`${group}Selected`])) {
        instance.setFilter(LAYER_IDS[`${group}Selected`], filter);
        instance.setFilter(`${LAYER_IDS[`${group}Selected`]}-edge`, filter);
      }
    }
  }, [selectedKey, ready, catchments, districts]);

  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;

    const located =
      geocode?.matched && geocode.lat !== null && geocode.lon !== null
        ? {
            type: "FeatureCollection" as const,
            features: [
              {
                type: "Feature" as const,
                geometry: { type: "Point" as const, coordinates: [geocode.lon, geocode.lat] },
                properties: { confidence: geocode.confidence, mode: geocode.mode },
              },
            ],
          }
        : EMPTY;

    setData(instance, SOURCE_IDS.geocode, located);
    if (located.features.length) {
      instance.flyTo({ center: [geocode!.lon!, geocode!.lat!], zoom: 14, speed: 1.2 });
    }
  }, [geocode, ready]);

  // Layer visibility only: never re-layouts the viewport.
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;

    const setVisible = (id: string, on: boolean) => {
      if (instance.getLayer(id)) {
        instance.setLayoutProperty(id, "visibility", on ? "visible" : "none");
      }
    };

    for (const group of AREA_GROUPS) {
      const on =
        (mode === "catchments" && group === "catchment") ||
        (mode === "districts" && group === "district");
      setVisible(LAYER_IDS[`${group}Fill`], on);
      setVisible(LAYER_IDS[`${group}Outline`], on);
      setVisible(LAYER_IDS[`${group}Hover`], on);
      setVisible(LAYER_IDS[`${group}Selected`], on);
      setVisible(`${LAYER_IDS[`${group}Selected`]}-edge`, on);
    }

    const heatmap = mode === "heatmap";
    setVisible(LAYER_IDS.heat, heatmap);
    // Anchors show over an area layer, or alone on the heatmap.
    setVisible(LAYER_IDS.stationOverlay, showStations || heatmap);
    setVisible(LAYER_IDS.stationOverlayRing, showStations || heatmap);
    setVisible(LAYER_IDS.rentCircles, showRent);
  }, [mode, showStations, showRent, ready]);

  // Clicking empty map clears the current selection.
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    const onEmpty = (event: MapMouseEvent) => {
      const layers = AREA_LAYER_IDS.filter((id) => instance.getLayer(id)) as string[];
      if (!instance.queryRenderedFeatures(event.point, { layers }).length) {
        handlers.current.onSelectArea?.({ match_key: "" });
      }
    };
    instance.on("click", onEmpty);
    return () => {
      instance.off("click", onEmpty);
    };
  }, [ready]);

  return <div className="map-canvas" ref={container} />;
}
