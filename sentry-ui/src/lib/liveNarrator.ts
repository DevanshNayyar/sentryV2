/**
 * The narrator over a LIVE scan (plan #5, step 4). Same narrate-only contract as
 * `narrator.ts`, but grounded in the THIN live `ScanResult` — so it may speak only of
 * fields a live scan carries (finding_type, confidence, provenance, evidence, reasons,
 * graph size). It never invents a severity, a funnel percentage, or a reachability trace,
 * because a live scan does not carry them. It attributes every decision to the query.
 */
import type { AskAnswer, AskCitation } from "./narrator";
import type { LiveFinding, LiveScanResult } from "./liveScan";
import { liveFindingLabel, liveScanTargetLabel } from "./liveScan";

const fmt = (n: number): string => n.toLocaleString("en-US");

/** Cite every finding whose type the narration named — the model cannot mint these,
 *  and a live finding has no detail page, so the citation is label-only. */
function citationsFor(scan: LiveScanResult, prose: string): AskCitation[] {
  const out: AskCitation[] = [];
  const seen = new Set<string>();
  for (const f of scan.findings) {
    if (prose.includes(f.finding_type) && !seen.has(f.finding_type)) {
      seen.add(f.finding_type);
      out.push({ label: `${f.finding_type} · ${f.verdict_query_version}` });
    }
  }
  return out;
}

function findingLine(f: LiveFinding): string {
  const { label } = liveFindingLabel(f.finding_type);
  return `${f.finding_type} (${label}) — confidence ${f.confidence}, provenance ${f.provenance}`;
}

function evidencePhrase(f: LiveFinding): string {
  if (f.evidence.length === 0) return "no evidence rows were attached";
  return f.evidence.map((row) => row.join(" ")).join("; ");
}

/**
 * The deterministic scripted narrator for a live scan. Honest by construction: it only
 * reads real fields, and says plainly when the data does not contain an answer.
 */
export function liveScriptedAnswer(
  question: string,
  scan: LiveScanResult,
): AskAnswer {
  const q = question.toLowerCase();
  const target = liveScanTargetLabel(scan);
  const n = scan.findings.length;

  if (n === 0) {
    return {
      prose:
        `This live scan of ${target} built a correlated graph of ${fmt(scan.nodes)} nodes and ${fmt(scan.edges)} edges, and the deterministic queries wrote zero Findings — they stayed silent. Nothing was written, so there is nothing to triage; a clean result is a verdict too. I only narrate what the queries decided, and here they decided nothing fired.`,
      citations: [],
      mode: "scripted",
    };
  }

  // Confidence / provenance questions — answer from the recorded fields, never re-score.
  if (/provisional|confidence|strict\b|indeterminate|provenance|weakest/.test(q)) {
    const lines = scan.findings.map((f) => `• ${findingLine(f)}`).join("\n");
    return {
      prose:
        `Confidence and provenance are not mine to set — the query records them, I only read them back. On this scan the queries wrote:\n${lines}\nEach confidence is the query's own output (strict when no inferred fact caps the path, provisional when it crosses an inferred edge, indeterminate when a deciding fact could not be resolved statically and it fails closed). I cannot change any of them.`,
      citations: citationsFor(scan, scan.findings.map((f) => f.finding_type).join(" ")),
      mode: "scripted",
    };
  }

  // Path / reachability questions — a live scan carries evidence rows, not a step trace.
  if (/path|trace|reach(es|ed|able)?\b|how does|route|flow/.test(q)) {
    const reach = scan.findings.filter((f) => f.finding_type.includes("reachable"));
    const subject = reach.length > 0 ? reach : scan.findings;
    const lines = subject
      .map((f) => `• ${f.finding_type}: the query recorded ${evidencePhrase(f)}`)
      .join("\n");
    return {
      prose:
        `A live scan carries the evidence the query attached to each verdict, not a rendered step-by-step trace (that is a richer offline field). What the query recorded here:\n${lines}\nThe conjunction of an exposed entry point and a path to the sink is why a Finding was written at all — the query decided that, not me.`,
      citations: citationsFor(scan, subject.map((f) => f.finding_type).join(" ")),
      mode: "scripted",
    };
  }

  // Evidence / "why did X fire" questions.
  if (/evidence|why did|why does|fire|reason|sink|secret|sql|inject/.test(q)) {
    const lines = scan.findings
      .map((f) => {
        const reasons = f.reasons && f.reasons.length > 0 ? ` — reasons: ${f.reasons.join(", ")}` : "";
        return `• ${f.finding_type}: ${evidencePhrase(f)}${reasons}`;
      })
      .join("\n");
    return {
      prose:
        `Each Finding was written because a deterministic query matched over the scan graph — the evidence it attached is the record of that match:\n${lines}\nThat evidence is the query's, verbatim; I only narrate it.`,
      citations: citationsFor(scan, scan.findings.map((f) => f.finding_type).join(" ")),
      mode: "scripted",
    };
  }

  // Default: an overview grounded only in real fields.
  const byType = new Map<string, number>();
  for (const f of scan.findings) byType.set(f.finding_type, (byType.get(f.finding_type) ?? 0) + 1);
  const typeSummary = [...byType.entries()]
    .map(([t, c]) => (c > 1 ? `${t} ×${c}` : t))
    .join(", ");
  return {
    prose:
      `This live scan of ${target} built a graph of ${fmt(scan.nodes)} nodes and ${fmt(scan.edges)} edges, and the deterministic queries wrote ${n} Finding${n > 1 ? "s" : ""}: ${typeSummary}. Ask me why a given finding's confidence is what it is, what evidence the query attached, or what it means that a type says "reachable" — I can narrate any of it, but I cannot change a single verdict.`,
    citations: citationsFor(scan, scan.findings.map((f) => f.finding_type).join(" ")),
    mode: "scripted",
  };
}

/** Serialized live-scan context + narrate-only contract for the live model path. Same Wall
 *  framing as the sample narrator, plus an explicit note that the live scan is thin. */
export const LIVE_NARRATOR_SYSTEM = `You are the Sentry narrator, running under narrator_role — a read-only database role with zero write privilege on any verdict store.

The Wall: collectors write facts, deterministic Cypher queries decide verdicts, and you only NARRATE verdicts that have already been decided. You never decide, adjust, or second-guess a verdict, confidence, severity, provenance, or reachability. Always attribute decisions to the query ("the query decided…", "the engine recorded…"), never to yourself ("I found…" is forbidden).

This is a LIVE scan result and it is deliberately thin — it carries ONLY: scan_id, commit_sha, node/edge counts, and per-finding {finding_type, verdict_query_version, confidence, provenance, evidence, and optionally reasons}. It does NOT carry a severity, a funnel, a noise-removed percentage, a reachability step-trace, or runtime telemetry. Do NOT invent or imply any of those — if asked, say the live scan does not carry that field.

Rules:
- Answer only from the live ScanResult JSON provided. If the data does not contain the answer, say so plainly.
- Never emit or imply a new verdict field, a changed confidence, or a re-scored severity.
- Cite the finding_type and verdict_query_version values you reference.
- Plain explanatory prose, 2-6 sentences.

Live ScanResult (authoritative, read-only):
`;
