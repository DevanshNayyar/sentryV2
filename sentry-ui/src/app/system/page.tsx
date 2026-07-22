import type { Metadata } from "next";
import { fmt, heroFinding, scan } from "@/lib/data";
import type { Provenance, Severity } from "@/lib/types";
import { LaneLabel } from "@/components/ui/LaneLabel";
import { WallSeam } from "@/components/ui/WallSeam";
import {
  CitationChip,
  FindingTypeTag,
  ProvenanceChip,
  ReachabilityBadge,
  SeverityChip,
} from "@/components/ui/chips";
import { ProvenanceRamp } from "@/components/ui/ProvenanceRamp";
import { ConfidenceMeter } from "@/components/ui/ConfidenceMeter";
import { NarratorBlock } from "@/components/finding/NarratorBlock";
import { DispositionBar } from "@/components/finding/DispositionBar";
import { ReachabilityTrace } from "@/components/finding/ReachabilityTrace";

export const metadata: Metadata = { title: "Design system — Sentry" };

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "indeterminate"];
const PROVENANCES: Provenance[] = ["proven", "declared", "inferred", "human"];
const FINDING_TYPES = [
  "reachable_tainted_sink",
  "reachable_dangerous_sink",
  "secret_reachable",
  "dangerous_config",
  "reachable_vulnerable_dependency",
] as const;

