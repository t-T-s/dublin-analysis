/** Server-state hooks. Filters are debounced so dragging a slider does not fire a
 * request per pixel. */

import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api } from "@/api/client";
import type { Filters } from "@/types";

/** Delay a value until it stops changing. */
export function useDebounced<T>(value: T, delayMs = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}

/** Debounce on a primitive key so object identity does not retrigger the timer. */
export function useDebouncedFilters(filters: Filters, delayMs = 250) {
  const key = [
    filters.counties.join(","),
    filters.yearFrom,
    filters.yearTo,
    filters.offences.join(","),
  ].join("|");
  const [snapshot, setSnapshot] = useState(filters);

  useEffect(() => {
    const timer = setTimeout(() => setSnapshot(filters), delayMs);
    return () => clearTimeout(timer);
    // Only the primitive key should retrigger the debounce, not object identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, delayMs]);

  return snapshot;
}

export const useCrimeMeta = () =>
  useQuery({ queryKey: ["crime-meta"], queryFn: api.crimeMeta, staleTime: 5 * 60_000 });

export const useStations = (filters: Filters) =>
  useQuery({
    queryKey: ["stations", filters],
    queryFn: () => api.stations(filters),
    placeholderData: (prev) => prev,
  });

export const useCatchments = (filters: Filters, enabled: boolean) =>
  useQuery({
    queryKey: ["catchments", filters],
    queryFn: () => api.catchments(filters),
    enabled,
    placeholderData: (prev) => prev,
  });

export const useDistricts = (filters: Filters, enabled: boolean) =>
  useQuery({
    queryKey: ["districts", filters],
    queryFn: () => api.districts(filters),
    enabled,
    placeholderData: (prev) => prev,
  });

export const useSummary = (filters: Filters) =>
  useQuery({
    queryKey: ["summary", filters],
    queryFn: () => api.summary(filters),
    placeholderData: (prev) => prev,
  });

export const useRentAreas = () =>
  useQuery({ queryKey: ["rent-areas"], queryFn: api.rentAreas, staleTime: 10 * 60_000 });

export const useRentSeries = (area: string | null) =>
  useQuery({
    queryKey: ["rent-series", area],
    queryFn: () => api.rentSeries(area as string),
    enabled: Boolean(area),
  });

/** Location lookup mutates (POST) and is rate-limited upstream, so it is a mutation
 * rather than a query: the user triggers it explicitly. */
export const useGeocode = () =>
  useMutation({ mutationFn: (query: string) => api.geocode(query) });
