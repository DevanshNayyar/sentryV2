# Sentry v2 demo

A tight, screen-recordable walkthrough. Target length: three to four minutes. The story is simple:
the engine finds a real vulnerability and proves it, then a polished interaction plane makes the
result explorable. Everything below is a real command with real output. Nothing is staged.

## The 30-second pitch (say this at the top)

Sentry v2 parses a codebase into a graph, writes only facts into it, and lets deterministic queries
decide findings. A language model helps collect and narrates results, but never decides a verdict.
The payoff: a finding you can trust, backed by a graph query and a passing both-polarity test.

## Pre-flight (do this before you hit record)

Run these once so nothing stalls or fails on camera.

```bash
cd ~/Documents/sentryV2

# 1. Warm Joern so the recorded scan is faster (first JVM start is the slow part).
./sentry scan ./VulnerableApp-master > /tmp/warm.json 2>/dev/null ; echo "warm done"

# 2. Start the scan service (leave it running in its own terminal tab).
.venv/bin/python -m pip install -r service/requirements.txt   # first time only
.venv/bin/python -m service        # http://127.0.0.1:8000

# 3. Start the UI (leave it running in another tab).
cd sentry-ui && npm install && npm run dev   # http://localhost:3000

# 4. Confirm both are up (should print 200 and the scans page HTML title).
curl -s -o /dev/null -w "service:%{http_code}\n" http://127.0.0.1:8000/
curl -s -o /dev/null -w "ui:%{http_code}\n"      http://localhost:3000/scans
```

Also: bump terminal font size, clear the scrollback, put the browser on `http://localhost:3000/scans`
in a clean window, and turn off system notifications.

## Segment 1: the engine is real (terminal, about 45 seconds)

Run the scan on OWASP VulnerableApp and pretty-print the findings.

```bash
./sentry scan ./VulnerableApp-master | python3 scripts/show_findings.py
```

If your system `python3` lacks the scan dependencies, run the scan through the project venv instead:
`.venv/bin/python sentry scan ./VulnerableApp-master | python3 scripts/show_findings.py`.

Expected output (verified this build):

```
graph: 14575 nodes, 19188 edges
findings: 2

[reachable_dangerous_sink] conf=provisional
  sink:   Cipher.getInstance
  method: EncryptionUtils.encrypt

[reachable_tainted_sink] conf=provisional
  sink:   this.applicationJdbcTemplate.query
  method: BlindSQLInjectionVulnerability.getCarInformationLevel1
```

What to say while it runs and when the result lands:

- The scan builds a real code property graph (14k nodes) and runs the verdicts in memory, no database
  needed.
- One finding is a SQL injection: request input reaches a JDBC query across the controller and service
  layers. This is a proven data-flow path, not a pattern match, so it comes with the exact sink call
  and the enclosing method as evidence.
- The other is weak cryptography reached in real code (`Cipher.getInstance` in `EncryptionUtils`).

Timing note: the scan takes roughly one to a few minutes depending on the machine. Either narrate the
architecture while it runs, or record it and trim the wait in editing. The pre-flight warm-up makes
this run noticeably faster than a cold start.

## Segment 2: the interaction plane (browser walkthrough, about two minutes)

This is the visual centerpiece. The UI talks only to the local scan service through a same-origin
route, and renders live scans plus a seeded reference dataset for the richer views.

Suggested click path on `http://localhost:3000`:

1. **Scans** (`/scans`): the landing view. Point out the scan-to-scan diff concept (new, fixed,
   regressed findings).
2. **Finding detail** (`/finding`): open a finding. Highlight that every finding shows its evidence,
   provenance, and confidence, the same fields the CLI printed. This is the Wall made visible: the UI
   only renders what the verdict produced.
3. **Graph** (`/graph`): show the code graph view. This is the same structure the verdicts query.
4. **Triage** (`/triage`) and **System** (`/system`): show the workflow and the system observatory for
   visual completeness.
5. **Ask** (`/ask`): the narration surface, where the model explains a finding after the verdict has
   concluded, never before.

If you want a live scan inside the UI, paste a small public GitHub URL into the scan box and let it
run. Keep this optional: a live browser scan clones and parses the repo, so it takes as long as a CLI
scan. For a smooth recording, lead with the seeded views and treat a live UI scan as a bonus.

## Segment 3: the honest frontier (about 30 seconds, optional but strong)

This segment shows judgment, which recruiters notice.

- On OWASP NodeGoat, the deterministic catalog alone found nothing, because that app's vulnerabilities
  use request shapes and sinks the catalog does not yet enumerate.
- A read-only graph-query agent, reading the same graph, found 13 of 15 documented vulnerabilities at
  zero false positives.
- That is the roadmap: a hybrid that keeps the deterministic engine as the trusted floor and adds an
  agent for recall, with independent verification before anything is promoted. See the README roadmap.

Close on the one-liner: deterministic where it must be trusted, agent-driven where it must be broad.

## Fallbacks and gotchas

- **Scan feels too long on camera.** Pre-run it (pre-flight step 1), then in the recording run it again
  and cut the dead time, or narrate over it.
- **Port already in use.** Service is `127.0.0.1:8000`, UI is `localhost:3000`. Free the port or set
  `SENTRY_SVC_PORT` for the service. The UI reads `SERVICE_URL` (default `http://127.0.0.1:8000`) if
  you move the service.
- **UI shows a live scan with fewer panels than the seeded views.** That is intentional and honest: a
  live scan only renders the fields it actually produced. Mention it as a feature, not a gap.
- **Joern not found.** Set `JOERN_HOME`, or ensure `~/joern/joern-cli/bin` exists. The scan needs Joern
  but no database.

## Reset between takes

```bash
rm -f /tmp/warm.json
# service and UI can stay up across takes; just reload the browser tab
```
