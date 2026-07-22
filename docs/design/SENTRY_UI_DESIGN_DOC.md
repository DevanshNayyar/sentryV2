# Sentry — UI Design Doc (for Fable)

> **What this is.** A complete design specification for the **Sentry interaction plane** — the human-facing
> front end of a production static-code security engine. It is written to be handed to **Fable**
> (`claude-fable-5`) to build a **highly well-built, production-grade Next.js/React app**. It is
> self-contained: a fresh Fable session can build the whole product from this file plus
> `docs/design/sentry_scan.sample.json` (the authoritative data contract).
>
> **The one rule that governs everything below — the Wall.** The engine's collectors write facts →
> deterministic queries produce the verdict → the LLM only *narrates* a verdict after the query has
> already concluded. **The UI is a read-only window onto verdicts that already crossed the Wall.** It
> never lets a human — or the model — *decide* a verdict, edit confidence/severity, or reason toward a
> conclusion. Human input enters only as a **proposal** that stays inert until a deterministic gate
> accepts it. This is not a theme; it is the product's reason to exist, and the design's job is to make
> it *legible*.

---

## 0. Decisions locked (the brief)

| Axis | Decision |
|---|---|
| Deliverable | Production-grade **functional product UI**, **Next.js + React**, room to grow into v3/v4 |
| Direction | **Fuse: Observatory shell + Narration inside** (Command Center → Triage → Deep-dive → Ask Sentry) |
| Audience | **Mixed** — reads as a real, usable security tool *and* lands hard on first look |
| Theme | **Theme-aware** (dark primary + light), SaaS-polished, disciplined |
| Data | **Real v2 shapes + real names**, grounded in a real generated `ScanResult` (§6) |
| Hero example | The **real VulnerableApp cross-method SQLi** (`reachable_tainted_sink`, controller→service) |
| Graph viz | **Both** — inline entry→sink stepper, expandable to a node-edge graph canvas |
| v3/v4 | **Designed-in but dormant** — reserved, visible-but-disabled surfaces; no faked runtime data |
| Interactivity (all live) | disposition-as-proposal · live Ask-Sentry chat · scan lifecycle · findings filter/sort/search |
| Identity | Keep the name **"Sentry"**, own it with a **fresh, subject-grounded identity** (§3–§4) |
| Scan scope | **Single scan rendered deeply**; multi-scan history / diff is a **reserved dormant seam** |

**Non-goals (v1):** not a runtime/dynamic view (that's v3), not "find every bug" (the claim is a correct,
labeled, comparable graph + proven discrimination), no verdict-authoring UI of any kind, no schema
widening, no marketing site.

---

## 1. The product in one page (context Fable must internalize)

**Sentry** builds a **Code Property Graph** of a target repository, writes only normalized facts into a
graph store, and lets **deterministic queries — never an LLM — decide whether a finding fires.** Its
flagship is **reachability**: a finding fires only when a dangerous condition exists **AND** it is
**reachable from an exposed entry point.** That conjunction is the whole value proposition — it removes
**60–95% of the false positives** that symbol-matching scanners drown teams in. The signature stat of the
product is the **funnel**: *47 vulnerable things present → 2 actually reachable → 2 findings written; 45
suppressed, no finding.* "96% of the noise removed." **Design the UI so a stranger understands that funnel
in five seconds, and a security engineer can work inside it all day.**

**Three planes (the UI is the third):**
1. **Data plane** — the dual graph: a per-scan *system graph* (normalized CPG + dependency/secret/config
   layers + entry points + findings) joined to an *immutable, snapshot-pinned reference knowledge graph*
   (CVE/CWE/CPE/CVSS), plus a version store (scans/deltas).
2. **Control plane** — the deterministic verdict engine *behind the Wall*. **Confidence is computed from
   the weakest-provenance edge on the reachability path** (`strict` vs `provisional`); every verdict is
   **pinned to a `snapshot_id`** — that pinning *is* reproducibility.
3. **Interaction plane — this UI.** The narrator (LLM) *summarizes* a verdict; the **human disposes**
   (nothing is auto-remediated); human facts carry forward by explicit migration.

**Four load-bearing concepts the UI renders (learn these names):**
- **`finding_type`** — the verdict that fired. Real values: `reachable_tainted_sink`,
  `reachable_dangerous_sink`, `secret_reachable`, `dangerous_config`, `reachable_vulnerable_dependency`.
- **`provenance`** — an ordinal trust label on *every node and edge*: `proven → declared → inferred → human`.
  The **weakest** one on a path caps the finding's provenance. This is a first-class visual (§4, the ramp).
- **`confidence`** — `strict` (zero inferred edges on the path) vs `provisional` (admits an inferred edge)
  vs `indeterminate` (fail-closed: could not resolve — needs evidence, never silently "safe").
- **`snapshot_id`** — the reference-graph snapshot the verdict was pinned to (e.g. `nvd-2026-07-01`).

**The roadmap the shell must leave room for:** **v3** adds runtime/live events on top of the same graph;
**v4** adds active intrusion tracing / lateral-movement over the same edges. Reserve their seats now.

---

## 2. Who it's for, and what success looks like

