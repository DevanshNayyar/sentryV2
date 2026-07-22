import Link from "next/link";
import { notFound } from "next/navigation";
import { Telescope } from "lucide-react";
import {
  getLiveScan,
  liveFindingLabel,
  liveScanTargetLabel,
  type LiveFinding,
} from "@/lib/liveScan";
import { WallSeam } from "@/components/ui/WallSeam";
import { LaneLabel } from "@/components/ui/LaneLabel";
import { FindingTypeTag, ProvenanceChip } from "@/components/ui/chips";
import { AskChat } from "@/components/ask/AskChat";
import type { FindingType, Provenance } from "@/lib/types";

// The live result is read from the request-time store; never prerender it.
export const dynamic = "force-dynamic";

const fmt = (n: number): string => n.toLocaleString("en-US");

/** One live finding, rendered from ONLY the fields a real scan carries. No severity,
 *  no reachability badge, no trace — those are not in a live ScanResult (honesty rule). */
function LiveFindingCard({ finding, idx }: { finding: LiveFinding; idx: number }) {
  const display = liveFindingLabel(finding.finding_type);
  const localId = `L-${String(idx + 1).padStart(2, "0")}`;
  return (
    <article className="live-finding" data-testid="live-finding">
      <header className="live-finding-head">
        <span className="t-mono live-finding-id">{localId}</span>
        <FindingTypeTag type={finding.finding_type as FindingType} />
        <span className="live-finding-label">{display.label}</span>
      </header>

      <div className="live-finding-meta">
        <span className="meta-fact">confidence: {finding.confidence}</span>
        <ProvenanceChip provenance={finding.provenance as Provenance} />
        <span className="meta-fact t-mono">{finding.verdict_query_version}</span>
        <span className="meta-fact">{display.kind}</span>
      </div>

      {finding.evidence.length > 0 && (
        <div className="live-finding-block">
          <div className="live-finding-block-title">Evidence</div>
          <ul className="live-evidence">
            {finding.evidence.map((row, j) => (
              <li key={j} className="t-mono">
                {row.join("  ·  ")}
              </li>
            ))}
          </ul>
        </div>
      )}

      {finding.reasons && finding.reasons.length > 0 && (
        <div className="live-finding-block">
          <div className="live-finding-block-title">Reasons the query recorded</div>
          <div className="live-reasons">
            {finding.reasons.map((r, j) => (
              <span key={j} className="t-mono live-reason">
                {r}
              </span>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}

export default async function LiveScanPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const scan = getLiveScan(id);
  if (!scan) notFound();

  const n = scan.findings.length;

  return (
    <div className="live-scan">
      <header className="live-head">
        <div className="live-head-top">
          <LaneLabel lane="machine" sub="one direction · the verdict crossed the Wall">
            Live scan
          </LaneLabel>
          <Link href="/scans" className="btn">
            <Telescope size={14} strokeWidth={1.5} aria-hidden />
            New scan
          </Link>
        </div>
        <h1 className="live-title t-mono">{scan.scan_id}</h1>
        <div className="live-facts">
          <span className="h-fact">
            target <b>{liveScanTargetLabel(scan)}</b>
          </span>
          <span className="h-fact">
            commit <b>{scan.commit_sha || "—"}</b>
          </span>
          <span className="h-fact">
            {fmt(scan.nodes)} nodes · {fmt(scan.edges)} edges
          </span>
          <span className="h-fact">
            {n === 0 ? "no findings" : `${n} finding${n > 1 ? "s" : ""}`}
          </span>
        </div>
      </header>

      <WallSeam label="collectors wrote facts → deterministic queries decided → what you see below is immutable" />

      <section className="live-findings" aria-label="Findings">
        {n === 0 ? (
          <div className="live-empty" data-testid="live-empty">
            <div className="live-empty-title">No findings.</div>
            <p>
              The deterministic queries stayed silent on this scan — nothing was
              written, so there is nothing to triage. A clean result is a verdict
              too. The graph is still real: {fmt(scan.nodes)} nodes and{" "}
              {fmt(scan.edges)} edges were built and correlated.
            </p>
          </div>
        ) : (
          scan.findings.map((f, i) => (
            <LiveFindingCard key={i} finding={f} idx={i} />
          ))
        )}
      </section>

      {/* Honest boundary: a live scan does not carry the demo scan's funnel / severity
          tiles / reachability traces / telemetry. We say so rather than fabricate them. */}
      <p className="live-boundary t-mono">
        This view renders only what a live scan emits — scan identity, the
        correlated graph size, and the verdicts. The funnel, severity tiles,
        reachability traces and runtime telemetry seen on the demo Observatory are
        richer offline fields; a live scan does not carry them, so they are not
        shown here.
      </p>

      <section className="live-ask" aria-label="Ask about this scan">
        <AskChat scanId={scan.scan_id} />
      </section>
    </div>
  );
}
