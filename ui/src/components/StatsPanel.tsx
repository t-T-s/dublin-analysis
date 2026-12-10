/** Statistics: filter totals, the selected tile or station, and the rent panel. */

import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useRentAreas, useRentSeries } from "@/hooks/useCrimeData";
import { formatEuro, formatInt, formatPct, formatRate, shortDivision } from "@/lib/format";
import type { OffenceTotal, Selection, StationProperties, SummaryResponse } from "@/types";

interface Props {
  summary: SummaryResponse | undefined;
  stations: StationProperties[];
  selection: Selection;
  onClear: () => void;
  onSelectStation: (station: StationProperties) => void;
}

function OffenceBars({ offences }: { offences: OffenceTotal[] }) {
  if (!offences.length) return null;
  const max = offences[0].total || 1;
  return (
    <ul className="bar-list">
      {offences.slice(0, 6).map((offence) => (
        <li key={offence.offence_code}>
          <span className="bar-label" title={offence.offence_label}>
            {offence.offence_label.replace(/\s*\(\d+\)$/, "")}
          </span>
          <span className="bar-track">
            <span className="bar-fill" style={{ width: `${(offence.total / max) * 100}%` }} />
          </span>
          <span className="bar-value">{formatInt(offence.total)}</span>
        </li>
      ))}
    </ul>
  );
}

