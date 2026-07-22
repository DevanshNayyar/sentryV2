import hashlib


def handle(data):
    return hashlib.sha256(data).hexdigest()   # SHA-256 is strong / uncatalogued -> SILENT
