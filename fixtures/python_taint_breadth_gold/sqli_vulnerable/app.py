def handle(request, cursor):
    q = request.get("q")
    cursor.execute(q)   # SQLi: tainted query reaches execute
