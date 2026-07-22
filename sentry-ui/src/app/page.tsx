import { Activity, Radar } from "lucide-react";
import { fmt, scan } from "@/lib/data";
import { WallSeam } from "@/components/ui/WallSeam";
import { LaneLabel } from "@/components/ui/LaneLabel";
import { ConvergenceHero } from "@/components/observatory/ConvergenceHero";
import { Funnel } from "@/components/observatory/Funnel";

function scanDuration(): string {
  const ms =
    new Date(scan.finished_at).getTime() - new Date(scan.started_at).getTime();
  const s = Math.round(ms / 1000);
  return `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}

export default function Observatory() {
  const t = scan.telemetry_v3_dormant;
  return (
    <div className="obs">
      <div className="obs-top">
        <h1 className="obs-title">Observatory</h1>
        <span className="obs-scanline">
          target <b>{scan.target}</b> · commit <b>{scan.commit_sha}</b> ·{" "}
          {scan.inventory.services.length} services ·{" "}
          {scan.inventory.languages.length} languages · {scanDuration()}
        </span>
      </div>

      {/* Below the Wall: the machine's pipeline, mono/teal */}
      <ConvergenceHero />

      <WallSeam label="collectors write facts → Cypher decides → the model only narrates" />

      {/* Above the Wall: the story — funnel hero + the one narrated line */}
      <div className="obs-lower">
        <Funnel />
        <aside className="narrated-strip" aria-label="Narrated summary">
          <LaneLabel lane="narrated" sub="the query decided; the model narrates">
            Narrated
          </LaneLabel>
          <p className="quote">
            &ldquo;This scan removed {scan.funnel.noise_removed_pct}% of the
            SCA noise by reachability.&rdquo;
          </p>
        </aside>
      </div>

      {/* v3/v4 dormant dock — visible, disabled, honest. Never fake-live. */}
      <footer className="dock" aria-label="Runtime dock — dormant until v3/v4">
        <span className="dock-soon">
          <Activity size={14} strokeWidth={1.5} aria-hidden />
          Runtime (v3) · soon
        </span>
        <span className="dock-sep" aria-hidden>
          ·
        </span>
        <span className="dock-soon">
          <Radar size={14} strokeWidth={1.5} aria-hidden />
          Intrusion (v4) · soon
        </span>
        <span className="dock-sep" aria-hidden>
          ·
        </span>
        <span className="dock-fact">
          verdict queries <b>{fmt(t.verdict_queries)}</b>
        </span>
        <span className="dock-fact">
          collection errors <b>{t.collection_errors}</b>
        </span>
        <span className="dock-fact">
          events ingested (24h) <b>{t.events_ingested_24h ?? "—"}</b>
        </span>
        <span className="dock-fact">
          facts written (24h) <b>{t.facts_written_24h ?? "—"}</b>
        </span>
      </footer>
    </div>
  );
}
