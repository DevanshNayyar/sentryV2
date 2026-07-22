"use client";

import { usePathname } from "next/navigation";
import { scan, shortScanId } from "@/lib/data";

function viewName(pathname: string): string {
  if (pathname === "/") return "Observatory";
  if (pathname.startsWith("/triage")) return "Triage";
  if (pathname.startsWith("/finding")) return "Finding";
  if (pathname.startsWith("/graph")) return "Reachability graph";
  if (pathname.startsWith("/ask")) return "Ask Sentry";
  if (pathname.startsWith("/scans")) return "Scans";
  if (pathname.startsWith("/system")) return "Design system";
  if (pathname.startsWith("/runtime")) return "Runtime (v3)";
  if (pathname.startsWith("/intrusion")) return "Intrusion (v4)";
  return "Sentry";
}

/**
 * Global scan identity + the permanent honesty badge (§5, §9.4):
 * `narrator_role · read-only` is pinned on every screen. This session
 * cannot write a verdict — the badge is part of the brand.
 */
export function ContextBar() {
  const pathname = usePathname();
  return (
    <header className="contextbar">
      <div className="contextbar-crumb">
        Sentry&thinsp;/&thinsp;<b>{viewName(pathname)}</b>
      </div>
      <div className="contextbar-meta">
        <span className="contextbar-fact" title={scan.scan_id}>
          scan <b>{shortScanId}</b>
        </span>
        <span className="contextbar-fact">
          snapshot <b>{scan.snapshot_id}</b>
        </span>
        <span className="readonly-badge">narrator_role · read-only</span>
      </div>
    </header>
  );
}
