"""Run Admin verification with only the local User test fixtures and synthetic settings."""

import os
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def local_only(event: str, args: tuple[object, ...]) -> None:
    if event == "socket.connect":
        remote = args[1]
        if not isinstance(remote, tuple) or remote[0] not in {"127.0.0.1", "::1"}:
            raise RuntimeError("Only test transports and loopback are permitted")


def main(loopback_pg: bool = False) -> int:
    sys.dont_write_bytecode = True
    root = Path(__file__).resolve().parents[1]
    if root != Path.cwd().resolve():
        raise RuntimeError("Run from the Admin checkout")
    # Independent synthetic defaults before importing the User application.
    for name in list(os.environ):
        if name.startswith(
            ("ADMIN_", "PG", "MYSQL", "TEST_", "SMTP_", "GMAIL_", "MAILJET_", "AWS_", "M3_TEST_")
        ):
            os.environ.pop(name)
    os.environ.update(
        DATABASE_URL="sqlite://",
        PYTHON_DOTENV_DISABLED="1",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        OTP_HASH_SECRET=secrets.token_urlsafe(40),
        EMAIL_DELIVERY_MODE="internal",
        SECURITY_NOTIFICATION_WORKER_ENABLED="true",
        ADMIN_ENABLED="false",
        REGISTRATION_CLEANUP_ENABLED="false",
        REGISTRATION_EXPIRATION_REMINDER_ENABLED="false",
    )
    sys.addaudithook(local_only)
    owner = (root.parent / "logsbee-user").resolve(strict=True)
    sys.path.insert(0, str(root))
    sys.path.extend((str(owner), str(owner / "tests")))
    build = root / "build"
    build.mkdir(exist_ok=True)
    if build.resolve().parent != root:
        raise RuntimeError("Use a local unlinked scratch directory")
    import coverage
    import pytest

    if loopback_pg:
        if sys.argv[1:] == ["--postgres-actors"]:
            os.environ["M3_DISTINCT_ACTORS"] = "1"
        from loopback_pg import standalone

        return int(standalone())
    with TemporaryDirectory(prefix="verification-", dir=build) as scratch:
        args = [
            "-q",
            "--tb=short",
            "--show-capture=no",
            "--basetemp",
            str(Path(scratch) / "suite"),
            *sys.argv[1:],
        ]
        if sys.argv[1:]:
            return int(pytest.main(args))
        stats = coverage.Coverage(
            branch=True, source=["app"], data_file=str(build / "admin.coverage")
        )
        with stats.collect():
            result = pytest.main(args)
        stats.save()
        stats.json_report(outfile=str(build / "metrics.json"))
        stats.report()
        return int(result)


if __name__ == "__main__":
    raise SystemExit(
        main(loopback_pg=sys.argv[1:] in (["--postgres-loopback"], ["--postgres-actors"]))
    )
