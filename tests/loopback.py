"""Opt-in, loopback TLS performance run with the local User app and synthetic records."""

import os
import socket
import ssl
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Thread

import pytest
import uvicorn
from conftest import httpx, onboard, settings, sign_in
from fastapi import FastAPI
from routers import admin_router
from services.admin import policy
from sqlalchemy.orm import sessionmaker
from test_admin_foundation import engine as sqlite_engine
from test_admin_management import owner
from uvicorn.protocols.http.h11_impl import H11Protocol
from workload import test_latency as measure

from app.config import Settings
from app.main import create_app
from app.security import ENV, SERVICE
from tools.setup_dev import identity

# Expose the owner fixture to pytest only for the opt-in multi-actor setup.
__all__ = ["owner", "test_loopback"]


@pytest.fixture
def engine(tmp_path):
    """User test harness only. Never accepts a URL or an existing owner database."""
    if not os.environ.get("M3_TEST_DATA"):
        yield from sqlite_engine.__wrapped__(tmp_path)
        return
    import test_admin_foundation as fixture
    from sqlalchemy import URL, create_engine, inspect

    folder = Path(os.environ["M3_TEST_DATA"]).resolve(strict=True)
    assert folder.parent.parent == Path("build").resolve() and folder.name == "pgdata"
    port = int(os.environ["M3_TEST_PORT"])
    assert (
        49152 <= port <= 65535
        and os.environ["M3_TEST_MARKER"] == (folder.parent / "marker").read_text()
    )
    url = URL.create(
        "postgresql+psycopg",
        host="127.0.0.1",
        port=port,
        username="m3_local",
        database="postgres",
        password=os.environ["M3_TEST_PASSWORD"],
    )
    db = create_engine(url, pool_size=12, max_overflow=0, connect_args={"connect_timeout": 2})
    try:
        with db.connect() as conn:
            actual = conn.exec_driver_sql("SHOW data_directory").scalar_one()
            assert Path(actual).resolve() == folder and not inspect(conn).get_table_names()
        fixture.Base.metadata.create_all(db)
        fixture.AdminBase.metadata.create_all(db, tables=fixture.TABLES)
        yield db
    finally:
        db.dispose()


class Peer(H11Protocol):
    """Transfer the actual verified client leaf, never an HTTP header."""

    def connection_made(self, transport):
        super().connection_made(transport)
        application = self.app
        peer = transport.get_extra_info("ssl_object")
        assert peer and peer.context.verify_mode == ssl.CERT_REQUIRED
        leaf = ssl.DER_cert_to_PEM_cert(peer.getpeercert(binary_form=True))

        async def authenticated(scope, receive, send):
            scope.setdefault("extensions", {})["tls"] = {"client_cert_chain": [leaf]}
            await application(scope, receive, send)

        self.app = authenticated


