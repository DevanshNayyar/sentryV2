"""Sentry v2 scan service — a thin front door that materializes an untrusted repo
(a dropped ``.zip`` or a public GitHub URL) and hands it to the proven ``driver.scan``.

This package sits ENTIRELY OUTSIDE the Wall (CLAUDE.md §0): it prepares input and relays
the verdict hub's own immutable ``ScanResult`` outward. It decides no verdict, writes no
schema fact, and computes no confidence/severity/reachability — those remain the verdict
modules' outputs crossing the Wall. The service only chooses HOW a repo reaches the scanner.

Layout (Option B — clean layered core, so localhost-now / multi-user-later is an extension,
not a rewrite):
  * ``config``        — env-driven settings (bind, limits, timeout, workdir, concurrency).
  * ``materialize``   — pure ``input -> repo dir``: safe zip extract + validated git clone.
  * ``scan_service``  — the transport-agnostic core: materialize -> driver.scan -> serialize.
  * ``app``           — the thin FastAPI transport (routing, uploads, concurrency, auth seam).
"""
