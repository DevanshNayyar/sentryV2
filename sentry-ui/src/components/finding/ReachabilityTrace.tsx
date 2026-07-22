import Link from "next/link";
import { Workflow } from "lucide-react";
import type { Provenance, TraceStep } from "@/lib/types";
import { ProvenanceChip } from "@/components/ui/chips";

const STEP_GLYPHS = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨"];

interface Row {
  kind: "edge" | "node";
  step: TraceStep;
  index: number;
}

/**
 * The entry→sink stepper (§7 S3). Rows reveal with a 60ms stagger (CSS only,
 * frozen under prefers-reduced-motion). The first edge matching the weakest
 * provenance is flagged `◄ weakest` — the confidence rule, taught inline.
 */
export function ReachabilityTrace({
  trace,
  weakestEdge,
  graphHref,
}: {
  trace: readonly TraceStep[];
  weakestEdge?: Provenance;
  graphHref?: string;
}) {
  const weakestIndex = weakestEdge
    ? trace.findIndex((s) => s.edge && s.provenance === weakestEdge)
    : -1;

  const rows: Row[] = trace.flatMap((step, index) =>
    step.edge
      ? [
          { kind: "edge" as const, step, index },
          { kind: "node" as const, step, index },
        ]
      : [{ kind: "node" as const, step, index }],
  );

  const markerFor = (s: TraceStep, index: number) =>
    s.step === "SINK"
      ? "⚠"
      : STEP_GLYPHS[trace.slice(0, index).filter((t) => t.step !== "SINK").length] ??
        "·";

  return (
    <div className="trace">
      {rows.map((row, rowIdx) => {
        const delay = { animationDelay: `${rowIdx * 60}ms` };
        if (row.kind === "edge") {
          return (
            <div key={`e${row.index}`} className="trace-edge" style={delay}>
              <span className="trace-edge-arrow" aria-hidden>
                ↓
              </span>
              <span className="trace-edge-type">{row.step.edge}</span>
              {row.step.provenance && (
                <ProvenanceChip
                  provenance={row.step.provenance}
                  weakest={row.index === weakestIndex}
                />
              )}
              {row.index === weakestIndex && (
                <span className="trace-weakest">◄ weakest</span>
              )}
            </div>
          );
        }
        const s = row.step;
        return (
          <div key={`n${row.index}`} className="trace-row" data-kind={s.step} style={delay}>
            <span className="trace-marker" aria-hidden>
              {markerFor(s, row.index)}
            </span>
            <span className="trace-main">
              <span className="trace-kind">{s.step}</span>
              <span className="trace-label">{s.label}</span>
              {s.note && <span className="trace-note">{s.note}</span>}
            </span>
            <span className="trace-side">
              {!s.edge && s.provenance && (
                <ProvenanceChip provenance={s.provenance} />
              )}
              <span className="trace-loc">{s.loc}</span>
            </span>
          </div>
        );
      })}
      {graphHref && (
        <div className="trace-actions">
          <Link href={graphHref} className="btn btn-primary">
            <Workflow size={14} strokeWidth={1.5} aria-hidden />
            Expand to graph view
          </Link>
        </div>
      )}
    </div>
  );
}
