/**
 * The single finding_type → display map (§6). The raw finding_type is ALWAYS
 * rendered in mono somewhere on every row/card — these labels are additive,
 * never a replacement.
 */
import type {
  Disposition,
  FindingType,
  Provenance,
  Severity,
} from "./types";

export const FINDING_TYPE_DISPLAY: Record<
  FindingType,
  { label: string; kind: string }
> = {
  reachable_tainted_sink: {
    label: "Tainted sink, reachable",
    kind: "taint · source→sink",
  },
  reachable_dangerous_sink: {
    label: "Dangerous sink, reachable",
    kind: "arg/config-decidable",
  },
  secret_reachable: {
    label: "Secret reachable",
    kind: "secret class",
  },
  dangerous_config: {
    label: "Dangerous configuration",
    kind: "config predicate",
  },
  reachable_vulnerable_dependency: {
    label: "Vulnerable dependency, reachable",
    kind: "SCA · reachability flagship",
  },
};

export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "CRIT",
  high: "HIGH",
  medium: "MED",
  low: "LOW",
  indeterminate: "INDET",
};

/** Sort weight: most severe first; indeterminate ranks between high and medium
 *  because fail-closed demands attention, never burial. */
export const SEVERITY_WEIGHT: Record<Severity, number> = {
  critical: 0,
  high: 1,
  indeterminate: 2,
  medium: 3,
  low: 4,
};

export const SEVERITY_ORDER: readonly Severity[] = [
  "critical",
  "high",
  "medium",
  "low",
  "indeterminate",
];

/** Ordinal ramp, strongest → weakest-adjacent (human is a person's assertion, not weakness of the machine). */
export const PROVENANCE_ORDER: readonly Provenance[] = [
  "proven",
  "declared",
  "inferred",
  "human",
];

export const PROVENANCE_SHORT: Record<Provenance, string> = {
  proven: "prv",
  declared: "dcl",
  inferred: "inf",
  human: "hum",
};

export const DISPOSITION_LABEL: Record<Disposition, string> = {
  open: "OPEN",
  needs_evidence: "NEEDS EVIDENCE",
  acknowledged: "ACK",
};

export const DISPOSITION_SUB: Record<Disposition, string> = {
  open: "awaiting triage",
  needs_evidence: "fail-closed · add a collector",
  acknowledged: "provenance: human",
};
