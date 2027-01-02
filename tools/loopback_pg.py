"""Launch only the marker-bound User workload suite in an empty, self-owned cluster."""

import os
import secrets
import shutil
import socket
import subprocess
from pathlib import Path
from tempfile import mkdtemp


def standalone():
    root = Path.cwd().resolve(strict=True)
    repo = root / "build"
    if not __debug__ or not repo.is_dir() or repo.resolve() != repo or repo.is_symlink():
        raise RuntimeError("Use the Admin build directory and normal Python verification mode")
    bindir = Path("C:/Program Files/PostgreSQL/17/bin")

    def native(name, *opts):
        cmd = [str(bindir / (name + ".exe")), *map(str, opts)]
        return subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=55,
        )

    folder = Path(mkdtemp(prefix="m3-benchmark-", dir=repo))
    data = folder / "pgdata"
    pwd = secrets.token_urlsafe(33)
    secret = folder / "credentials"
    marker = secrets.token_hex(24)
    (folder / "marker").write_text(marker)
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        assert 49152 <= port <= 65535
        secret.write_text(pwd + "\n")
        assert (
            native(
                "initdb",
                "-D",
                data,
                "--auth=scram-sha-256",
                "-U",
                "m3_local",
                "--encoding=UTF8",
                "--no-locale",
                "--pwfile",
                secret,
            ).returncode
            == 0
        )
        secret.unlink()
        code = native(
            "pg_ctl",
            "-D",
            data,
            "-l",
            folder / "server.log",
            "-o",
            f"-h 127.0.0.1 -p {port} -c ssl=off -c log_statement=none -c logging_collector=off",
            "-w",
            "-t",
            "28",
            "start",
        ).returncode
        assert code == 0, "Disposable PG startup refused"
        pid = (data / "postmaster.pid").read_text().splitlines()
        assert Path(pid[1]).resolve() == data and int(pid[3]) == port
        os.environ.update(
            M3_TEST_PORT=str(port),
            M3_TEST_MARKER=marker,
            M3_TEST_PASSWORD=pwd,
            M3_TEST_DATA=str(data),
        )
        import pytest

        return pytest.main(
            [
                "-q",
                "--show-capture=no",
                "--tb=short",
                "-s",
                "--basetemp",
                str(folder / "suite"),
                "-p",
                "no:cacheprovider",
                "tests/loopback.py",
            ]
        )
    finally:
        if (data / "postmaster.pid").is_file():
            pid = (data / "postmaster.pid").read_text().splitlines()
            assert Path(pid[1]).resolve() == data and int(pid[3]) == port
            assert (
                native("pg_ctl", "-D", data, "-w", "-t", "24", "stop", "-m", "fast").returncode == 0
            )
        if (
            folder.parent == repo
            and folder.name.startswith("m3-benchmark-")
            and (folder / "marker").read_text() == marker
            and not (data / "postmaster.pid").exists()
        ):
            shutil.rmtree(folder)
            print("Disposable fixture shut down and removed")
