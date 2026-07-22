import Link from "next/link";
import type { FindingType, Provenance, Severity } from "@/lib/types";
import { SEVERITY_LABEL } from "@/lib/findingDisplay";

/** The real finding_type, always visible, always mono, always machine-teal. */
export function FindingTypeTag({ type }: { type: FindingType }) {
  return <span className="finding-type-tag">{type}</span>;
}

export function SeverityChip({ severity }: { severity: Severity }) {
  return (
    <span className="chip sev-chip" data-sev={severity}>
      {SEVERITY_LABEL[severity]}
    </span>
  );
}

export function ProvenanceChip({
  provenance,
  weakest,
}: {
  provenance: Provenance;
  weakest?: boolean;
}) {
  return (
    <span
      className="chip prov-chip"
      data-prov={provenance}
      data-weakest={weakest || undefined}
    >
      {provenance}
    </span>
  );
}

export type ReachState = "reachable" | "na" | "unresolved" | "silent";

export function reachStateOf(
  reachable: boolean | null,
  label: string,
): ReachState {
  if (reachable === true) return "reachable";
  if (label.startsWith("unresolved")) return "unresolved";
  return "na";
}

/** Teal dot = a live path exists; ○ = the query stayed silent; n/a for secret/config classes. */
export function ReachabilityBadge({
  state,
  label,
}: {
  state: ReachState;
  label: string;
}) {
  return (
    <span className="reach-badge" data-state={state}>
      {state === "reachable" ? (
        <span className="reach-dot" aria-hidden />
      ) : (
        <span aria-hidden>{state === "silent" ? "○" : state === "unresolved" ? "?" : "—"}</span>
      )}
      {label}
    </span>
  );
}

/** A mono/teal fact citation inside narration — the Wall running through a sentence. */
export function CitationChip({
  children,
  href,
}: {
  children: React.ReactNode;
  href?: string;
}) {
  if (href) {
    return (
      <Link className="citation-chip" href={href}>
        {children}
      </Link>
    );
  }
  return <span className="citation-chip">{children}</span>;
}
