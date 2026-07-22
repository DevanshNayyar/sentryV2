"""dispatch/ — the Sentry v2 scan front door (control plane, Doc 23).

The automatic front door over the hand-aimed data-plane collectors (PR #9): it
resolves a scan target, discovers an inventory (L0), routes collectors (L1), drives
collect/normalize/correlate (L2–L4), and reads verdicts (L5). The Wall (CLAUDE.md §0)
is unchanged — L0 is deterministic tool facts, L1 only CHOOSES collectors, L5 Cypher
is the only decider. This package never writes a fact by judgment or a verdict.
"""
