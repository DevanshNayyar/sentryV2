import type { Metadata } from "next";
import { GitCompareArrows } from "lucide-react";
import { fmt, scan, shortScanId } from "@/lib/data";
import { ScanRunner } from "@/components/scans/ScanRunner";
import { LaneLabel } from "@/components/ui/LaneLabel";

export const metadata: Metadata = { title: "Scans — Sentry" };

export default function ScansPage() {
  return (
    <div className="scans">
      <h1 className="scans-title">Scans</h1>

      <ScanRunner />

      {/* History / diff — the dormant seam (§7 S6): laid out, reachable, honest. */}
      <section className="history" aria-label="Scan history">
        <div className="history-head">
          <LaneLabel lane="machine">History</LaneLabel>
          <span className="t-mono" style={{ color: "var(--text-lo)" }}>
            sample data (demo) · run a scan above for live results · the version
            store holds Scan/Delta for what comes next
          </span>
        </div>

        <div className="history-card">
          <span className="h-fact">
            scan <b>{shortScanId}</b>
          </span>
          <span className="h-fact">
            commit <b>{scan.commit_sha}</b>
          </span>
          <span className="h-fact">
            snapshot <b>{scan.snapshot_id}</b>
          </span>
          <span className="h-fact">
            target <b>{scan.target}</b>
          </span>
          <span className="h-fact">
            {fmt(scan.node_count)} nodes · {fmt(scan.edge_count)} edges ·{" "}
            {scan.funnel.reachable_or_decidable} findings
          </span>
          <span className="h-fact">
            finished <b>{new Date(scan.finished_at).toISOString().slice(0, 16).replace("T", " ")}Z</b>
          </span>
        </div>

        <div className="history-dormant" aria-disabled="true">
          <GitCompareArrows size={16} strokeWidth={1.5} aria-hidden />
          Scan-to-scan diff — new · fixed · regressed findings from the version
          store&apos;s Scan/Delta. Coming; never faked.
        </div>
      </section>
    </div>
  );
}
