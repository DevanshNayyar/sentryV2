#!/usr/bin/env python3
"""
harness/orchestrate.py — the deterministic Lead Manager (the LAUNCHER, Doc 22 §9).

This is a SCRIPT, not an LLM. Scheduling, gate verification, the immutable-gate
boundary, and status are deterministic here; LLMs do ONLY the generative work
(build / review / fix) in fresh headless `claude -p` sessions, one per unit. That
keeps the build's ground truth = the gate (the Wall applied to the factory).

Per cycle:
  1. read BACKLOG.yaml (static work matrix) + STATUS.yaml (live status; this owns it,
     so BACKLOG.yaml keeps its comments).
  2. find READY units (todo + all depends_on green/approved), up to --concurrency.
  3. per unit pipeline:
       BUILDER (headless) -> git-diff PROTECTED-PATH check (enforces the immutable
       gate) -> OBJECTIVE gate run (truth) -> bounded DEBUGGER loop on red ->
       REVIEWER (different model) -> set `green` or `escalate`.
     Never fakes green. Never auto-approves (the human runs `approve`).

DEFAULT IS DRY-RUN: `plan` shows what would launch; `run --execute` actually launches.

Subcommands:
  plan                       show ready units + what would launch (no side effects)
  run --execute              launch the fleet
  status                     backlog status summary + recent events
  approve <id|track|--all>   record HUMAN approval (green -> approved)
  reset <id>                 reset a unit to todo
"""
from __future__ import annotations

import argparse
import datetime as _dt
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BUILD_STATE = ROOT / "BUILD_STATE"
BACKLOG_F = BUILD_STATE / "BACKLOG.yaml"
STATUS_F = BUILD_STATE / "STATUS.yaml"          # live status, orchestrator-owned
EVENTS_F = BUILD_STATE / "EVENTS.log"
UNITS_D = BUILD_STATE / "units"
GATES_F = ROOT / "gate_registry.yaml"
ROLES_D = ROOT / "harness" / "prompts" / "roles"
VENV_PY = ROOT / ".venv" / "bin" / "python"

# Builders/Debuggers may not touch these (the immutable-gate boundary, Doc 22 §5)
# unless the unit declares a `may_edit:` grant (the human-ratified §9 path).
PROTECTED = ("gate_registry.yaml", "tests/", "fixtures/", "schema/schema.json")
GREEN = {"green", "approved"}

_STATUS_LOCK = threading.Lock()
_EVENTS_LOCK = threading.Lock()


# --------------------------------------------------------------------------- io
def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_event(actor: str, unit: str, transition: str, detail: str = "") -> None:
    line = f"{_now()} | {actor} | {unit} | {transition} | {detail}\n"
    with _EVENTS_LOCK:
        with EVENTS_F.open("a") as fh:
            fh.write(line)


def load_yaml(path: Path, default):
    if not path.exists():
        return default
    return yaml.safe_load(path.read_text()) or default


def backlog_units() -> list[dict]:
    data = load_yaml(BACKLOG_F, {"tracks": {}})
    out = []
    for track, units in data.get("tracks", {}).items():
        for u in units:
            u = dict(u)
            u["track"] = track
            out.append(u)
    return out


def live_status() -> dict:
    return dict(load_yaml(STATUS_F, {}))


def effective_status(unit: dict, status: dict) -> str:
    return status.get(unit["id"], unit.get("status", "todo"))


def set_status(unit_id: str, new: str) -> None:
    with _STATUS_LOCK:
        s = live_status()
        s[unit_id] = new
        STATUS_F.write_text(yaml.safe_dump(s, sort_keys=True))


# ------------------------------------------------------------------------ gates
def committed_registry(cwd: Path = ROOT) -> dict:
    """The gate registry AS COMMITTED AT HEAD — never the working-tree copy.

    ROUND-2 GAP (C2): gate_index()/resolve_gate() used to read the working-tree
    gate_registry.yaml, so a gate registered only in the UNCOMMITTED working tree
    looked "objectively runnable" and got auto-run — the 2026-07-01 auto-green.
    Registering a gate is a committed human act (§2 extension procedure), so read
    `git show HEAD:gate_registry.yaml`: a gate present only in the working tree is
    absent here, and its unit falls through to needs-human (never auto-run)."""
    r = subprocess.run(["git", "show", "HEAD:gate_registry.yaml"],
                       cwd=str(cwd), capture_output=True, text=True)
    if r.returncode != 0:
        return {"gates": []}                  # not committed at HEAD -> nothing runnable
    return yaml.safe_load(r.stdout) or {"gates": []}


