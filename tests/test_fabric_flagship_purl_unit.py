"""No-db unit for the purl-native fabric flagship's pure decision logic (decide_purl).

Three-way both-polarity: a reachable in-range dep FIRES; an in-range-but-UNREACHABLE dep is SILENT
(module not used — the discriminator that keeps an unused pinned dep quiet); a patched version
(== fixed, half-open excludes) produces no match at all. The DB composite read + verdict_role write
are certified by the neo4j gate; this proves the join+reachability gate in isolation."""
import reachable_vulnerable_dependency_purl as rvdp

RANGES = [{"osv_id": "PYSEC-2021-142", "uid": "u1", "ecosystem": "pypi", "package": "pyyaml",
           "introduced": "0", "fixed": "5.4", "cve_ids": ["CVE-2020-14343"]}]


def _dep(purl, reachable, scope="required"):
    return {"purl": purl, "name": None, "version": None, "scope": scope,
            "commit_sha": "c0ffee", "reachable": reachable, "bridge_prov": "declared"}


def test_reachable_in_range_fires():
    res = rvdp.decide_purl([_dep("pkg:pypi/pyyaml@5.3.1", True)], RANGES, "s1", "osv-s1")
    fired = [r for r in res if r.fired]
    assert len(fired) == 1
    assert fired[0].cve_id == "CVE-2020-14343"
    assert fired[0].reference_snapshot_id == "osv-s1"
    assert fired[0].confidence == "provisional"
    assert fired[0].uid is not None


def test_in_range_but_unreachable_is_silent():
    res = rvdp.decide_purl([_dep("pkg:pypi/pyyaml@5.3.1", False)], RANGES, "s1", "osv-s1")
    assert all(not r.fired for r in res)


def test_patched_version_out_of_range_is_silent():
    res = rvdp.decide_purl([_dep("pkg:pypi/pyyaml@5.4", True)], RANGES, "s1", "osv-s1")
    assert all(not r.fired for r in res)


def test_dev_only_scope_is_silent():
    res = rvdp.decide_purl([_dep("pkg:pypi/pyyaml@5.3.1", True, scope="optional")],
                           RANGES, "s1", "osv-s1")
    assert all(not r.fired for r in res)
