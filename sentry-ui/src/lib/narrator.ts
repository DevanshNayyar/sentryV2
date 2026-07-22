/**
 * The scripted narrator (server-side). Used when live model access is off —
 * identical UI contract (§7 S5). Every answer reads the seed ScanResult and
 * NARRATES what the deterministic queries decided; it never decides, and it
 * always attributes the decision to the query (§9.3).
 */
import { findings, fmt, heroFinding, scan } from "./data";

export interface AskCitation {
  label: string;
  href?: string;
}

export interface AskAnswer {
  prose: string;
  citations: AskCitation[];
  mode: "scripted" | "live";
}

const hero = heroFinding;
const secret = findings.find((f) => f.finding_type === "secret_reachable");
const xxe = findings.find((f) => f.confidence === "indeterminate");
const config = findings.find((f) => f.finding_type === "dangerous_config");
const cipher = findings.find(
  (f) =>
    f.finding_type === "reachable_dangerous_sink" &&
    f.confidence !== "indeterminate",
);

function cite(f: { id: string; finding_type: string; verdict_query_version: string }): AskCitation[] {
  return [
    { label: `${f.id} · ${f.verdict_query_version}`, href: `/finding/${f.id}` },
    { label: f.finding_type, href: `/finding/${f.id}` },
  ];
}