@contextmanager
def run_service(app, tmp, private):
    options = (
        {"ssl_ca_certs": str(tmp / "ca.pem"), "ssl_cert_reqs": ssl.CERT_REQUIRED} if private else {}
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                http=Peer if private else "h11",
                host="127.0.0.1",
                port=sock.getsockname()[1],
                proxy_headers=False,
                ssl_certfile=str(tmp / "server.pem"),
                ssl_keyfile=str(tmp / "server.key"),
                timeout_graceful_shutdown=6,
                log_config=None,
                access_log=False,
                ws="none",
                lifespan="on",
                **options,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            expires = time.monotonic() + 12
            while not server.started:
                assert thread.is_alive() and time.monotonic() < expires
                time.sleep(0.02)
            yield sock.getsockname()[1]
        finally:
            server.should_exit = True
            thread.join(25)
            assert not thread.is_alive()


def enrolled_admins(setup):
    """Exercise actual invitation, dual control, acceptance and MFA before starting clocks."""
    from datetime import timedelta

    import test_admin_foundation as foundation
    import test_admin_management as management
    from models.admin_model import Role
    from models.user_model import User
    from sqlalchemy import select

    ctx, parties, sent = setup
    admins = []
    for cookies, seed in parties:
        actor = foundation.auth_context(ctx, cookies).actor
        admins.append((ctx.db.get(User, actor.user_id), seed))
    ctx.db.commit()
    role = ctx.db.scalar(select(Role).filter_by(environment=ctx.env, protected=True))
    for index in range(2, 25):
        person = foundation.person(ctx, f"reviewer{index}")
        assignment = management.dto.Assignment(
            role_id=role.id, environment=ctx.env, service_key=None
        )
        invite = management.v.TeamInvite(
            subject_id=person.id,
            email=person.email,
            assignments=[assignment],
            **foundation.rationale(),
        )
        # Each approval advances the synthetic MFA clock. Renew both operators via
        # real logins so the setup outlasts multiple access-token lifetimes.
        if index % 3 == 0:
            ctx.time += timedelta(hours=1, minutes=1)
            parties = tuple((foundation.login(ctx, actor, key), key) for actor, key in admins[:2])
            setup = ctx, parties, sent
        item = management.execute(setup, "team.invite", invite)
        assert item.id == sent[-1][0]
        outcome = management.acceptance(ctx, sent[-1], password=foundation.SYNTHETIC)
        assert outcome["status"] == "pending_enrollment"
        ctx.db.commit()
        challenge = foundation.login_start(ctx, person, True)
        assert foundation.otp(ctx, challenge).stage == "totp_enrollment"
        secret, _ = foundation.provision(ctx, challenge)
        admins.append((person, secret))
    assert len({person.id for person, _ in admins}) == 25
    return admins


def test_loopback(ctx, tmp_path, monkeypatch, request):
    assert ctx.env == "dev" and ctx.config.origin == "https://admin.example.test"
    distinct = os.getenv("M3_DISTINCT_ACTORS") == "1"
    if distinct:
        assert os.environ.get("M3_TEST_DATA") and ctx.db.get_bind().dialect.name == "postgresql"
        parties = enrolled_admins(request.getfixturevalue("owner"))
    else:
        user, seed, _ = onboard(ctx, 1)
        parties = [(user, seed)]
    ctx.config.clients["bff"] = identity(tmp_path)
    service = FastAPI()
    sent = []
    factory = sessionmaker(ctx.db.get_bind(), expire_on_commit=False, autoflush=False)
    admin_router.install(service, ctx.config, factory, lambda *a: sent.append(a))
    service.state.seen = set()

    @service.middleware("http")
    async def track_socket(request, next_handler):
        service.state.seen.add(request.client.port)
        return await next_handler(request)

    profile_mode = os.getenv("M3_PROFILE_TEAM") == "1"
    if profile_mode:
        from team_latency import install_trace

        timeline, peak, dispose = install_trace(service, monkeypatch, ctx.db.get_bind())
    service.openapi()
    default = policy.Context

    def clock(*a, **kw):
        kw.setdefault("time", ctx.time)
        return default(*a, **kw)

    monkeypatch.setattr(policy, "Context", clock)
    with run_service(service, tmp_path, True) as port:
        cfg = Settings(
            _env_file=None,
            **{
                **settings().model_dump(by_alias=True),
                "client_cert": tmp_path / "bff.pem",
                "client_key": tmp_path / "bff.key",
                "user_ca": tmp_path / "ca.pem",
                "user_port": port,
                "rate_per_minute": 600,
                "connections": int(
                    os.getenv("M3_TEAM_POOL", str(Settings.model_fields["connections"].default))
                ),
            },
        )
        app = create_app(cfg)
        with run_service(app, tmp_path, False) as public:
            # Only the test destination changes. Production requires a fixed private IP.
            app.state.user.url = app.state.user.url.replace(str(cfg.user_ip), "127.0.0.1")
            trust = ssl.create_default_context(cafile=str(tmp_path / "ca.pem"))
            with ExitStack() as stack:
                sessions = []
                for user, seed in parties:
                    web = stack.enter_context(
                        httpx.Client(
                            base_url=f"https://127.0.0.1:{public}",
                            verify=trust,
                            trust_env=False,
                            headers={
                                "Host": cfg.origin[8:],
                                "Origin": cfg.origin,
                                ENV: ctx.env,
                                SERVICE: "user",
                            },
                        )
                    )
                    web.app, web.owner, web.sent = app, service, sent
                    sign_in(ctx, web, user, seed)
                    sessions.append(web)
                web = sessions[0]
                if profile_mode:
                    from services.admin.management_config import Options
                    from team_latency import profile

                    service.state.admin_options = Options(True)
                    try:
                        profile(web, ctx.db.get_bind(), timeline, peak)
                    finally:
                        dispose()
                else:
                    measure(web, None, ctx, sessions if distinct else None)
