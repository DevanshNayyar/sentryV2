# catalog.go.taint + catalog.go.sink — BLOCKED (frontend unavailable)

**Track:** catalog_breadth (Phase 3). **Gates:** G-CATALOG-GO-TAINT, G-CATALOG-GO-SINK (both UNREGISTERED — never armed).

## Status: BLOCKED — cannot be built on this host.
The `gosrc` Joern frontend (`gosrc2cpg`) fails to parse even a trivial valid Go file with a go.mod:
`joern-parse --language gosrc <dir>` throws `java.util.NoSuchElementException: None.get` inside the
frontend. Verified 2026-07-06 across multiple tiny fixtures (with and without `go.mod`). This is a
frontend defect, not a fixable catalog-data problem — so the both-polarity captured-CPG gate these units
require CANNOT be produced here.

Because their gates are never registered, the fleet's protected-gate guard parks them (unarmed) and never
launches a builder — they are correctly skipped, not failed.

## Intended coverage (deferred until the gosrc frontend works)
- **catalog.go.taint** — go_taint.py: cmdi (os/exec.Command) / sqli (database/sql Query) / path (os.Open) /
  redirect (http.Redirect) / xss (ResponseWriter.Write). XXE + deser N/A for Go.
- **catalog.go.sink** — go_sinks.py: weak-crypto (crypto/md5, crypto/des).

## Unblock path
Same shape as the other sink/taint units once `gosrc2cpg` can export a CPG: write tiny vuln/safe Go
sources → `capture.sh` (`--language gosrc`) → prune → spike the resolved FQNs (Go static resolution should
give clean `crypto/md5.New`, `os/exec.Command` symbols — likely the CLEANEST language to catalog) →
author the RED gate + register + spike note → let the fleet add the go_*.py data. Related: the
`frontend-coverage-and-unblock` memory tracks gosrc among the blocked frontends.
