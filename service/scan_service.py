"""The transport-agnostic scan core: ``materialize -> driver.scan -> serialize -> cleanup``.

This is the whole job of the service in one function, ``run_scan``. It is framework-agnostic
on purpose (Option B): the FastAPI layer, a future CLI, or a test all call the SAME core. It
stays outside the Wall — it forwards ``driver.scan``'s immutable ``ScanResult`` and authors no
field of a Finding.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path

from service.auth import Principal
from service.config import Settings
from service.materialize import clone_repo, extract_zip

# The pipeline's bare imports (collectors' `framework`, verdict's `registry`, oracle) are on
# pytest.ini's `pythonpath` under test, but a plain process (uvicorn) does not add them. Mirror
# that path set BEFORE importing driver, exactly as harness/verify_repo.py does for script runs.
_ROOT = Path(__file__).resolve().parents[1]
for _p in (_ROOT, _ROOT / "collectors", _ROOT / "oracle", _ROOT / "verdict"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from dispatch import driver  # noqa: E402  (import after the path bootstrap above)


class ScanTimeout(Exception):
    """The scan exceeded ``settings.scan_timeout_s``. Maps to a 504."""


_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def _safe_component(name: str) -> str:
    """A single, path-safe directory component. ``principal.id`` is trusted keystore data, but
    strip separators / leading dots defensively so no id can escape the per-user root."""
    cleaned = _SAFE.sub("_", name).lstrip(".")
    return cleaned or "user"


def _serialize(result, source: dict, owner: str | None) -> dict:
    """The outward-crossing JSON — the SAME shape ``dispatch/cli.py`` prints, plus a ``source``
    breadcrumb so a caller can tell a zip scan from a url scan, and the ``owner`` principal.
    Findings are copied field-for-field from the verdict hub's output; nothing is judged or
    recomputed here (the Wall, §0)."""
    return {
        "source": source,
        "owner": owner,
        "scan_id": result.scan_id,
        "commit_sha": result.commit_sha,
        "nodes": result.node_count,
        "edges": result.edge_count,
        "findings": [
            {
                "finding_type": f.finding_type,
                "verdict_query_version": f.verdict_query_version,
                "confidence": f.confidence,
                "provenance": f.provenance,
                "evidence": list(f.evidence),
            }
            for f in result.findings
        ],
    }


def _scan_with_timeout(root: str, workdir: str, timeout_s: int):
    """Run the blocking ``driver.scan`` under a wall-clock budget.

    The scan drives Joern as a subprocess; a Python thread cannot be force-killed, so on
    timeout we surface ``ScanTimeout`` and let the abandoned worker/subprocess wind down while
    the temp tree is cleaned up. Acceptable for the localhost/single-operator v1; the multi-user
    step replaces this with a killable subprocess worker.
    """
    # NOT a `with` block: the context manager's shutdown(wait=True) would block until the scan
    # finishes, defeating the timeout. Shut down non-blocking on timeout and let the abandoned
    # worker wind down on its own (documented v1 limitation).
    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(driver.scan, root, workdir=workdir)
    try:
        result = fut.result(timeout=timeout_s)
    except FutureTimeout as exc:
        pool.shutdown(wait=False, cancel_futures=True)
        raise ScanTimeout(f"scan exceeded {timeout_s}s") from exc
    pool.shutdown(wait=False)
    return result


def run_scan(
    *,
    zip_bytes: bytes | None = None,
    github_url: str | None = None,
    filename: str | None = None,
    settings: Settings | None = None,
    principal: Principal | None = None,
) -> dict:
    """Materialize exactly one source, scan it, and return the serialized findings.

    Exactly one of ``zip_bytes`` / ``github_url`` must be given (fail-closed otherwise). The
    scan runs in a private temp tree UNDER the caller's per-user workspace
    (``<workdir>/sentry-users/<principal>/…``) so one user's untrusted bytes never share a root
    with another's; the tree is ALWAYS removed, success or failure. The result is stamped with
    the ``owner`` principal (``None`` when called without one, e.g. the CLI).
    """
    settings = settings or Settings.from_env()
    if (zip_bytes is None) == (github_url is None):
        raise ValueError("provide exactly one of a zip upload or a github_url")

    owner_id = principal.id if principal else None
    base = settings.workdir or tempfile.gettempdir()
    user_base = os.path.join(base, "sentry-users", _safe_component(owner_id or "local"))
    os.makedirs(user_base, exist_ok=True)

    scratch = Path(tempfile.mkdtemp(prefix="sentry-svc-", dir=user_base))
    try:
        repo_dir = scratch / "src"
        if zip_bytes is not None:
            root = extract_zip(zip_bytes, repo_dir, settings)
            source = {"kind": "zip", "filename": filename}
        else:
            root = clone_repo(github_url, repo_dir, settings)
            source = {"kind": "github_url", "url": github_url}

        work = scratch / "work"
        work.mkdir(parents=True, exist_ok=True)
        result = _scan_with_timeout(str(root), str(work), settings.scan_timeout_s)
        return _serialize(result, source, owner_id)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
