"""Separate listener controls from browser authority and workload trust."""

from pathlib import Path

import pytest
from conftest import httpx, settings
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.catalog import PUBLIC
from app.config import Settings
from app.development import viewer
from app.main import create_app
from tools.setup_dev import provision


@pytest.fixture
def fresh_profile(tmp_path, monkeypatch):
    provision(tmp_path, 18443)
    assert settings().environment == "dev"
    monkeypatch.chdir(tmp_path)
    for line in (tmp_path / "profile.env").read_text().splitlines():
        monkeypatch.delenv(line.partition("=")[0], raising=False)
    data = (tmp_path / "profile.env").read_text()
    (tmp_path / ".env").write_text(data + "UVICORN_HOST=127.0.0.1\nUVICORN_PORT=8010\n")
    return tmp_path


def test_dotenv_and_trust_lifecycle(fresh_profile, monkeypatch):
    cfg = Settings()
    assert cfg.swagger and cfg.listener_port == 8010
    assert cfg.environment == "dev" and cfg.user_port == 18443
    monkeypatch.setenv("ADMIN_USER_PORT", "18510")
    assert Settings().user_port == 18510
    with monkeypatch.context() as away:
        away.delenv("ADMIN_USER_PORT")
        away.chdir(Path(__file__).resolve().parents[1])
        assert settings().user_port == 8443
    assert (fresh_profile / "peer.sha256").is_file()
    with TestClient(
        create_app(), base_url="http://127.0.0.1:8010", client=("127.0.0.1", 4475)
    ) as local:
        assert local.get("/docs").status_code == 200
        assert local.get("/docs?url=https://external.invalid/spec").status_code == 400
        assert local.get("/openapi.json").json()["openapi"] == "3.1.0"
        assert local.get(PUBLIC + "/health/live").status_code == 200
        assert local.get(PUBLIC + "/health/ready").status_code == 503
        assert local.get(PUBLIC + "/me").status_code == 403
        assert local.post(PUBLIC + "/auth/login", json={}).status_code == 403
        assert local.get("/docs", headers={"Host": "localhost.evil:8010"}).status_code == 403
        assert local.get("/docs", headers={"X-Forwarded-Host": "127.0.0.1"}).status_code == 400
        assert local.get("/docs", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert "Access-Control-Allow-Origin" not in local.get("/docs").headers
    for scope in ("staging", "prod"):
        monkeypatch.setenv("ADMIN_ENVIRONMENT", scope)
        for docs, target in (("true", "10.1.1.3"), ("false", "127.0.0.1")):
            monkeypatch.setenv("ADMIN_SWAGGER", docs)
            monkeypatch.setenv("ADMIN_USER_IP", target)
            with pytest.raises(ValidationError):
                Settings()


def test_local_profile_does_not_open_remote_http(fresh_profile, monkeypatch):
    cfg = Settings()
    monkeypatch.setattr(
        Settings, "transport", lambda s: httpx.MockTransport(lambda r: httpx.Response(503))
    )
    app = create_app(cfg)
    with TestClient(app, base_url="http://127.0.0.1:8010", client=("192.0.2.10", 4321)) as outside:
        assert outside.get("/docs").status_code == 403
        assert outside.get(PUBLIC + "/health/live").status_code == 403
    with TestClient(app, base_url=cfg.origin, client=("127.0.0.1", 440)) as client:
        assert client.get("/docs").status_code == 200
        assert client.post("/docs", headers={"Origin": cfg.origin}, json={}).status_code == 400
        assert client.get("/unknown-path").status_code == 404
        assert client.get("/docs/swagger-ui-bundle.js").status_code in (200, 503)
    assert viewer("/docs/unexpected.js").status_code == 404


def test_nondev_docs_are_closed(web):
    assert web.get(PUBLIC + "/openapi.json").status_code == 404
    api = web.app
    assert api.openapi()["openapi"].startswith("3.1")


def test_viewer_asset_availability(tmp_path, monkeypatch):
    from app import development

    monkeypatch.setattr(development, "OFFLINE", tmp_path)
    request = "/docs/swagger-ui.css"
    assert viewer(request).status_code == 503
    (tmp_path / "swagger-ui.css").write_bytes(b"body {}")
    assert viewer(request).body == b"body {}"
    script = viewer("/docs/initialize.js")
    assert b"supportedSubmitMethods: []" in script.body
    assert b"validatorUrl: null" in script.body


def test_transport_disconnect_cannot_start_a_second_response(web):
    # Once the server has accepted headers, a send failure must propagate to ASGI.
    statuses = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            statuses.append(message["status"])
        else:
            raise ConnectionResetError("connection closed")

    scope = {
        "type": "http",
        "scheme": "https",
        "http_version": "1.1",
        "method": "GET",
        "path": PUBLIC + "/health/live",
        "query_string": b"",
        "headers": [(b"host", web.app.state.user.cfg.origin[8:].encode())],
        "client": ("127.0.0.1", 8080),
    }
    with pytest.raises(ConnectionResetError):
        web.portal.call(web.app, scope, receive, send)
    assert statuses == [200]