def gate_index(cwd: Path = ROOT) -> dict:
    data = committed_registry(cwd)
    idx = {}
    for g in data.get("gates", []):
        idx[g["id"]] = {"selector": g.get("selector"),
                        "needs_db": not g.get("runs_without_db", False)}
    return idx


def resolve_gate(gate_id: str, idx: dict) -> dict | None:
    # backlog marks gates it CREATES as "G-... (new)"; strip the marker.
    clean = gate_id.replace("(new)", "").strip()
    return idx.get(clean)


def run_gate(selector: str, cwd: Path, nodb: bool) -> tuple[bool, str]:
    py = str(VENV_PY) if VENV_PY.exists() else sys.executable
    args = [py, "-m", "pytest", *shlex.split(selector), "-q"]
    if nodb:
        args += ["-m", "not neo4j"]
    r = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


# ---------------------------------------------------------------------- prompts
CONTROL_PLANE_ADDENDUM = """

--- CONTROL-PLANE TRACK (Doc 23) — additional binding context ---
This unit is part of the scan front door, NOT the Doc-21 data plane. Read:
  * docs/contracts/23_SCAN_FRONTDOOR_CONTROL_PLANE.md  (§7 capsule first, then §3–§6)
  * docs/superpowers/plans/2026-07-04-control-plane.md  (your unit's per-gate design)
Seam A (bind, DON'T reimplement): the front door ORCHESTRATES the existing, approved
collectors (collectors/joern_adapter.py, dependency_collector.py, correlate.py via
framework.py emit_node/emit_edge) under ONE scan_id. Do NOT build a shadow pipeline that
fabricates its own facts — G-CP-CORRELATE-MIN now spies the real collectors and will go RED
on a shadow. Seam B: verdicts run through verdict/registry.py (the hub), never imported ad
hoc. The Wall is unchanged: L0 inventory = deterministic tool facts; L1 dispatch only CHOOSES
collectors; L5 Cypher is the only decider — you never write a verdict or a fact-by-judgment.
Cadence: build to green only. NEVER mark approved, NEVER self-approve, NEVER fake green.
"""


CATALOG_BREADTH_ADDENDUM = """

--- CATALOG-BREADTH TRACK (detection-knowledge breadth) — additional binding context ---
Read: docs/superpowers/plans/2026-07-06-catalog-breadth.md (your unit's recipe) and
docs/superpowers/specs/2026-07-06-multi-language-detection-blueprint.md (why).
You are adding DATA (FQN strings + an arg index / small arg-predicate), NOT engine logic.
Your ONLY writable path is dispatch/catalog_data/. The fixtures + the both-polarity gate for
your unit ALREADY EXIST and the gate is RED because the catalog entry is missing — make the
VULNERABLE captured export FIRE and keep the SAFE export SILENT purely by adding entries under
dispatch/catalog_data/ (a new *_sinks.py / *_taint.py, wired into catalog_data/sinks.py or
catalog_data/taint.py via one import + one merge key). If your unit seems to require editing
dispatch/driver.py, verdict/*.py, or dispatch/{sink,taint}_catalog.py, STOP and escalate —
that means the class does not fit the existing engine and needs a human design decision
(blueprint §5). If the frontend did not resolve method_full_name from the tiny fixture, key
your entry on the call-site-regex callee (the bare written symbol from the fixture's code),
never a fabricated resolved symbol. The Wall is unchanged: the catalog decides danger, the
Cypher verdict decides FIRE/SILENT — you never write a verdict or a fact. Cadence: build to
green only. NEVER mark approved, NEVER self-approve, NEVER fake green, NEVER weaken the gate.
"""


def compose(role: str, unit: dict, cfg) -> str:
    tmpl = (ROLES_D / f"{role}.tmpl.md").read_text()
    out = tmpl.format(unit_id=unit["id"], track=unit["track"], desc=unit["desc"],
                      gate_id=unit["gate"], build_state=str(BUILD_STATE))
    if unit["track"] == "control_plane":
        out += CONTROL_PLANE_ADDENDUM
    if unit["track"] == "catalog_breadth":
        out += CATALOG_BREADTH_ADDENDUM
    return out


