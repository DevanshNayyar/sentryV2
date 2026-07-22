"""G-FIXTURE-POLARITY — INV-REACH-POS / INV-REACH-NEG via the AST oracle.
G-FIXTURE-INDETERMINATE — INV-FAIL-CLOSED via the third (undecidable) polarity.
All three polarities required. Runs without a database."""
import reachability_oracle as oracle


def test_all_polarities_match_expected(gold_fixture):
    results = oracle.run(gold_fixture)
    assert len(results) == 3, "gold fixture must declare all three polarities"
    by_name = {r["polarity"]: r for r in results}
    assert by_name["vulnerable"]["actual"] == "FIRE", "known-bad must FIRE (true positive)"
    assert by_name["patched"]["actual"] == "SILENT", "known-safe must stay SILENT (true negative)"
    assert by_name["indeterminate"]["actual"] == "INDETERMINATE", \
        "undecidable path must FAIL CLOSED, never read as safe"
    assert all(r["pass"] for r in results)


def test_vulnerable_path_reaches_yaml_load(gold_fixture):
    results = {r["polarity"]: r for r in oracle.run(gold_fixture)}
    path = results["vulnerable"]["evidence_path"]
    assert path is not None and path[-1] == "yaml.load"
    assert path[0] == "handle_request", "path must start at the exposed entry point"


def test_patched_has_no_path_to_sink(gold_fixture):
    results = {r["polarity"]: r for r in oracle.run(gold_fixture)}
    assert results["patched"]["evidence_path"] is None


def test_indeterminate_fails_closed_not_silent(gold_fixture):
    """INV-FAIL-CLOSED: a reflective call into the sink module that cannot be
    resolved must surface as INDETERMINATE (with an objective reason), NOT SILENT.
    Silence here would be the false negative the whole verdict layer exists to
    prevent (Design 8.5 / Architecture C5.5 / Part IV-B B.1)."""
    results = {r["polarity"]: r for r in oracle.run(gold_fixture)}
    ind = results["indeterminate"]
    assert ind["actual"] == "INDETERMINATE"
    assert ind["actual"] != "SILENT", "fail-closed: undecidable must never be reported as safe"
    assert ind["evidence_path"] is None
    assert ind["indeterminate_reason"] == "unresolved_dynamic_dispatch_on_sink_module"
