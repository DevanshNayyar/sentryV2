"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useRouter } from "next/navigation";
import { findings, fmt, scan } from "@/lib/data";
import {
  DISPOSITION_LABEL,
  DISPOSITION_SUB,
  SEVERITY_LABEL,
  SEVERITY_WEIGHT,
} from "@/lib/findingDisplay";
import type { FindingType, FindingWithId, Severity } from "@/lib/types";
import { LaneLabel } from "@/components/ui/LaneLabel";
import {
  FindingTypeTag,
  ProvenanceChip,
  ReachabilityBadge,
  SeverityChip,
  reachStateOf,
} from "@/components/ui/chips";

type ReachFilter = "all" | "reachable" | "not-path";
type SortKey = "severity" | "confidence";

const CONF_WEIGHT = { indeterminate: 0, provisional: 1, strict: 2 } as const;

export function TriageTable() {
  const router = useRouter();
  const searchRef = useRef<HTMLInputElement>(null);
  const filterRef = useRef<HTMLButtonElement>(null);

  const [sev, setSev] = useState<Severity | "all">("all");
  const [reach, setReach] = useState<ReachFilter>("all");
  const [service, setService] = useState<string>("all");
  const [ftype, setFtype] = useState<FindingType | "all">("all");
  const [q, setQ] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("severity");
  const [sortAsc, setSortAsc] = useState(false); // false = most severe first
  const [cursor, setCursor] = useState(0);

  const sevCounts = useMemo(() => {
    const m = new Map<Severity, number>();
    for (const f of findings) {
      m.set(f._ui_display.severity, (m.get(f._ui_display.severity) ?? 0) + 1);
    }
    return m;
  }, []);

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const filtered = findings.filter((f) => {
      const ui = f._ui_display;
      if (sev !== "all" && ui.severity !== sev) return false;
      if (reach === "reachable" && ui.reachable !== true) return false;
      if (reach === "not-path" && ui.reachable === true) return false;
      if (service !== "all" && ui.service !== service) return false;
      if (ftype !== "all" && f.finding_type !== ftype) return false;
      if (needle) {
        const hay =
          `${ui.title} ${ui.service} ${f.finding_type} ${f.verdict_query_version}`.toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      return true;
    });
    const dir = sortAsc ? -1 : 1;
    return [...filtered].sort((a, b) => {
      const wa =
        sortKey === "severity"
          ? SEVERITY_WEIGHT[a._ui_display.severity]
          : CONF_WEIGHT[a.confidence];
      const wb =
        sortKey === "severity"
          ? SEVERITY_WEIGHT[b._ui_display.severity]
          : CONF_WEIGHT[b.confidence];
      return (wa - wb) * dir;
    });
  }, [sev, reach, service, ftype, q, sortKey, sortAsc]);

  // clamp at render time — the stored cursor may exceed a freshly-filtered list
  const cur = Math.min(cursor, Math.max(rows.length - 1, 0));

  const openRow = useCallback(
    (f: FindingWithId | undefined) => {
      if (f) router.push(`/finding/${f.id}`);
    },
    [router],
  );

  // Keyboard: j/k move · Enter open · / search · f filter (§7 S2)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      const typing =
        el.tagName === "INPUT" ||
        el.tagName === "TEXTAREA" ||
        el.tagName === "SELECT";
      if (typing) {
        if (e.key === "Escape") (el as HTMLInputElement).blur();
        return;
      }
      if (e.key === "j" || e.key === "ArrowDown") {
        e.preventDefault();
        setCursor(Math.min(cur + 1, rows.length - 1));
      } else if (e.key === "k" || e.key === "ArrowUp") {
        e.preventDefault();
        setCursor(Math.max(cur - 1, 0));
      } else if (e.key === "Enter") {
        openRow(rows[cur]);
      } else if (e.key === "/") {
        e.preventDefault();
        searchRef.current?.focus();
      } else if (e.key === "f") {
        e.preventDefault();
        filterRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rows, cur, openRow]);

  const services = useMemo(
    () => [...new Set(findings.map((f) => f._ui_display.service))],
    [],
  );
  const types = useMemo(
    () => [...new Set(findings.map((f) => f.finding_type))],
    [],
  );

  const reachableCritical = findings.filter(
    (f) =>
      f._ui_display.reachable === true &&
      f._ui_display.severity === "critical",
  ).length;
  const indeterminate = findings.filter(
    (f) => f.confidence === "indeterminate",
  ).length;

  const sortBtn = (key: SortKey, label: string) => (
    <button
      type="button"
      className="sortable"
      onClick={() => {
        if (sortKey === key) setSortAsc((a) => !a);
        else {
          setSortKey(key);
          setSortAsc(false);
        }
      }}
      aria-sort={
        sortKey === key ? (sortAsc ? "ascending" : "descending") : undefined
      }
    >
      {label} {sortKey === key ? (sortAsc ? "↑" : "↓") : ""}
    </button>
  );

  return (
    <div className="triage">
      <div className="triage-top">
        <h1 className="triage-title">Triage</h1>
        <span className="triage-counts">
          <b>{findings.length}</b> findings · <b>{reachableCritical}</b>{" "}
          reachable-critical · <b>{indeterminate}</b> indeterminate ·{" "}
          <b>{fmt(scan.funnel.no_finding)}</b> silent
        </span>
        <input
          ref={searchRef}
          className="triage-search"
          type="search"
          placeholder="Search title, service, finding_type…  ( / )"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search findings"
        />
      </div>

      <div className="triage-filters">
        <button
          ref={filterRef}
          type="button"
          className="filter-chip"
          aria-pressed={sev === "all"}
          onClick={() => setSev("all")}
        >
          All {findings.length}
        </button>
        {([...sevCounts.entries()] as [Severity, number][]).map(([s, n]) => (
          <button
            key={s}
            type="button"
            className="filter-chip"
            aria-pressed={sev === s}
            onClick={() => setSev(sev === s ? "all" : s)}
          >
            {SEVERITY_LABEL[s]} {n}
          </button>
        ))}
        <span className="filter-sep" aria-hidden>
          |
        </span>
        <select
          value={reach}
          onChange={(e) => setReach(e.target.value as ReachFilter)}
          aria-label="Filter by reachability"
        >
          <option value="all">reachable · all</option>
          <option value="reachable">reachable only</option>
          <option value="not-path">n/a or unresolved</option>
        </select>
        <select
          value={service}
          onChange={(e) => setService(e.target.value)}
          aria-label="Filter by service"
        >
          <option value="all">service · all</option>
          {services.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select
          value={ftype}
          onChange={(e) => setFtype(e.target.value as FindingType | "all")}
          aria-label="Filter by finding type"
        >
          <option value="all">finding_type · all</option>
          {types.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <span className="filter-hint">
          <kbd>j</kbd>/<kbd>k</kbd> move · <kbd>/</kbd> search · <kbd>f</kbd>{" "}
          filter · <kbd>↵</kbd> open
        </span>
      </div>

      <div className="ttable" role="grid" aria-label="Findings">
        {/* Wall column groups */}
        <div className="ttable-groups" role="row">
          <div className="ghead-machine">
            <LaneLabel lane="machine" sub="verdict_role">
              Machine-decided
            </LaneLabel>
          </div>
          <div className="ghead-narrated">
            <LaneLabel lane="narrated">Narrated</LaneLabel>
          </div>
          <div className="ghead-human">
            <LaneLabel lane="human">Human</LaneLabel>
          </div>
        </div>

        <div className="ttable-cols" role="row">
          <div>{sortBtn("severity", "sev")}</div>
          <div>finding / target</div>
          <div>reach</div>
          <div>{sortBtn("confidence", "conf")}</div>
          <div>prov</div>
          <div className="cell-narrated" style={{ display: "block" }}>
            narrator summary
          </div>
          <div className="cell-human" style={{ display: "block" }}>
            dispo
          </div>
        </div>

        {rows.length === 0 ? (
          <div className="triage-empty">
            <b>No findings match these filters.</b>
            <br />
            Clear the filters to see all {findings.length} — the engine&apos;s
            verdicts don&apos;t change with the view.
          </div>
        ) : (
          rows.map((f, i) => {
            const ui = f._ui_display;
            return (
              <button
                type="button"
                key={f.id}
                className="trow"
                data-selected={i === cur}
                onClick={() => openRow(f)}
                onFocus={() => setCursor(i)}
                role="row"
              >
                <div className="cell-sev">
                  <SeverityChip severity={ui.severity} />
                </div>
                <div className="cell-finding">
                  <span className="f-title">{ui.title}</span>
                  <span className="f-sub">
                    <FindingTypeTag type={f.finding_type} />
                    <span className="f-service">{ui.service}</span>
                  </span>
                </div>
                <div className="trow-machine-chips">
                  <div className="cell-reach">
                    <ReachabilityBadge
                      state={reachStateOf(ui.reachable, ui.reachability_label)}
                      label={
                        ui.reachable === true ? "reach" : ui.reachability_label.split(" ")[0]
                      }
                    />
                  </div>
                  <div className="cell-conf">
                    {/* S2 spec: CONF is a mono chip in the table; the full meter lives in the deep-dive */}
                    <span className="conf-label" data-conf={f.confidence}>
                      {f.confidence === "indeterminate" ? "indet" : f.confidence}
                    </span>
                  </div>
                  <div className="cell-prov">
                    <ProvenanceChip provenance={f.provenance} />
                  </div>
                </div>
                <div className="cell-narrated">{ui.narrator_summary}</div>
                <div className="cell-human">
                  <span className="h-state">
                    {DISPOSITION_LABEL[ui.disposition]}
                  </span>
                  <span className="h-sub">{DISPOSITION_SUB[ui.disposition]}</span>
                </div>
              </button>
            );
          })
        )}

        {/* SILENT / SUPPRESSED — the value prop, quiet but present (§7 S2) */}
        <div className="silent-head t-label">
          Silent / suppressed — no Finding written
        </div>
        <div className="silent-row">
          <span className="s-mark" aria-hidden>
            ○
          </span>
          <span className="s-pkg">{scan.suppressed_example.package}</span>
          <span className="s-query">
            {scan.suppressed_example.query} · {scan.suppressed_example.service}
          </span>
          <span className="s-reason">{scan.suppressed_example.reason}</span>
        </div>
        <div className="silent-foot">
          1 example of {fmt(scan.funnel.no_finding)} silent candidates — the
          query stayed silent; nothing exists to edit or triage
        </div>
      </div>
    </div>
  );
}