- **Security engineer (primary user).** Lives in the Triage view daily. Needs density, keyboard flow,
  fast filter/sort/search, and a deep-dive that shows the *actual path* and *why the confidence is what it
  is*. Never wants to wonder whether the tool "guessed."
- **Eng leadership / buyer (skims).** Needs the funnel and the trust story in one screen (Observatory).
- **A discerning first-time viewer (the "impress" axis).** The Observatory + the Wall signature must make
  the architecture *felt*, not explained.

**Success = the Wall is obvious without a caption.** A viewer should be able to point at any pixel and know
which side of the Wall it's on: *machine-decided* (immutable fact), *LLM-narrated* (interpretation, never
authoritative), or *human* (a proposal). If that reads instantly, the design has done its job.

---

## 3. Design thesis & signature (the fresh identity)

**Thesis — "The Wall, made literal."** Sentry's product truth is a hard, one-directional boundary. So the
identity is that boundary, rendered as a **precise, load-bearing seam** that recurs across every surface,
plus a **type system where the typeface itself tells you which side of the Wall you're reading.** We do not
decorate the architecture; we *draw* it.

### 3.1 The signature element — THE WALL
A thin, faintly-luminous horizontal seam with a centered micro-label:

```
──────────────────  THE WALL · verdict crosses up once · immutable  ──────────────────
```

- **Below the Wall** = machine-authored, immutable, one direction up: verdict, confidence, provenance,
  reachability trace, the reference join. Rendered in **mono**, keyed **machine-teal**. Nothing here is
  editable, ever.
- **Above the Wall** = narration + human. The narrator's prose (**serif**, keyed **narrated-violet**) and
  the human's disposition controls (**grotesque**, keyed **human-amber**).

It appears three ways: as a **literal divider** in the Finding deep-dive; as the **column-group boundary**
in the Triage table (machine columns | narrated column | human column); and as the **structural line** in
the Observatory between the ingest→graph→verdict flow (below) and the findings/narration surfaces (above).

### 3.2 The aesthetic risk (justified) — tri-voice typography
The face encodes the *provenance of the words themselves*:

- **Machine-authored facts → monospace.** Every value the engine wrote is set in mono: `finding_type`,
  `verdict_query_version`, `provenance`, `confidence`, hop counts, `method_full_name`, `purl`, `scan_id`,
  `snapshot_id`, evidence tuples. Leading a security product's *data* in mono makes the machine's ledger
  read as machine-authored — precise, non-negotiable.
- **LLM narration → a humanist serif.** The narrator's prose is set in a **serif** — deliberately, so the
  AI's voice reads as *interpretation / argument*, visibly and permanently distinct from the machine's mono
  ledger. **A serif for the AI against mono for the machine is the risk, and it is the point: the type
  *is* the Wall.**
- **App chrome + human controls → a grotesque.** Nav, labels, buttons, filters, the disposition lane.
  Neutral; gets out of the way.

This is content-derived, not stylistic garnish — remove it and you lose information.

### 3.3 What we deliberately are NOT (avoiding the AI-generated defaults)
Not cream-background + high-contrast serif + terracotta. Not near-black + a single acid-green accent. Not a
broadsheet of hairline rules and newspaper columns. Sentry is **theme-aware graphite/paper**, a **multi-pole
semantic palette** (teal/violet/amber mapped to the three Wall lanes) plus a **provenance ramp** that
visibly degrades, and **serif reserved for exactly one semantic lane.** The teal is disciplined into a
system with the violet, amber, and the ramp — it is never a lone neon on black.

---

## 4. Design language — tokens (implement as CSS variables / a theme file)

Theme-aware. `--*` values below are **dark (primary)**; the light overrides follow. Provide both via
`:root[data-theme="dark"|"light"]` and default to the OS preference.

### 4.1 Color

**Surfaces & structure (dark):**
```
--surface-0: #0B0E14   /* app background — graphite ink w/ blue undertone, NOT pure black */
--surface-1: #12161F   /* panels */
--surface-2: #1A1F2B   /* cards, rows */
--surface-3: #222836   /* raised / hover */
--line:      #262C3A   /* hairlines */
--line-strong:#333B4D  /* dividers, table group separators */
--text-hi:   #E6EAF2   /* primary text */
--text:      #AEB6C6   /* body */
--text-lo:   #6C7689   /* captions, meta */
```

**The three Wall lanes (semantic — do not reassign):**
```
--machine:   #2FD4C6   /* machine-decided / deterministic verdict lane (teal-cyan) */
--machine-dim:#1C7E76
--narrated:  #9A8CFF   /* LLM-narrated lane (iris/periwinkle violet) */
--narrated-dim:#5B51A6
--human:     #F4B860   /* human disposition lane (amber) */
--human-dim: #A87E38
--wall:      #43F0D8   /* the Wall seam glow — a brighter machine-teal, used ONLY on the seam */
```

**Provenance ramp (ordinal — proven strongest → human):** render as chips, ticks, and the path meter.
```
--prov-proven:   #2FD4C6   /* strongest — fully static, machine */
--prov-declared: #5AB8E0   /* cool blue — from a manifest */
--prov-inferred: #C9A24B   /* warning ochre — the "weakest edge" color */
--prov-human:    #F4B860   /* amber — a person asserted it */
```
The ramp visibly cools→warms as trust weakens; the **weakest edge on a path is highlighted in
`--prov-inferred`** to teach the confidence rule at a glance.

