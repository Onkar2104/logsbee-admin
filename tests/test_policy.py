"""Revocation, tenant binding, sanitizer and lifetime boundary tests."""

import json
import ssl
from dataclasses import replace
from uuid import uuid4

import pytest
from conftest import api, httpx, settings

from app import dto
from app.catalog import OPERATIONS, PUBLIC, SUCCESS
from app.common import Problem
from app.main import create_app
from app.security import ACCESS, CSRF, Browser
from app.user import Envelope, validate_reply, verify_data


def test_cookie_rotation_and_workload_incident(web, ctx, signed, monkeypatch, caplog):
    from services.admin import delegation
    from services.admin.management_config import Options

    web.owner.state.admin_options = Options(True)
    actor = api(web, "/me")
    signature = web.cookies[ACCESS]
    assert web.get(PUBLIC + "/auth/csrf").status_code == 409
    assert web.cookies[ACCESS] == signature
    assert (
        web.get(
            PUBLIC + "/me", headers={"Authorization": "Bearer ordinary.customer.jwt"}
        ).status_code
        == 400
    )
    assert web.get(PUBLIC + "/me", headers={"X-Admin-Source-Id": "b" * 64}).status_code == 400
    account = api(web, "/team/" + actor["id"] + "/sessions")["items"]
    assert account and all("grant" not in item and "token" not in item for item in account)

    def unavailable(*args):
        raise policy.Denied()

    from services.admin import policy

    monkeypatch.setattr(delegation, "client", unavailable)
    api(web, "/roles", status=403)
    assert signature not in caplog.text
    assert not any(signature in record.getMessage() for record in caplog.records)
    api(web, "/auth/logout", {}, 403)
    assert not web.cookies


def test_projection_denies_replayed_or_misbound_decisions():
    rid = uuid4()
    op = next(
        r
        for r in OPERATIONS
        if r.path.endswith("/{id}/approve") and r.path.startswith("/approvals")
    )
    ctx = Browser(rid, {}, {}, None, {}, str(uuid4()))
    code = "APPROVAL_ACCEPTED"
    user = uuid4()
    item = {
        "id": uuid4(),
        "requester_id": user,
        "approver_id": uuid4(),
        "status": "approved",
        "revision": 2,
        "expires_at": "2027-01-02T00:00:00Z",
        "decision_at": "2027-01-01T00:00:00Z",
        "environment": "dev",
        "service_key": "user",
        "target": {"id": uuid4(), "type": "admin_role"},
        "operation": "admin.roles.create",
        "execution_code": None,
    }
    event = Envelope[dto.Approval](
        code=code,
        message=SUCCESS[code][1],
        data=dto.Approval.model_validate_json(json.dumps(item, default=str)),
        request_id=rid,
    )
    h = httpx.Headers({"Content-Type": "application/json", "X-Request-ID": str(rid)})
    for candidate in (
        event,
        event.model_copy(update={"data": event.data.model_copy(update={"approver_id": user})}),
    ):
        with pytest.raises(Problem):
            validate_reply(op, ctx, 202, h, candidate.model_dump_json().encode(), "dev")
    with pytest.raises(Problem):
        validate_reply(
            op,
            replace(ctx, identifier=str(item["id"])),
            202,
            h,
            event.model_dump_json().encode(),
            "dev",
        )
    with pytest.raises(Problem):
        verify_data(
            dto.OperationStatus.model_construct(id=uuid4(), approval_id=uuid4()), "", "dev", "", {}
        )
    with pytest.raises(Problem):
        verify_data(
            dto.Identity.model_construct(
                allowed_environments=["dev"],
                roles=[dto.Assignment.model_construct(environment="prod")],
            ),
            "",
            "dev",
            "",
            {},
        )
    with pytest.raises(Problem):
        verify_data(
            dto.Execution.model_construct(result=dto.Event.model_construct(environment="prod")),
            "",
            "dev",
            "",
            {},
        )
    with pytest.raises(Problem):
        verify_data(
            dto.OperationStatus.model_construct(id=rid, approval_id=rid, result_code="LEAK"),
            "",
            "dev",
            "",
            {},
        )
    assert dto.Login.model_fields["password"].repr is False


