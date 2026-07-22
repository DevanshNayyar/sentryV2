import type { LucideIcon } from "lucide-react";
import { fmt, scan } from "@/lib/data";

/**
 * The v3 / v4 reserved surfaces (§12): visible, disabled, honest.
 * Dormant means "the seat exists" — never fake-live data.
 */
export function DormantPlane({
  icon: Icon,
  title,
  version,
  description,
  seams,
}: {
  icon: LucideIcon;
  title: string;
  version: string;
  description: string;
  seams: readonly string[];
}) {
  const t = scan.telemetry_v3_dormant;
  return (
    <div
      style={{
        maxWidth: 720,
        margin: "0 auto",
        padding: "var(--s-7) var(--s-5)",
        display: "flex",
        flexDirection: "column",
        gap: "var(--s-4)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "var(--s-3)" }}>
        <Icon size={22} strokeWidth={1.5} aria-hidden style={{ color: "var(--text-lo)" }} />
        <h1
          style={{
            color: "var(--text-hi)",
            fontSize: "1.5rem",
            fontWeight: 600,
            letterSpacing: "-0.01em",
          }}
        >
          {title}
        </h1>
        <span className="chip" style={{ color: "var(--text-lo)" }}>
          {version} · soon
        </span>
      </div>

      <p style={{ color: "var(--text)", maxWidth: "58ch" }}>{description}</p>

      <div
        className="card"
        style={{ padding: "var(--s-4)", display: "flex", flexDirection: "column", gap: "var(--s-2)" }}
      >
        <span className="t-label" style={{ color: "var(--text-lo)" }}>
          Reserved seams — already in the graph
        </span>
        {seams.map((s) => (
          <span key={s} className="t-mono" style={{ color: "var(--text)" }}>
            · {s}
          </span>
        ))}
      </div>

      <div
        style={{
          border: "1px dashed var(--line-strong)",
          borderRadius: "var(--radius-card)",
          padding: "var(--s-3) var(--s-4)",
          display: "flex",
          gap: "var(--s-4)",
          flexWrap: "wrap",
          opacity: 0.8,
        }}
      >
        <span className="t-mono" style={{ color: "var(--text-lo)" }}>
          events ingested (24h) — {t.events_ingested_24h ?? "—"}
        </span>
        <span className="t-mono" style={{ color: "var(--text-lo)" }}>
          facts written (24h) — {t.facts_written_24h ?? "—"}
        </span>
        <span className="t-mono" style={{ color: "var(--text-lo)" }}>
          verdict queries {fmt(t.verdict_queries)} · collection errors{" "}
          {t.collection_errors}
        </span>
      </div>

      <p className="t-mono" style={{ color: "var(--text-lo)", fontSize: "0.75rem" }}>
        no runtime data is faked here — this plane lights up when {version}
        {" "}ships
      </p>
    </div>
  );
}
