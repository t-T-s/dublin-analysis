/** Filter state, mirrored into the URL so any view can be shared.
 *
 * There is no normalisation option: per-1,000 rates are published per Garda district
 * only, so that measure is implied by the district layer rather than being a filter.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import type { Filters } from "@/types";

const DEFAULT_FILTERS: Filters = {
  counties: ["Dublin", "Kildare", "Meath"],
  yearFrom: 2016,
  yearTo: 2025,
  offences: [],
};

function readFromUrl(fallback: Filters): Filters {
  const params = new URLSearchParams(window.location.search);
  const counties = params.get("counties");
  const offences = params.getAll("offence");
  const yearFrom = Number(params.get("yearFrom"));
  const yearTo = Number(params.get("yearTo"));

  return {
    counties: counties ? counties.split(",").filter(Boolean) : fallback.counties,
    yearFrom: Number.isFinite(yearFrom) && yearFrom ? yearFrom : fallback.yearFrom,
    yearTo: Number.isFinite(yearTo) && yearTo ? yearTo : fallback.yearTo,
    offences: offences.length ? offences : fallback.offences,
  };
}

function writeToUrl(filters: Filters): void {
  const params = new URLSearchParams();
  params.set("counties", filters.counties.join(","));
  params.set("yearFrom", String(filters.yearFrom));
  params.set("yearTo", String(filters.yearTo));
  for (const code of filters.offences) params.append("offence", code);
  window.history.replaceState(null, "", `${window.location.pathname}?${params}`);
}

export function useFilterState() {
  const [filters, setFilters] = useState<Filters>(() => readFromUrl(DEFAULT_FILTERS));

  useEffect(() => {
    writeToUrl(filters);
  }, [filters]);

  const update = useCallback((patch: Partial<Filters>) => {
    setFilters((current) => ({ ...current, ...patch }));
  }, []);

  const toggleOffence = useCallback((code: string) => {
    setFilters((current) => ({
      ...current,
      offences: current.offences.includes(code)
        ? current.offences.filter((c) => c !== code)
        : [...current.offences, code],
    }));
  }, []);

  const toggleCounty = useCallback((county: string) => {
    setFilters((current) => {
      const next = current.counties.includes(county)
        ? current.counties.filter((c) => c !== county)
        : [...current.counties, county];
      // Never allow an empty county set: it would silently mean "all".
      return { ...current, counties: next.length ? next : [county] };
    });
  }, []);

  const reset = useCallback(() => setFilters(DEFAULT_FILTERS), []);

  /** Stable key for React Query caches; avoids refetching on array identity. */
  const queryKey = useMemo(
    () =>
      [
        "crime",
        filters.counties.join(","),
        filters.yearFrom,
        filters.yearTo,
        filters.offences.join(","),
      ] as const,
    [filters],
  );

  return { filters, update, toggleOffence, toggleCounty, reset, queryKey };
}
