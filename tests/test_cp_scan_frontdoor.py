"""G-CP-FRONTDOOR — `sentry scan` resolves a target to a DETERMINISTIC ScanContext.

The unit builds dispatch/driver.py::resolve_target(target, workdir) -> ScanContext with
.scan_id / .commit_sha / .root. Both polarities (§1.4):
  * FIRE: a valid local path resolves to a ScanContext with a non-empty scan_id, and the
    SAME target resolves to the SAME scan_id (deterministic — Doc 2 §5.3, so re-scans don't
    duplicate nodes).
  * SILENT / fail-closed: a non-existent target raises and yields NO partial scan_id.
Falsify: make scan_id random -> the determinism assert goes RED.

RED (ModuleNotFoundError: dispatch) until dispatch/driver.py exists. No database.
"""
from __future__ import annotations

import pytest

from dispatch import driver  # RED until cp.scan-frontdoor builds it


def test_valid_local_path_resolves_deterministically(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    a = driver.resolve_target(str(tmp_path), workdir=str(tmp_path))
    b = driver.resolve_target(str(tmp_path), workdir=str(tmp_path))
    assert a.scan_id, "a valid target must yield a non-empty scan_id"
    assert isinstance(a.commit_sha, str), "commit_sha must be a (possibly sentinel) string"
    assert a.scan_id == b.scan_id, "same target must yield the same scan_id (deterministic)"


def test_bad_target_fails_closed():
    with pytest.raises(Exception):
        driver.resolve_target("/no/such/path/definitely/xyz", workdir="/tmp")
