"""Validate the browser boundary before contacting any service."""

import hmac
import re
import time
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Any
from uuid import UUID

from fastapi import Request
from pydantic import ValidationError
from starlette.responses import Response

from app import dto
from app.catalog import FIELDS, Operation
from app.common import Problem, document
from app.config import Settings

ACCESS = "__Host-admin-access"
REFRESH = "__Host-admin-refresh"
CSRF = "__Host-admin-csrf"
STEP = "__Host-admin-step"
FLOW = "__Host-admin-flow"
BROWSER = "__Host-admin-browser"
NAMES = (ACCESS, REFRESH, CSRF, STEP, FLOW, BROWSER)
ENV = "X-LogsBee-Environment"
SERVICE = "X-LogsBee-Service"
SESSION = {ACCESS, REFRESH, CSRF}
AUTH_COOKIES = {
    "/auth/csrf": {CSRF, BROWSER},
    "/auth/login": {FLOW, BROWSER},
    "/auth/mfa/start": {FLOW, BROWSER},
    "/auth/step-up": {FLOW},
    "/auth/verify": {FLOW, *SESSION},
    "/auth/step-up/verify": {STEP, FLOW},
    "/auth/refresh": SESSION,
    "/environments/switch": SESSION,
}
CLEAR = {"/auth/logout", "/auth/mfa/confirm", "/auth/mfa/recovery-codes/regenerate"}
TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,4096}")
BAD = "UPSTREAM_INVALID_RESPONSE"


