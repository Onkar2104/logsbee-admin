"""Browser isolation, parser differentials and adversarial upstream contracts."""

import json
from uuid import uuid4

import pytest
from conftest import api, httpx, settings
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import dto
from app.catalog import ERROR, OPERATIONS, PUBLIC, READS, SUCCESS
from app.common import Problem
from app.config import Settings
from app.main import create_app
from app.security import (
    ACCESS,
    BAD,
    BROWSER,
    CSRF,
    ENV,
    FLOW,
    REFRESH,
    STEP,
    Browser,
    authorize,
    canonical_id,
    credential,
    credentials,
    translate,
)
from app.user import allowed_credentials, validate_reply, verify_data


@pytest.fixture
def local(monkeypatch):
    cfg = settings()

    def answer(request):
        raise httpx.ConnectError("sensitive-infrastructure-address")

    monkeypatch.setattr(Settings, "transport", lambda self: httpx.MockTransport(answer))
    with TestClient(create_app(cfg), base_url=cfg.origin, client=("127.0.0.1", 443)) as client:
        client.headers.update({"Origin": cfg.origin, ENV: cfg.environment})
        yield client


def test_boundary(local, caplog):
    assert api(local, "/health/live")["completed"]
    api(local, "/health/ready", status=503)
    api(local, "/auth/csrf", status=503)
    api(local, "/unknown", status=404)
    api(local, "/me", {}, 405)
    api(local, "/health/live?unsupported=1", status=400)
    api(local, "/me", status=401)
    api(local, "/auth/refresh", {}, 403)
    assert local.get(PUBLIC + "/me", headers={"Origin": "null"}).status_code == 403
    assert local.get(PUBLIC + "/me", headers={ENV: "prod"}).status_code == 409
    assert (
        local.get(PUBLIC + "/me", headers={"Cookie": ACCESS + "=x; " + ACCESS + "=y"}).status_code
        == 400
    )
    assert local.post(PUBLIC + "/auth/login", content="invalid").status_code == 415
    assert local.post(PUBLIC + "/auth/login", content=b"x" * 32769).status_code == 413
    assert local.post(PUBLIC + "/auth/login", headers={"Content-Length": "-1"}).status_code == 400
    assert local.get(PUBLIC + "/me", headers={"X-Test": "x" * 25000}).status_code == 413
    assert local.get(PUBLIC + "/me?x=" + "a" * 8193).status_code == 413
    for h in (
        "x-forwarded-host",
        "x-admin-source-id",
        "authorization",
        "transfer-encoding",
        "x-http-method-override",
    ):
        assert local.get(PUBLIC + "/me", headers={h: "no"}).status_code == 400
    response = local.options(PUBLIC + "/me")
    assert (
        response.status_code == 204 and "*" not in response.headers["access-control-allow-origin"]
    )
    assert "sensitive-infrastructure-address" not in caplog.text
    local.cookies.update({CSRF: "test"})
    api(local, "/auth/refresh", {}, 401)
    local.cookies.update({CSRF: "test", ACCESS: "fake"})
    for path in (
        "/delegations",
        "/authorizations/check",
        "/documents",
        "/accounts/documents/preview",
        "/jobs",
        "/impersonation",
        "/templates",
        "/admin/bootstrap",
    ):
        api(local, path, status=404)
    for path in (
        "/team?z=1",
        "/team?page_size=0",
        "/team?page_size=21&page_size=21",
        "/team?sort=1",
        "/team?cursor=",
        "/team/%7Bid%7D",
        "/team/not-a-uuid",
        "/accounts?is_admin=true",
        "/audit-events?start=2026-06-01T00:00:00Z&end=2026-01-01T00:00:00Z",
    ):
        api(local, path, status=422)
    api(local, "/audit-events?service=email", status=409)
    api(local, "/audit-events?environment=prod", status=409)
    api(local, "/approvals", status=409)
    api(local, "/roles", {}, 422)
    api(local, "/roles", {"password": "not-returned"}, 422, **{"Idempotency-Key": "h" * 22})
    api(local, "/auth/csrf", status=409)
    api(
        local,
        "/auth/step-up",
        {
            "service_key": "email",
            "environment": "dev",
            "target_id": None,
            "operation_id": "admin.roles.create",
            "expected_revision": None,
            "password": "fake",
            "intent_digest": "0" * 64,
        },
        409,
    )
    api(local, "/environments/switch", {"environment": "prod", "confirm": True}, 409)
    assert local.request("GET", PUBLIC + "/me", content="{}").status_code == 400
    for data in ["null", "{bad", '{"confirm":true,"confirm":false}']:
        assert (
            local.post(
                PUBLIC + "/auth/logout",
                content=data,
                headers={"Content-Type": "application/json", "X-CSRF-Token": "test"},
            ).status_code
            == 422
        )
    api(local, "/auth/logout", {}, 503)
    cleared = local.post(PUBLIC + "/auth/logout", json={}, headers={"X-CSRF-Token": "test"})
    assert any(
        line.startswith(ACCESS + "=") and "Max-Age=0" in line
        for line in cleared.headers.get_list("set-cookie")
    )
    assert "not-returned" not in caplog.text


