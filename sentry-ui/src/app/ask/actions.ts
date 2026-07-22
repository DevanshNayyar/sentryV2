"use server";

import { findings, scan } from "@/lib/data";
import { getLiveScan, type LiveScanResult } from "@/lib/liveScan";
import { LIVE_NARRATOR_SYSTEM, liveScriptedAnswer } from "@/lib/liveNarrator";
import {
  NARRATOR_SYSTEM,
  scriptedAnswer,
  type AskAnswer,
  type AskCitation,
} from "@/lib/narrator";

/**
 * The narrate-only server action (§7 S5). It (a) may read a ScanResult, (b) is prompted
 * to narrate only, and (c) cannot emit a verdict field — the return shape is prose +
 * citations, nothing else, and the session runs under narrator_role either way.
 *
 * When `scanId` resolves to a LIVE scan (from the in-memory store the /api/scan route
 * populated), the narrator reads THAT thin live ScanResult. Otherwise it narrates the
 * demo sample (the Ask page with no active scan). Live model path: SENTRY_ASK_LIVE=1 +
 * ANTHROPIC_API_KEY; else the scripted narrator answers with the identical UI contract.
 */
export async function askSentry(
  question: string,
  scanId?: string,
): Promise<AskAnswer> {
  const q = question.slice(0, 2000);
  const live = scanId ? getLiveScan(scanId) : undefined;

  if (live) {
    if (process.env.SENTRY_ASK_LIVE === "1" && process.env.ANTHROPIC_API_KEY) {
      try {
        return await liveModelAnswer(q, live);
      } catch {
        return liveScriptedAnswer(q, live);
      }
    }
    return liveScriptedAnswer(q, live);
  }

  if (process.env.SENTRY_ASK_LIVE === "1" && process.env.ANTHROPIC_API_KEY) {
    try {
      return await sampleModelAnswer(q);
    } catch {
      // Live narrator unreachable — the scripted narrator answers instead.
      return scriptedAnswer(q);
    }
  }
  return scriptedAnswer(q);
}

/** Live model narration over the demo sample (unchanged behaviour, sample-bound). */
async function sampleModelAnswer(question: string): Promise<AskAnswer> {
  const { default: Anthropic } = await import("@anthropic-ai/sdk");
  const client = new Anthropic();

  const response = await client.messages.create({
    model: "claude-opus-4-8",
    max_tokens: 1024,
    system: NARRATOR_SYSTEM + JSON.stringify(scan),
    messages: [{ role: "user", content: question }],
  });

  const prose = textOf(response);

  // Citations are derived from which real finding ids / types the narration
  // mentioned — the model cannot mint them.
  const citations: AskCitation[] = [];
  for (const f of findings) {
    if (prose.includes(f.id) || prose.includes(f.finding_type)) {
      citations.push({
        label: `${f.id} · ${f.verdict_query_version}`,
        href: `/finding/${f.id}`,
      });
    }
  }

  return { prose, citations, mode: "live" };
}

/** Live model narration over a LIVE scan — the thin ScanResult only, narrate-only. */
async function liveModelAnswer(
  question: string,
  live: LiveScanResult,
): Promise<AskAnswer> {
  const { default: Anthropic } = await import("@anthropic-ai/sdk");
  const client = new Anthropic();

  const response = await client.messages.create({
    model: "claude-opus-4-8",
    max_tokens: 1024,
    system: LIVE_NARRATOR_SYSTEM + JSON.stringify(live),
    messages: [{ role: "user", content: question }],
  });

  const prose = textOf(response);

  const citations: AskCitation[] = [];
  const seen = new Set<string>();
  for (const f of live.findings) {
    if (prose.includes(f.finding_type) && !seen.has(f.finding_type)) {
      seen.add(f.finding_type);
      citations.push({ label: `${f.finding_type} · ${f.verdict_query_version}` });
    }
  }

  return { prose, citations, mode: "live" };
}

function textOf(response: { content: Array<{ type: string; text?: string }> }): string {
  return response.content
    .filter((b) => b.type === "text")
    .map((b) => b.text ?? "")
    .join("\n")
    .trim();
}