**Severity:**
```
--sev-critical:    #FF5C6C
--sev-high:        #FF8A4C
--sev-medium:      #F4C24B
--sev-low:         #7C8AA5
--sev-indeterminate:#B968D6   /* muted magenta — a distinct EPISTEMIC state (fail-closed), never gray */
--sev-suppressed:  #4A5468   /* dimmed — "silent, no finding written" */
```

**Reachability & status:**
```
--reachable:   #2FD4C6   /* live path exists */
--unreachable: #4A5468   /* suppressed / no path */
--ok:          #4FD07A
--warn:        #F4C24B
```

**Light-theme overrides (cool paper):**
```
--surface-0:#F6F7F9  --surface-1:#FFFFFF  --surface-2:#FFFFFF  --surface-3:#EFF1F5
--line:#E3E7EE  --line-strong:#CDD4DF
--text-hi:#0E1420  --text:#3A4354  --text-lo:#6C7689
--machine:#0FA896  --narrated:#5D53C9  --human:#B7791F  --wall:#0FA896
--prov-proven:#0FA896 --prov-declared:#2C7DB8 --prov-inferred:#9A7414 --prov-human:#B7791F
--sev-critical:#D8323F --sev-high:#C25A1B --sev-medium:#9A7414 --sev-low:#5B6577
--sev-indeterminate:#8E3FB0 --sev-suppressed:#9AA3B2
```

### 4.2 Typography (tri-voice)
Self-host with `next/font`. Faces (each with a robust fallback so the app never falls back to a default
system-serif accidentally):

| Voice | Role | Face (primary → fallback) | Applies to |
|---|---|---|---|
| **Mono** | machine-authored fact | **Geist Mono** → JetBrains Mono → ui-monospace | `finding_type`, `verdict_query_version`, provenance, confidence, hops, `method_full_name`, `purl`, ids, evidence, code locations, all numerals in the funnel/stat strip |
| **Serif** | LLM narration | **Newsreader** (body) + **Instrument Serif** (narrated display/pull-quote) → Georgia | narrator summaries, Ask-Sentry answers, any LLM-authored prose |
| **Grotesque** | chrome + human | **Geist Sans** → Inter → system-ui | nav, labels, buttons, filters, tabs, the human disposition lane, dialogs |

**Type scale (rem, 1rem = 16px):**
```
display   3.0 / 1.05  (Instrument Serif for narrated hero; Geist Sans 600 for chrome hero)
h1        2.0 / 1.15
h2        1.5 / 1.2
h3        1.25 / 1.3
body      1.0 / 1.55  (serif for narration; sans for chrome)
small     0.875 / 1.45
mono-data 0.8125 / 1.4  (tabular-nums ON, letter-spacing -0.01em)
label     0.6875 / 1.3  uppercase, letter-spacing 0.08em (eyebrows / lane labels)
```
Rules: **numerals are always mono + `font-variant-numeric: tabular-nums`.** Lane/eyebrow labels are the
uppercase `label` style, tinted to the lane color. Never set narration in mono or facts in serif — the
voice IS the metadata.

### 4.3 Space, grid, shape, elevation
- **Spacing scale:** 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64. Generous around the Observatory; tight, tabular
  rhythm in the Triage table.
- **Grid:** 12-column fluid, max content width ~1440px; Observatory may go full-bleed.
- **Radius:** 4px (chips, inputs), 6px (cards), 10px (modals). **Instrument-precise, never pill-soft**
  (exception: the provenance/severity chips are 4px, not fully rounded).
- **Borders over shadows.** Separation is primarily `1px solid var(--line)`. Elevation is a *slightly*
  lighter surface + a hairline, not a heavy drop-shadow. One soft shadow allowed on modals/popovers.
- **The Wall seam styling:** a `1px` line in `--line-strong` with a `2px` inner glow in `--wall` at ~35%
  opacity; the centered micro-label is `label` style in `--text-lo` with the word THE WALL tinted `--wall`.

### 4.4 Motion (restrained, one orchestrated moment)
- **The one set piece — Observatory convergence.** On scan-complete (and on first load), collector streams
  animate *flowing* from the source rail into the graph core; the verdict engine "fires"; the funnel
  resolves its numbers (count-up `2317 → 6`, and `45 → suppressed`). ≤1.2s, eased, plays once.
- **Everywhere else:** micro hover (120ms), the reachability stepper reveals steps sequentially (staggered
  60ms) on deep-dive open, the Wall label has a *very* subtle 4s luminous breathing pulse.
- **`prefers-reduced-motion`:** freeze all streams/pulses to their resolved static state; keep instant state
  changes only. The design must be fully legible with zero motion.

### 4.5 Iconography
Line icons, 1.5px stroke, 20px grid (Lucide is fine). Reserve **filled** icons for state emphasis only
(a filled ⚠ on a sink). Give each collector group a small consistent glyph (static / deps / secrets /
xservice). Do not iconify severities — severity is color + the mono label (`CRIT`, `HIGH`…).

