"""
Doc 21 breadth_net — Opengrep/Semgrep SAST collector (net.opengrep-core unit).

Wraps Opengrep/Semgrep's JSON report and NORMALIZES each rule match into a canonical
Observation fact (Doc 1 L2, normalize-before-write). This is the *shallow-but-wide net*
(Doc 21 L3): a syntactic pattern engine flags call sites that LOOK dangerous (yaml.load,
eval, subprocess with shell=True, …) across many languages, cheaply, without a CPG. Such a
match is low-fidelity by construction — a pattern hit is not a proof of a reachable sink —
so it lands as an Observation, the typed escape-hatch node, NEVER a first-class proven fact.

THE WALL (CLAUDE.md §0): this collector records the FACT that rule R matched at file:line.
It does NOT decide the match is a real vulnerability — whether a SAST hit on a reachable,
exposed surface warrants a Finding is the verdict layer's job, COMPUTED across the Wall by
deterministic Cypher at verdict time. Recording the match is normalizing an upstream tool
fact (the same way osv_scan records advisories OSV matched and checkov_scan records checks
Checkov failed) — never a Sentry verdict. This collector never writes a Finding.

INV-OBS-NOPROVEN: every Observation is provenance='inferred'. A shallow pattern match can
never be 'proven' — and the schema enforces it too: Observation.provenance_allowed excludes
'proven', so framework.py would reject a proven Observation with SchemaConformanceError. The
guard here is belt-and-suspenders honesty, not the only line of defense.

Emitted system shape — matches schema.json Observation (Doc 21 L3):
  Observation {scan_id, commit_sha, uid, kind, provenance, subject_uid?, summary?, file_path?, line?}
    uid      : deterministic identity  synthesize_uid(scan_id,'Observation',file,line,col,check_id)
               — same match on a re-scan MERGEs, never duplicates; distinct rules at one
               location get distinct uids because check_id is folded into the hash.
    kind     : 'sast_match'  — the honest typed category for a syntactic SAST hit (distinct
               from the CPG-derived 'suspected_sink'); it says "a rule matched here", nothing
               deeper.
    summary  : "<check_id>: <message>" — carries the matched rule id verbatim (the fact that
               makes this Observation attributable to a specific rule) plus the rule's message.
    file_path/line : where the pattern matched (Semgrep 'path' + 'start.line').

Both polarities (§1.4) come from committed real captures under fixtures/semgrep_gold/:
  vuln.json  -> yaml.load() trips rule python-yaml-load: results=[{check_id:...python-yaml-load}]
                -> one Observation carrying that rule id.
  safe.json  -> yaml.safe_load() matches nothing: results=[] -> SILENT (no Observation).
The collector must NOT hardcode the rule id: it emits one Observation per result generically,
and the discriminating id lands only because Opengrep reported it only on the dangerous file.
Special-casing 'python-yaml-load', or synthesizing an Observation when results is empty, would
break the safe polarity.
"""
from __future__ import annotations

import json
from pathlib import Path

import framework
from framework import Collector


def _results(doc) -> list:
    """Opengrep/Semgrep JSON top-level 'results' is the list of rule matches. A non-dict
    document, or one without 'results', is treated as no matches (SILENT) — never an error
    the collector papers over with a synthesized finding."""
    if not isinstance(doc, dict):
        return []
    return [r for r in (doc.get("results") or []) if isinstance(r, dict)]


def _location(match: dict) -> tuple[str, int, int]:
    """The (file, line, column) a rule matched at, read deterministically from Semgrep's
    'path' + 'start' object. Missing pieces fall back to '' / 0 so the identity is always
    computable; the fields are read, never interpreted."""
    path = match.get("path") or ""
    start = match.get("start") or {}
    line = start.get("line") if isinstance(start, dict) else None
    col = start.get("col") if isinstance(start, dict) else None
    return path, (line if isinstance(line, int) else 0), (col if isinstance(col, int) else 0)


def _summary(check_id: str, match: dict) -> str:
    """A human summary that CARRIES the matched rule id (the attributing fact) followed by
    the rule's own message. The message is Semgrep's 'extra.message'; absent, the summary is
    just the rule id — so the required-carrying id is never lost."""
    extra = match.get("extra") or {}
    message = (extra.get("message") if isinstance(extra, dict) else "") or ""
    message = message.strip()
    return f"{check_id}: {message}" if message else check_id


class OpengrepCoreCollector(Collector):
    """System collector: reads an Opengrep/Semgrep JSON report, emits one Observation per
    rule match in results[]. Only actual matches are facts (an empty results list is the
    engine saying "nothing matched" — not a security-interest observation to record); this
    filters on the engine's own results list, it does not judge danger. Duplicate uids (the
    same rule at the same location reported twice) are de-duplicated so the batch is honest;
    the store would MERGE them on node_key anyway."""

    def __init__(self, scan_id: str = "opengrep-scan", commit_sha: str = "0" * 40):
        super().__init__(scan_id=scan_id, commit_sha=commit_sha, service_id=None)
        self._seen: set[str] = set()

    def collect(self, opengrep_json_path) -> dict:
        doc = json.loads(Path(opengrep_json_path).read_text())
        for match in _results(doc):
            self._ingest_match(match)
        return self.batch()

    def _ingest_match(self, match: dict) -> None:
        check_id = match.get("check_id")
        if not check_id:
            return  # a match with no rule id cannot be attributed — nothing honest to emit
        file_path, line, col = _location(match)
        uid = framework.synthesize_uid(self.scan_id, "Observation", file_path, line, col, check_id)
        if uid in self._seen:
            return
        self._seen.add(uid)
        self.emit_node("Observation", {
            "uid": uid,
            "kind": "sast_match",              # a syntactic rule match — not a CPG suspected_sink
            "summary": _summary(check_id, match),  # carries the matched rule id (attributing fact)
            "file_path": file_path or None,
            "line": line or None,
            "provenance": "inferred",          # a shallow pattern hit is never proof (INV-OBS-NOPROVEN)
        })


def collect(opengrep_json_path, *, scan_id: str = "opengrep-scan", commit_sha: str = "0" * 40) -> dict:
    """Parse an Opengrep/Semgrep JSON report at `opengrep_json_path` into a framework batch of
    Observation facts (one per rule match). scan_id/commit_sha default so the gate can call
    collect(path) with the capture alone; Observation is a system node partitioned on them."""
    return OpengrepCoreCollector(scan_id=scan_id, commit_sha=commit_sha).collect(opengrep_json_path)