def test_quota(local, monkeypatch):
    assert all(local.get(PUBLIC + "/health/live").status_code == 200 for _ in range(3))
    from starlette.requests import Request

    from app.security import Limiter

    limiter = Limiter(settings(rate_per_minute=5))
    scope = {
        "type": "http",
        "path": "/me",
        "scheme": "https",
        "headers": [],
        "client": ("127.0.0.1", 10),
    }
    request = Request(scope)
    for _ in range(5):
        limiter.apply(request)
    with pytest.raises(Problem) as limited:
        limiter.apply(request)
    assert limited.value.status == 429
    limiter.rows = {str(i): 1 for i in range(16384)}
    with pytest.raises(Problem):
        limiter.apply(request)
    with pytest.raises(Problem):
        limiter.apply(Request({**scope, "client": None}))


def test_cross_environment_and_credentials():
    raw = {
        "id": str(uuid4()),
        "user_id": str(uuid4()),
        "email": "sample@example.test",
        "display_name": "Test",
        "status": "active",
        "roles": [{"environment": "dev", "role_id": str(uuid4()), "service_key": "user"}],
        "allowed_environments": ["dev"],
        "effective_permission_keys": [],
        "revision": 1,
    }
    identity = dto.Identity.model_validate_json(json.dumps(raw))
    authorize(identity, "active", "dev")
    with pytest.raises(Problem):
        authorize(identity, "admin.team.read", "dev")
    with pytest.raises(Problem):
        authorize(identity, "active", "prod")
    with pytest.raises(Problem):
        authorize(identity.model_copy(update={"roles": []}), "active", "dev")
    assert not canonical_id("bad") and not credential(STEP, "bad")
    assert credential(STEP, str(uuid4()))
    for value in (ACCESS + "=a; " + ACCESS + "=b", FLOW + "=x/y", CSRF + "="):
        with pytest.raises(Problem):
            credentials(value)
    session = Browser(
        uuid4(),
        {
            ACCESS: "access",
            REFRESH: "refresh",
            STEP: str(uuid4()),
            CSRF: "csrf",
            FLOW: "flow",
            BROWSER: "browser",
        },
        {},
        None,
        {},
    )
    for op in OPERATIONS:
        cookie = allowed_credentials(session, op)
        assert (REFRESH in cookie) == (op.scope == "refresh")
        assert (STEP in cookie) == (op.approval or op.path.endswith("/regenerate"))
        assert (BROWSER in cookie) == (op.scope == "challenge" and op.path != "/auth/csrf")


def test_strict_cookie_translation():
    op = READS["/me"]
    attrs = "; Path=/; Max-Age=300; SameSite=Strict; Secure; HttpOnly"
    first = ACCESS + "=cookie" + attrs
    assert translate(["foreign=value"], op, "x", None) == {}
    for lines in [
        [first],
        [first + "; Domain=attacker.invalid"],
        [ACCESS + "=" + attrs],
        [first.replace("HttpOnly", "")],
        [first + "; Secure"],
        [first.replace("Strict", "none")],
        [first.replace("Path=/", "Path=/root")],
        [first.replace("300", "lots")],
        [first.replace("Secure", "other")],
        [first.replace("300", "0")],
        [first, first],
        [],
    ]:
        with pytest.raises(Problem):
            translate(lines, op, "ADMIN_LOGIN_SUCCESS", None)
    for code in ("ADMIN_REAUTHENTICATED", "ADMIN_OTP_REQUIRED"):
        with pytest.raises(Problem):
            translate([], op, code, None)
    payload = dto.Csrf.model_validate_json(
        '{"csrf_token":"different","expires_at":"2026-01-01T00:00:00Z"}'
    )
    csrf = READS["/auth/csrf"]
    good = CSRF + "=guess" + attrs
    for lines in [
        [good, good],
        [good, BROWSER + "=other" + attrs],
        [good, BROWSER + "=other" + attrs.replace("300", "99999")],
    ]:
        with pytest.raises(Problem):
            translate(lines, csrf, "CSRF_TOKEN_ISSUED", payload)