---

## 5. Information architecture & the shell

```
┌ Sidebar (grotesque) ─────────┐┌ Main ────────────────────────────────────────────┐
│ ◈ Sentry            [theme ☾]││  Contextbar:  Sentry / <View>   scan <id> ·        │
│                              ││  snapshot <snapshot_id> ·  narrator_role · read-only│
│  ◉ Observatory   (default)   ││ ─────────────────────────────────────────────────  │
│  ▤ Triage                    ││                                                    │
│  ⌥ Reachability graph        ││              < the active view >                   │
│  ✦ Ask Sentry                ││                                                    │
│  ⟲ Scans (history)  ·dormant ││                                                    │
│ ─────────────────────────    ││                                                    │
│  RUNTIME  (v3)      ·soon     ││                                                    │
│  INTRUSION (v4)     ·soon     ││                                                    │
└──────────────────────────────┘└────────────────────────────────────────────────────┘
```

- **`narrator_role · read-only`** is pinned in the context bar on every screen — a permanent, honest badge
  that the session viewing this data cannot write a verdict. It is part of the brand.
- **Primary nav:** Observatory · Triage · Reachability graph · Ask Sentry. **Scans (history)** is present
  but marked dormant (single-scan v1). **Runtime (v3)** and **Intrusion (v4)** are visible, disabled, and
  labeled `soon` — the roadmap is on the wall, never faked.
- **Global scan identity** (`scan_id`, `commit_sha`, `snapshot_id`) is always one glance away.

---

## 6. The data contract (authoritative — render only this)

**File:** `docs/design/sentry_scan.sample.json`. Fable builds against this shape; every field name is real.
**Rule: nothing on screen may imply data this contract does not contain.** If a surface wants a field the
engine doesn't produce, cut the surface — do not invent the field.

**`ScanResult`** (top level): `scan_id`, `commit_sha`, `target`, `snapshot_id`, `node_count`, `edge_count`,
`findings[]`, plus UI-composed `inventory`, `funnel`, `suppressed_example`, `telemetry_v3_dormant`.

**`Finding`** (the immutable artifact that crossed the Wall — these fields are the real dataclass; the
`_ui_display` sub-object is presentation-only, clearly separated):
```
finding_type            e.g. "reachable_tainted_sink"        (mono, machine)
verdict_query_version   e.g. "reachable_tainted_sink/v1"     (mono, machine)  ← the query that decided
confidence              "strict" | "provisional" | "indeterminate"            (mono, machine)
provenance              "proven" | "declared" | "inferred" | "human"          (ramp chip, machine)
scan_id                 partition key                        (mono, machine)
evidence                tuple(tuple(...))  e.g. [["this.jdbc.query","..."]]   (mono, machine)
reasons                 tuple  e.g. ["flows=2","sources=1","sinks=1","tainted_reachable=1"]  (mono, machine)
```

**The real hero payload (verbatim engine output, do not alter the machine fields):**
```json
{ "finding_type": "reachable_tainted_sink", "verdict_query_version": "reachable_tainted_sink/v1",
  "confidence": "provisional", "provenance": "inferred",
  "evidence": [["this.jdbc.query","getCarInformationLevel3:...(java.lang.String)"]],
  "reasons": ["flows=2","sources=1","sinks=1","tainted_reachable=1"] }
```
This is why the hero is honest: a real cross-method Spring SQLi where `flows=2` is the interprocedural
stitch, `confidence=provisional` because the taint path crosses an `inferred` edge, and
`provenance=inferred` because the **weakest edge caps it.** The UI's deep-dive must *explain that exact
sentence visually.*

**Verdict registry (the real `finding_type`s the UI must style):** `reachable_tainted_sink` (taint),
`reachable_dangerous_sink` (arg/config-decidable: weak crypto / XXE / deser), `secret_reachable`,
`dangerous_config`, `reachable_vulnerable_dependency` (the SCA reachability flagship). Provide a
`finding_type → {label, cwe-ish, lane accents}` display map in one module; **the raw `finding_type` is
always visible in mono somewhere on the row/card** (real names, per the brief).

---

## 7. Screens (spec + wireframes)

### S1 — Observatory (Command Center) · default view
**Job:** make the funnel and the Wall felt in five seconds; be a real operations overview.