export function scriptedAnswer(question: string): AskAnswer {
  const q = question.toLowerCase();

  if (/provisional|confidence|weakest|strict\b/.test(q)) {
    return {
      prose:
        `Confidence is not a judgement call — it is computed from the weakest-provenance edge on the reachability path, by the query, not by me. For ${hero.id}, the entry point is declared (a route the framework states), but the taint path crosses ${hero._ui_display.trace?.filter((s) => s.edge).length ?? 0} FLOWS_TO edges whose provenance is inferred — the engine stitched them across methods rather than reading them from a manifest. The weakest edge caps the finding: weakest = inferred, so the finding's provenance is inferred, and because the path admits an inferred edge, the query recorded confidence as provisional rather than strict. Nothing about that is mine to change.`,
      citations: cite(hero),
      mode: "scripted",
    };
  }

  if (/path|trace|reach(es|ed)?\b|how does|route/.test(q)) {
    const steps = hero._ui_display.trace ?? [];
    const walk = steps
      .map((s) => `${s.step === "SINK" ? "⚠ " : ""}${s.label} (${s.loc})`)
      .join(" → ");
    return {
      prose:
        `The query found a static taint path from an exposed entry point to the sink — that conjunction is why a Finding was written at all. The path it recorded: ${walk}. The reasons the query wrote alongside the verdict were ${hero.reasons.join(", ")}. You can see the same path as a stepper on the finding page or as a node-edge graph.`,
      citations: [
        ...cite(hero),
        { label: "open graph view", href: `/graph/${hero.id}` },
      ],
      mode: "scripted",
    };
  }

  if (/suppress|silent|noise|requests|stayed? quiet|not fire|didn'?t fire/.test(q)) {
    return {
      prose:
        `Of ${fmt(scan.funnel.candidate_sinks)} candidate sinks in this scan, the deterministic queries wrote Findings for ${scan.funnel.reachable_or_decidable} and stayed silent on ${fmt(scan.funnel.no_finding)} — ${scan.funnel.noise_removed_pct}% of the noise removed by reachability. One example the engine chose not to fire on: ${scan.suppressed_example.package} in ${scan.suppressed_example.service}. ${scan.suppressed_example.reason}. Silence is a verdict too — nothing was written, so there is nothing to triage.`,
      citations: [
        { label: scan.suppressed_example.query },
        { label: "view triage · silent section", href: "/triage" },
      ],
      mode: "scripted",
    };
  }

  if (/sqli|sql injection|cve|why did .*fire/.test(q)) {
    return {
      prose:
        `The difference is reachability, which the deterministic query decides — not me. For the SQL injection, a cross-method static taint path runs from the exposed route through getCarInformationLevel1 → Level2 → Level3 into JdbcTemplate.query, so a Finding was written (provisional, because the path crosses inferred edges). For ${scan.suppressed_example.package}, no path reaches a vulnerable sink from any entry point, so the query stayed silent and wrote nothing.`,
      citations: [
        ...cite(hero),
        { label: scan.suppressed_example.query },
      ],
      mode: "scripted",
    };
  }

  if (secret && /secret|aws|key\b|credential/.test(q)) {
    return {
      prose:
        `The secret_reachable query decided this one: a committed value at ${secret.evidence[0]?.[1]} matches the ${secret.evidence[0]?.[0]} format class, and the query's reasons record ${secret.reasons.join(", ")}. Reachability is n/a for a secret class — the evidence is the format predicate itself. ${secret._ui_display.narrator_summary}`,
      citations: cite(secret),
      mode: "scripted",
    };
  }

  if (xxe && /xxe|indeterminate|fail.?closed|unresolved|evidence/.test(q)) {
    return {
      prose:
        `${xxe._ui_display.title.replace(" — fail-closed", "")}: the sibling setFeature call that would disable external entities could not be resolved statically (${xxe.reasons.join(", ")}). The engine fails closed — it records confidence: indeterminate and asks for evidence rather than deciding "safe". Indeterminate is an epistemic state, not a severity; the fix is a collector that can resolve the guard, not a human overriding the verdict.`,
      citations: cite(xxe),
      mode: "scripted",
    };
  }

  if (cipher && /cipher|des|ecb|crypto/.test(q)) {
    return {
      prose:
        `The reachable_dangerous_sink query decided this: the call configures ${cipher.evidence[0]?.[1]}, the argument literal fails the crypto-strength predicate (${cipher.reasons[0]}), and a live path reaches it (${cipher.reasons[1]}). Because the argument is decidable statically, no taint tracking was needed — the verdict is strict, provenance declared.`,
      citations: cite(cipher),
      mode: "scripted",
    };
  }

  if (config && /debug|config|settings/.test(q)) {
    return {
      prose:
        `The dangerous_config query wrote this one from declared facts: ${config.evidence[0]?.join(" = ")} in a production environment (${config.reasons.join(", ")}). ${config._ui_display.narrator_summary}`,
      citations: cite(config),
      mode: "scripted",
    };
  }

  // default: overview
  return {
    prose:
      `This scan of ${scan.target} built a graph of ${fmt(scan.node_count)} nodes and ${fmt(scan.edge_count)} edges, and the deterministic queries — pinned to snapshot ${scan.snapshot_id} — wrote ${scan.funnel.reachable_or_decidable} Findings out of ${fmt(scan.funnel.candidate_sinks)} candidates. The one to look at first is the cross-method SQL injection: an attacker-controlled parameter reaches JdbcTemplate.query across three methods, and the query judged that path actually reachable. I can narrate any verdict here — try "why is the SQLi provisional?", "show the path", or "what did we suppress?" — but I cannot change any of them.`,
    citations: cite(hero),
    mode: "scripted",
  };
}

/** Serialized scan context + narrate-only contract for the live model path. */
export const NARRATOR_SYSTEM = `You are the Sentry narrator, running under narrator_role — a read-only database role with zero write privilege on any verdict store.

The Wall: collectors write facts, deterministic Cypher queries decide verdicts, and you only NARRATE verdicts that have already been decided. You never decide, adjust, or second-guess a verdict, confidence, severity, provenance, or reachability. Always attribute decisions to the query ("the query decided…", "the engine recorded…"), never to yourself ("I found…" is forbidden).

Rules:
- Answer only from the ScanResult JSON provided. If the data does not contain the answer, say so plainly.
- Never emit or imply a new verdict field, a changed confidence, or a re-scored severity.
- Cite the finding ids (F-01…) and verdict_query_version values you reference.
- Plain explanatory prose, 2-6 sentences. No headers, no bullet lists unless walking a path.

ScanResult (authoritative, read-only):
`;
