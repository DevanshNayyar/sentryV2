"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Play } from "lucide-react";

const PHASES = [
  { name: "resolve", desc: "resolve the target — a public git URL, pinned or HEAD" },
  { name: "inventory", desc: "languages, services, manifests" },
  { name: "dispatch", desc: "pick collectors for what was found" },
  { name: "collect · correlate", desc: "drive Joern & friends, normalize to the canonical schema" },
  { name: "verdicts", desc: "deterministic queries decide; findings written & pinned" },
] as const;

type RunState =
  | { kind: "idle" }
  | { kind: "running" }
  | { kind: "error"; message: string };

/**
 * Runs a REAL scan (plan #5, step 3): POST the target to `/api/scan`, which proxies the
 * FastAPI service, then route to the live result view. A live run is one long opaque call
 * — the service does not stream per-phase progress — so we show an honest indeterminate
 * state and list the lifecycle without faking completion of any step.
 */
export function ScanRunner() {
  const [target, setTarget] = useState("");
  const [state, setState] = useState<RunState>({ kind: "idle" });
  const router = useRouter();

  const start = async () => {
    const t = target.trim();
    if (!t || state.kind === "running") return;
    setState({ kind: "running" });
    try {
      const res = await fetch("/api/scan", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ github_url: t }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setState({
          kind: "error",
          message: (data && data.detail) || `scan failed (HTTP ${res.status})`,
        });
        return;
      }
      if (!data || typeof data.scan_id !== "string") {
        setState({ kind: "error", message: "scan service returned no scan_id" });
        return;
      }
      // Hand off to the live result view; it reads the stored ScanResult server-side.
      router.push(`/scans/${data.scan_id}`);
    } catch (err) {
      setState({
        kind: "error",
        message: `could not reach the scan API: ${String(err)}`,
      });
    }
  };

  const running = state.kind === "running";

  return (
    <section className="runner" aria-label="Run a scan">
      <div className="runner-row">
        <input
          type="text"
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") start();
          }}
          placeholder="https://github.com/owner/repo   ·  or  git-url@commit"
          aria-label="Scan target"
          disabled={running}
        />
        <button
          type="button"
          className="btn btn-primary"
          onClick={start}
          disabled={running || target.trim() === ""}
        >
          <Play size={14} strokeWidth={1.5} aria-hidden />
          {running ? "Scanning…" : "Run scan"}
        </button>
      </div>

      {state.kind === "idle" && (
        <p className="runner-note">
          Give a public GitHub URL. A run drives Joern over the whole target — a
          real scan takes minutes. This posts to the scan service and, when the
          verdicts are in, opens the live result.
        </p>
      )}

      {state.kind === "error" && (
        <p className="runner-error" role="alert" data-testid="runner-error">
          {state.message}
        </p>
      )}

      {running && (
        <div className="runner-running">
          <p className="runner-toast" role="status">
            Scanning · {target} — driving Joern; a real run can take minutes.
          </p>
          <div className="runner-indeterminate" aria-hidden>
            <span className="runner-indeterminate-fill" />
          </div>
          <div className="phases phases-info" aria-hidden>
            {PHASES.map((p) => (
              <div key={p.name} className="phase" data-state="pending">
                <span className="phase-mark">·</span>
                <span className="phase-name">{p.name}</span>
                <span className="phase-desc">{p.desc}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
