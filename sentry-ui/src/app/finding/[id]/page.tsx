import Link from "next/link";
import { notFound } from "next/navigation";
import { findingById, findings, scan } from "@/lib/data";
import { FINDING_TYPE_DISPLAY } from "@/lib/findingDisplay";
import { WallSeam } from "@/components/ui/WallSeam";
import {
  FindingTypeTag,
  ReachabilityBadge,
  SeverityChip,
  reachStateOf,
} from "@/components/ui/chips";
import { ProvenanceRamp } from "@/components/ui/ProvenanceRamp";
import { NarratorBlock } from "@/components/finding/NarratorBlock";
import { VerdictCard } from "@/components/finding/VerdictCard";
import { ReachabilityTrace } from "@/components/finding/ReachabilityTrace";
import { DispositionBar } from "@/components/finding/DispositionBar";

export function generateStaticParams() {
  return findings.map((f) => ({ id: f.id }));
}

export default async function FindingPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const finding = findingById(id);
  if (!finding) notFound();

  const ui = finding._ui_display;
  const display = FINDING_TYPE_DISPLAY[finding.finding_type];

  return (
    <div className="dd">
      {/* ------------------------- header (chrome) ------------------------- */}
      <header className="dd-head">
        <div className="dd-crumb">
          <Link href="/triage">Findings</Link>
          <span aria-hidden>/</span>
          <span>{ui.service}</span>
          <span aria-hidden>/</span>
          <span className="t-mono">{finding.id}</span>
          <FindingTypeTag type={finding.finding_type} />
        </div>
        <h1 className="dd-title">{ui.title}</h1>
        <div className="dd-meta">
          <SeverityChip severity={ui.severity} />
          {ui.cwe && <span className="meta-fact">{ui.cwe}</span>}
          <span className="meta-fact">{ui.service}</span>
          <span className="meta-fact">{finding.verdict_query_version}</span>
          <ReachabilityBadge
            state={reachStateOf(ui.reachable, ui.reachability_label)}
            label={ui.reachability_label}
          />
        </div>
      </header>

      {/* ---------------------- above the Wall: narration ------------------ */}
      <NarratorBlock askHref={`/ask?finding=${finding.id}`}>
        {ui.narrator_summary}
      </NarratorBlock>

      {/* ------------------------------ THE WALL --------------------------- */}
      <WallSeam label="verdict crosses up once · immutable · nothing below is model-writable" />

      {/* ------------------- below the Wall: the machine's proof ----------- */}
      <VerdictCard finding={finding}>
        {ui.trace ? (
          <div className="verdict-section">
            <div className="verdict-section-title">
              Reachability trace{" "}
              <span className="sub">— entrypoint → sink · {display.kind}</span>
            </div>
            <ReachabilityTrace
              trace={ui.trace}
              weakestEdge={ui.weakest_edge}
              graphHref={`/graph/${finding.id}`}
            />
          </div>
        ) : (
          <div className="verdict-section">
            <div className="verdict-section-title">
              Reachability <span className="sub">— {display.kind}</span>
            </div>
            <p className="t-mono" style={{ color: "var(--text-lo)" }}>
              no path trace — this verdict is not path-based ·{" "}
              {ui.reachability_label}
            </p>
          </div>
        )}

        <div className="verdict-section">
          <div className="verdict-section-title">
            Provenance <span className="sub">— weakest-edge rule</span>
          </div>
          {ui.provenance_path ? (
            <>
              <ProvenanceRamp
                path={ui.provenance_path}
                weakest={ui.weakest_edge}
              />
              <p className="t-mono" style={{ color: "var(--text)" }}>
                weakest = {ui.weakest_edge} ⇒ finding provenance:{" "}
                {finding.provenance}
                <br />
                path crosses an {ui.weakest_edge} edge ⇒ confidence:{" "}
                {finding.confidence}
                {finding.confidence === "provisional" && " (not strict)"}
              </p>
            </>
          ) : finding.confidence === "indeterminate" ? (
            <p className="t-mono" style={{ color: "var(--text)" }}>
              provenance: {finding.provenance} · the deciding fact could not be
              resolved statically ⇒ the query fails closed: confidence:
              indeterminate — needs evidence, never silently &quot;safe&quot;
            </p>
          ) : (
            <p className="t-mono" style={{ color: "var(--text)" }}>
              provenance: {finding.provenance} · no inferred fact caps this
              verdict ⇒ confidence: {finding.confidence}
            </p>
          )}
        </div>

        <div className="verdict-section">
          <div className="verdict-section-title">
            Reference join{" "}
            <span className="sub">— snapshot {scan.snapshot_id} · pinned</span>
          </div>
          {ui.cwe ? (
            <p className="t-mono" style={{ color: "var(--text)" }}>
              —IS_INSTANCE_OF→ <span style={{ color: "var(--machine-text)" }}>{ui.cwe}</span>
              <br />
              <span style={{ color: "var(--text-lo)" }}>
                this finding class carries no CVE; SCA findings
                (reachable_vulnerable_dependency) show CVE / CVSS / EPSS / KEV /
                fixed-in here instead
              </span>
            </p>
          ) : (
            <p className="t-mono" style={{ color: "var(--text-lo)" }}>
              no reference entry joined for this verdict class — the decisive
              evidence is the {finding.reasons[0]}
            </p>
          )}
        </div>
      </VerdictCard>

      {/* ------------------------ the human's proposal --------------------- */}
      <DispositionBar current={ui.disposition} />
    </div>
  );
}
