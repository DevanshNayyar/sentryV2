"""Live monitor: tails scan_events.jsonl and pretty-prints each stage event as it lands."""
import json
import sys
import time

path = sys.argv[1] if len(sys.argv) > 1 else "scan_events.jsonl"

print(f"watching {path} ... (ctrl-c to stop)\n")
with open(path, "a"):
    pass  # ensure it exists

with open(path, "r") as fh:
    fh.seek(0, 2)  # start at end, only show new events from here
    while True:
        line = fh.readline()
        if not line:
            time.sleep(0.3)
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        status = ev.pop("status", "?")
        stage = ev.pop("stage", "?")
        ts = ev.pop("ts", "")
        marker = {"start": "…", "ok": "OK ", "fail": "FAIL", "done": "DONE"}.get(status, status)
        extra = " ".join(f"{k}={v}" for k, v in ev.items() if k != "trace")
        line_out = f"[{ts}] {marker:<5} {stage:<22} {extra}"
        print(line_out)
        if status == "fail" and "trace" in ev:
            print("---- traceback ----")
            print(ev["trace"])
            print("-------------------")
