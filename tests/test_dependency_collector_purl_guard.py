"""dependency_collector must skip SBOM components that are not complete package facts.

A real syft CycloneDX SBOM includes non-package components — a file/directory SOURCE component
(e.g. the scanned `requirements.txt`) that carries NO purl. A Dependency needs purl+name+version;
a component missing any of those is not a package and must be skipped, not crash the scan
(regression: reading comp["purl"] unconditionally raised KeyError once SBOM generation was wired
into the live scan)."""
import json

from dependency_collector import DependencyCollector


def test_skips_components_without_purl(tmp_path):
    sbom = {"components": [
        {"type": "file", "name": "requirements.txt"},                        # no purl -> skip
        {"type": "library", "name": "pyyaml", "version": "5.3.1",
         "purl": "pkg:pypi/pyyaml@5.3.1"},                                    # real package -> kept
    ]}
    p = tmp_path / "sbom.json"
    p.write_text(json.dumps(sbom))

    batch = DependencyCollector("s1", "0" * 40).collect(p)
    deps = [n for n in batch["nodes"] if n.label == "Dependency"]
    assert len(deps) == 1
    assert deps[0].props["name"] == "pyyaml"
    assert deps[0].props["purl"] == "pkg:pypi/pyyaml@5.3.1"
