def handle(request, cursor):
    q = "SELECT 1"
    cursor.execute(q)   # constant query -> safe
