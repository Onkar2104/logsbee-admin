"""Transport fault injection, visibility changes and dependency health."""

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from conftest import api, httpx, settings
from fastapi.testclient import TestClient

from app import dto
from app.catalog import ERROR, OPERATIONS, PUBLIC, READS, SUCCESS
from app.common import Problem
from app.config import Settings
from app.dashboard import COMPONENTS, dashboard
from app.main import create_app
from app.security import ACCESS, CSRF, ENV, REFRESH, Browser
from app.user import Envelope, validate_reply, verify_data


@pytest.mark.parametrize(
    ("mode", "status"),
    [
        ("timeout", 504),
        ("disconnect", 503),
        ("broken", 502),
        ("too_big", 502),
        ("redirect", 502),
        ("general", 500),
        ("slow", 504),
        ("zipped", 502),
    ],
)
def test_pool_failures(monkeypatch, mode, status, caplog):
    calls = []

    async def owner(req):
        calls.append(req.url.path)
        assert "authorization" not in req.headers and "proxy-authorization" not in req.headers
        assert "other-cookie" not in req.headers.get("Cookie", "")
        assert req.url.host == "10.1.1.5"
        if mode == "timeout":
            raise httpx.ReadTimeout("private-upstream")
        if mode == "disconnect":
            raise OSError("private-upstream")
        if mode == "slow":
            await asyncio.sleep(0.4)
        if mode == "general":
            raise RuntimeError("private-upstream")
        if mode == "redirect":
            return httpx.Response(
                302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
            )
        if mode == "zipped":
            return httpx.Response(200, headers={"content-encoding": "identity, gzip"})
        return httpx.Response(
            200,
            content=b"x" * 1500 if mode == "too_big" else b"{}",
            headers={"Content-Type": "application/json"},
        )

    cfg = settings(read_ms=100, connect_ms=100, budget_ms=200, response_bytes=1024)
    monkeypatch.setattr(Settings, "transport", lambda _: httpx.MockTransport(owner))
    with TestClient(create_app(cfg), base_url=cfg.origin, client=("127.0.0.1", 4443)) as client:
        client.headers.update({"origin": cfg.origin, ENV: cfg.environment})
        client.cookies.update({"other-cookie": "unrelated", REFRESH: "test", CSRF: "csrf"})
        api(client, "/auth/refresh", {}, status)
        assert len(calls) == 1
        assert "private-upstream" not in caplog.text


def test_hostile_registry(web, ctx):
    web.cookies.update({ACCESS: "invalid", CSRF: "binding"})
    key = {"Idempotency-Key": str(uuid4())}
    body = {
        "environment": ctx.env,
        "adapter": "user-v1",
        "endpoint_key": "user.dev.internal",
        "name": "Identity",
        "service": "user",
        "confirm": True,
        "reason": "Security review required",
        "reason_code": "policy_change",
    }
    for endpoint in ("user.prod.internal", "email.dev.internal", "docsbee.dev.internal"):
        api(web, "/services", {**body, "endpoint_key": endpoint}, 409, **key)
    for endpoint in ("https://169.254.169.254/", "user.dev.internal@127.0.0.1", "file:///secrets"):
        api(web, "/services", {**body, "endpoint_key": endpoint}, 422, **key)
    api(web, "/services", {**body, "adapter": "email-v1"}, 409, **key)
    api(web, "/services", body, 401, **key)
    patch = dict(body, expected_revision=1)
    for k in ("adapter", "service", "environment"):
        patch.pop(k)
    api(web, "/services/" + str(uuid4()), patch, 401, method="PATCH", **key)
    changes = {k: v for k, v in patch.items() if k not in ("endpoint_key", "name")}
    api(web, "/roles/" + str(uuid4()), changes, 422, method="PATCH", **key)
    api(
        web, "/roles/" + str(uuid4()), dict(changes, permission_keys=[]), 401, method="PATCH", **key
    )
    api(web, "/audit-events?start=2026-01-01T00:00:00", status=422)
    api(web, "/audit-events?start=2026-01-01T00:00:00Z&end=2026-01-02T00:00:00Z", status=401)
    assert api(web, "/health/ready")["completed"]
    assert (
        web.get(PUBLIC + "/health/live", headers={"sec-fetch-site": "cross-site"}).status_code
        == 403
    )
    assert (
        web.post(
            PUBLIC + "/auth/logout", headers={"origin": "https://elsewhere.invalid"}, json={}
        ).status_code
        == 403
    )


def test_dashboard():
    class Selective:
        def __init__(self):
            self.scopes = {READS[p].scope for p in COMPONENTS.values()}

        health_error = 503

        async def authority(self, ctx, scope):
            return SimpleNamespace(effective_permission_keys=self.scopes)

        async def call(self, ctx, op, params):
            assert params in ({"page_size": "5"}, {"page_size": "100"}, {})
            if op.path == "/readiness":
                raise Problem(
                    "SERVICE_UNAVAILABLE" if self.health_error == 503 else "PERMISSION_DENIED"
                )
            entries = (
                [
                    SimpleNamespace(service="docsbee", status="disabled"),
                    SimpleNamespace(service="email", status="enabled"),
                ]
                if op.path == "/services"
                else []
            )
            page = SimpleNamespace(has_more=op.path == "/accounts", items=entries)
            return SimpleNamespace(envelope=SimpleNamespace(data=page))

    adapter = Selective()
    result = asyncio.run(dashboard(adapter, None))
    assert result.partial and result.enabled.value == 1 and result.customers.value is None
    assert [i.state for i in result.health] == ["unavailable", "disabled", "not_integrated"]
    adapter.health_error = 403
    with pytest.raises(Problem):
        asyncio.run(dashboard(adapter, None))
    adapter.scopes = set()
    masked = asyncio.run(dashboard(adapter, None))
    assert masked.health == [] and masked.activity is None and masked.enabled.value is None


def test_authenticated_denials_and_operation_binding():
    import json

    from app.catalog import FIELDS

    rid = uuid4()
    op = next(op for op in OPERATIONS if op.path == "/roles" and op.approval)
    session = Browser(rid, {}, {}, None, {})
    headers = httpx.Headers({"Content-Type": "application/json", "X-Request-ID": str(rid)})
    issue, detail = FIELDS["missing"]
    failure = {
        "code": "VALIDATION_ERROR",
        "message": ERROR["VALIDATION_ERROR"][1],
        "errors": [{"field": "name", "code": issue, "message": detail}],
        "request_id": str(rid),
    }
    with pytest.raises(Problem) as exc:
        validate_reply(op, session, 422, headers, json.dumps(failure).encode(), "dev")
    assert exc.value.errors[0].field == "name"
    logout = next(op for op in OPERATIONS if op.path == "/auth/logout")
    code = logout.codes[0]
    good = Envelope[dto.Done](
        code=code, message=SUCCESS[code][1], request_id=rid, data=dto.Done(completed=True)
    )
    with pytest.raises(Problem):
        validate_reply(
            logout,
            session,
            200,
            headers,
            good.model_copy(update={"request_id": uuid4()}).model_dump_json().encode(),
            "dev",
        )
    key = uuid4()
    for item in (
        dto.OperationStatus.model_construct(id=key, approval_id=key, result_code="unexpected"),
        dto.RecoverySet.model_construct(codes=["same"] * 10),
    ):
        with pytest.raises(Problem):
            verify_data(item, code, "dev", "", {})
    assert (
        validate_reply(logout, session, 200, headers, good.model_dump_json().encode(), "dev").status
        == 200
    )
