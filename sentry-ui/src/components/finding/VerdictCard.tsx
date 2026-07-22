import type { Finding } from "@/lib/types";
import { LaneLabel } from "@/components/ui/LaneLabel";
import { ConfidenceMeter } from "@/components/ui/ConfidenceMeter";
import { ProvenanceChip } from "@/components/ui/chips";
import { scan, shortScanId } from "@/lib/data";

/**
 * The below-the-Wall machine block. Everything in here was written by the
 * deterministic engine and is render-only — there is no edit affordance,
 * by absence (§9.1).
 */
export function VerdictCard({
  finding,
  children,
}: {
  finding: Finding;
  children?: React.ReactNode;
}) {
  return (
    <section
      className="verdict-card"
      aria-label="Deterministic verdict — machine-authored, immutable"
    >
      <LaneLabel lane="machine" sub="deterministic · immutable">
        Deterministic verdict — verdict_role
      </LaneLabel>

      <div className="verdict-facts">
        <span className="verdict-fact">
          <span className="k">confidence:</span>
          <ConfidenceMeter confidence={finding.confidence} />
        </span>
        <span className="verdict-fact">
          <span className="k">query</span>
          <span className="v">{finding.verdict_query_version}</span>
        </span>
        <span className="verdict-fact">
          <span className="k">pinned</span>
          <span className="v">{scan.snapshot_id}</span>
        </span>
        <span className="verdict-fact">
          <span className="k">provenance:</span>
          <ProvenanceChip provenance={finding.provenance} />
        </span>
        <span className="verdict-fact">
          <span className="k">scan</span>
          <span className="v">{shortScanId}</span>
        </span>
      </div>

      <div className="verdict-section">
        <div className="verdict-section-title">
          Reasons <span className="sub">— the query&apos;s own account</span>
        </div>
        <div className="reason-chips">
          {finding.reasons.map((r) => (
            <span key={r} className="chip" style={{ color: "var(--machine-text)" }}>
              {r}
            </span>
          ))}
        </div>
      </div>

      <div className="verdict-section">
        <div className="verdict-section-title">
          Evidence <span className="sub">— written at verdict time</span>
        </div>
        <div className="evidence-block">
          {finding.evidence.map((tuple, i) => (
            <div key={i} className="tuple">
              <span className="idx">[{i}]</span>{" "}
              {tuple.map((t, j) => (
                <span key={j}>
                  {j > 0 && <span className="idx"> · </span>}
                  {t}
                </span>
              ))}
            </div>
          ))}
        </div>
      </div>

      {children}
    </section>
  );
}
