"""``python -m service`` — start the scan service on the configured bind (localhost by default).

Equivalent to ``uvicorn service.app:app --host $SENTRY_SVC_HOST --port $SENTRY_SVC_PORT``.
"""
from __future__ import annotations

import uvicorn

from service.config import Settings


def main() -> None:
    s = Settings.from_env()
    uvicorn.run("service.app:app", host=s.host, port=s.port, log_level="info")


if __name__ == "__main__":
    main()
