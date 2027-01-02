"""Launch local Admin HTTPS on 8010 using the generated fixed-port profile."""
import os
from pathlib import Path

import uvicorn


def main():
    root = Path(__file__).resolve().parents[1]
    if Path.cwd().resolve() != root:
        raise RuntimeError("Run from Admin repository")
    folder = root / "build" / "fixed-ports-mtls"
    for line in (folder / "profile.env").read_text(encoding="utf-8").splitlines():
        name, value = line.split("=", 1)
        os.environ[name] = value
    if (os.environ.get("ADMIN_ENVIRONMENT") != "dev"
            or os.environ.get("ADMIN_ORIGIN") != "https://admin.example.test:8010"
            or os.environ.get("ADMIN_USER_IP") != "127.0.0.1"
            or os.environ.get("ADMIN_USER_PORT") != "8000"):
        raise RuntimeError("Invalid fixed-port development profile")
    uvicorn.run(
        "app.main:app", host="127.0.0.1", port=8010,
        ssl_certfile=str(folder / "admin-browser.pem"),
        ssl_keyfile=str(folder / "admin-browser.key"),
        proxy_headers=False, access_log=False, ws="none",
    )


if __name__ == "__main__":
    main()
