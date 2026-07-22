import hashlib


def handle(data):
    return hashlib.md5(data).hexdigest()   # SINK: MD5 is a broken hash (weak crypto) -> FIRES