```
 Sentry / Observatory        scan 44f381fd · snapshot nvd-2026-07-01 · narrator_role · read-only
 ────────────────────────────────────────────────────────────────────────────────────────────
  DATA SOURCES — COLLECTORS                 GRAPH CORE                 VERDICT ENGINE
  ▾ STATIC · 4        12,980  ╮                                        deterministic · verdict_role
    Joern · CPG        12,980 ┤                                        ╭─▶  6  FINDINGS WRITTEN
    OpenGrep            3,100 ┤        ┌───────────────┐                │    reachable · pinned
    Semgrep rules       2,400 ┼──────▶ │  14,558 nodes │ ─── 2,317 ───▶ ●
    Route mappers         812 ┤        │  17,039 edges │   candidate    │    ╭──────────────────
  ▾ DEPENDENCIES · 3         ╯        │  CANDIDATE     │    paths        ╰─▶  2,311  NO FINDING
    Grype / OSV / Syft  2,150         └───────────────┘                      unreachable or safe
  ▾ SECRETS · XSERVICE                                                  ────────────────────────
    Secret/config · HTTP/gRPC/Kafka                                     BY SEVERITY
                                                                        ● CRIT 1  ● HIGH 2
 ══════════════════  THE WALL · collectors write facts → Cypher decides → the model only narrates  ═════
                                                                        ● MED 1  ● LOW 1  ◈ INDET 1
  REACHABILITY FUNNEL                                                   ── narrated strip ──────────
   47 vulnerable deps ▸ 2 reachable → fired ▸ 45 suppressed            "This scan removed 96% of the
   ████████████████████░  96% noise removed                             SCA noise by reachability."  (serif)
 ────────────────────────────────────────────────────────────────────────────────────────────
  RUNTIME (v3) · soon     ·     INTRUSION (v4) · soon     ·     verdict queries 1,409 · errors 0 clean
```
- The collector rail → graph core → verdict fan-out is the **convergence set piece** (§4.4). Below-the-Wall
  numbers are mono/teal; the one narrated line is serif/violet.
- The funnel bar is the hero — **not** a big-number-with-gradient. It is a literal narrowing: full width of
  "vulnerable present" collapsing to the sliver that "fired," with the suppressed remainder dimmed.
- The v3/v4 + telemetry footer is the dormant runtime strip: rendered, disabled, honest.
- Clicking the FINDINGS block → Triage; clicking the graph core → Reachability graph.

### S2 — Triage (the daily driver)
**Job:** the Wall as **column grouping**; dense, keyboard-first, fully filterable.

```
 Sentry / Triage      6 open · 1 reachable-critical · 1 indeterminate · 45 suppressed   [⌕ search]
 Filters:  ⦿ All 6   CRIT 1   HIGH 2   MED 1   INDET 1   |  reachable ▾  service ▾  finding_type ▾
 ┌──────── MACHINE-DECIDED (verdict_role) ────────────────┬── NARRATED ──────────┬─ HUMAN ─┐
 │ SEV  FINDING / TARGET            REACH   CONF   PROV    │ narrator summary     │ dispo   │
 ├────────────────────────────────────────────────────────┼──────────────────────┼─────────┤
 │ CRIT Reachable SQLi · JdbcTemplate.query               │ Untrusted @PathVar   │ OPEN    │
 │      reachable_tainted_sink · ingest-api               │ reaches query across │ awaiting│
 │                                 ●reach  provisional inf │ 3 methods…           │ triage  │
 │ HIGH Live AWS key · config/prod.env:12                 │ Committed key matches │ OPEN    │
 │      secret_reachable · billing-worker  n/a   strict dcl│ live AWS format…     │         │
 │ HIGH Reachable weak cipher (DES/ECB)                   │ Broken cipher on a    │ OPEN    │
 │      reachable_dangerous_sink · web-gateway ●reach strict dcl│ reachable path…      │         │
 │ INDET XXE guard indeterminate — fail-closed            │ Guard unresolvable;   │ NEEDS   │
 │      reachable_dangerous_sink · notifications  ? indet inf│ failed closed…       │ EVIDENCE│
 │ MED  DEBUG=True in production                          │ Debug leaks traces &  │ ACK     │
 │      dangerous_config · ingest-api      n/a   strict dcl│ secret key…          │ ·human  │
 ├──────────────── SILENT / SUPPRESSED (no Finding written) ───────────────────────────────┤
 │ ○    requests 2.20.0 · web-gateway  ·  no path reaches a vulnerable sink → nothing written│
 └───────────────────────────────────────────────────────────────────────────────────────────┘
```
- **Column groups are the Wall.** A `--line-strong` separator with tiny lane labels sits between the
  machine group, the narrated column (serif), and the human column. The group headers read
  `MACHINE-DECIDED · verdict_role` (teal), `NARRATED` (violet), `HUMAN` (amber).
- **Every machine cell is mono.** `finding_type` shows in full, real, under the title. `REACH` = a teal dot
  + label / a dim `○` for suppressed. `CONF`/`PROV` are mono chips (PROV is a ramp chip).
- **The suppressed row is a feature, not a footnote** — it renders *what the engine chose not to fire on*,
  which is the value prop. Keep it visually quieter (`--sev-suppressed`) but present.
- **Interactions (all live):** filter chips (severity), dropdown filters (reachable / service /
  finding_type), free-text search (title, target, finding_type, service), column sort. Row click → Deep-dive.
  Full keyboard: `j/k` move, `/` search, `f` filter, `Enter` open.

### S3 — Finding deep-dive (the Wall drawn as a literal divider)
**Job:** the flagship. Narration above the Wall; the machine's proof below; the human's proposal at the end.