def test_reply_boundary():
    rid = uuid4()
    ctx = Browser(rid, {}, {}, None, {})
    h = httpx.Headers({"content-type": "application/json", "X-Request-ID": str(rid)})
    op = READS["/me"]
    code = op.codes[0]
    reply = {"code": code, "message": SUCCESS[code][1], "request_id": str(rid), "data": {}}

    def bad(payload, status=200, headers=h):
        with pytest.raises(Problem) as error:
            validate_reply(op, ctx, status, headers, json.dumps(payload).encode(), "dev")
        assert error.value.code == BAD

    bad(reply)
    bad(reply, headers=httpx.Headers())
    bad(dict(reply, code="CUSTOMER_SESSION"))
    bad(dict(reply, message="unsafe"))
    bad(reply, 302)
    bad(dict(reply, data={"document": "anything"}))
    bad(dict(reply, code="AUTHENTICATION_REQUIRED", errors=[]), 401)
    failure = {
        "code": "AUTHENTICATION_REQUIRED",
        "errors": [],
        "message": ERROR["AUTHENTICATION_REQUIRED"][1],
        "request_id": str(rid),
    }
    bad(dict(failure, message="private"), 401)
    bad(dict(failure, request_id=str(uuid4())), 401)
    bad(
        dict(failure, errors=[{"code": "INVALID_FORMAT", "field": None, "message": "private"}]), 401
    )
    bad(
        dict(
            failure,
            errors=[
                {"code": "INVALID_FORMAT", "field": "arbitrary", "message": "Enter a valid value."}
            ],
        ),
        401,
    )
    bad(dict(failure, errors=[{}] * 11), 401)
    bad(dict(failure, errors=[], undocumented={}), 401)
    with pytest.raises(Problem) as exc:
        validate_reply(op, ctx, 401, h, json.dumps(failure).encode(), "dev")
    assert exc.value.status == 401


def test_projection_guards():
    key = uuid4()
    for payload in (
        dto.Identity.model_construct(allowed_environments=[], roles=[]),
        dto.Assignment.model_construct(environment="prod"),
        dto.Event.model_construct(
            id=uuid4(), environment="dev", outcome="bad\nvalue", reason_code=None
        ),
        dto.ServiceEntry.model_construct(
            environment="dev", endpoint_key="https://169.254.169.254/", service="user"
        ),
        dto.OperationStatus.model_construct(id=key, approval_id=key, result_code="unexpected"),
        dto.Approval.model_construct(
            status="executed", environment="dev", approver_id=None, requester_id=key
        ),
        dto.Page_Account_.model_construct(page_size=20, items=[], has_more=True, next_cursor=None),
    ):
        with pytest.raises(Problem):
            verify_data(payload, "APPROVAL_REQUIRED", "dev", "", {})
    with pytest.raises(Problem):
        verify_data(
            dto.TeamDetail.model_construct(id=uuid4(), assignments=[]), "", "dev", str(uuid4()), {}
        )


def test_scope_and_review_guards():
    foreign = dto.Assignment.model_construct(environment="staging")
    for data in (
        [dto.Environment.model_construct(key="prod")],
        dto.TeamDetail.model_construct(assignments=[foreign]),
        dto.ApprovalDetail.model_construct(
            summary=dto.ChangeSummary.model_construct(assignments=[foreign])
        ),
        dto.Role.model_construct(permissions=["admin.roles.read", "admin.roles.read"]),
        dto.OperationStatus.model_construct(id=uuid4(), approval_id=uuid4()),
    ):
        with pytest.raises(Problem):
            verify_data(data, "APPROVAL_REQUIRED", "dev", "", {})


def test_disabled_diagnostics_and_rate_feedback(web):
    import time

    from app.common import event

    cfg = settings(enable_request_logging=False)
    event(cfg, uuid4(), "GET", "/me", time.perf_counter(), 200)
    response = Problem("RATE_LIMIT_EXCEEDED").response(uuid4())
    assert response.status_code == 429 and response.headers["Retry-After"] == "60"
    web.cookies.update({ACCESS: "invalid", CSRF: "binding"})
    url = PUBLIC + "/team/" + str(uuid4()) + "/role-assignments"
    body = {
        "confirm": True,
        "expected_revision": 1,
        "reason": "Access review approved by scope policy",
        "reason_code": "access_review",
        "assignments": [{"role_id": str(uuid4()), "environment": "prod", "service_key": "user"}],
    }
    denied = web.put(
        url, json=body, headers={"Idempotency-Key": str(uuid4()), "X-CSRF-Token": "binding"}
    )
    assert denied.status_code == 409
    assert web.get(PUBLIC + "/me?bypass=true").status_code == 422
    web.headers.pop("Origin")
    assert web.post(PUBLIC + "/auth/logout", json={}).status_code == 403


def test_settings():
    cfg = settings()
    for k, v in [
        ("origin", "http://invalid.test"),
        ("origin", "https://*.example.test"),
        ("user_ip", "169.254.169.254"),
        ("client_key", cfg.client_cert),
        ("source_key", "short"),
        ("budget_ms", 250),
        ("connections", 0),
    ]:
        with pytest.raises(ValidationError):
            Settings.model_validate({**cfg.model_dump(), k: v})
    with pytest.raises(ValidationError):
        Settings.model_validate({**cfg.model_dump(), "environment": "prod", "swagger": True})
