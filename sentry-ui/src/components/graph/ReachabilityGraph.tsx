"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { FindingWithId, Provenance } from "@/lib/types";
import { LaneLabel } from "@/components/ui/LaneLabel";

interface GNode {
  id: string;
  kind: "ENTRYPOINT" | "CALL" | "SINK" | "CWE";
  cpgLabel: string; // real node label vocabulary
  label: string;
  loc?: string;
  provenance?: Provenance;
  note?: string;
  x: number;
  y: number;
}

interface GEdge {
  from: string;
  to: string;
  type: string;
  provenance?: Provenance;
  weakest?: boolean;
}

const NODE_W = 168;
const NODE_H = 56;
const GAP_X = 128;

const PROV_STROKE: Record<Provenance, string> = {
  proven: "var(--prov-proven)",
  declared: "var(--prov-declared)",
  inferred: "var(--prov-inferred)",
  human: "var(--prov-human)",
};

/**
 * The same path as the S3 stepper, as a tidy left→right DAG (shared data
 * source: _ui_display.trace). Edges are labeled with their real type and
 * tinted by edge provenance; the weakest edge glows ochre — the confidence
 * rule re-stated spatially. Read-only: everything here is below the Wall.
 */
export function ReachabilityGraph({ finding }: { finding: FindingWithId }) {
  const ui = finding._ui_display;

  const { nodes, edges, width, height } = useMemo(() => {
    const nodes: GNode[] = [];
    const edges: GEdge[] = [];
    const trace = ui.trace ?? [];
    const spineY = 96;

    if (trace.length > 0) {
      trace.forEach((s, i) => {
        nodes.push({
          id: `n${i}`,
          kind: s.step,
          cpgLabel:
            s.step === "ENTRYPOINT"
              ? "EntryPoint · exposed"
              : s.step === "SINK"
                ? "CpgCall · sink"
                : "CpgMethod",
          label: s.label,
          loc: s.loc,
          provenance: s.provenance,
          note: s.note,
          x: 24 + i * (NODE_W + GAP_X),
          y: spineY,
        });
        if (i > 0) {
          edges.push({
            from: `n${i - 1}`,
            to: `n${i}`,
            type: s.edge ?? "CALL",
            provenance: s.provenance,
            weakest: false,
          });
        }
      });
      // flag the FIRST edge at the weakest provenance — the one that caps the finding
      if (ui.weakest_edge) {
        const first = edges.find(
          (e) => e.provenance === ui.weakest_edge && e.type !== "CALL",
        );
        if (first) first.weakest = true;
      }
    } else {
      nodes.push({
        id: "n0",
        kind: "CALL",
        cpgLabel: "Finding",
        label: finding.finding_type,
        loc: finding.verdict_query_version,
        x: 24,
        y: spineY,
      });
    }

    // reference join hangs off the last spine node
    if (ui.cwe) {
      const last = nodes[nodes.length - 1];
      nodes.push({
        id: "cwe",
        kind: "CWE",
        cpgLabel: "Cwe · reference",
        label: ui.cwe,
        x: last.x + 40,
        y: spineY + 128,
      });
      edges.push({ from: last.id, to: "cwe", type: "IS_INSTANCE_OF" });
    }

    const width =
      Math.max(...nodes.map((n) => n.x)) + NODE_W + 24;
    const height = ui.cwe ? 300 : 220;
    return { nodes, edges, width, height };
  }, [finding, ui]);

  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const [selected, setSelected] = useState<string | null>(null);
  const [hoverEdge, setHoverEdge] = useState<GEdge | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ px: number; py: number } | null>(null);

  // wheel zoom needs a non-passive listener
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      setView((v) => ({
        ...v,
        k: Math.min(2.5, Math.max(0.4, v.k * Math.exp(-e.deltaY * 0.0012))),
      }));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, []);

  const nodeById = (id: string) => nodes.find((n) => n.id === id)!;
  const sel = selected ? nodeById(selected) : null;

  return (
    <div className="gv-body">
      <div className="gv-canvas-card">
        <svg
          ref={svgRef}
          className="gv-svg"
          viewBox={`0 0 ${Math.max(width, 720)} ${height}`}
          role="img"
          aria-label={`Reachability graph for ${finding.id}: ${nodes.length} nodes, ${edges.length} edges`}
          onPointerDown={(e) => {
            drag.current = { px: e.clientX, py: e.clientY };
            (e.target as Element).setPointerCapture?.(e.pointerId);
          }}
          onPointerMove={(e) => {
            if (!drag.current) return;
            const dx = e.clientX - drag.current.px;
            const dy = e.clientY - drag.current.py;
            drag.current = { px: e.clientX, py: e.clientY };
            setView((v) => ({ ...v, x: v.x + dx / v.k, y: v.y + dy / v.k }));
          }}
          onPointerUp={() => (drag.current = null)}
        >
          <g transform={`scale(${view.k}) translate(${view.x} ${view.y})`}>
            {/* edges under nodes */}
            {edges.map((e, i) => {
              const a = nodeById(e.from);
              const b = nodeById(e.to);
              const vertical = b.y !== a.y;
              const x1 = vertical ? a.x + NODE_W / 2 : a.x + NODE_W;
              const y1 = vertical ? a.y + NODE_H : a.y + NODE_H / 2;
              const x2 = vertical ? b.x + NODE_W / 2 : b.x;
              const y2 = vertical ? b.y : b.y + NODE_H / 2;
              const mx = (x1 + x2) / 2;
              const my = (y1 + y2) / 2;
              const stroke = e.provenance
                ? PROV_STROKE[e.provenance]
                : "var(--line-strong)";
              return (
                <g
                  key={i}
                  className="gedge"
                  data-weakest={e.weakest || undefined}
                  aria-label={`${e.type}${e.provenance ? ` · provenance: ${e.provenance}` : ""}${e.weakest ? " · weakest edge" : ""}`}
                  onPointerEnter={() => setHoverEdge(e)}
                  onPointerLeave={() => setHoverEdge(null)}
                >
                  <path
                    d={
                      vertical
                        ? `M ${x1} ${y1} C ${x1} ${y1 + 30}, ${x2} ${y2 - 30}, ${x2} ${y2}`
                        : `M ${x1} ${y1} C ${x1 + 26} ${y1}, ${x2 - 26} ${y2}, ${x2} ${y2}`
                    }
                    stroke={stroke}
                    strokeDasharray={e.type === "IS_INSTANCE_OF" ? "5 4" : undefined}
                    markerEnd="url(#garrow)"
                  />
                  <text
                    className="ge-label"
                    x={vertical ? mx + 10 : mx}
                    y={vertical ? my - 4 : my - 10}
                    textAnchor={vertical ? "start" : "middle"}
                  >
                    {e.type}
                  </text>
                  {e.provenance && (
                    <text
                      className="ge-prov"
                      x={vertical ? mx + 10 : mx}
                      y={vertical ? my + 10 : my + 16}
                      textAnchor={vertical ? "start" : "middle"}
                      fill={stroke}
                    >
                      {e.provenance}
                    </text>
                  )}
                  {e.weakest && (
                    <text
                      className="ge-prov"
                      x={mx}
                      y={my + 28}
                      textAnchor="middle"
                      fill="var(--prov-inferred)"
                    >
                      ◄ weakest
                    </text>
                  )}
                </g>
              );
            })}

            {nodes.map((n) => (
              <g
                key={n.id}
                className="gnode"
                data-kind={n.kind}
                data-selected={selected === n.id}
                transform={`translate(${n.x} ${n.y})`}
                tabIndex={0}
                role="button"
                aria-label={`${n.cpgLabel}: ${n.label}`}
                onClick={() => setSelected(n.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelected(n.id);
                  }
                }}
              >
                <rect width={NODE_W} height={NODE_H} rx={6} />
                <text className="g-kind" x={10} y={16}>
                  {n.kind === "SINK" ? "⚠ " : ""}
                  {n.cpgLabel}
                </text>
                <text className="g-label" x={10} y={33}>
                  {n.label.length > 24 ? `${n.label.slice(0, 23)}…` : n.label}
                </text>
                {n.loc && (
                  <text className="g-loc" x={10} y={47}>
                    {n.loc}
                  </text>
                )}
              </g>
            ))}
          </g>

          <defs>
            <marker
              id="garrow"
              viewBox="0 0 8 8"
              refX="7"
              refY="4"
              markerWidth="7"
              markerHeight="7"
              orient="auto-start-reverse"
            >
              <path d="M 0 0 L 8 4 L 0 8 z" fill="var(--line-strong)" />
            </marker>
          </defs>
        </svg>

        <div className="gv-zoom">
          <button
            type="button"
            aria-label="Zoom in"
            onClick={() => setView((v) => ({ ...v, k: Math.min(2.5, v.k * 1.2) }))}
          >
            +
          </button>
          <button
            type="button"
            aria-label="Zoom out"
            onClick={() => setView((v) => ({ ...v, k: Math.max(0.4, v.k / 1.2) }))}
          >
            −
          </button>
          <button
            type="button"
            aria-label="Reset view"
            onClick={() => setView({ x: 0, y: 0, k: 1 })}
          >
            ⌂
          </button>
        </div>

        <div className="gv-status">
          {hoverEdge ? (
            <span>
              edge {hoverEdge.type}
              {hoverEdge.provenance && ` · provenance: ${hoverEdge.provenance}`}
              {hoverEdge.weakest && " · ◄ weakest — caps the finding"}
            </span>
          ) : (
            <span>drag to pan · scroll or +/− to zoom · click a node for its facts</span>
          )}
        </div>
      </div>

      <aside className="gv-facts" aria-label="Node facts">
        <LaneLabel lane="machine" sub="read-only fact">
          Node facts
        </LaneLabel>
        {sel ? (
          <>
            <div className="gv-fact-row">
              <span className="k">label</span>
              <span className="v">{sel.cpgLabel}</span>
            </div>
            <div className="gv-fact-row">
              <span className="k">code</span>
              <span className="v">{sel.label}</span>
            </div>
            {sel.loc && (
              <div className="gv-fact-row">
                <span className="k">loc</span>
                <span className="v">{sel.loc}</span>
              </div>
            )}
            {sel.provenance && (
              <div className="gv-fact-row">
                <span className="k">provenance</span>
                <span className="v">{sel.provenance}</span>
              </div>
            )}
            {sel.note && (
              <div className="gv-fact-row">
                <span className="k">note</span>
                <span className="v">{sel.note}</span>
              </div>
            )}
            <div className="gv-fact-row">
              <span className="k">scan_id</span>
              <span className="v">{finding.scan_id.slice(0, 12)}…</span>
            </div>
          </>
        ) : (
          <p className="gv-facts-empty">
            Click a node to read its facts. Every value here was written by a
            collector — nothing on this canvas is editable.
          </p>
        )}
      </aside>
    </div>
  );
}
