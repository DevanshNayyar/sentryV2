def handle(request):
    p = request.get("path")
    open(p)   # path traversal: tainted path reaches open
