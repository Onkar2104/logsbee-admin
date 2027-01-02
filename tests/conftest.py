from pathlib import Path

from app.main import Settings, create_app


def settings(**options):
    return Settings(
        _env_file=None,
        environment="dev",
        origin="https://admin.example.test",
        user_ip="10.1.1.5",
        client_cert=Path("README.md"),
        client_key=Path("requirements.txt"),
        user_ca=Path("README.md"),
        source_key="s" * 32,
        **options,
    )


import httpx2 as httpx
import pytest
import test_admin_foundation as foundation
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routers import admin_router
from services.admin import delegation, policy
from sqlalchemy.orm import sessionmaker
from test_admin_foundation import SYNTHETIC, current, onboard

from app.catalog import PUBLIC
from app.security import CSRF, ENV, SERVICE

ctx = foundation.ctx
engine = foundation.engine


@pytest.fixture
def web(ctx, monkeypatch):
    owner = FastAPI()
    sent = []
    admin_router.install(
        owner,
        ctx.config,
        sessionmaker(ctx.db.get_bind(), expire_on_commit=False, autoflush=False),
        lambda *v: sent.append(v),
    )
    owner.openapi()
    original = policy.Context

    def clock(*a, **kw):
        kw.setdefault("time", ctx.time)
        return original(*a, **kw)

    monkeypatch.setattr(policy, "Context", clock)
    monkeypatch.setattr(delegation, "client", lambda scope, config: "bff")
    cfg = settings(rate_per_minute=600)
    pool = httpx.ASGITransport(app=owner)
    monkeypatch.setattr(Settings, "transport", lambda self: pool)
    app = create_app(cfg)
    with TestClient(app, base_url=cfg.origin, client=("127.0.0.1", 4443)) as client:
        client.headers.update({"Origin": cfg.origin, ENV: ctx.env, SERVICE: "user"})
        client.sent = sent
        client.owner = owner
        yield client


def api(web, path, body=None, status=200, method=None, **headers):
    if body is not None:
        headers["X-CSRF-Token"] = web.cookies.get(CSRF, "invalid")
    reply = web.request(
        method or ("GET" if body is None else "POST"), PUBLIC + path, json=body, headers=headers
    )
    result = reply.json()
    assert reply.status_code == status, (
        path,
        reply.status_code,
        result["code"],
        result.get("errors"),
    )
    assert result["request_id"] == reply.headers["x-request-id"]
    assert "no-store" in reply.headers["cache-control"]
    if status >= 400:
        return result
    return result["data"]


def sign_in(ctx, web, user, seed):
    api(web, "/auth/csrf")
    challenge = api(
        web, "/auth/login", {"email": user.email, "password": SYNTHETIC, "environment": "dev"}
    )
    check = {"challenge_id": challenge["challenge_id"]}
    assert (
        api(web, "/auth/verify", dict(check, stage="email_otp", code=web.sent[-1][1]))["stage"]
        == "totp"
    )
    return api(web, "/auth/verify", dict(check, stage="totp", code=current(ctx, seed)))


@pytest.fixture
def signed(ctx, web):
    user, seed, _ = onboard(ctx, 1)
    actor = sign_in(ctx, web, user, seed)
    return user, seed, actor
