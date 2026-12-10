/** Location panel: accepts a full Eircode (property-precise) or an incomplete
 * Daft-style address, and places the result on the map.
 *
 * The mode is shown explicitly, and the confidence band is rendered prominently, so a
 * locality-level address match can never look like an exact Eircode hit. */

import { useState } from "react";

import { useGeocode } from "@/hooks/useCrimeData";
import type { Confidence, GeocodeResponse } from "@/types";

const CONFIDENCE_LABELS: Record<Confidence, { text: string; tone: string }> = {
  exact: { text: "Exact location", tone: "good" },
  street_level: { text: "Street level", tone: "ok" },
  locality: { text: "Approximate — locality only", tone: "warn" },
  coarse: { text: "Coarse — broad area", tone: "bad" },
  none: { text: "No match", tone: "bad" },
};

const EXAMPLES = [
  { label: "K67 AH28", hint: "Eircode" },
  { label: "12 Main Street, Swords, K67 AH28", hint: "Address + Eircode" },
  { label: "3 bed semi, Blanchardstown, Dublin 15", hint: "Listing text" },
];

interface Props {
  result: GeocodeResponse | null;
  onResult: (result: GeocodeResponse) => void;
}

export function LocationSearchPanel({ result, onResult }: Props) {
  const [query, setQuery] = useState("");
  const geocode = useGeocode();

  const submit = (value: string) => {
    const trimmed = value.trim();
    if (trimmed.length < 3) return;
    geocode.mutate(trimmed, { onSuccess: onResult });
  };

  const band = result ? CONFIDENCE_LABELS[result.confidence] : null;

  return (
    <section className="panel-section location-panel">
      <h3>Look up a location</h3>
      <p className="hint">
        Enter a full Eircode for a property-precise result, or paste an address as it appears
        on a listing. A routing key on its own is not enough: it covers a whole postal
        district, so include the code or the town.
      </p>

      <form
        className="location-form"
        onSubmit={(event) => {
          event.preventDefault();
          submit(query);
        }}
      >
        <input
          className="input"
          type="text"
          value={query}
          placeholder="e.g. K67 AH28 or 12 Main St, Swords"
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Eircode or address to locate"
        />
        <button
          type="submit"
          className="button"
          disabled={geocode.isPending || query.trim().length < 3}
        >
          {geocode.isPending ? "Locating…" : "Locate"}
        </button>
      </form>

      <div className="quick-row">
        {EXAMPLES.map((example) => (
          <button
            key={example.label}
            type="button"
            className="link-button"
            title={example.hint}
            onClick={() => {
              setQuery(example.label);
              submit(example.label);
            }}
          >
            {example.hint}
          </button>
        ))}
      </div>

      {geocode.isError && <p className="alert alert-bad">{geocode.error.message}</p>}

      {result && band && (
        <div className="location-result">
          <div className="badge-row">
            <p className={`badge badge-${band.tone}`}>{band.text}</p>
            {result.mode === "eircode" && <p className="badge">Eircode lookup</p>}
          </div>

          {result.matched ? (
            <>
              <p className="location-label">{result.label}</p>
              <p className="hint">
                {result.lat?.toFixed(5)}, {result.lon?.toFixed(5)}
              </p>
            </>
          ) : (
            <p className="hint">Nothing matched. Try adding a town or county.</p>
          )}

          {result.mode === "eircode" && result.eircode && (
            <p className="hint">
              Resolved from Eircode <strong>{result.eircode}</strong>
              {result.eircode_routing_key ? ` (routing key ${result.eircode_routing_key})` : ""}.
            </p>
          )}

          {result.in_scope === false && (
            <p className="hint">
              This point is outside Dublin, Kildare and Meath, so no crime area is highlighted.
            </p>
          )}

          {result.candidates.length > 1 && (
            <>
              <h4 className="subhead">Other possible matches</h4>
              <ul className="candidate-list">
                {result.candidates.slice(0, 5).map((candidate) => (
                  <li key={`${candidate.lat},${candidate.lon}`}>
                    <span className="candidate-label">{candidate.label}</span>
                    <span className="candidate-band">
                      {CONFIDENCE_LABELS[candidate.confidence].text}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}

          {result.warnings.length > 0 && (
            <ul className="warning-list">
              {result.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