def test_tls_rejects_untrusted_input():
    with pytest.raises(ssl.SSLError):
        settings().transport()


def test_security_limits(web, ctx, monkeypatch):
    import asyncio

    from starlette.requests import Request

    from app.main import boundary
    from app.security import Limiter

    cfg = settings()
    assert (
        web.get(PUBLIC + "/health/live", headers={"x-request-id": "bad"}).headers["x-request-id"]
        != "bad"
    )
    assert web.get(PUBLIC + "/health/live", headers={"Cookie": "x=one; y=two"}).status_code == 200

    cfg2 = settings(swagger=True)
    openapi = create_app(cfg2)
    assert openapi.openapi()["paths"]
    assert openapi.openapi() is openapi.openapi()
    web.cookies.update({CSRF: "a", ACCESS: "test"})
    for path in (
        "/audit-events?start=2026-01-01T09:00:00",
        "/audit-events?end=2026-02-01T09:00:00",
    ):
        api(web, path, status=422)
    for content, declared in [(b"raw", b"0"), (b"z" * (cfg.request_bytes + 1), b"1")]:

        async def receive(content=content):
            return {"type": "http.request", "body": content, "more_body": False}

        request = Request(
            {
                "type": "http",
                "scheme": "https",
                "path": "/",
                "method": "GET",
                "client": ("127.0.0.1", 120),
                "query_string": b"",
                "headers": [(b"host", cfg.origin[8:].encode()), (b"content-length", declared)],
            },
            receive,
        )
        with pytest.raises(Problem):
            asyncio.run(boundary(request, cfg, Limiter(cfg)))
    assert (
        web.get(PUBLIC + "/health/live", headers={"origin": "https://foreign.test"}).status_code
        == 403
    )
    assert web.get(PUBLIC + "/health/live", headers={"host": "foreign.test"}).status_code == 403
    api(web, "/services/" + str(uuid4()) + "/audit-events", status=401)
    key = {"Idempotency-Key": str(uuid4())}
    data = {
        "confirm": True,
        "reason_code": "policy_change",
        "reason": "Test gateway interface",
        "service": "user",
        "adapter": "user-v1",
        "environment": "dev",
        "endpoint_key": "user.dev.internal",
        "name": "Identity Service",
    }
    api(web, "/services", {**data, "confirm": 1}, 422, **key)
    api(web, "/services", {**data, "endpoint_key": "email.dev.internal"}, 409, **key)


def test_fingerprint_and_environment(ctx, web, signed):
    from app.security import SERVICE

    for url in ("/approvals", "/operations/" + str(uuid4())):
        assert web.get(PUBLIC + url, headers={SERVICE: "email"}).status_code == 409
    api(
        web,
        "/team/invitations",
        body={"email": "one@x.example"},
        status=422,
        **{"Idempotency-Key": str(uuid4())},
    )
    api(web, "/accounts?page_size=101", status=422)
    api(web, "/accounts?organization_id=not-an-id", status=422)
    api(web, "/team?sort=display_name", status=422)
    api(web, "/services?status=enabled&status=disabled", status=422)
    api(web, "/auth/resend", {"challenge_id": str(uuid4())}, 401)
    api(web, "/environments/switch", {"confirm": True, "environment": "prod"}, 409)
    assert ACCESS in web.cookies
    for key in (
        "product_key",
        "role_id",
        "email",
        "organization_id",
        "password",
        "document_url",
        "recovery_channel",
    ):
        api(
            web,
            "/accounts/" + str(uuid4()),
            {key: "never allowed"},
            422,
            method="PATCH",
            **{"Idempotency-Key": str(uuid4())},
        )
    assert (
        web.post(PUBLIC + "/roles", json={}, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    )
