import yaml

def handler(data):
    return yaml.safe_load(data)
