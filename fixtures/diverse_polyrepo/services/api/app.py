"""Python service (fixture). Exposed Flask handler -> a yaml.load sink (arg-safe here)."""
import yaml
from flask import Flask, request

app = Flask(__name__)


@app.route("/load", methods=["POST"])
def load():
    # SafeLoader -> not a dangerous sink (arg-safety predicate passes)
    return yaml.load(request.data, Loader=yaml.SafeLoader)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