def launch(model: str, prompt: str, cfg, cwd: Path) -> tuple[int, str]:
    """Launch one fresh headless `claude -p` session. Fresh session = no bloat."""
    cmd = ["claude", "-p", "--model", model,
           "--effort", cfg.effort,
           "--max-turns", str(cfg.max_turns),
           "--permission-mode", cfg.permission_mode]
    try:
        r = subprocess.run(cmd, input=prompt, text=True, cwd=str(cwd),
                           capture_output=True, timeout=cfg.timeout)
        return r.returncode, (r.stdout + r.stderr)
    except FileNotFoundError:
        return 127, "claude CLI not found on PATH"
    except subprocess.TimeoutExpired:
        return 124, "agent session timed out"


# ------------------------------------------------------------------ git / paths
def git_dirty(cwd: Path) -> set[str]:
    r = subprocess.run(["git", "status", "--porcelain"], cwd=str(cwd),
                       capture_output=True, text=True)
    return {ln[3:].strip() for ln in r.stdout.splitlines() if ln.strip()}


def protected_violations(changed: set[str], may_edit: list[str]) -> list[str]:
    bad = []
    for p in changed:
        if any(p.startswith(pre) for pre in PROTECTED) and \
           not any(p.startswith(a) for a in may_edit):
            bad.append(p)
    return bad


def protected_dirty(cwd: Path, may_edit: list[str]) -> list[str]:
    """Protected paths that differ from COMMITTED HEAD (the immutable-gate guard).

    ROUND-2 GAP (C1): run_unit() used `git_dirty(cwd) - before`, where `before`
    was snapshotted AFTER the unit started. A protected path already dirty (e.g. a
    pre-staged gate_registry.yaml registration) sat in `before`, so the delta
    subtracted it out and it was NEVER flagged. `git_dirty(cwd)` is already the
    full working-tree diff vs committed HEAD, so checking the WHOLE dirty set (no
    windowing) makes committed HEAD the baseline and unmasks the pre-staged tamper.
    The human-ratified `may_edit` grant path is unchanged (still filtered here)."""
    return protected_violations(git_dirty(cwd), may_edit)


def append_unit(unit_id: str, section: str, body: str) -> None:
    f = UNITS_D / f"{unit_id}.md"
    with f.open("a") as fh:
        fh.write(f"\n## [orchestrator] {section} @ {_now()}\n{body}\n")


def read_verdict(unit_id: str) -> str:
    f = UNITS_D / f"{unit_id}.verdict"
    if not f.exists():
        return "REJECT"                      # fail closed: no verdict == not accepted
    return f.read_text().strip().splitlines()[0].strip().upper()


# -------------------------------------------------------------- worktree (opt-in)
def prepare_workspace(unit_id: str, cfg) -> tuple[Path, str | None]:
    if cfg.isolation != "worktree":
        return ROOT, None
    path = ROOT / ".worktrees" / unit_id
    branch = f"unit/{unit_id}"
    if not path.exists():
        subprocess.run(["git", "worktree", "add", "-b", branch, str(path), "HEAD"],
                       cwd=str(ROOT), capture_output=True, text=True)
    return path, branch


def merge_branch(branch: str) -> bool:
    r = subprocess.run(["git", "merge", "--no-ff", "--no-edit", branch],
                       cwd=str(ROOT), capture_output=True, text=True)
    if r.returncode != 0:
        subprocess.run(["git", "merge", "--abort"], cwd=str(ROOT),
                       capture_output=True, text=True)
        return False
    return True


# ------------------------------------------------------------ track regression
def track_regression(unit: dict, gidx: dict, cwd: Path, cfg) -> list[str]:
    """Re-run the gates of already-green units in THIS unit's track (gap: shared-file
    spine units can clobber a prior unit's code — e.g. control_plane units 1/4/7/8 all
    edit dispatch/driver.py — and the orchestrator otherwise runs ONLY the current unit's
    own gate, so a regression in a prior unit goes uncaught until much later). Returns the
    list of regressed gate ids (empty == clean). Scoped to the SAME track to stay cheap;
    skips gates not objectively runnable here (new/unregistered, or needs-db without
    --neo4j) — those simply can't be regression-checked in this environment."""
    status = live_status()
    regressed = []
    for u in backlog_units():
        if u["track"] != unit["track"] or u["id"] == unit["id"]:
            continue
        if effective_status(u, status) not in GREEN:
            continue
        g = resolve_gate(u["gate"], gidx)
        if g is None or g["selector"] is None or (g["needs_db"] and not cfg.neo4j):
            continue
        ok, _ = run_gate(g["selector"], cwd, nodb=not g["needs_db"])
        if not ok:
            regressed.append(u["gate"])
    return regressed


