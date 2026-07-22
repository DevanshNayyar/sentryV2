"""No-db unit for collectors/canon_refresh.refresh_canon — writes the osv_scan batch to
sentry-reference under the per-scan snapshot. osv-scanner (LIVE) is neutralized by patching
run_osv_scanner to hand back the committed osv_gold capture; the store write is faked so this
needs no Neo4j (the faithful WRITE is certified by the neo4j round-trip gate)."""
import canon_refresh


def test_refresh_canon_writes_under_per_scan_snapshot(monkeypatch):
    monkeypatch.setattr(canon_refresh, "run_osv_scanner",
                        lambda *a, **k: "fixtures/osv_gold/vuln.json")

    captured = {}

    def _fake_write_batch(driver, batch, database):
        captured["database"] = database
        captured["labels"] = sorted({n.label for n in batch["nodes"]})
        captured["snapshots"] = sorted({n.props.get("snapshot_id") for n in batch["nodes"]})

    monkeypatch.setattr(canon_refresh.system_store, "write_batch", _fake_write_batch)

    result = canon_refresh.refresh_canon(object(), "scan123", "unused")
    assert captured["database"] == "sentry-reference"
    assert "OsvVuln" in captured["labels"]
    assert captured["snapshots"] == ["osv-scan123"]
    assert result["snapshot_id"] == "osv-scan123"
    assert result["osv_vulns"] >= 1


def test_no_report_returns_none(monkeypatch):
    monkeypatch.setattr(canon_refresh, "run_osv_scanner", lambda *a, **k: None)
    monkeypatch.setattr(canon_refresh.system_store, "write_batch",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not write")))
    assert canon_refresh.refresh_canon(object(), "scan123", "unused") is None
