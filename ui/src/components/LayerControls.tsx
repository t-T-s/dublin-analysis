/** Layer switching, the station overlay toggle, and the granularity caveat. */

import type { CrimeMeta, LayerMode } from "@/types";

interface Props {
  mode: LayerMode;
  onModeChange: (mode: LayerMode) => void;
  showStations: boolean;
  onShowStationsChange: (value: boolean) => void;
  showRent: boolean;
  onShowRentChange: (value: boolean) => void;
  meta: CrimeMeta | undefined;
}

export function LayerControls({
  mode,
  onModeChange,
  showStations,
  onShowStationsChange,
  showRent,
  onShowRentChange,
  meta,
}: Props) {
  const modes: { id: LayerMode; label: string; hint: string }[] = [
    {
      id: "catchments",
      label: "Station areas",
      hint: "One crimson tile per station — areas equal stations",
    },
    {
      id: "districts",
      label: "Districts",
      hint: "Burgundy tiles: the published Garda districts, several stations each",
    },
    { id: "heatmap", label: "Heatmap", hint: "Density weighted by incident count" },
  ];

  return (
    <div className="layer-controls">
      <div className="segmented" role="group" aria-label="Crime layer">
        {modes.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`segmented-item ${mode === item.id ? "segmented-on" : ""}`}
            aria-pressed={mode === item.id}
            title={item.hint}
            onClick={() => onModeChange(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="overlay-toggles">
        <label className="toggle">
          <input
            type="checkbox"
            checked={showStations}
            onChange={(event) => onShowStationsChange(event.target.checked)}
          />
          <span>Station points</span>
        </label>
        <label className="toggle">
          <input
            type="checkbox"
            checked={showRent}
            onChange={(event) => onShowRentChange(event.target.checked)}
          />
          <span>3-bed rent</span>
        </label>
      </div>

      {mode !== "heatmap" && meta && (
        <p className="layer-note" role="status">
          {mode === "catchments"
            ? `${meta.catchment_count} crimson tiles for ${meta.station_count} stations — one tile each.`
            : `${meta.district_count} burgundy tiles covering ${meta.station_count} stations — several per tile.`}
          {" Hover to preview, click to keep."}
        </p>
      )}

      <p className="caveat" role="note">
        <strong>Area figures, not points of crime.</strong> An Garda Síochána does not
        publish incident-level coordinates, so each figure is the recorded total for a
        Garda station catchment.
      </p>
    </div>
  );
}