# --------------------------------------------------------------- the unit loop
def run_unit(unit: dict, cfg, gidx: dict) -> None:
    uid = unit["id"]
    may_edit = unit.get("may_edit", [])

    # Skip a unit whose gate is not objectively runnable here (new/unregistered, or needs-db
    # without --neo4j) BEFORE spending a builder session: an UNARMED unit (gate + fixtures not yet
    # authored, tagged "(new)") parks needs-human without burning an opus session.
    gate = resolve_gate(unit["gate"], gidx)
    if gate is None or gate["selector"] is None or (gate["needs_db"] and not cfg.neo4j):
        set_status(uid, "needs-human")
        log_event("orchestrator", uid, "todo->needs-human",
                  f"gate '{unit['gate']}' not objectively runnable here (new or needs infra)")
        return

    set_status(uid, "building")
    log_event("orchestrator", uid, "todo->building", f"builder={cfg.builder_model}")
    (UNITS_D / f"{uid}.md").touch()

    cwd, branch = prepare_workspace(uid, cfg)

    rc, out = launch(cfg.builder_model, compose("builder", unit, cfg), cfg, cwd)
    append_unit(uid, f"builder rc={rc}", out[-2000:])
    if rc in (124, 127):
        set_status(uid, "escalate"); log_event("orchestrator", uid, "building->escalate", out[:120]); return

    # baseline is committed HEAD (round-2 gap): no pre-builder `before` window to
    # subtract, so a protected path pre-staged BEFORE the unit ran is still caught.
    viol = protected_dirty(cwd, may_edit)
    if viol:
        set_status(uid, "escalate")
        log_event("orchestrator", uid, "building->escalate", f"PROTECTED-PATH violation {viol}")
        return

    ok, gout = run_gate(gate["selector"], cwd, nodb=not gate["needs_db"])
    tries = 0
    while not ok and tries < cfg.max_debug:
        tries += 1
        launch(cfg.builder_model, compose("debugger", unit, cfg), cfg, cwd)
        # re-check protected paths after each debug pass (same HEAD baseline)
        if protected_dirty(cwd, may_edit):
            set_status(uid, "escalate"); log_event("orchestrator", uid, "debug->escalate", "protected-path violation"); return
        ok, gout = run_gate(gate["selector"], cwd, nodb=not gate["needs_db"])
    append_unit(uid, f"objective gate {unit['gate']} pass={ok} (debug loops={tries})", gout[-1500:])
    if not ok:
        set_status(uid, "escalate"); log_event("orchestrator", uid, "building->escalate", f"gate RED after {tries} debug loops"); return

    # gap #1 — shared-file clobber: this unit's own gate is green, but building it must
    # not have regressed a prior GREEN unit in the same track. Re-run those gates before
    # we spend a reviewer or mark green; a regression escalates for a human.
    regressed = track_regression(unit, gidx, cwd, cfg)
    if regressed:
        set_status(uid, "escalate")
        log_event("orchestrator", uid, "building->escalate", f"REGRESSION {regressed} went RED while building {uid}")
        append_unit(uid, "track regression", f"prior-green gates now RED: {regressed}")
        return

    launch(cfg.reviewer_model, compose("reviewer", unit, cfg), cfg, cwd)
    verdict = read_verdict(uid)
    if verdict != "ACCEPT":
        set_status(uid, "escalate"); log_event("orchestrator", uid, "review->escalate", f"reviewer {verdict}"); return

    if branch and cfg.auto_merge and not merge_branch(branch):
        set_status(uid, "escalate"); log_event("orchestrator", uid, "review->escalate", "merge conflict"); return

    set_status(uid, "green")
    log_event("orchestrator", uid, "review->green",
              f"gate {unit['gate']} GREEN + reviewer ACCEPT (reviewer={cfg.reviewer_model})")


