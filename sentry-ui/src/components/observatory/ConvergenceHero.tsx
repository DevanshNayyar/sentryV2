"use client";

import Link from "next/link";
import { Braces, KeyRound, Network, Package } from "lucide-react";
import { collectorGroups, fmt, heroFinding, scan } from "@/lib/data";
import { SEVERITY_LABEL } from "@/lib/findingDisplay";
import { useCountUp } from "@/lib/motion";
import { LaneLabel } from "@/components/ui/LaneLabel";
import type { Severity } from "@/lib/types";

const GROUP_ICON = {
  static: Braces,
  deps: Package,
  secrets: KeyRound,
  xservice: Network,
} as const;

const SEV_DOT: Record<Severity, string> = {
  critical: "var(--sev-critical)",
  high: "var(--sev-high)",
  medium: "var(--sev-medium)",
  low: "var(--sev-low)",
  indeterminate: "var(--sev-indeterminate)",
};

/**
 * The one orchestrated moment (§4.4): collector streams flow into the graph
 * core, the verdict engine fires, the numbers resolve. ≤1.2s, plays once,
 * fully legible frozen (reduced motion / no JS renders the resolved state).
 */
export function ConvergenceHero() {
  const groups = collectorGroups();
  const nodes = useCountUp(scan.node_count);
  const edges = useCountUp(scan.edge_count);
  const candidates = useCountUp(scan.funnel.candidate_sinks);
  const fired = useCountUp(scan.funnel.reachable_or_decidable, 900);
  const silent = useCountUp(scan.funnel.no_finding);

  return (
    <section className="hero" aria-label="Scan pipeline — collectors to verdicts">
      {/* -------- data sources (below the Wall: machine facts) -------- */}
      <div>
        <div className="hero-col-title t-label">Data sources — collectors</div>
        <div className="rail">
          {groups.map((g) => {
            const Icon = GROUP_ICON[g.key];
            return (
              <div key={g.key} className="rail-group">
                <div className="rail-group-head">
                  <span className="g-icon">
                    <Icon size={15} strokeWidth={1.5} aria-hidden />
                  </span>
                  <span className="g-name">
                    {g.label} · {g.collectors.length}
                  </span>
                  <span className="g-sub">{fmt(g.subtotal)}</span>
                </div>
                {g.collectors.map((c) => (
                  <div key={c.name} className="rail-row">
                    <span>{c.name}</span>
                    <span className="r-facts">{fmt(c.facts)}</span>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      </div>

      {/* -------- converging streams -------- */}
      <svg className="stream" viewBox="0 0 56 320" preserveAspectRatio="none" aria-hidden>
        <path d="M 0 48 C 30 48, 26 160, 56 160" />
        <path d="M 0 150 C 30 150, 26 160, 56 160" />
        <path d="M 0 226 C 30 226, 26 160, 56 160" />
        <path d="M 0 288 C 30 288, 26 160, 56 160" />
      </svg>

      {/* -------- graph core -------- */}
      <div className="core">
        <div className="hero-col-title t-label" style={{ textAlign: "center" }}>
          Graph core
        </div>
        <Link
          href={`/graph/${heroFinding.id}`}
          className="core-box"
          title="Open the reachability graph"
        >
          <div className="core-num">
            <b>{fmt(nodes)}</b> <span className="core-unit">nodes</span>
          </div>
          <div className="core-num">
            <b>{fmt(edges)}</b> <span className="core-unit">edges</span>
          </div>
          <div className="core-tag t-label">candidate</div>
        </Link>
        <div className="core-paths">
          {fmt(candidates)} candidate paths →
        </div>
      </div>

      {/* -------- fan-out streams -------- */}
      <svg className="stream" viewBox="0 0 56 320" preserveAspectRatio="none" aria-hidden>
        <path d="M 0 160 C 30 160, 26 92, 56 92" />
        <path d="M 0 160 C 30 160, 26 210, 56 210" />
      </svg>

      {/* -------- verdict engine -------- */}
      <div className="verdict-col">
        <div className="hero-col-title t-label">Verdict engine</div>
        <div className="verdict-engine">deterministic · verdict_role</div>

        <Link href="/triage" className="verdict-out" data-kind="fired">
          <span className="vo-num">{fired}</span>
          <span className="vo-label">FINDINGS WRITTEN</span>
          <span className="vo-sub">reachable or decidable · pinned {scan.snapshot_id}</span>
        </Link>

        <div className="verdict-out" data-kind="silent">
          <span className="vo-num">{fmt(silent)}</span>
          <span className="vo-label">NO FINDING</span>
          <span className="vo-sub">unreachable or safe — nothing written</span>
        </div>

        <LaneLabel lane="machine">By severity</LaneLabel>
        <div className="by-sev">
          {(Object.entries(scan.funnel.by_severity) as [Severity, number][]).map(
            ([sev, n]) => (
              <span key={sev} className="bs-item">
                <span
                  className="bs-dot"
                  data-shape={sev === "indeterminate" ? "diamond" : undefined}
                  style={{ background: SEV_DOT[sev] }}
                  aria-hidden
                />
                {SEVERITY_LABEL[sev]} {n}
              </span>
            ),
          )}
        </div>
      </div>
    </section>
  );
}
