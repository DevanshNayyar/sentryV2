/**
 * The LIVE scan contract — the thin ScanResult a real `sentry scan` emits over the
 * FastAPI `service/` (`service/scan_service.py::_serialize`). This is DELIBERATELY
 * narrower than the rich sample in `data.ts`: a live scan carries only the fields the
 * engine actually authored. The honesty rule (plan #5): the UI may render ONLY these
 * fields for a live scan — no funnel, no severity tiles, no reachability trace, no
 * telemetry, no `_ui_display`. If the live scan lacks a field, the UI degrades; it
 * never backfills from the sample.
 *
 * Every machine-authored field is `readonly` — the Wall made structural, same as
 * `types.ts`. Nothing here is UI-writable; the store is a transport cache only.
 */
import { FINDING_TYPE_DISPLAY } from "./findingDisplay";
import type { FindingType } from "./types";

/** One verdict the engine wrote, as the service forwards it. Field-for-field from
 *  `_serialize` (finding_type, verdict_query_version, confidence, provenance, evidence);
 *  `reasons` is optional because the current service transport does not forward it —
 *  the UI renders it iff present, and does not invent it. */
export interface LiveFinding {
  readonly finding_type: string;
  readonly verdict_query_version: string;
  readonly confidence: string;
  readonly provenance: string;
  readonly evidence: ReadonlyArray<readonly string[]>;
  readonly reasons?: readonly string[];
}

/** The `source` breadcrumb the service attaches so the UI can say what was scanned. */
export interface LiveScanSource {
  readonly kind: string; // "github_url" | "zip"
  readonly url?: string;
  readonly filename?: string | null;
}

/** The whole live result, exactly as thin as the service makes it. `received_at` is a
 *  UI-transport timestamp (when this session received the result) — clearly UI-side,
 *  never presented as an engine fact. */
export interface LiveScanResult {
  readonly scan_id: string;
  readonly commit_sha: string;
  readonly nodes: number;
  readonly edges: number;
  readonly findings: readonly LiveFinding[];
  readonly source?: LiveScanSource;
  readonly received_at: string;
}

function asStringMatrix(raw: unknown): ReadonlyArray<readonly string[]> {
  if (!Array.isArray(raw)) return [];
  return raw.map((row) =>
    Array.isArray(row) ? row.map((cell) => String(cell)) : [String(row)],
  );
}

/**
 * Defensive normalizer: turn the service's JSON into a `LiveScanResult`, coercing types
 * and dropping anything unexpected. A malformed response fails honestly (throws) rather
 * than rendering garbage; a well-formed one is forwarded field-for-field. No field is
 * invented here — if the service omits `reasons`, the finding simply has none.
 */
export function toLiveScanResult(raw: unknown): LiveScanResult {
  if (!raw || typeof raw !== "object") {
    throw new Error("scan service returned a non-object result");
  }
  const r = raw as Record<string, unknown>;
  if (typeof r.scan_id !== "string" || !r.scan_id) {
    throw new Error("scan service result is missing scan_id");
  }
  const rawFindings = Array.isArray(r.findings) ? r.findings : [];
  const findings: LiveFinding[] = rawFindings.map((f) => {
    const o = (f ?? {}) as Record<string, unknown>;
    const finding: LiveFinding = {
      finding_type: String(o.finding_type ?? ""),
      verdict_query_version: String(o.verdict_query_version ?? ""),
      confidence: String(o.confidence ?? ""),
      provenance: String(o.provenance ?? ""),
      evidence: asStringMatrix(o.evidence),
      ...(Array.isArray(o.reasons)
        ? { reasons: o.reasons.map((x) => String(x)) }
        : {}),
    };
    return finding;
  });

  const rawSource = r.source as Record<string, unknown> | undefined;
  const source: LiveScanSource | undefined =
    rawSource && typeof rawSource === "object"
      ? {
          kind: String(rawSource.kind ?? ""),
          ...(rawSource.url != null ? { url: String(rawSource.url) } : {}),
          ...(rawSource.filename != null
            ? { filename: String(rawSource.filename) }
            : {}),
        }
      : undefined;

  return {
    scan_id: r.scan_id,
    commit_sha: typeof r.commit_sha === "string" ? r.commit_sha : "",
    nodes: Number.isFinite(Number(r.nodes)) ? Number(r.nodes) : 0,
    edges: Number.isFinite(Number(r.edges)) ? Number(r.edges) : 0,
    findings,
    ...(source ? { source } : {}),
    received_at: new Date().toISOString(),
  };
}

/**
 * In-memory live-scan store, keyed by scan_id. Anchored on `globalThis` so it survives
 * dev HMR module reloads and is shared by the `/api/scan` route handler (writer) and the
 * `/scans/[id]` server component (reader) in the SAME Node process. Single-process v1 —
 * the multi-user step replaces this with a real store (the same seam the service documents).
 */
type LiveScanStore = Map<string, LiveScanResult>;

function store(): LiveScanStore {
  const g = globalThis as unknown as { __sentryLiveScans?: LiveScanStore };
  if (!g.__sentryLiveScans) g.__sentryLiveScans = new Map();
  return g.__sentryLiveScans;
}

export function putLiveScan(result: LiveScanResult): void {
  store().set(result.scan_id, result);
}

export function getLiveScan(scanId: string): LiveScanResult | undefined {
  return store().get(scanId);
}

/**
 * Presentation-only label for a finding_type — reuses the shared `FINDING_TYPE_DISPLAY`
 * map (above the Wall, additive to the raw type which is always shown in mono). A live
 * scan may carry a finding_type outside the known union (breadth catalogs); fall back to
 * the raw type as its own label rather than inventing one.
 */
export function liveFindingLabel(findingType: string): {
  label: string;
  kind: string;
} {
  return (
    FINDING_TYPE_DISPLAY[findingType as FindingType] ?? {
      label: findingType,
      kind: "verdict",
    }
  );
}

/** What was scanned, in one honest phrase — derived from the service `source` breadcrumb. */
export function liveScanTargetLabel(result: LiveScanResult): string {
  const s = result.source;
  if (!s) return "uploaded source";
  if (s.url) return s.url;
  if (s.filename) return s.filename;
  return s.kind || "uploaded source";
}
