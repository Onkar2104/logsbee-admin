"""Safe failures, bounded JSON and credential-free telemetry."""

import json
import logging
import traceback
from datetime import UTC, datetime
from time import perf_counter
from typing import Any
from uuid import UUID

from starlette.responses import JSONResponse

from app.catalog import ERROR
from app.config import Settings
from app.dto import Failure, Issue


class Problem(Exception):
    def __init__(self, code: str, errors: list[Issue] | None = None):
        self.code = code
        self.status, self.message = ERROR[code]
        self.errors = errors or []

    def response(self, rid: UUID) -> JSONResponse:
        body = Failure(code=self.code, message=self.message, errors=self.errors, request_id=rid)
        headers = {}
        if self.status == 429:
            headers["Retry-After"] = "60"
        if self.status == 401:
            headers["WWW-Authenticate"] = 'AdminSession realm="LogsBee"'
        return JSONResponse(body.model_dump(mode="json"), self.status, headers=headers)


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError
        result[k] = v
    return result


def document(content: bytes) -> dict[str, Any]:
    result = json.loads(content.decode("utf8"), object_pairs_hook=unique)
    if not isinstance(result, dict):
        raise TypeError
    return result


def event(
    settings: Settings,
    rid: UUID,
    method: str,
    endpoint: str,
    start: float,
    status: int,
    upstream: bool = False,
    failure: Exception | None = None,
) -> None:
    if not settings.enable_request_logging and status < 400:
        return
    duration = round((perf_counter() - start) * 1000, 3)
    level = (
        logging.ERROR
        if status >= 500
        else logging.WARNING
        if status >= 400 or duration >= settings.slow_request_threshold_ms
        else logging.INFO
    )
    record: dict[str, object] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": logging.getLevelName(level),
        "service": "admin",
        "environment": settings.environment,
        "module": "clients" if upstream else "api",
        "event": "owner_response" if upstream else "request",
        "message": "Administrative request finished.",
        "request_id": str(rid),
        "method": method if method in {"GET", "POST", "PUT", "PATCH", "OPTIONS"} else "other",
        "endpoint": endpoint,
        "upstream_service": "user" if upstream else None,
        "status": status,
        "duration_ms": duration,
    }
    if failure is not None:
        record.update(
            exception_type=type(failure).__name__,
            stack=[
                f"{frame.name}:{frame.lineno}"
                for frame in traceback.extract_tb(failure.__traceback__, limit=-12)
            ],
        )
    logging.getLogger("admin.events").log(level, json.dumps(record, separators=(",", ":")))
