/** Filter controls: counties, year range and offence groups. */

import type { CrimeMeta, Filters } from "@/types";

interface Props {
  meta: CrimeMeta | undefined;
  filters: Filters;
  onToggleCounty: (county: string) => void;
  onToggleOffence: (code: string) => void;
  onUpdate: (patch: Partial<Filters>) => void;
  onReset: () => void;
}

/** Offence groups a general audience recognises, used for the "common" preset. */
const COMMON_PRESET = ["03", "06", "07", "08", "10", "12"];

export function FilterPanel({
  meta,
  filters,
  onToggleCounty,
  onToggleOffence,
  onUpdate,
  onReset,
}: Props) {
  const years = meta?.years ?? [];
  const minYear = years.length ? years[0] : 2016;
  const maxYear = years.length ? years[years.length - 1] : 2025;
  const offences = Object.entries(meta?.offences ?? {});

  const isPresetActive =
    filters.offences.length === COMMON_PRESET.length &&
    COMMON_PRESET.every((code) => filters.offences.includes(code));

  return (
    <aside className="panel filter-panel" aria-label="Filters">
      <header className="panel-header">
        <h2>Filters</h2>
        <button type="button" className="link-button" onClick={onReset}>
          Reset
        </button>
      </header>

      <section className="field">
        <h3>Counties</h3>
        <div className="chip-row">
          {(meta?.counties ?? ["Dublin", "Kildare", "Meath"]).map((county) => (
            <button
              key={county}
              type="button"
              className={`chip ${filters.counties.includes(county) ? "chip-on" : ""}`}
              aria-pressed={filters.counties.includes(county)}
              onClick={() => onToggleCounty(county)}
            >
              {county}
            </button>
          ))}
        </div>
      </section>

      <section className="field">
        <h3>
          Years{" "}
          <span className="muted">
            {filters.yearFrom}–{filters.yearTo}
          </span>
        </h3>
        <label className="slider-label">
          From
          <input
            type="range"
            min={minYear}
            max={maxYear}
            value={filters.yearFrom}
            onChange={(event) => {
              const value = Number(event.target.value);
              onUpdate({ yearFrom: Math.min(value, filters.yearTo) });
            }}
          />
        </label>
        <label className="slider-label">
          To
          <input
            type="range"
            min={minYear}
            max={maxYear}
            value={filters.yearTo}
            onChange={(event) => {
              const value = Number(event.target.value);
              onUpdate({ yearTo: Math.max(value, filters.yearFrom) });
            }}
          />
        </label>
        <div className="quick-row">
          <button
            type="button"
            className="link-button"
            onClick={() => onUpdate({ yearFrom: maxYear - 4, yearTo: maxYear })}
          >
            Last 5 years
          </button>
          <button
            type="button"
            className="link-button"
            onClick={() => onUpdate({ yearFrom: maxYear - 9, yearTo: maxYear })}
          >
            Last 10 years
          </button>
        </div>
      </section>

      <section className="field">
        <h3>Offence groups</h3>
        <div className="quick-row">
          <button
            type="button"
            className="link-button"
            onClick={() => onUpdate({ offences: isPresetActive ? [] : COMMON_PRESET })}
          >
            {isPresetActive ? "Clear common" : "Common crimes"}
          </button>
          <button type="button" className="link-button" onClick={() => onUpdate({ offences: [] })}>
            All offences
          </button>
        </div>
        <ul className="offence-list">
          {offences.map(([code, label]) => (
            <li key={code}>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={filters.offences.includes(code)}
                  onChange={() => onToggleOffence(code)}
                />
                <span>{label}</span>
              </label>
            </li>
          ))}
        </ul>
        <p className="hint">
          {filters.offences.length === 0
            ? "All offence groups included."
            : `${filters.offences.length} group(s) selected.`}
        </p>
      </section>
    </aside>
  );
}
