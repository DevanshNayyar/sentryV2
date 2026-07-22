"""`sentry` CLI entry — the scan front door (control plane, Doc 23).

``sentry scan <target>`` runs the whole pipeline over a local repo path or a
``git-url@commit``: resolve identity → L0 inventory → L1 dispatch → drive the existing
collectors + correlate → read the verdict hub → print the Findings (Doc 23 NORTH STAR).
``--resolve-only`` stops after the deterministic identity resolve (the front-door
smoke check). It decides no verdict — the Wall (CLAUDE.md §0) is unchanged; every
Finding printed is a verdict module's own output crossing the Wall outward.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# The pipeline's bare imports (collectors' `framework`, verdict's `registry`, oracle) are on
# pytest.ini's `pythonpath` under test, but a plain process (this CLI) does not get that for
# free. Mirror the same path set service/scan_service.py and harness/verify_repo.py already
# carry, BEFORE importing driver. (Do NOT let an import-sorter hoist `from dispatch import driver`
# above this block — driver's bare `import framework` fails without it.)
_ROOT = Path(__file__).resolve().parents[1]
for _p in (_ROOT, _ROOT / "collectors", _ROOT / "oracle", _ROOT / "verdict"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from dispatch import driver  # noqa: E402  (import after the path bootstrap above)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sentry", description="Sentry v2 scan front door")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan a repo|git-url@commit and print Findings")
    scan.add_argument("target", help="a local repo path or git-url@commit")
    scan.add_argument("--workdir", default=os.getcwd(), help="working dir for clones")
    scan.add_argument("--resolve-only", action="store_true",
                      help="resolve the scan identity and stop (front-door smoke check)")
    args = parser.parse_args(argv)

    if args.command == "scan":
        if args.resolve_only:
            try:
                ctx = driver.resolve_target(args.target, workdir=args.workdir)
            except Exception as exc:  # fail closed: report, non-zero exit, no partial output
                print(f"sentry: cannot resolve target: {exc}", file=sys.stderr)
                return 2
            print(json.dumps({"scan_id": ctx.scan_id, "commit_sha": ctx.commit_sha, "root": ctx.root}))
            return 0
        try:
            result = driver.scan(args.target, workdir=args.workdir)
        except Exception as exc:  # fail closed: report, non-zero exit, no partial output
            print(f"sentry: scan failed: {exc}", file=sys.stderr)
            return 2
        print(json.dumps({
            "scan_id": result.scan_id, "commit_sha": result.commit_sha,
            "nodes": result.node_count, "edges": result.edge_count,
            "persisted": result.persisted,   # {"nodes","edges","database"} iff landed in sentry-system
            "canon_refreshed": result.canon_refreshed,  # {"osv_vulns",...} iff canon refreshed in sentry-reference
            "fabric_findings": result.fabric_findings,   # [{"cve_id",...}] fired by the composite flagship over sentry-fabric
            "findings": [{"finding_type": f.finding_type,
                          "verdict_query_version": f.verdict_query_version,
                          "confidence": f.confidence, "provenance": f.provenance,
                          "evidence": list(f.evidence)} for f in result.findings],
        }, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
