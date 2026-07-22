import yaml

def handler(data):
    return yaml.load(data)  # nosec-free: real sink