```
 Findings / ingest-api / F-… reachable_tainted_sink              narrator_role · read-only
 Reachable SQL injection via JdbcTemplate.query
 CRIT · CWE-89 · ingest-api · reachable_tainted_sink/v1                             (title: grotesque)

 ┌ NARRATED — LLM summary · fills the summary, never affects the verdict ────────────────────┐
 │  A controller endpoint passes an attacker-controlled @PathVariable through                │  (serif,
 │  getCarInformationLevel1 → Level2 → Level3 into JdbcTemplate.query without                 │   violet)
 │  parameterization. Because a static taint path exists across three methods, the SQL        │
 │  injection is actually reachable — not merely present.       [ ✦ Ask about this finding ]  │
 └────────────────────────────────────────────────────────────────────────────────────────────┘
 ═════════════  THE WALL · verdict crosses up once · immutable · nothing below is model-writable  ═════

 ┌ DETERMINISTIC VERDICT — verdict_role ──────────────────────────────────────────────────────┐
 │  confidence: provisional     query reachable_tainted_sink/v1     pinned nvd-2026-07-01      │  (all mono,
 │                                                                                             │   teal)
 │  REACHABILITY TRACE  ·  entrypoint → sink            reasons: flows=2 sources=1 sinks=1     │
 │   ① ENTRYPOINT  GET /car/{id} (@PathVariable)   CarController.java:34   prov: declared      │
 │   ↓ FLOWS_TO                                                            prov: inferred      │
 │   ② getCarInformationLevel1(id)                 CarService.java:58                          │
 │   ↓ FLOWS_TO                                                            prov: inferred ◄ weakest
 │   ③ getCarInformationLevel3(arg)                CarService.java:84                          │
 │   ⚠ SINK  this.jdbc.query(sql)                  CarService.java:88   untrusted → unparam.   │
 │                                          [ ⌥ Expand to graph view ]                         │
 │                                                                                             │
 │  PROVENANCE — weakest-edge rule                                                             │
 │   declared ─▶ inferred ─▶ inferred      weakest = inferred  ⇒  finding provenance: inferred │
 │   path crosses an inferred edge  ⇒  confidence: provisional (not strict)                    │
 │                                                                                             │
 │  REFERENCE JOIN — snapshot nvd-2026-07-01                                                   │
 │   Dependency —IS_INSTANCE_OF→ CWE-89   (this taint finding has no CVE; SCA findings show CVE/│
 │   CVSS/EPSS/KEV/fixed-in here instead)                                                      │
 └────────────────────────────────────────────────────────────────────────────────────────────┘

 ┌ HUMAN DISPOSES — writes provenance:human · a PROPOSAL, inert until a gate accepts · next scan ┐
 │   [ Confirm & assign ]   [ False positive ]   [ Accept risk ]      current: OPEN · awaiting   │  (grotesque,
 └────────────────────────────────────────────────────────────────────────────────────────────┘   amber)
```
- **The Wall is a full-width seam** physically separating the serif/violet narration from the mono/teal
  verdict. This is the single most important screen — it is the architecture, drawn.
- **Provenance weakest-edge is taught inline:** the trace marks the `inferred` edge as `◄ weakest`, and the
  provenance block spells out the exact rule that produced `provisional`. This is the "why is this
  provisional and not strict?" answer made visual (and the chat can elaborate).
- **Human disposition = a proposal.** Copy is explicit: *"a PROPOSAL, inert until a gate accepts."* Clicking
  records the proposed disposition locally and shows a pending state; it visibly does **not** change the
  verdict, confidence, or severity. That restraint is the demonstration of the Wall's "proposal-in."
