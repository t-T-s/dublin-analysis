/** Number and currency formatting for Irish data. */

const eur = new Intl.NumberFormat("en-IE", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});

const int = new Intl.NumberFormat("en-IE", { maximumFractionDigits: 0 });

export const formatEuro = (value: number | null | undefined): string =>
  value === null || value === undefined ? "—" : eur.format(value);

export const formatInt = (value: number | null | undefined): string =>
  value === null || value === undefined ? "—" : int.format(value);

export const formatPct = (value: number | null | undefined): string =>
  value === null || value === undefined ? "—" : `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;

export const formatDate = (iso: string | null): string => {
  if (!iso) return "unknown";
  const parsed = new Date(iso);
  return Number.isNaN(parsed.getTime()) ? iso : parsed.toLocaleDateString("en-IE");
};

/** "D.M.R. North Division" -> "D.M.R. North" for compact display. */
export const shortDivision = (division: string | null): string =>
  (division ?? "").replace(/\s*Division\s*$/i, "") || "—";

/** "% per 1,000 people" figure for a district. */
export const formatRate = (value: number | null | undefined): string =>
  value === null || value === undefined ? "—" : value.toFixed(0);
