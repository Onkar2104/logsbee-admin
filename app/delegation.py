"""Workload-only support for the single owner-approved delegation scope."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Literal

from app.catalog import Operation
from app.common import Problem
from app.dto import Delegate, Grant, Scope, SessionResult
from app.security import BAD, Browser
from app.user import User

ISSUE = Operation(
    "POST",
    "/delegations",
    "admin.services.health.read",
    "Issue one sender-bound health authorization",
    ("DELEGATION_ISSUED",),
    body=Delegate,
)


async def issue_health(
    owner: User,
    browser: Browser,
    session: SessionResult,
    service: Literal["user", "docsbee", "email"],
) -> Grant:
    """Trusted adapter input only. No request DTO accepts a session or target URL."""
    if session.environment != owner.cfg.environment:
        raise Problem("UNSUPPORTED_SCOPE")
    scope = Scope(environment=session.environment, request_id=browser.rid, service_key=service)
    normalized = json.dumps(
        scope.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    request = Delegate(
        **scope.model_dump(),
        session_id=session.session_id,
        scope_digest=hashlib.sha256(normalized.encode()).hexdigest(),
    )
    context = replace(browser, body=request.model_dump_json().encode(), params={}, identifier="")
    # User enforces the requested service scope on issue; no health read at another service is live yet.
    result = await owner.execute(context, ISSUE)
    grant: Grant = result.envelope.data
    now = datetime.now(UTC)
    expiry = grant.expires_at
    if not now < expiry <= now + timedelta(seconds=35):
        raise Problem(BAD)
    return grant