- For **SCA findings** (`reachable_vulnerable_dependency`) the Reference Join shows the full CVE/CVSS/EPSS/
  KEV/fixed-in row; for taint/config it shows the CWE and omits CVE fields (don't fabricate a CVE).

### S4 — Reachability graph canvas (the "expand")
**Job:** the same path as a node-edge graph; the "graph engine" made tangible.
- Nodes: `EntryPoint`, `CpgMethod`/`CpgCall` along the path, the `Dependency`→`CpgModule` bridge, and the
  reference nodes (`Cwe`/`Cve`). Edges labeled by real type (`FLOWS_TO`, `RESOLVES_TO`, `EXPORTS_MODULE`,
  `IS_INSTANCE_OF`) and **tinted by edge provenance** (the ramp). The entry point is haloed as `exposed`;
  the sink carries the ⚠.
- The **weakest edge glows `--prov-inferred`** — the graph re-states the confidence rule spatially.
- Interactions: pan/zoom, click a node → its facts panel (mono), hover an edge → its provenance + type.
  A toggle collapses back to the S3 stepper. Everything on this canvas is below the Wall (read-only fact).
- Keep it deterministic and legible (a tidy left→right DAG for the path, not a physics hairball). Layout the
  path as a spine; hang the reference join off the dependency node.

### S5 — Ask Sentry (the narrator chat) · LIVE
**Job:** a read-only Q&A that *reads verdicts and never decides.*
```
 Ask Sentry   reads verdicts under narrator_role · cannot change any verdict
 ────────────────────────────────────────────────────────────────────────────
  you   Why did the SQLi fire but the requests CVE stay silent?
  ✦     Both carry a known issue in this snapshot. The difference is reachability,     (serif,
        which the deterministic query decides — not me:                                violet)
        ✓ SQLi — a cross-method static taint path runs @PathVariable → JdbcTemplate.query,
          so a Finding was written (provisional).
        ∅ requests — no path reaches a vulnerable sink, so the query stayed silent.
        🔗 F-… · reachable_tainted_sink/v1                       (mono citation chips, teal)
        ⓘ This answer reads the graph & findings; it cannot change any verdict.
 ────────────────────────────────────────────────────────────────────────────
 [ Ask about a finding, a path, or a package…                          ] [ Send ]
```
- **Chat prose is serif/violet** (narration); **every fact it cites is a mono/teal chip** (`finding_type`,
  `verdict_query_version`, `F-…`) — the Wall runs *through a single answer*.
- A persistent, non-dismissable `narrator_role · read-only` affordance. Suggested prompts seed it
  ("why is this provisional?", "show the path", "what did we suppress?").
- **Wiring contract (implement, even if the model is stubbed behind a flag):** the chat calls a
  server action that (a) may read the `ScanResult`/findings/graph, (b) is prompted to *narrate only*, and
  (c) **cannot emit a verdict field.** Responses render prose + citations. If live model access is not wired
  at build time, ship a small scripted transcript that makes the same point and keep the same UI/contract.

### S6 — Scan lifecycle (run · progress · history seam)
- **Run a scan:** a target field (`local path` or `git-url@commit`) → "Run scan." While running, show the
  **collector convergence** live-ish (phases: resolve → inventory → dispatch → collect/correlate → verdicts),
  with the honest note that this drives Joern and can take minutes. On done → Observatory for the new scan.
- **Scan identity** (`scan_id`, `commit_sha`, `snapshot_id`) is stamped on completion.
- **History / diff = dormant seam.** A "Scans" list and a scan-to-scan diff (new / fixed / regressed
  findings, from the version store's `Scan`/`Delta`) are laid out and reachable but disabled/"coming" in v1.

---

## 8. Component inventory & states

Build these as reusable components; each ties to a token/lane.

- **`<LaneLabel>`** — the uppercase eyebrow tinted machine/narrated/human.
- **`<FindingTypeTag>`** — mono, the real `finding_type`, teal. Always visible on a finding.
- **`<SeverityChip>`** — mono `CRIT/HIGH/MED/LOW/INDET`, severity color; `INDET` is magenta (epistemic).
- **`<ProvenanceChip>` / `<ProvenanceRamp>`** — the 4-stop ramp; single chip on a fact, full ramp on a
  path with the weakest stop emphasized.
- **`<ConfidenceMeter>`** — `strict` (full/teal), `provisional` (partial/teal-ochre), `indeterminate`
  (magenta, hatched) — mono label always present.
- **`<ReachabilityBadge>`** — teal dot "reachable" / dim `○` "no path"; `n/a` for secret/config.
- **`<WallSeam>`** — the signature divider (label variants for each screen). Reduced-motion safe.
- **`<VerdictCard>`** — the below-the-Wall machine block (all mono/teal, non-interactive).
- **`<ReachabilityTrace>`** (stepper) and **`<ReachabilityGraph>`** (canvas) — share one data source.
- **`<NarratorBlock>` / `<NarratorBubble>`** — serif/violet prose + mono citation chips.
- **`<DispositionBar>`** — the human proposal control; renders a pending/inert state after action.
- **`<CollectorStream>` / `<ConvergenceHero>` / `<Funnel>`** — the Observatory set pieces.
- **`<StatStrip>`** — mono tabular figures; the v3 telemetry variant is the dormant/disabled skin.

**Required states for every data surface (design all, don't skip the unglamorous ones):**
- **Loading** — skeleton rows/cards; the Observatory shows the pipeline "in progress" per phase.
- **Empty (clean repo)** — *not* an error. "No findings — and that's a result." Show the graph is still a
  real, labeled, non-empty artifact (`node_count`/`edge_count`) + the funnel with everything suppressed.
  Empty is an invitation, in the interface's voice.
- **No-finding / suppressed** — the quiet row/section (§7 S2). Present, never hidden.
- **Indeterminate / fail-closed** — magenta, "needs evidence," explicitly *not* "safe." Copy names what
  couldn't be resolved and what collector would resolve it.
- **Error** — "Couldn't reach the scan service" / "Joern not found." State what happened and the fix, in the
  interface's voice; never a raw stack trace, never an apology.

---

## 9. Interaction & behavior rules (the Wall in code)

1. **No control anywhere writes a verdict field.** Confidence, severity, reachability, provenance,
   `finding_type` are render-only. There is no edit affordance on them — by absence, not by a disabled
   button.
2. **Disposition is a proposal.** The disposition buttons record a *proposed* human action and show a
   pending state; they never mutate the machine block. Copy says so.
3. **The narrator never asserts a verdict.** Chat and summaries describe what the query decided and cite it;
   they never phrase themselves as the decider ("the query decided…", not "I found…").
4. **`narrator_role · read-only` is always visible.** It is a permanent honesty badge.
5. **Filter/sort/search operate on findings only** — never on "what should have fired." The suppressed set is
   shown, not editable.
6. **Determinism visible:** the same scan always renders identically; nothing on screen is probabilistic
   except the clearly-labeled narration.

---

## 10. Copy & voice

- **Machine surfaces:** terse, literal, mono. Label things by the real name (`reachable_tainted_sink`,
  `FLOWS_TO`, `provenance: inferred`). No adjectives.
- **Narration:** plain, explanatory serif prose; describes the verdict and the path; **always attributes the
  decision to the query, not itself.**
- **Human controls:** active voice, sentence case, action = result. "Confirm & assign," "Accept risk,"
  "Run scan." A button that says "Run scan" produces a toast that says "Scan started."
- **Emptiness & failure are direction, not mood.** "No findings — the graph is clean for this snapshot."
  "Joern wasn't found — set `JOERN_HOME` and re-run." Errors don't apologize and are never vague.
- **The funnel is the tagline, in the product's own words:** "96% of the SCA noise removed by reachability."

---

## 11. Quality floor (non-negotiable, un-announced)

- **Responsive** to mobile: the Triage table collapses to stacked cards that *preserve the Wall grouping*
  (machine block → narrated → human, top to bottom). The Observatory hero reflows to vertical
  collectors→core→verdict.
- **Accessibility:** WCAG AA contrast in **both** themes (verify the teal/violet/amber on both surfaces —
  darken for light theme per §4.1); full keyboard operation incl. the Triage table; visible focus rings
  (2px, `--machine`); `prefers-reduced-motion` fully respected; color is never the *only* signal — every
  lane/severity/provenance also carries a mono text label.
- **Performance:** the graph canvas virtualizes / caps rendered nodes; the Triage table virtualizes long
  lists; fonts self-hosted with `font-display: swap` and correct fallbacks so the tri-voice never
  silently degrades.

---

## 12. v3 / v4 — reserved seams (designed-in, dormant)

- **Nav seats** for **Runtime (v3)** and **Intrusion (v4)** exist, disabled, labeled `soon`.
- **The Observatory telemetry strip** (events ingested / facts written per 24h) is the **v3 runtime dock** —
  present but rendered dormant (`null` → "—", disabled skin). It is where live-event throughput will land.
- **The reachability graph** is the **v4 substrate** — its edges are exactly what intrusion tracing will
  traverse. Keep edges first-class, provenance-tinted, and hoverable so the v4 "traversal-condition" overlay
  can attach later without a redesign.
- **Do not fabricate runtime data.** Dormant means visible + honest, never fake-live.

---

## 13. Build notes for Fable

- **Stack:** Next.js (App Router) + React + TypeScript. Tailwind (or CSS variables) driven entirely by the
  §4 tokens in one theme module; theme via `data-theme` + OS preference. `next/font` self-hosting the three
  faces with the specified fallbacks.
- **Data:** import `docs/design/sentry_scan.sample.json` as the seed. Model the `ScanResult`/`Finding`
  types from §6 exactly. Keep `_ui_display` separate from the real `Finding` fields in the type system so
  the Wall is enforced structurally — machine fields are `readonly`.
- **Routes:** `/` Observatory · `/triage` · `/finding/[id]` deep-dive · `/graph/[id]` · `/ask` · `/scans`
  (dormant) · disabled `/runtime` `/intrusion`.
- **Ask Sentry:** a server action with the narrate-only contract (§7 S5); behind a flag, fall back to a
  scripted transcript with the identical UI.
- **Scan lifecycle:** a mocked run state machine (resolve→inventory→dispatch→collect→verdicts) driving the
  convergence animation; wire to a real endpoint later.
- **Component-first:** build the §8 inventory as the design system, then compose screens. Ship Storybook-ish
  states (loading/empty/no-finding/indeterminate/error) for each.

---

## 14. Acceptance — how we'll know Fable nailed it

1. **The Wall is unmistakable** on every screen without reading a caption (machine mono/teal below,
   narration serif/violet above, human amber lane).
2. **The funnel lands in five seconds** on the Observatory; a stranger can say "it only fires on reachable."
3. **The deep-dive explains `provisional`** — a viewer can see *why* this finding is provisional (the
   inferred weakest edge), from the trace + provenance block alone.
4. **Real names, real shapes** — every finding shows its true `finding_type`/`verdict_query_version`; nothing
   on screen implies a field the contract lacks.
5. **The hero is the real SQLi** — `reachable_tainted_sink`, `flows=2`, cross-method, `provisional/inferred`.
6. **Nothing lets anyone decide a verdict**; disposition is visibly a proposal.
7. **Both themes pass AA; reduced-motion is fully legible; mobile preserves the Wall grouping.**
8. **v3/v4 are present, disabled, honest** — the roadmap is on the wall, the data is never faked.

---

### Appendix — source of truth pointers (for a cold Fable session)
- Product contract: `CLAUDE.md` §0 (the Wall), `README.md`, `docs/contracts/23_SCAN_FRONTDOOR_CONTROL_PLANE.md`.
- Real data shapes: `dispatch/driver.py` (`ScanResult`, `Finding`), `verdict/registry.py`, `schema/schema.json`.
- Real hero evidence: `BUILD_STATE/JAVA_TRACK_RESUME.md` (VulnerableApp cross-method SQLi, `getCarInformationLevel1/2/3`, `JdbcTemplate.query`).
- The seed payload: `docs/design/sentry_scan.sample.json`.
- The original design inspiration (Fable canvas, 5 riffs): `Sentry Narration GUI (standalone).html`.
