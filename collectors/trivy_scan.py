"""
Doc 21 deps_container_iac — Trivy IaC misconfiguration collector (dep.trivy unit).

Wraps Aqua Trivy's JSON misconfiguration report and NORMALIZES it to canonical
ConfigItem facts (Doc 1 L2, normalize-before-write). Trivy evaluates declared IaC
manifests (Terraform, CloudFormation, k8s, …) against its built-in policy checks and
reports, per resource, which checks the declared configuration FAILED. Each such failing
check is a "configuration setting of security interest" — exactly what the ConfigItem
node records (schema.json: keyed by resource_path, carrying key + value).

THE WALL (CLAUDE.md §0): this collector records the FACT that Trivy's check C failed on
resource R with the offending declared value V. It does NOT decide that the resource is a
product-level risk — whether a failing IaC check on a reachable/exposed surface warrants a
Finding is the verdict layer's job (verdict/dangerous_config.decide, COMPUTED across the
Wall at verdict time). Recording Trivy's per-rule FAIL is normalizing an upstream tool
fact, the same way osv_scan records the advisories OSV matched and syft_sbom records the
purls Syft found — never a Sentry verdict. This collector never writes a Finding.

Emitted system shape — matches schema.json ConfigItem (Doc 10):
  ConfigItem {scan_id, commit_sha, resource_path, key, value, provenance, file_path?}
    resource_path : deterministic identity  "<file>:<resource>#<check_id>"  (node_key)
    key           : the Trivy check id       (e.g. AWS-0086)
    value         : the offending declared config line (CauseMetadata cause line),
                    falling back to Trivy's Message — the literal setting of interest
provenance = 'declared': the value is read from a declared IaC manifest (Doc 2 §2.5), the
same manifest-analysis rule secret_config.ConfigCollector uses. ConfigItem lives in the
system graph, so it is partitioned on scan_id + commit_sha (framework stamps both).

Both polarities (§1.4) come from committed real Trivy captures under fixtures/trivy_gold/:
  vuln.json  -> a public-ACL S3 (block_public_acls = false): Trivy FAILS AWS-0086 (+ others)
  safe.json  -> a locked-down S3: AWS-0086 is NOT reported (absent) -> SILENT on that id
Both configs still trip some generic checks (AWS-0089/0090/0132), so the collector must
NOT hardcode AWS-0086: it emits every FAIL generically and the discriminating id lands only
because Trivy reported it only on the public bucket. A collector that special-cased the id,
or that emitted PASS/non-failing checks, would break one polarity.
"""
from __future__ import annotations

import json
from pathlib import Path

from framework import Collector


def _cause_value(misconf: dict) -> str:
    """The offending declared configuration for a Trivy misconfiguration, extracted
    deterministically (never interpreted): the Code line CauseMetadata marks IsCause, else
    Trivy's human Message. This is the literal setting value of security interest that
    tripped the check (e.g. 'block_public_acls = false'), recorded as the ConfigItem value.
    Falls back to 'FAIL' so the required `value` property is always a non-empty string."""
    cause_meta = misconf.get("CauseMetadata") or {}
    lines = (cause_meta.get("Code") or {}).get("Lines") or []
    for line in lines:
        if line.get("IsCause"):
            content = (line.get("Content") or "").strip()
            if content:
                return content
    message = (misconf.get("Message") or "").strip()
    return message or (misconf.get("Status") or "FAIL")


def _location(misconf: dict, result: dict) -> str:
    """The manifest file the misconfiguration lives in: the first Occurrence's Filename,
    else the Result target. Used for the resource_path identity and the optional file_path."""
    cause_meta = misconf.get("CauseMetadata") or {}
    occurrences = cause_meta.get("Occurrences") or []
    if occurrences and occurrences[0].get("Filename"):
        return occurrences[0]["Filename"]
    return result.get("Target") or "iac"


class TrivyScanCollector(Collector):
    """System collector: reads a Trivy misconfig JSON report, emits one ConfigItem per
    FAILED check. Only FAIL statuses are misconfiguration facts (a PASS is Trivy confirming
    the setting is fine — not a security-interest configuration to record); this filters on
    Trivy's own status, it does not judge danger. Duplicate resource_paths (the same check
    reported under multiple targets) are de-duplicated so the batch is honest about what was
    found — the store would MERGE them on node_key anyway."""

    def __init__(self, scan_id: str = "trivy-scan", commit_sha: str = "0" * 40):
        super().__init__(scan_id=scan_id, commit_sha=commit_sha, service_id=None)
        self._seen: set[str] = set()

    def collect(self, trivy_json_path) -> dict:
        report = json.loads(Path(trivy_json_path).read_text())
        for result in report.get("Results", []):
            for misconf in result.get("Misconfigurations", []):
                self._ingest_misconf(misconf, result)
        return self.batch()

    def _ingest_misconf(self, misconf: dict, result: dict) -> None:
        if misconf.get("Status") != "FAIL":
            return  # only Trivy-failed checks are misconfiguration facts (record, don't judge)
        check_id = misconf.get("ID")
        if not check_id:
            return  # a check with no id cannot be keyed — nothing honest to emit
        cause_meta = misconf.get("CauseMetadata") or {}
        resource = cause_meta.get("Resource") or check_id
        file_path = _location(misconf, result)
        resource_path = f"{file_path}:{resource}#{check_id}"
        if resource_path in self._seen:
            return
        self._seen.add(resource_path)
        self.emit_node("ConfigItem", {
            "resource_path": resource_path,
            "key": check_id,               # WHICH security check the declared config failed
            "value": _cause_value(misconf),  # the offending declared setting (Doc 2 §2.5: declared)
            "file_path": file_path,
            "provenance": "declared",      # read from a declared IaC manifest (Doc 2 §2.5)
        })


def collect(trivy_json_path, *, scan_id: str = "trivy-scan", commit_sha: str = "0" * 40) -> dict:
    """Parse a Trivy misconfig JSON report at `trivy_json_path` into a framework batch of
    ConfigItem facts (one per FAILED check). scan_id/commit_sha default so the gate can call
    collect(path) with the capture alone; ConfigItem is a system node partitioned on them."""
    return TrivyScanCollector(scan_id=scan_id, commit_sha=commit_sha).collect(trivy_json_path)
