from datetime import datetime, timezone

from fastapi import Request


def runtime(request: Request):
    return request.app.state.runtime


def now():
    return datetime.now(timezone.utc).isoformat()