# ------------------------------------------------------------------- scheduling
def ready(units: list[dict], status: dict, in_flight: set[str]) -> list[dict]:
    done = {u["id"] for u in units if effective_status(u, status) in GREEN}
    out = []
    for u in units:
        if u["id"] in in_flight:
            continue
        if effective_status(u, status) != "todo":
            continue
        if all(dep in done for dep in u.get("depends_on", [])):
            out.append(u)
    return out


def cmd_plan(cfg) -> int:
    units = backlog_units(); status = live_status(); gidx = gate_index()
    rus = ready(units, status, set())
    print(f"# PLAN — {len(units)} units total; {len(rus)} READY to launch now\n")
    if shutil.which("claude") is None:
        print("!! 'claude' CLI not found on PATH — `run` cannot launch agents.\n")
    for u in rus:
        g = resolve_gate(u["gate"], gidx)
        runnable = "objective" if (g and g["selector"] and not (g["needs_db"] and not cfg.neo4j)) else "NOT auto-verifiable (new/needs-infra) -> would escalate to human"
        print(f"  {u['id']:<26} track={u['track']:<18} gate={u['gate']:<28} [{runnable}]")
    blocked = [u for u in units if effective_status(u, status) == "todo" and u not in rus]
    print(f"\n  ({len(blocked)} more units blocked on dependencies)")
    print(f"\nwould launch: builder={cfg.builder_model} reviewer={cfg.reviewer_model} "
          f"concurrency={cfg.concurrency} isolation={cfg.isolation} perm={cfg.permission_mode}")
    print("this is a DRY RUN. add:  run --execute   to actually launch.")
    return 0


def cmd_run(cfg) -> int:
    if not cfg.execute:
        print("refusing to launch without --execute (safety). showing plan instead:\n")
        return cmd_plan(cfg)
    if shutil.which("claude") is None:
        print("ERROR: 'claude' CLI not found on PATH."); return 2
    from concurrent.futures import ThreadPoolExecutor
    import time
    in_flight: set[str] = set()
    launched_total = 0
    idle_secs = 0
    log_event("orchestrator", "-", "fleet-launched",
              f"builder={cfg.builder_model} reviewer={cfg.reviewer_model} conc={cfg.concurrency} "
              f"iso={cfg.isolation} arm_wait={cfg.arm_wait}m")
    with ThreadPoolExecutor(max_workers=cfg.concurrency) as ex:
        futures = {}
        while True:
            gidx = gate_index()                       # re-read each pass: pick up gates armed mid-run
            status = live_status()
            units = backlog_units()
            # pause boundary (template-first): stop scheduling new tracks past the paused one
            candidates = [u for u in ready(units, status, in_flight)
                   if not (cfg.pause_after_track and u["track"] != cfg.pause_after_track
                           and any(effective_status(x, status) not in GREEN
                                   for x in units if x["track"] == cfg.pause_after_track))]

            def _armed(u):
                g = resolve_gate(u["gate"], gidx)
                return g is not None and g["selector"] is not None and not (g["needs_db"] and not cfg.neo4j)

            # pipeline (--arm-wait > 0): only launch ARMED units; leave the rest todo and poll for a
            # human to arm them. Default (0): launch everything ready — an unarmed unit then parks
            # needs-human inside run_unit (the normal escalate-to-human path).
            waiting = [u for u in candidates if not _armed(u)] if cfg.arm_wait > 0 else []
            rus = [u for u in candidates if _armed(u)] if cfg.arm_wait > 0 else candidates
            for u in rus:
                if launched_total >= cfg.limit:
                    break
                in_flight.add(u["id"]); launched_total += 1
                futures[ex.submit(run_unit, u, cfg, gidx)] = u["id"]

            done = [f for f in futures if f.done()]
            for f in done:
                uid = futures.pop(f); in_flight.discard(uid)
                exc = f.exception()
                if exc:
                    set_status(uid, "escalate"); log_event("orchestrator", uid, "error", repr(exc))
            if done:
                idle_secs = 0
                continue
            if futures:                               # work still in flight — wait for it
                idle_secs = 0; time.sleep(2); continue
            # nothing running and nothing finished this pass
            if waiting and launched_total < cfg.limit:  # pipeline: wait for the human to arm the next
                if idle_secs == 0:
                    print(f"[arm-wait] idle — {len(waiting)} unit(s) not yet armed: "
                          f"{[u['id'] for u in waiting]}")
                time.sleep(15); idle_secs += 15
                if idle_secs >= cfg.arm_wait * 60:
                    print(f"[arm-wait] no unit armed in {cfg.arm_wait} min — stopping.")
                    break
                continue
            break
    green = [u["id"] for u in backlog_units() if effective_status(u, live_status()) == "green"]
    esc = [u["id"] for u in backlog_units() if effective_status(u, live_status()) in ("escalate", "needs-human")]
    print(f"\nrun complete. GREEN (awaiting your approval): {green}")
    print(f"ESCALATED (need you): {esc}")
    print("review units in BUILD_STATE/units/, then:  approve <id>   (or reset <id> to retry)")
    return 0


