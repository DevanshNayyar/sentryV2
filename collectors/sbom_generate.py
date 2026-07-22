"""Generate a CycloneDX SBOM for a repo via syft, so the dependency_collector AND osv-scanner
share ONE dependency source of truth. Wraps syft as a LIVE tool (like drive_joern): fail-silent,
bounded timeout, idempotent. Writes <root>/sbom.json (CycloneDX); returns the path or None.

Folds in the documented-but-unwired "raw tool run (syft on ctx.root)" step (dispatch/driver
_resolve_sbom): without it, most real repos (which ship lockfiles, not CycloneDX SBOMs) yield no
:Dependency facts and nothing for osv-scanner to scan. This module NEVER writes a Finding or a
verdict; it only produces the inert dependency inventory both downstream collectors consume."""
from __future__ import annotations

import os
import shutil
import subprocess

SBOM_NAME = "sbom.json"
SYFT_TIMEOUT = 300  # bounded: a slow syft never blocks a scan indefinitely (fail-silent -> None)


def generate_sbom(root: str, *, timeout: int = SYFT_TIMEOUT) -> str | None:
    """Return <root>/sbom.json (CycloneDX), generating it with syft if absent. Idempotent (an
    existing file is returned as-is, no re-run). Fail-silent: syft missing / non-zero / timeout /
    no file produced -> None -> honest absence (no Dependency facts, no canon)."""
    dst = os.path.join(root, SBOM_NAME)
    if os.path.isfile(dst):
        return dst
    if shutil.which("syft") is None:
        return None
    try:
        r = subprocess.run(["syft", root, "-o", f"cyclonedx-json={dst}"],
                           capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None
    if r.returncode != 0 or not os.path.isfile(dst):
        return None
    return dst
