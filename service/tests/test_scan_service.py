"""The core must relay driver.scan's ScanResult FAITHFULLY (no field authored, the Wall §0),
enforce exactly-one-source, and always clean up its temp tree."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from service import scan_service
from service.config import Settings


class _Finding:
    finding_type = "reachable_tainted_sink"
    verdict_query_version = "v-1.2.3"
    confidence = "high"
    provenance = "proven"
    evidence = ("src->sink", "arg 0")


class _Result:
    scan_id = "abc123"
    commit_sha = "deadbeef"
    node_count = 7
    edge_count = 9
    findings = (_Finding(),)


@pytest.fixture
def _stub_scan(monkeypatch):
    """driver.scan replaced by a fixed ScanResult; extraction replaced by a no-op that just
    makes the dir — so no Joern/JVM runs and we test the wiring, not the pipeline."""
    monkeypatch.setattr(scan_service.driver, "scan", lambda root, workdir: _Result())

    def _fake_extract(data, dest, settings):
        Path(dest).mkdir(parents=True, exist_ok=True)
        return Path(dest)

    monkeypatch.setattr(scan_service, "extract_zip", _fake_extract)


def test_run_scan_relays_findings_unmodified(_stub_scan):
    out = scan_service.run_scan(zip_bytes=b"PK\x03\x04", filename="r.zip", settings=Settings())
    assert out["scan_id"] == "abc123"
    assert out["commit_sha"] == "deadbeef"
    assert out["nodes"] == 7 and out["edges"] == 9
    assert out["source"] == {"kind": "zip", "filename": "r.zip"}
    (f,) = out["findings"]
    assert f == {
        "finding_type": "reachable_tainted_sink",
        "verdict_query_version": "v-1.2.3",
        "confidence": "high",
        "provenance": "proven",
        "evidence": ["src->sink", "arg 0"],   # tuple -> list, values untouched
    }


def test_exactly_one_source_required():
    with pytest.raises(ValueError):
        scan_service.run_scan(settings=Settings())                       # neither
    with pytest.raises(ValueError):
        scan_service.run_scan(zip_bytes=b"x", github_url="https://github.com/o/r",
                              settings=Settings())                        # both


def test_temp_tree_is_cleaned_up(monkeypatch, tmp_path):
    made = {}
    real_mkdtemp = tempfile.mkdtemp

    def _tracked(*a, **k):
        p = real_mkdtemp(*a, **k)
        made["path"] = p
        return p

    monkeypatch.setattr(scan_service.tempfile, "mkdtemp", _tracked)
    monkeypatch.setattr(scan_service.driver, "scan", lambda root, workdir: _Result())
    monkeypatch.setattr(scan_service, "extract_zip",
                        lambda data, dest, settings: (Path(dest).mkdir(parents=True, exist_ok=True) or Path(dest)))

    scan_service.run_scan(zip_bytes=b"PK", settings=Settings(workdir=str(tmp_path)))
    assert not Path(made["path"]).exists()      # scratch removed, success path


def test_temp_tree_cleaned_up_on_failure(monkeypatch, tmp_path):
    made = {}
    real_mkdtemp = tempfile.mkdtemp
    monkeypatch.setattr(scan_service.tempfile, "mkdtemp",
                        lambda *a, **k: made.setdefault("path", real_mkdtemp(*a, **k)))

    from service.materialize import MaterializeError
    monkeypatch.setattr(scan_service, "extract_zip",
                        lambda data, dest, settings: (_ for _ in ()).throw(MaterializeError("bad zip")))

    with pytest.raises(MaterializeError):
        scan_service.run_scan(zip_bytes=b"PK", settings=Settings(workdir=str(tmp_path)))
    assert not Path(made["path"]).exists()      # scratch removed even on failure
