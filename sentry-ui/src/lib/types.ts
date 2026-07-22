/**
 * Types mirror docs/design/sentry_scan.sample.json — the AUTHORITATIVE data contract.
 * Every field name is real (dispatch/driver.py ScanResult/Finding + verdict/registry.py).
 *
 * The Wall, enforced structurally: every machine-authored field is `readonly`.
 * `_ui_display` is presentation-only and kept as a separate type so nothing
 * above the Wall can masquerade as an engine fact.
 */

export type FindingType =
  | "reachable_tainted_sink"
  | "reachable_dangerous_sink"
  | "secret_reachable"
  | "dangerous_config"
  | "reachable_vulnerable_dependency";

export type Confidence = "strict" | "provisional" | "indeterminate";

/** Ordinal trust label; the weakest one on a path caps the finding. */
export type Provenance = "proven" | "declared" | "inferred" | "human";

export type Severity = "critical" | "high" | "medium" | "low" | "indeterminate";

export type Disposition = "open" | "needs_evidence" | "acknowledged";

export interface TraceStep {
  readonly step: "ENTRYPOINT" | "CALL" | "SINK";
  readonly label: string;
  readonly loc: string;
  /** Edge type arriving at this step, e.g. "FLOWS_TO". Absent on the entrypoint and the sink attachment. */
  readonly edge?: string;
  readonly provenance?: Provenance;
  readonly note?: string;
}

/** Presentation-only block. Clearly separated from the machine fields. */
export interface UiDisplay {
  readonly title: string;
  readonly severity: Severity;
  readonly service: string;
  readonly reachable: boolean | null;
  readonly reachability_label: string;
  readonly cwe?: string;
  readonly sink_fqn?: string;
  readonly source_kind?: string;
  readonly narrator_summary: string;
  readonly disposition: Disposition;
  readonly trace?: readonly TraceStep[];
  readonly provenance_path?: readonly Provenance[];
  readonly weakest_edge?: Provenance;
}

/** The immutable artifact that crossed the Wall. Machine fields only; render-only. */
export interface Finding {
  readonly finding_type: FindingType;
  readonly verdict_query_version: string;
  readonly confidence: Confidence;
  readonly provenance: Provenance;
  readonly scan_id: string;
  readonly evidence: ReadonlyArray<readonly string[]>;
  readonly reasons: readonly string[];
  readonly _ui_display: UiDisplay;
}

/** A Finding plus a UI-composed stable id (routing only — not an engine field). */
export interface FindingWithId extends Finding {
  readonly id: string;
}

export interface CollectorFact {
  readonly group: "static" | "deps" | "secrets" | "xservice";
  readonly name: string;
  readonly facts: number;
}

export interface Funnel {
  readonly candidate_sinks: number;
  readonly reachable_or_decidable: number;
  readonly no_finding: number;
  readonly noise_removed_pct: number;
  readonly by_severity: Readonly<Record<Severity, number>>;
}

export interface SuppressedExample {
  readonly finding_type: FindingType;
  readonly query: string;
  readonly package: string;
  readonly service: string;
  readonly reason: string;
  readonly state: "suppressed";
}

export interface TelemetryV3Dormant {
  readonly events_ingested_24h: number | null;
  readonly facts_written_24h: number | null;
  readonly verdict_queries: number;
  readonly collection_errors: number;
}

export interface ScanResult {
  readonly scan_id: string;
  readonly commit_sha: string;
  readonly target: string;
  readonly snapshot_id: string;
  readonly started_at: string;
  readonly finished_at: string;
  readonly node_count: number;
  readonly edge_count: number;
  readonly inventory: {
    readonly services: readonly string[];
    readonly languages: readonly string[];
    readonly collectors: readonly CollectorFact[];
  };
  readonly funnel: Funnel;
  readonly findings: readonly Finding[];
  readonly suppressed_example: SuppressedExample;
  readonly telemetry_v3_dormant: TelemetryV3Dormant;
}
