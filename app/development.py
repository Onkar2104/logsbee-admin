"""Development OpenAPI viewer with a closed, loopback-only HTTP surface."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from starlette.responses import HTMLResponse, Response

from app.catalog import PUBLIC
from app.config import Settings

OFFLINE = Path(__file__).resolve().parents[1] / "build" / "swagger"
ASSETS = {
    "swagger-ui-bundle.js": "text/javascript",
    "swagger-ui.css": "text/css",
}
PROBES = {PUBLIC + "/health/live", PUBLIC + "/health/ready"}
SCHEMA = PUBLIC + "/openapi.json"
VIEWER = {
    "/docs",
    "/openapi.json",
    SCHEMA,
    "/docs/initialize.js",
    *("/docs/" + item for item in ASSETS),
}
SOURCES = {"127.0.0.1", "::1"}
DOC_POLICY = "default-src 'none'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def local(request: Request, cfg: Settings) -> bool:
    """Only a direct loopback process can use cleartext, and only for the probes and UI."""
    if (
        cfg.environment != "dev"
        or request.method != "GET"
        or not request.client
        or request.client.host not in SOURCES
    ):
        return False
    hosts = {
        f"{name}:{port}"
        for name in ("127.0.0.1", "localhost")
        for port in (8010, cfg.listener_port)
    }
    return (
        request.url.scheme == "http"
        and request.headers.get("host") in hosts
        and (request.url.path in PROBES or cfg.swagger and request.url.path in VIEWER)
    )


def viewer(path: str, *, interactive: bool = False) -> Response:
    if path == "/docs":
        return HTMLResponse("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LogsBee Admin | Swagger UI</title>
<link rel="stylesheet" href="/docs/swagger-ui.css">
<script defer src="/docs/swagger-ui-bundle.js"></script>
<script defer src="/docs/initialize.js"></script></head>
<body><div id="swagger-ui">Loading Swagger UI. If this message persists, install the pinned local assets using tools/swagger_assets.py.</div></body></html>""")
    if path == "/docs/initialize.js":
        if interactive:
            return Response("""SwaggerUIBundle({
              url: '/openapi.json', dom_id: '#swagger-ui', validatorUrl: null,
              persistAuthorization: false, withCredentials: true, queryConfigEnabled: false,
              supportedSubmitMethods: ['get', 'post', 'put', 'patch'],
              displayRequestDuration: true, deepLinking: true, docExpansion: 'none',
              requestInterceptor: function(req) {
                if (new URL(req.url, location.href).origin !== location.origin) {
                  throw new Error('Only same-origin requests are allowed');
                }
                return req;
              }
            });""", media_type="text/javascript")
        return Response(
            """SwaggerUIBundle({
          url: '/openapi.json', dom_id: '#swagger-ui', validatorUrl: null,
          persistAuthorization: false, withCredentials: false, queryConfigEnabled: false,
          supportedSubmitMethods: [], displayRequestDuration: true, deepLinking: true,
          defaultModelsExpandDepth: -1, docExpansion: 'none'
        });""",
            media_type="text/javascript",
        )
    name = path.removeprefix("/docs/")
    if name not in ASSETS:
        return Response(status_code=404)
    try:
        payload = (OFFLINE / name).read_bytes()
    except OSError:
        return Response(status_code=503)
    return Response(payload, media_type=ASSETS[name])