class Limiter:
    """Worker-local protection. Owner's distributed factor locks are authoritative."""

    def __init__(self, settings: Settings):
        self.key = settings.source_key.get_secret_value().encode()
        self.limit = settings.rate_per_minute
        self.rows: dict[str, int] = {}
        self.window = -1

    def apply(self, request: Request) -> str:
        if request.client is None:
            raise Problem("ORIGIN_DENIED")
        peer = ip_address(request.client.host).packed
        source = hmac.digest(self.key, peer, "sha256").hex()
        minute = int(time.monotonic() // 60)
        if minute != self.window:
            self.rows.clear()
            self.window = minute
        key = source + ("auth" if "/auth/" in request.url.path else "api")
        count = self.rows.get(key, 0)
        if count >= self.limit or (not count and len(self.rows) >= 16384):
            raise Problem("RATE_LIMIT_EXCEEDED")
        self.rows[key] = count + 1
        return source


def credential(name: str, value: str) -> bool:
    return bool(TOKEN.fullmatch(value)) and (name != STEP or canonical_id(value))


def canonical_id(value: str) -> bool:
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def credentials(raw: str) -> dict[str, str]:
    cookies = {}
    for part in raw.split(";"):
        key, _, value = part.strip().partition("=")
        if key in NAMES:
            if key in cookies or not credential(key, value):
                raise Problem("INVALID_REQUEST")
            cookies[key] = value
    return cookies


def translate(
    lines: list[str], op: Operation, code: str, payload: Any
) -> dict[str, tuple[str, int]]:
    expected = AUTH_COOKIES.get(op.path, set())
    if code == "ADMIN_LOGIN_SUCCESS" or op.path in {"/auth/refresh", "/environments/switch"}:
        required = SESSION
    elif code == "ADMIN_REAUTHENTICATED":
        required = {STEP}
    elif code == "ADMIN_OTP_REQUIRED":
        required = {FLOW}
    elif op.path == "/auth/csrf":
        required = {BROWSER, CSRF}
    else:
        required = set()
    output: dict[str, tuple[str, int]] = {}
    for line in lines:
        pair, *attrs = line.split(";")
        name, _, value = pair.partition("=")
        if value == '""':
            value = ""
        if name not in NAMES:
            continue
        options = {k.lower(): v for k, _, v in (x.strip().partition("=") for x in attrs)}
        age = options.get("max-age", "")
        if (
            name in output
            or len(options) != len(attrs)
            or options.get("path") != "/"
            or options.get("samesite", "").lower() != "strict"
            or "secure" not in options
            or "httponly" not in options
            or "domain" in options
            or not re.fullmatch("[0-9]{1,5}", age)
        ):
            raise Problem(BAD)
        if value:
            if (
                name not in expected
                or not credential(name, value)
                or not 0
                < int(age)
                <= {ACCESS: 600, STEP: 300, FLOW: 600, BROWSER: 600}.get(name, 28800)
            ):
                raise Problem(BAD)
        elif age != "0":
            raise Problem(BAD)
        output[name] = (value, int(age))
    if required != {k for k, v in output.items() if v[0]}:
        raise Problem(BAD)
    if isinstance(payload, dto.Csrf) and output[CSRF][0] != payload.csrf_token:
        raise Problem(BAD)
    return output


def clear(response: Response) -> None:
    for name in NAMES:
        response.delete_cookie(name, secure=True, httponly=True, samesite="strict")


@dataclass(frozen=True, repr=False)
class Browser:
    rid: UUID
    cookies: dict[str, str]
    headers: dict[str, str]
    body: bytes | None
    params: dict[str, str]
    identifier: str = ""


def inputs(request: Request, op: Operation, env: str) -> tuple[bytes | None, dict[str, str]]:
    try:
        query = dict(request.query_params)
        if len(query) != len(request.query_params.multi_items()):
            raise ValueError
        if op.query:
            if "page_size" in query and not re.fullmatch("[1-9][0-9]{0,2}", query["page_size"]):
                raise ValueError
            filters = op.query.model_validate_strings(query)
            if isinstance(filters, dto.AuditEventsQuery):
                if filters.service != "user" or filters.environment not in (None, env):
                    raise Problem("UNSUPPORTED_SCOPE")
                if any(value and value.tzinfo is None for value in (filters.start, filters.end)):
                    raise ValueError
                if (
                    filters.start
                    and filters.end
                    and not 0 < (filters.end - filters.start).total_seconds() <= 90 * 86400
                ):
                    raise ValueError
        elif query:
            raise ValueError
        raw: bytes = request.state.content
        if not op.body:
            if raw:
                raise Problem("INVALID_REQUEST")
            return None, query
        json_input = document(raw)
        body = op.body.model_validate_json(raw)
        if hasattr(body, "confirm") and json_input.get("confirm") is not True:
            raise ValueError
        if getattr(body, "environment", env) != env:
            raise Problem("UNSUPPORTED_SCOPE")
        if any(a.environment != env for a in getattr(body, "assignments", ())):
            raise Problem("UNSUPPORTED_SCOPE")
        if isinstance(body, dto.StepStart) and body.service_key != "user":
            raise Problem("UNSUPPORTED_SCOPE")
        if isinstance(body, (dto.ServiceCreate, dto.ServiceUpdate)):
            service = body.endpoint_key.split(".")[0]
            if (
                body.endpoint_key != f"{service}.{env}.internal"
                or isinstance(body, dto.ServiceCreate)
                and (service != body.service or body.adapter != service + "-v1")
            ):
                raise Problem("UNSUPPORTED_SCOPE")
        if isinstance(body, dto.RolePatch) and not body.model_fields_set.intersection(
            {"name", "description", "permission_keys"}
        ):
            raise ValueError
        return raw, query
    except ValidationError as exc:
        problems = []
        for e in exc.errors()[:10]:
            field = str(e["loc"][0]) if e["loc"] and e["type"] != "extra_forbidden" else None
            code, msg = FIELDS.get(
                field or "", FIELDS.get(e["type"], ("INVALID_FORMAT", "Enter a valid value."))
            )
            problems.append(dto.Issue(field=field, code=code, message=msg))
        raise Problem("VALIDATION_ERROR", problems) from None
    except (ValueError, TypeError, RecursionError):
        raise Problem("VALIDATION_ERROR") from None


def browser(request: Request, op: Operation, settings: Settings) -> Browser:
    h = request.headers
    if h.get(ENV) != settings.environment:
        raise Problem("UNSUPPORTED_SCOPE")
    headers = {
        ENV: settings.environment,
        "X-Request-ID": str(request.state.rid),
        "Origin": settings.origin,
    }
    cookies = credentials(h.get("cookie", ""))
    if op.method != "GET":
        if not re.fullmatch(
            "application/json(?:; ?charset=utf-8)?", h.get("content-type", "").lower()
        ):
            raise Problem("UNSUPPORTED_MEDIA_TYPE")
        token = h.get("X-CSRF-Token", "")
        if (
            not token
            or not token.isascii()
            or len(token) > 160
            or not hmac.compare_digest(token, cookies.get(CSRF, ""))
        ):
            raise Problem("ORIGIN_DENIED")
        headers["X-CSRF-Token"] = token
    if op.path == "/auth/csrf" and REFRESH in cookies:
        raise Problem("RESOURCE_CONFLICT")
    if op.scope not in {"challenge", "refresh"} and ACCESS not in cookies:
        raise Problem("AUTHENTICATION_REQUIRED")
    if op.path == "/auth/refresh" and REFRESH not in cookies:
        raise Problem("SESSION_EXPIRED")
    if op.path in {"/auth/login", "/auth/mfa/start", "/auth/step-up"}:
        headers["X-Admin-Source-Id"] = request.state.source
    if op.path in {"/auth/csrf", "/auth/login", "/auth/mfa/start"} and SESSION.intersection(
        cookies
    ) - {CSRF}:
        raise Problem("RESOURCE_CONFLICT")
    if op.approval:
        key = h.get("Idempotency-Key", "")
        if not re.fullmatch(r"[a-zA-Z0-9_.:-]{16,128}", key):
            raise Problem("VALIDATION_ERROR")
        headers["Idempotency-Key"] = key
    if op.user_header:
        if h.get(SERVICE) != "user":
            raise Problem("UNSUPPORTED_SCOPE")
        headers[SERVICE] = "user"
    identifier = request.path_params.get("id", "")
    if "{id}" in op.path and not canonical_id(identifier):
        raise Problem("VALIDATION_ERROR")
    body, query = inputs(request, op, settings.environment)
    return Browser(request.state.rid, cookies, headers, body, query, identifier)


def authorize(identity: dto.Identity, scope: str, env: str) -> None:
    if env not in identity.allowed_environments or not any(
        r.environment == env and r.service_key in (None, "user") for r in identity.roles
    ):
        raise Problem("PERMISSION_DENIED")
    if scope.startswith("admin.") and scope not in identity.effective_permission_keys:
        raise Problem("PERMISSION_DENIED")
