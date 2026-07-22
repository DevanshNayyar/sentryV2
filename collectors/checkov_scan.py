"""
Doc 21 deps_container_iac — Checkov IaC misconfiguration collector (dep.checkov unit).

Wraps Bridgecrew/Prisma Checkov's JSON report and NORMALIZES it to canonical ConfigItem
facts (Doc 1 L2, normalize-before-write). Checkov evaluates declared IaC manifests
(Terraform, CloudFormation, k8s, Dockerfile, …) against its built-in policy checks and
reports, per resource, which checks the declared configuration FAILED (`failed_checks`).
Each such failing check is a "configuration setting of security interest" — exactly what
the ConfigItem node records (schema.json: keyed by resource_path, carrying key + value).

THE WALL (CLAUDE.md §0): this collector records the FACT that Checkov's check C failed on
resource R with the offending declared value V. It does NOT decide that the resource is a
product-level risk — whether a failing IaC check on a reachable/exposed surface warrants a
Finding is the verdict layer's job (verdict/dangerous_config.decide, COMPUTED across the
Wall at verdict time). Recording Checkov's per-rule FAIL is normalizing an upstream tool
fact, the same way trivy_scan records the misconfigs Trivy failed and osv_scan records the
advisories OSV matched — never a Sentry verdict. This collector never writes a Finding.

Emitted system shape — matches schema.json ConfigItem (Doc 10):
  ConfigItem {scan_id, commit_sha, resource_path, key, value, provenance, file_path?}
    resource_path : deterministic identity  "<file>:<resource>#<check_id>"  (node_key)
    key           : the Checkov check id     (e.g. CKV_AWS_53)
    value         : the offending declared config line (the code_block line touching an
                    evaluated_key), falling back to the evaluated keys / check_name — the
                    literal setting of interest
provenance = 'declared': the value is read from a declared IaC manifest (Doc 2 §2.5), the
same manifest-analysis rule trivy_scan / secret_config.ConfigCollector use. ConfigItem lives
in the system graph, so it is partitioned on scan_id + commit_sha (framework stamps both).

Both polarities (§1.4) come from committed real Checkov captures under fixtures/checkov_gold/:
  vuln.json  -> a public-ACL S3 (block_public_acls = false): Checkov FAILS CKV_AWS_53 (+ others)
  safe.json  -> a locked-down S3: CKV_AWS_53 is NOT reported (absent) -> SILENT on that id
Both configs still trip some generic checks (CKV2_AWS_62/61, CKV_AWS_18/145/…), so the
collector must NOT hardcode CKV_AWS_53: it emits every FAILED check generically and the
discriminating id lands only because Checkov reported it only on the public bucket. A
collector that special-cased the id, or that emitted passed_checks, would break one polarity.
"""
from __future__ import annotations

import json
from pathlib import Path

from framework import Collector


def _reports(doc) -> list:
    """Checkov's JSON is a single report object when one framework ran, or a LIST of
    report objects when several did (terraform + dockerfile + …). Normalize to a list so
    the ingest loop is uniform. A non-dict/list is treated as no reports."""
    if isinstance(doc, list):
        return [r for r in doc if isinstance(r, dict)]
    if isinstance(doc, dict):
        return [doc]
    return []


def _offending_value(check: dict) -> str:
    """The offending declared configuration for a failed check, extracted deterministically
    (never interpreted): the code_block line whose content mentions one of the check's
    evaluated_keys (e.g. 'block_public_acls = false'). Falls back to the joined evaluated
    keys, then the check_name, then 'FAILED' — so the required `value` property is always a
    non-empty string. This is the literal setting value that tripped the check."""
    result = check.get("check_result") or {}
    evaluated = [k for k in (result.get("evaluated_keys") or []) if k]
    for entry in check.get("code_block") or []:
        # code_block entries are [line_no, content]
        content = (entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else "")
        stripped = (content or "").strip()
        if stripped and any(k in stripped for k in evaluated):
            return stripped
    if evaluated:
        return ", ".join(evaluated)
    name = (check.get("check_name") or "").strip()
    return name or (result.get("result") or "FAILED")


def _location(check: dict) -> str:
    """The manifest file the misconfiguration lives in: Checkov's repo-relative file_path
    (e.g. '/main.tf'), else repo_file_path, else 'iac'. Used for the resource_path identity
    and the optional file_path property."""
    return check.get("file_path") or check.get("repo_file_path") or "iac"


class CheckovScanCollector(Collector):
    """System collector: reads a Checkov JSON report, emits one ConfigItem per FAILED check.
    Only failed_checks are misconfiguration facts (a passed_check is Checkov confirming the
    setting is fine — not a security-interest configuration to record); this filters on
    Checkov's own results.failed_checks list, it does not judge danger. Duplicate
    resource_paths (the same check reported twice) are de-duplicated so the batch is honest
    about what was found — the store would MERGE them on node_key anyway."""

    def __init__(self, scan_id: str = "checkov-scan", commit_sha: str = "0" * 40):
        super().__init__(scan_id=scan_id, commit_sha=commit_sha, service_id=None)
        self._seen: set[str] = set()

    def collect(self, checkov_json_path) -> dict:
        doc = json.loads(Path(checkov_json_path).read_text())
        for report in _reports(doc):
            failed = ((report.get("results") or {}).get("failed_checks")) or []
            for check in failed:
                if isinstance(check, dict):
                    self._ingest_check(check)
        return self.batch()

    def _ingest_check(self, check: dict) -> None:
        check_id = check.get("check_id")
        if not check_id:
            return  # a check with no id cannot be keyed — nothing honest to emit
        resource = check.get("resource") or check.get("resource_address") or check_id
        file_path = _location(check)
        resource_path = f"{file_path}:{resource}#{check_id}"
        if resource_path in self._seen:
            return
        self._seen.add(resource_path)
        self.emit_node("ConfigItem", {
            "resource_path": resource_path,
            "key": check_id,                 # WHICH security check the declared config failed
            "value": _offending_value(check),  # the offending declared setting (Doc 2 §2.5: declared)
            "file_path": file_path,
            "provenance": "declared",        # read from a declared IaC manifest (Doc 2 §2.5)
        })


def collect(checkov_json_path, *, scan_id: str = "checkov-scan", commit_sha: str = "0" * 40) -> dict:
    """Parse a Checkov JSON report at `checkov_json_path` into a framework batch of ConfigItem
    facts (one per FAILED check). scan_id/commit_sha default so the gate can call collect(path)
    with the capture alone; ConfigItem is a system node partitioned on them."""
    return CheckovScanCollector(scan_id=scan_id, commit_sha=commit_sha).collect(checkov_json_path)
