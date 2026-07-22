import os


# NOTE (blueprint §4/§5a): the taint SOURCE is written as a SINGLE-LEVEL call `request.get(...)`.
# pythonsrc's DDG collapses one-level `obj.method()` calls into FLOWS_TO, but NOT the multi-level
# `request.args.get()` chain idiomatic to Flask/Django (a known collectors/joern_adapter
# collapse_flows gap, tracked separately). This fixture proves the taint MACHINERY end-to-end for
# Python with a connecting source; realistic multi-level web sources need the engine follow-up.
def handle(request):
    cmd = request.get("cmd")   # SOURCE: attacker-controlled request value (single-level call)
    os.system(cmd)             # SINK: os.system — tainted command string reaches arg 1
