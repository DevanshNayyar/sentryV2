"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  History,
  ListTree,
  Radar,
  Rows3,
  Sparkles,
  SwatchBook,
  Telescope,
} from "lucide-react";
import { heroFinding } from "@/lib/data";
import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { href: "/", label: "Observatory", icon: Telescope },
  { href: "/triage", label: "Triage", icon: Rows3 },
  {
    href: `/graph/${heroFinding.id}`,
    match: "/graph",
    label: "Reachability graph",
    icon: ListTree,
  },
  { href: "/ask", label: "Ask Sentry", icon: Sparkles },
  { href: "/scans", label: "Scans", icon: History, tag: "dormant" },
] as const;

export function Sidebar() {
  const pathname = usePathname();
  const isActive = (item: (typeof NAV)[number]) => {
    const base = "match" in item ? item.match : item.href;
    return base === "/" ? pathname === "/" : pathname.startsWith(base);
  };

  return (
    <nav className="sidebar" aria-label="Primary">
      <div className="sidebar-brand">
        <Link href="/" className="sidebar-brand-name">
          <span className="sidebar-brand-mark" aria-hidden>
            ◈
          </span>
          Sentry
        </Link>
        <ThemeToggle />
      </div>

      {NAV.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          className="nav-item"
          data-active={isActive(item)}
          aria-current={isActive(item) ? "page" : undefined}
        >
          <span className="nav-icon">
            <item.icon size={17} strokeWidth={1.5} aria-hidden />
          </span>
          {item.label}
          {"tag" in item && item.tag ? (
            <span className="nav-tag">{item.tag}</span>
          ) : null}
        </Link>
      ))}

      <div className="sidebar-divider" role="separator" />
      <div className="nav-section t-label">Roadmap</div>

      {/* v3 / v4 — reserved seats: visible, disabled, honest (§12). */}
      <span
        className="nav-item-disabled"
        aria-disabled="true"
        title="Runtime (v3) — live events on the same graph. Not in v1; never faked."
      >
        <span className="nav-icon">
          <Activity size={17} strokeWidth={1.5} aria-hidden />
        </span>
        Runtime (v3)
        <span className="nav-tag">soon</span>
      </span>
      <span
        className="nav-item-disabled"
        aria-disabled="true"
        title="Intrusion (v4) — active tracing over the same edges. Not in v1; never faked."
      >
        <span className="nav-icon">
          <Radar size={17} strokeWidth={1.5} aria-hidden />
        </span>
        Intrusion (v4)
        <span className="nav-tag">soon</span>
      </span>

      <div className="sidebar-foot">
        <Link href="/system">
          <SwatchBook
            size={13}
            strokeWidth={1.5}
            aria-hidden
            style={{ verticalAlign: "-2px", marginRight: 6 }}
          />
          Design system
        </Link>
      </div>
    </nav>
  );
}
