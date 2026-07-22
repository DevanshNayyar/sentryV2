# Documentation index

Start with the [project README](../README.md) for what Sentry v2 is and what it finds, and
[DEMO.md](../DEMO.md) to run the demo.

## Public documentation

| Path | What it covers |
|---|---|
| [`../README.md`](../README.md) | Project overview, capabilities, real findings, honest limits, roadmap |
| [`../DEMO.md`](../DEMO.md) | Guided demo: a live scan in the terminal, then the interaction-plane UI |
| [`../CLAUDE.md`](../CLAUDE.md) | The operating contract: the Wall, build-loop discipline, gate rules |
| [`contracts/`](contracts) | Canonical schema, provenance and identity rules, environment (Docs 1 to 3) |
| [`design/`](design) | Design docs, including the UI design brief |
| [`superpowers/`](superpowers) | `specs/` design records and `plans/` gate-first build plans |
| [`research/`](research) | Exploratory work outside the Wall, including the GraphRAG agent PoC |
| [`robustness/`](robustness) | The repo-acceptance and robustness loop and its event log |

## Internal state

`docs/internal/` and `BUILD_STATE/` hold live build tracking (per-track status, event logs,
resume notes). They are working memory for the build, not part of the product surface.
