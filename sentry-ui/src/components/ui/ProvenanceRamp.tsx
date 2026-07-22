import { Fragment } from "react";
import type { Provenance } from "@/lib/types";
import { ProvenanceChip } from "./chips";

/**
 * The ordinal trust ramp over a path. The weakest stop is emphasized —
 * this is the confidence rule (weakest edge caps the finding) taught visually.
 */
export function ProvenanceRamp({
  path,
  weakest,
}: {
  path: readonly Provenance[];
  weakest?: Provenance;
}) {
  const firstWeakest = weakest ? path.indexOf(weakest) : -1;
  return (
    <span className="prov-ramp">
      {path.map((p, i) => (
        <Fragment key={i}>
          {i > 0 && (
            <span className="prov-ramp-arrow" aria-hidden>
              ─▶
            </span>
          )}
          <ProvenanceChip provenance={p} weakest={i === firstWeakest} />
        </Fragment>
      ))}
      {weakest ? (
        <span className="prov-ramp-weakest-note">weakest = {weakest}</span>
      ) : null}
    </span>
  );
}
