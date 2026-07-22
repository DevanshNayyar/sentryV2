"""No-db unit for collectors/sbom_generate.generate_sbom (syft SBOM generation).

Idempotent (existing file returned as-is), fail-silent (syft absent/non-zero -> None). syft itself
is a LIVE tool, mocked here so the unit needs no syft install and no network."""
import sbom_generate


def test_existing_sbom_is_returned_without_running_syft(tmp_path, monkeypatch):
    dst = tmp_path / "sbom.json"
    dst.write_text("{}")
    monkeypatch.setattr(sbom_generate.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run syft")))
    assert sbom_generate.generate_sbom(str(tmp_path)) == str(dst)


def test_syft_absent_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(sbom_generate.shutil, "which", lambda _n: None)
    assert sbom_generate.generate_sbom(str(tmp_path)) is None


def test_syft_writes_file_returns_path(tmp_path, monkeypatch):
    dst = str(tmp_path / "sbom.json")
    monkeypatch.setattr(sbom_generate.shutil, "which", lambda _n: "/usr/bin/syft")

    class _R:
        returncode = 0

    def _fake_run(cmd, **k):
        with open(dst, "w") as f:
            f.write('{"bomFormat":"CycloneDX"}')  # syft "wrote" the file
        return _R()

    monkeypatch.setattr(sbom_generate.subprocess, "run", _fake_run)
    assert sbom_generate.generate_sbom(str(tmp_path)) == dst
