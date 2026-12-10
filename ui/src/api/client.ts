/** Thin fetch wrapper. Errors surface the API's detail message when present. */

import type {
  CatchmentCollection,
  CrimeMeta,
  DistrictCollection,
  Filters,
  GeocodeResponse,
  RentAreaCollection,
  RentSeriesResponse,
  StationCollection,
  SummaryResponse,
} from "@/types";

const BASE = import.meta.env.VITE_API_BASE_URL ?? "";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Non-JSON error body: keep the status text.
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

/** Build the filter query string shared by the crime endpoints. */
export function filterParams(filters: Filters): string {
  const params = new URLSearchParams();
  if (filters.counties.length) params.set("county", filters.counties.join(","));
  params.set("year_from", String(filters.yearFrom));
  params.set("year_to", String(filters.yearTo));
  for (const code of filters.offences) params.append("offence", code);
  return params.toString();
}

export const api = {
  crimeMeta: () => request<CrimeMeta>("/api/crime/meta"),

  stations: (filters: Filters) =>
    request<StationCollection>(`/api/crime/stations?${filterParams(filters)}`),

  catchments: (filters: Filters) =>
    request<CatchmentCollection>(`/api/crime/catchments?${filterParams(filters)}`),

  districts: (filters: Filters) =>
    request<DistrictCollection>(`/api/crime/districts?${filterParams(filters)}`),

  summary: (filters: Filters) =>
    request<SummaryResponse>(`/api/crime/summary?${filterParams(filters)}`),

  rentAreas: () => request<RentAreaCollection>("/api/rent/areas"),

  rentSeries: (area: string) =>
    request<RentSeriesResponse>(`/api/rent/series?area=${encodeURIComponent(area)}`),

  geocode: (query: string) =>
    request<GeocodeResponse>("/api/geocode", {
      method: "POST",
      body: JSON.stringify({ query }),
    }),
};