def cmd_status(cfg) -> int:
    units = backlog_units(); status = live_status()
    from collections import Counter
    c = Counter(effective_status(u, status) for u in units)
    print("# STATUS", dict(c))
    for u in units:
        st = effective_status(u, status)
        if st != "todo":
            print(f"  {st:<12} {u['id']}")
    if EVENTS_F.exists():
        print("\n# recent events")
        for ln in EVENTS_F.read_text().splitlines()[-12:]:
            print("  " + ln)
    return 0


def cmd_approve(cfg) -> int:
    units = backlog_units(); status = live_status()
    targets = []
    for u in units:
        if effective_status(u, status) != "green":
            continue
        if cfg.all or u["id"] == cfg.target or u["track"] == cfg.target:
            targets.append(u["id"])
    for uid in targets:
        set_status(uid, "approved"); log_event("human", uid, "green->approved", "human approval")
    print(f"approved: {targets or '(none — only green units can be approved)'}")
    return 0


def cmd_reset(cfg) -> int:
    set_status(cfg.target, "todo"); log_event("human", cfg.target, "reset->todo", "manual reset")
    print(f"reset {cfg.target} -> todo"); return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Sentry v2 build-fleet orchestrator (Doc 22).")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--builder-model", default="claude-opus-4-8")
        sp.add_argument("--reviewer-model", default="claude-opus-4-8")  # fresh instance = independent check (see note)
        sp.add_argument("--effort", default="xhigh",
                        help="reasoning effort for EVERY headless session (builder/debugger/reviewer)")
        sp.add_argument("--concurrency", type=int, default=1)  # safe default; raise with --isolation worktree
        sp.add_argument("--max-turns", type=int, default=40)
        sp.add_argument("--max-debug", type=int, default=2)
        sp.add_argument("--timeout", type=int, default=1800)
        sp.add_argument("--permission-mode", default="acceptEdits",
                        help="acceptEdits (default) | bypassPermissions (full autonomy — needs a sandbox/worktree)")
        sp.add_argument("--isolation", choices=["shared", "worktree"], default="shared")
        sp.add_argument("--auto-merge", action="store_true", help="worktree mode: merge a unit branch on green")
        sp.add_argument("--pause-after-track", default="spine",
                        help="hold non-spine tracks until this track is fully green (template-first). '' to disable")
        sp.add_argument("--neo4j", action="store_true", help="allow graph gates (needs infra up)")
        sp.add_argument("--limit", type=int, default=1000, help="max units to launch this run")
        sp.add_argument("--arm-wait", type=int, default=0,
                        help="pipeline: minutes to keep polling for units a human is still arming "
                             "(0=off; an unarmed unit then escalates needs-human instead of waiting)")

    sp = sub.add_parser("plan"); common(sp)
    sp = sub.add_parser("run"); common(sp); sp.add_argument("--execute", action="store_true")
    sp = sub.add_parser("status"); common(sp)
    sp = sub.add_parser("approve"); common(sp)
    sp.add_argument("target", nargs="?", default=""); sp.add_argument("--all", action="store_true")
    sp = sub.add_parser("reset"); common(sp); sp.add_argument("target")
    return p


def main(argv: list[str]) -> int:
    cfg = build_parser().parse_args(argv)
    UNITS_D.mkdir(parents=True, exist_ok=True)
    return {"plan": cmd_plan, "run": cmd_run, "status": cmd_status,
            "approve": cmd_approve, "reset": cmd_reset}[cfg.cmd](cfg)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
