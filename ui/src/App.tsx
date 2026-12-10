import { Suspense, lazy, useCallback, useMemo, useState } from "react";

import { FilterPanel } from "@/components/FilterPanel";
import { LayerControls } from "@/components/LayerControls";
import { Legend } from "@/components/Legend";
import { LocationSearchPanel } from "@/components/LocationSearchPanel";
import { StatsPanel } from "@/components/StatsPanel";
import {
  useCatchments,
  useCrimeMeta,
  useDebouncedFilters,
  useDistricts,
  useRentAreas,
  useStations,
  useSummary,
} from "@/hooks/useCrimeData";
import { useFilterState } from "@/hooks/useFilterState";
import { formatDate } from "@/lib/format";
import type {
  GeocodeResponse,
  LayerMode,
  Selection,
  StationProperties,
} from "@/types";

// MapLibre is the largest dependency and is not needed for first paint.
const MapView = lazy(() =>
  import("@/components/MapView").then((module) => ({ default: module.MapView })),
);

export default function App() {
  const { filters, update, toggleOffence, toggleCounty, reset } = useFilterState();
  const debounced = useDebouncedFilters(filters);

  const [mode, setMode] = useState<LayerMode>("catchments");
  const [showStations, setShowStations] = useState(true);
  const [showRent, setShowRent] = useState(false);
  const [selection, setSelection] = useState<Selection>(null);
  const [geocode, setGeocode] = useState<GeocodeResponse | null>(null);

  /**
   * Switching layer changes what a tile means, so any selection from the previous
   * layer is dropped. Without this the panel would keep describing a district while
   * the map shows station areas.
   */
  const changeMode = useCallback((next: LayerMode) => {
    setMode(next);
    setSelection((current) =>
      current?.kind === "station" ? current : null,
    );
  }, []);

  const meta = useCrimeMeta();
  const stations = useStations(debounced);
  const summary = useSummary(debounced);
  // Each area layer is only fetched when it is actually displayed.
  const catchments = useCatchments(debounced, mode === "catchments");
  const districts = useDistricts(debounced, mode === "districts");
  const rentAreas = useRentAreas();

  const stationList = useMemo<StationProperties[]>(
    () =>
      (stations.data?.features ?? [])
        .map((feature) => feature.properties)
        .sort((a, b) => b.total - a.total),
    [stations.data],
  );

  /** Clicking a tile selects it. An empty key means the user clicked empty map. */
  const handleSelectArea = useCallback(
    (properties: Record<string, unknown>) => {
      const key = properties.match_key;
      if (!key) {
        setSelection(null);
        return;
      }
      if (mode === "catchments") {
        const match = (catchments.data?.features ?? []).find(
          (feature) => feature.properties.match_key === key,
        );
        if (match) setSelection({ kind: "station-area", catchment: match.properties });
      } else if (mode === "districts") {
        const match = (districts.data?.features ?? []).find(
          (feature) => feature.properties.match_key === key,
        );
        if (match) setSelection({ kind: "district", district: match.properties });
      }
    },
    [mode, catchments.data, districts.data],
  );

  const handleSelectStation = useCallback(
    (properties: Record<string, unknown>) => {
      const match = stationList.find((s) => s.match_key === properties.match_key);
      if (match) setSelection({ kind: "station", station: match });
    },
    [stationList],
  );

  /** The locked tile shade, so the map can keep it highlighted. */
  const selectedKey = useMemo(() => {
    if (!selection) return null;
    if (selection.kind === "station-area") return selection.catchment.match_key;
    if (selection.kind === "district") return selection.district.match_key;
    return null;
  }, [selection]);

  const loading = stations.isLoading || summary.isLoading;
  const error = stations.error ?? summary.error ?? meta.error;

  /** Legend denominator follows whichever layer is on screen. */
  const { areaCount, totalAreas, metric } = useMemo(() => {
    if (mode === "catchments") {
      return {
        areaCount: catchments.data?.features.length ?? 0,
        totalAreas: meta.data?.catchment_count ?? 0,
        metric: "Incidents",
      };
    }
    if (mode === "districts") {
      return {
        areaCount: districts.data?.features.length ?? 0,
        totalAreas: meta.data?.district_count ?? 0,
        metric: "Incidents",
      };
    }
    return {
      areaCount: stationList.length,
      totalAreas: meta.data?.station_count ?? 0,
      metric: "Weighted density",
    };
  }, [mode, catchments.data, districts.data, stationList.length, meta.data]);

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <div className="brand-kicker">Crime &amp; Rental Atlas</div>
          <h1>
            Dublin <em>Analysis</em>
          </h1>
          <p className="subtitle">
            Recorded crime and 3-bed rental prices · Dublin · Kildare · Meath
          </p>
        </div>
        <div className="header-meta">
          <span className="badge badge-ok">
            {meta.data?.station_count ?? "—"} station areas · {meta.data?.district_count ?? "—"}{" "}
            districts
          </span>
          <span className="badge">Data as of {formatDate(meta.data?.data_as_of ?? null)}</span>
          {loading && <span className="badge badge-warn">Loading…</span>}
        </div>
      </header>

      {error && (
        <div className="alert alert-bad" role="alert">
          {error.message}
        </div>
      )}

      {meta.data?.warnings?.length ? (
        <details className="warnings">
          <summary>Data caveats ({meta.data.warnings.length})</summary>
          <ul>
            {meta.data.warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </details>
      ) : null}

      <main className="layout">
        <FilterPanel
          meta={meta.data}
          filters={filters}
          onToggleCounty={toggleCounty}
          onToggleOffence={toggleOffence}
          onUpdate={update}
          onReset={reset}
        />

        <div className="map-wrap">
          <Suspense fallback={<div className="map-fallback">Loading map…</div>}>
            <MapView
              stations={stations.data}
              catchments={catchments.data}
              districts={districts.data}
              rentAreas={rentAreas.data}
              geocode={geocode}
              mode={mode}
              showStations={showStations}
              showRent={showRent}
              selectedKey={selectedKey}
              onSelectArea={handleSelectArea}
              onSelectStation={handleSelectStation}
            />
          </Suspense>
          <LayerControls
            mode={mode}
            onModeChange={changeMode}
            showStations={showStations}
            onShowStationsChange={setShowStations}
            showRent={showRent}
            onShowRentChange={setShowRent}
            meta={meta.data}
          />
          <Legend
            mode={mode}
            dataAsOf={meta.data?.data_as_of ?? null}
            areaCount={areaCount}
            totalAreas={totalAreas}
            metric={metric}
          />
        </div>

        <div className="side-stack">
          <StatsPanel
            summary={summary.data}
            stations={stationList}
            selection={selection}
            onClear={() => setSelection(null)}
            onSelectStation={(station) => setSelection({ kind: "station", station })}
          />
          <LocationSearchPanel result={geocode} onResult={setGeocode} />
        </div>
      </main>
    </div>
  );
}
