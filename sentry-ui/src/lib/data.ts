/**
 * Seed loader. The sample ScanResult is the authoritative contract
 * (copied verbatim from docs/design/sentry_scan.sample.json).
 * Rule: nothing on screen may imply data this contract does not contain.
 */
import seed from "@/data/sentry_scan.sample.json";
import type {
  CollectorFact,
  Finding,
  FindingWithId,
  ScanResult,
  Severity,
} from "./types";

export const scan = seed as unknown as ScanResult;

/** Stable UI-composed ids (F-01…) for routing only — not an engine field. */
export const findings: readonly FindingWithId[] = scan.findings.map(
  (f: Finding, i: number) => ({ ...f, id: `F-${String(i + 1).padStart(2, "0")}` }),
);

export function findingById(id: string): FindingWithId | undefined {
  return findings.find((f) => f.id === id);
}

/** The real cross-method SQLi — the hero (reachable_tainted_sink, flows=2). */
export const heroFinding: FindingWithId =
  findings.find((f) => f.finding_type === "reachable_tainted_sink") ?? findings[0];

export const shortScanId = scan.scan_id.slice(0, 8);

export function severityCounts(): Partial<Record<Severity, number>> {
  const out: Partial<Record<Severity, number>> = {};
  for (const f of findings) {
    const s = f._ui_display.severity;
    out[s] = (out[s] ?? 0) + 1;
  }
  return out;
}

export interface CollectorGroup {
  readonly key: CollectorFact["group"];
  readonly label: string;
  readonly collectors: readonly CollectorFact[];
  readonly subtotal: number;
}

const GROUP_LABEL: Record<CollectorFact["group"], string> = {
  static: "STATIC",
  deps: "DEPENDENCIES",
  secrets: "SECRETS",
  xservice: "XSERVICE",
};

export function collectorGroups(): readonly CollectorGroup[] {
  const order: CollectorFact["group"][] = ["static", "deps", "secrets", "xservice"];
  return order.map((key) => {
    const collectors = scan.inventory.collectors.filter((c) => c.group === key);
    return {
      key,
      label: GROUP_LABEL[key],
      collectors,
      subtotal: collectors.reduce((n, c) => n + c.facts, 0),
    };
  });
}

export const fmt = (n: number): string => n.toLocaleString("en-US");