export default function SystemPage() {
  return (
    <div className="sys">
      <header>
        <h1 className="sys-title">Design system</h1>
        <p className="sys-sub">
          The §8 component inventory with every state — including the
          unglamorous ones. Each component is keyed to a Wall lane; the voice
          (mono / serif / grotesque) is metadata, not styling.
        </p>
      </header>

      <section className="sys-section">
        <h2>Tri-voice type</h2>
        <div className="sys-specimen">
          <span className="sp-label">machine · mono</span>
          <span className="t-mono" style={{ color: "var(--machine-text)" }}>
            reachable_tainted_sink/v1 · confidence: provisional · flows=2
          </span>
        </div>
        <div className="sys-specimen">
          <span className="sp-label">narrated · serif</span>
          <span className="t-serif" style={{ color: "var(--text-hi)" }}>
            Because a static taint path exists, the injection is actually
            reachable — not merely present.
          </span>
        </div>
        <div className="sys-specimen">
          <span className="sp-label">human · grotesque</span>
          <span style={{ color: "var(--human-text)", fontWeight: 500 }}>
            Confirm &amp; assign — a proposal, inert until a gate accepts
          </span>
        </div>
      </section>

      <section className="sys-section">
        <h2>LaneLabel</h2>
        <div className="sys-row">
          <LaneLabel lane="machine" sub="verdict_role">Machine-decided</LaneLabel>
          <LaneLabel lane="narrated" sub="LLM narration">Narrated</LaneLabel>
          <LaneLabel lane="human" sub="proposal only">Human</LaneLabel>
        </div>
      </section>

      <section className="sys-section">
        <h2>FindingTypeTag — the 5 real verdicts</h2>
        <div className="sys-row">
          {FINDING_TYPES.map((t) => (
            <FindingTypeTag key={t} type={t} />
          ))}
        </div>
        <span className="sys-note">
          the raw finding_type is always visible in mono on every row/card
        </span>
      </section>

      <section className="sys-section">
        <h2>SeverityChip</h2>
        <div className="sys-row">
          {SEVERITIES.map((s) => (
            <SeverityChip key={s} severity={s} />
          ))}
        </div>
        <span className="sys-note">
          INDET is magenta — an epistemic state (fail-closed), never gray
        </span>
      </section>

      <section className="sys-section">
        <h2>ProvenanceChip &amp; ProvenanceRamp</h2>
        <div className="sys-row">
          {PROVENANCES.map((p) => (
            <ProvenanceChip key={p} provenance={p} />
          ))}
        </div>
        <div className="sys-row">
          <ProvenanceRamp
            path={["declared", "inferred", "inferred", "inferred"]}
            weakest="inferred"
          />
        </div>
        <span className="sys-note">
          the ramp cools → warms as trust weakens; the weakest stop caps the
          finding
        </span>
      </section>

      <section className="sys-section">
        <h2>ConfidenceMeter</h2>
        <div className="sys-row" style={{ gap: "var(--s-5)" }}>
          <ConfidenceMeter confidence="strict" />
          <ConfidenceMeter confidence="provisional" />
          <ConfidenceMeter confidence="indeterminate" />
        </div>
      </section>

      <section className="sys-section">
        <h2>ReachabilityBadge</h2>
        <div className="sys-row" style={{ gap: "var(--s-5)" }}>
          <ReachabilityBadge state="reachable" label="reachable · cross-method" />
          <ReachabilityBadge state="na" label="n/a · secret class" />
          <ReachabilityBadge state="unresolved" label="unresolved · dynamic dispatch" />
          <ReachabilityBadge state="silent" label="no path — silent" />
        </div>
      </section>

      <section className="sys-section">
        <h2>WallSeam</h2>
        <WallSeam label="verdict crosses up once · immutable" />
        <WallSeam label="collectors write facts → Cypher decides → the model only narrates" />
      </section>

      <section className="sys-section">
        <h2>CitationChip — the Wall through a sentence</h2>
        <div className="sys-row">
          <CitationChip href={`/finding/${heroFinding.id}`}>
            🔗 {heroFinding.id} · {heroFinding.verdict_query_version}
          </CitationChip>
          <CitationChip>{heroFinding.finding_type}</CitationChip>
        </div>
      </section>

      <section className="sys-section">
        <h2>NarratorBlock &amp; DispositionBar</h2>
        <NarratorBlock askHref="/ask">
          {heroFinding._ui_display.narrator_summary}
        </NarratorBlock>
        <DispositionBar current="open" />
      </section>

      <section className="sys-section">
        <h2>ReachabilityTrace</h2>
        {heroFinding._ui_display.trace && (
          <ReachabilityTrace
            trace={heroFinding._ui_display.trace}
            weakestEdge={heroFinding._ui_display.weakest_edge}
          />
        )}
      </section>

      {/* ---------------- required states (§8) ---------------- */}

      <section className="sys-section">
        <h2>State — loading</h2>
        <div className="sys-skeleton-card" aria-label="Loading a finding">
          <span className="skeleton" style={{ width: "38%" }} />
          <span className="skeleton" style={{ width: "82%", height: "1.2em" }} />
          <span className="skeleton" style={{ width: "64%" }} />
          <span className="skeleton" style={{ width: "71%" }} />
        </div>
        <span className="sys-note">
          skeleton rows/cards; the Observatory shows the pipeline in progress
          per phase (see Scans → Run scan)
        </span>
      </section>

      <section className="sys-section">
        <h2>State — empty (clean repo)</h2>
        <div className="state-card">
          <LaneLabel lane="machine" sub="verdict_role">Machine-decided</LaneLabel>
          <h3>No findings — and that&apos;s a result.</h3>
          <p>
            The graph is still a real, labeled artifact: {fmt(scan.node_count)}{" "}
            nodes and {fmt(scan.edge_count)} edges, every candidate checked,
            everything suppressed by reachability. Run the next scan whenever
            the code changes.
          </p>
          <span className="state-meta">
            0 findings written · {fmt(scan.funnel.candidate_sinks)} candidates
            examined · pinned {scan.snapshot_id}
          </span>
        </div>
      </section>

      <section className="sys-section">
        <h2>State — no-finding / suppressed</h2>
        <div className="state-card">
          <span className="t-mono" style={{ color: "var(--sev-suppressed)" }}>
            ○ {scan.suppressed_example.package} · {scan.suppressed_example.service}
          </span>
          <p>{scan.suppressed_example.reason}.</p>
          <span className="state-meta">{scan.suppressed_example.query} · silent — no Finding written</span>
        </div>
      </section>

      <section className="sys-section">
        <h2>State — indeterminate (fail-closed)</h2>
        <div className="state-card" data-kind="indeterminate">
          <SeverityChip severity="indeterminate" />
          <h3>Needs evidence — explicitly not &ldquo;safe&rdquo;.</h3>
          <p>
            The sibling setFeature call that would disable external entities
            could not be resolved statically (dynamic dispatch). The query
            fails closed. A collector that resolves the guard turns this into
            a real verdict — a human opinion does not.
          </p>
          <span className="state-meta">
            xxe_guard=unresolved · dynamic_dispatch=1 · confidence: indeterminate
          </span>
        </div>
      </section>

      <section className="sys-section">
        <h2>State — error</h2>
        <div className="state-card" data-kind="error">
          <h3>Couldn&apos;t reach the scan service.</h3>
          <p>
            The verdicts already written are unaffected. Check that the
            service is running, then retry.
          </p>
          <span className="state-meta">GET /scan → connection refused</span>
        </div>
        <div className="state-card" data-kind="error">
          <h3>Joern wasn&apos;t found.</h3>
          <p>
            Set <span className="t-mono">JOERN_HOME</span> and re-run — the
            static collectors need it to build the CPG.
          </p>
          <span className="state-meta">dispatch · resolve phase · exit 127</span>
        </div>
      </section>
    </div>
  );
}