function Sparkline({ series }: { series: Record<string, number> }) {
  const data = Object.entries(series)
    .map(([year, value]) => ({ year: Number(year), value }))
    .sort((a, b) => a.year - b.year);

  if (data.length < 2) return <p className="hint">Not enough years for a trend.</p>;

  return (
    <div className="sparkline">
      <ResponsiveContainer width="100%" height={104}>
        <LineChart data={data} margin={{ top: 6, right: 8, bottom: 0, left: -20 }}>
          <CartesianGrid strokeDasharray="2 3" stroke="#ddd3c8" />
          <XAxis dataKey="year" tick={{ fontSize: 10, fill: "#6b5f58" }} interval="preserveStartEnd" />
          <YAxis tick={{ fontSize: 10, fill: "#6b5f58" }} width={44} />
          <Tooltip
            formatter={(value) => [formatInt(Number(value)), "Incidents"]}
            labelFormatter={(year) => `Year ${year}`}
            contentStyle={{
              border: "1px solid #ddd3c8",
              borderRadius: 4,
              fontFamily: "Work Sans, sans-serif",
              fontSize: 12,
            }}
          />
          <Line type="monotone" dataKey="value" stroke="#a32118" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function RentPanel() {
  const { data } = useRentAreas();
  const [selected, setSelected] = useState<string | null>(null);
  const series = useRentSeries(selected);

  return (
    <section className="panel-section">
      <h3>3-bed rent (any bath)</h3>
      <p className="hint">
        Official RTB figures from the CSO, area average per month. Daft listings are not
        collected; the link opens a search on their site.
      </p>

      <select
        className="select"
        value={selected ?? ""}
        onChange={(event) => setSelected(event.target.value || null)}
        aria-label="Rent area"
      >
        <option value="">Select an area…</option>
        {(data?.features ?? []).map((area) => (
          <option key={area.properties.location_code} value={area.properties.area_slug}>
            {area.properties.location_label}
          </option>
        ))}
      </select>

      {series.data && (
        <div className="rent-result">
          <div className="stat-row">
            <div className="stat">
              <span className="stat-value">
                {formatEuro(series.data.series.at(-1)?.avg_monthly_eur)}
              </span>
              <span className="stat-label">
                latest ({series.data.series.at(-1)?.year ?? "—"})
              </span>
            </div>
            <div className="stat">
              <span className="stat-value">
                {formatPct(series.data.series.at(-1)?.yoy_pct ?? null)}
              </span>
              <span className="stat-label">year on year</span>
            </div>
          </div>

          {series.data.daft_search_url && (
            <a
              className="link-button"
              href={series.data.daft_search_url}
              target="_blank"
              rel="noreferrer noopener"
            >
              Open 3-bed rentals on Daft.ie ↗
            </a>
          )}
        </div>
      )}
    </section>
  );
}

export function StatsPanel({ summary, stations, selection, onClear, onSelectStation }: Props) {
  return (
    <aside className="panel stats-panel" aria-label="Statistics">
      <header className="panel-header">
        <h2>Statistics</h2>
        {selection && (
          <button type="button" className="link-button" onClick={onClear}>
            Clear
          </button>
        )}
      </header>

      <section className="panel-section">
        <div className="stat-row">
          <div className="stat">
            <span className="stat-value">{formatInt(summary?.total_incidents)}</span>
            <span className="stat-label">recorded incidents in view</span>
          </div>
        </div>
        {summary?.top_offences?.length ? (
          <>
            <h4 className="subhead">Top offence groups</h4>
            <OffenceBars offences={summary.top_offences} />
          </>
        ) : null}
      </section>

      {selection?.kind === "station-area" && (
        <section className="panel-section">
          <h3>{selection.catchment.station_name}</h3>
          <p className="hint">
            {selection.catchment.county}
            {selection.catchment.division
              ? ` · ${shortDivision(selection.catchment.division)}`
              : ""}
            {selection.catchment.district ? ` · ${selection.catchment.district} district` : ""}
          </p>
          <div className="stat-row">
            <div className="stat">
              <span className="stat-value">{formatInt(selection.catchment.total)}</span>
              <span className="stat-label">incidents in this station area</span>
            </div>
          </div>
          <OffenceBars offences={selection.catchment.offences} />
          <p className="hint">
            Each crimson tile belongs to exactly one station; the boundary is derived, not
            an official Garda boundary.
          </p>
        </section>
      )}

      {selection?.kind === "district" && (
        <section className="panel-section">
          <h3>{selection.district.district}</h3>
          <p className="hint">
            {selection.district.county}
            {selection.district.division ? ` · ${selection.district.division}` : ""}
          </p>
          <div className="stat-row">
            <div className="stat">
              <span className="stat-value">{formatInt(selection.district.total)}</span>
              <span className="stat-label">
                incidents · {selection.district.station_count} station(s)
              </span>
            </div>
            {selection.district.rate_per_1000 !== null && (
              <div className="stat">
                <span className="stat-value">{formatRate(selection.district.rate_per_1000)}</span>
                <span className="stat-label">per 1,000 people</span>
              </div>
            )}
          </div>
          {selection.district.population !== null && (
            <p className="hint">District population {formatInt(selection.district.population)}.</p>
          )}
          <OffenceBars offences={selection.district.offences} />
          <p className="hint">
            A burgundy tile groups several stations and can straddle a county border; totals
            cover its stations inside the selected counties.
          </p>
        </section>
      )}

      {selection?.kind === "station" && (
        <section className="panel-section">
          <h3>{selection.station.station_name}</h3>
          <p className="hint">
            {selection.station.county}
            {selection.station.division ? ` · ${shortDivision(selection.station.division)}` : ""}
          </p>
          {selection.station.address && <p className="hint">{selection.station.address}</p>}
          <div className="stat-row">
            <div className="stat">
              <span className="stat-value">{formatInt(selection.station.total)}</span>
              <span className="stat-label">incidents in selected years</span>
            </div>
          </div>
          <Sparkline series={selection.station.series} />
          <p className="hint">Trend covers all available years, not just the filtered window.</p>
        </section>
      )}

      <RentPanel />

      <section className="panel-section">
        <h3>Busiest stations in view</h3>
        <ul className="rank-list">
          {stations.slice(0, 8).map((item) => (
            <li key={item.station_code}>
              <button type="button" className="link-button" onClick={() => onSelectStation(item)}>
                {item.station_name}
              </button>
              <span className="rank-value">{formatInt(item.total)}</span>
            </li>
          ))}
          {!stations.length && <li className="hint">No stations in the current filters.</li>}
        </ul>
      </section>
    </aside>
  );
}
