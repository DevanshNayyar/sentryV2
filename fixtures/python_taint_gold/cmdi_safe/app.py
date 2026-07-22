import os


def handle(request):
    cmd = request.get("cmd")   # source read but NOT used in the command (no flow to the sink)
    os.system("/bin/true")     # constant in the dangerous arg -> must stay SILENT
