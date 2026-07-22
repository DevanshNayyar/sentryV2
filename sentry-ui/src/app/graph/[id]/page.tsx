import Link from "next/link";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { List } from "lucide-react";
import { findingById, findings } from "@/lib/data";
import {
  FindingTypeTag,
  ReachabilityBadge,
  SeverityChip,
  reachStateOf,
} from "@/components/ui/chips";
import { ReachabilityGraph } from "@/components/graph/ReachabilityGraph";

export const metadata: Metadata = { title: "Reachability graph — Sentry" };

export function generateStaticParams() {
  return findings.map((f) => ({ id: f.id }));
}

export default async function GraphPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const finding = findingById(id);
  if (!finding) notFound();
  const ui = finding._ui_display;

  return (
    <div className="gv">
      <div className="gv-head">
        <h1 className="gv-title">{ui.title}</h1>
        <SeverityChip severity={ui.severity} />
        <FindingTypeTag type={finding.finding_type} />
        <ReachabilityBadge
          state={reachStateOf(ui.reachable, ui.reachability_label)}
          label={ui.reachability_label}
        />
        <div className="gv-actions">
          <Link href={`/finding/${finding.id}`} className="btn">
            <List size={14} strokeWidth={1.5} aria-hidden />
            Collapse to stepper
          </Link>
        </div>
      </div>

      {!ui.trace && (
        <p className="t-mono" style={{ color: "var(--text-lo)" }}>
          This verdict is not path-based ({ui.reachability_label}) — the graph
          shows the finding and its reference join only. No path is implied.
        </p>
      )}

      <ReachabilityGraph finding={finding} />

      <div className="gv-foot">
        <span>
          every node and edge on this canvas is a collector-written fact ·
          below the Wall · read-only
        </span>
        <span aria-hidden>·</span>
        <span style={{ opacity: 0.7 }}>
          v4 intrusion tracing will traverse these same edges — soon, never
          faked
        </span>
      </div>
    </div>
  );
}
