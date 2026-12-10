/** Dynamic legend: crimson for station areas, burgundy for districts. */

import { formatDate } from "@/lib/format";
import type { LayerMode } from "@/types";

interface Props {
  mode: LayerMode;
  dataAsOf: string | null;
  areaCount: number;
  totalAreas: number;
  metric: string;
}

const TITLES: Record<LayerMode, string> = {
  catchments: "Incidents per station area",
  districts: "Incidents per district",
  heatmap: "Incident density (station areas)",
};

export function Legend({ mode, dataAsOf, areaCount, totalAreas, metric }: Props) {
  const rampClass =
    mode === "catchments"
      ? "legend-ramp legend-ramp-crimson"
      : mode === "districts"
        ? "legend-ramp legend-ramp-burgundy"
        : "legend-ramp legend-ramp-heat";

  return (
    <div className="legend">
      <span className="legend-title">{TITLES[mode]}</span>
      <span className={rampClass} aria-hidden="true" />
      <span className="legend-scale">
        <span>low</span>
        <span>high</span>
      </span>

      <dl className="legend-meta">
        <div>
          <dt>{mode === "heatmap" ? "Stations" : "Tiles drawn"}</dt>
          <dd>
            {areaCount} / {totalAreas}
          </dd>
        </div>
        <div>
          <dt>Measure</dt>
          <dd>{metric}</dd>
        </div>
        <div>
          <dt>Data as of</dt>
          <dd>{formatDate(dataAsOf)}</dd>
        </div>
      </dl>

      <p className="legend-attribution">
        Crime and rent: CSO (CC-BY-4.0). Geometry: Esri Ireland / An Garda Síochána.
        Basemap, address and Eircode lookup: OpenStreetMap contributors (ODbL).
      </p>
    </div>
  );
}
