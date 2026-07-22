import type { Confidence } from "@/lib/types";

/**
 * strict — full teal (zero inferred edges on the path)
 * provisional — partial, teal→ochre (the path admits an inferred edge)
 * indeterminate — magenta hatch (fail-closed: needs evidence, never "safe")
 * The mono label is always present; color is never the only signal.
 */
export function ConfidenceMeter({ confidence }: { confidence: Confidence }) {
  return (
    <span
      className="conf-meter"
      data-conf={confidence}
      role="img"
      aria-label={`confidence: ${confidence}`}
    >
      <span className="conf-meter-track">
        <span className="conf-meter-fill" />
      </span>
      <span className="conf-meter-label">{confidence}</span>
    </span>
  );
}
