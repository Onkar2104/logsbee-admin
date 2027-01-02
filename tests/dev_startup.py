"""Start a real isolated Uvicorn listener against a real User test router."""

import json
import os
import socket
import subprocess
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

import pytest
from conftest import httpx
from fastapi import FastAPI
from loopback import run_service
from routers import admin_router
from sqlalchemy.orm import sessionmaker

from app.catalog import PUBLIC
from tools.setup_dev import provision


@contextmanager
def reload_server(path, env):
    """The reloader owns its worker. Use a dedicated job for cancellation on Windows."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    job = kernel.CreateJobObjectW(None, None)
    assert job
    cmd = ["uvicorn", "app.main:app", "--reload", "--port", "8010"]
    with (path / "startup.log").open("w", encoding="utf-8") as out:
        process = subprocess.Popen(
            cmd,
            executable=str(Path(".venv/Scripts/uvicorn.exe").resolve(strict=True)),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            env=env,
            cwd=path,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        try:
            assert kernel.AssignProcessToJobObject(job, int(process._handle))
            yield process
        finally:
            kernel.TerminateJobObject(job, 0)
            kernel.CloseHandle(job)
            process.wait(timeout=10)


@pytest.mark.skipif(os.name != "nt", reason="Windows reload job ownership")
def test_uvicorn_reload(ctx, tmp_path):
    assert ctx.env == "dev"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8010))
    provision(tmp_path, 8443)
    ctx.config.clients["bff"] = (tmp_path / "peer.sha256").read_text().strip()
    assert ctx.config.origin == "https://admin.example.test"
    user = FastAPI()
    sent = []
    admin_router.install(
        user,
        ctx.config,
        sessionmaker(ctx.db.get_bind(), expire_on_commit=False, autoflush=False),
        lambda *a: sent.append(a),
    )
    user.openapi()
    # Bootstrap receives only our ephemeral test profile and inherits the isolated environment.
    env = os.environ.copy()
    env["PATH"] = str(Path(".venv/Scripts").resolve()) + os.pathsep + env["PATH"]
    env["PYTHONPATH"] = str(Path.cwd())
    env.pop("PYTHON_DOTENV_DISABLED", None)
    env.pop("UVICORN_HOST", None)
    env.pop("UVICORN_PORT", None)
    (tmp_path / "profile.env").rename(tmp_path / ".env")
    with run_service(user, tmp_path, True) as port:
        env.update(ADMIN_USER_PORT=str(port))
        with (
            reload_server(tmp_path, env) as proc,
            httpx.Client(base_url="http://127.0.0.1:8010", trust_env=False, timeout=3) as client,
        ):
            limit = monotonic() + 25
            while True:
                if proc.poll() is not None or monotonic() >= limit:
                    import re

                    report = (tmp_path / "startup.log").read_text(
                        encoding="utf-8", errors="replace"
                    )
                    hints = re.findall(
                        r"WinError [0-9]+|[A-Za-z]+Error: [A-Za-z0-9 ._-]{1,46}|^ERROR: +[^:\n]{1,60}",
                        report,
                        re.MULTILINE,
                    )

                    safe_summary = {
                        "lines": len(report.splitlines()),
                        "logging_error": "Logging error" in report,
                        "runtime_error": "RuntimeError" in report,
                        "validation": "ValidationError" in report,
                        "permission_block": "10013" in report or "Access is denied" in report,
                        "uvicorn_started": "Uvicorn running" in report,
                        "address_busy": "10048" in report,
                        "process_failed": proc.returncode,
                        "missing": "No such file or directory" in report
                        or "Unable to create process" in report,
                        "import_failure": "Could not import" in report,
                        "counters": [len(v) for v in report.splitlines()[:6]],
                    }
                    pytest.fail("Startup: " + str(safe_summary) + " " + str(hints[-4:]))
                try:
                    response = client.get(PUBLIC + "/health/live")
                    if response.status_code == 200:
                        break
                except httpx.RequestError:
                    pass
                sleep(0.25)
            report = {}
            for path in [
                PUBLIC + "/health/live",
                PUBLIC + "/health/ready",
                "/docs",
                "/docs/initialize.js",
                "/openapi.json",
                PUBLIC + "/openapi.json",
            ]:
                result = client.get(path)
                report[path] = result.status_code
                assert result.status_code == 200, (path, result.status_code)
                assert "no-store" in result.headers["cache-control"]
                if path.endswith("openapi.json"):
                    assert len(result.json()["paths"]) == 68
                if path == "/docs":
                    assert "Swagger UI" in result.text
                    assert "script-src 'self'" in result.headers["content-security-policy"]
                if path.endswith("/ready"):
                    assert "set-cookie" not in result.headers
            for file in ("swagger-ui-bundle.js", "swagger-ui.css"):
                if (Path("build/swagger") / file).is_file():
                    result = client.get("/docs/" + file)
                    assert result.status_code == 200 and len(result.content) > 10000
                    report[file] = result.status_code
            for path in ("/auth/csrf", "/me", "/team", "/dashboard"):
                assert client.get(PUBLIC + path).status_code == 403
            assert (
                client.get("/docs", headers={"Host": "rebinding.invalid:8010"}).status_code == 403
            )
            assert (
                client.get("/docs", headers={"Origin": "https://example.invalid"}).status_code
                == 403
            )
            print("Reload listener, real User mTLS probe, schema and docs:", json.dumps(report))
    with socket.socket() as verify:
        assert verify.connect_ex(("127.0.0.1", 8010)) != 0
