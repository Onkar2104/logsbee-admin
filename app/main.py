"""LogsBee Admin BFF. No lifespan side effects on import."""

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import dto
from app.catalog import OPERATIONS, PUBLIC, READS, Operation
from app.common import Problem, event
from app.config import Settings
from app.dashboard import Dashboard, dashboard
from app.development import DOC_POLICY, VIEWER, local, viewer
from app.documentation import schema
from app.security import ENV, SERVICE, Browser, Limiter, browser, canonical_id, clear
from app.user import Envelope, User

SUMMARY = Operation(
    "GET", "/dashboard", "active", "Aggregate permitted owner projections", ("DASHBOARD_RETRIEVED",)
)
HEALTH = Operation("GET", "/health/ready", "challenge", "Check required dependency", ())


async def boundary(request: Request, cfg: Settings, limit: Limiter) -> None:
    h = request.headers
    local_read = local(request, cfg)
    if cfg.origin == "https://admin.example.test:8010" and not local_read:
        if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
            raise Problem("ORIGIN_DENIED")
    expected = "http://" + h.get("host", "") if local_read else cfg.origin
    direct_docs = (
        cfg.environment == "dev"
        and cfg.swagger
        and cfg.origin == "https://admin.example.test:8010"
        and request.method == "GET"
        and request.url.path == "/docs"
        and request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
        and h.get("sec-fetch-site") == "none"
    )
    if (
        (not local_read and (request.url.scheme != "https" or h.get("host") != cfg.origin[8:]))
        or h.get("origin", expected) != expected
        or (h.get("sec-fetch-site", "same-origin") != "same-origin" and not direct_docs)
    ):
        raise Problem("ORIGIN_DENIED")
    if request.method != "GET" and h.get("origin") != cfg.origin:
        raise Problem("ORIGIN_DENIED")
    keys = [k for k, _ in h.raw]
    if len(keys) > 64 or sum(len(k) + len(v) for k, v in h.raw) > 24576:
        raise Problem("PAYLOAD_TOO_LARGE")
    seen = set()
    for k, v in h.raw:
        name = k.decode("latin1").lower()
        if (
            name in seen
            or name.startswith(("x-forwarded", "x-admin-", "x-internal", "proxy-"))
            or name
            in {
                "authorization",
                "forwarded",
                "transfer-encoding",
                "content-encoding",
                "upgrade",
                "x-http-method-override",
            }
            or b"\r" in v
            or b"\n" in v
            or b"\x00" in v
        ):
            raise Problem("INVALID_REQUEST")
        seen.add(name)
    if len(request.scope["query_string"]) > 8192:
        raise Problem("PAYLOAD_TOO_LARGE")
    request.state.source = limit.apply(request)
    length = h.get("content-length", "0")
    if not re.fullmatch("[0-9]{1,9}", length):
        raise Problem("INVALID_REQUEST")
    if int(length) > cfg.request_bytes:
        raise Problem("PAYLOAD_TOO_LARGE")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > cfg.request_bytes:
            raise Problem("PAYLOAD_TOO_LARGE")
        content.extend(chunk)
    if len(content) != int(length):
        raise Problem("INVALID_REQUEST")
    request.state.content = bytes(content)


def secure(response: Response, rid: UUID, origin: str) -> None:
    response.headers.update(
        {
            "X-Request-ID": str(rid),
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            "Strict-Transport-Security": "max-age=31536000",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
            "Access-Control-Expose-Headers": "X-Request-ID, X-CSRF-Token, X-Operation-ID, Location, Retry-After",
        }
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    # Load runtime configuration only once, at lifespan startup. Imports remain inert.
    def config() -> Settings:
        nonlocal settings
        if settings is None:
            settings = Settings()
        return settings

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        cfg = config()
        cfg.configure_logging()
        app.state.limiter = Limiter(cfg)
        transport = cfg.transport()
        app.state.user = User(cfg, transport)
        try:
            yield
        finally:
            await transport.aclose()

    class AdminAPI(FastAPI):
        def openapi(self) -> dict[str, Any]:
            if self.openapi_schema is None:
                cfg = config()
                self.openapi_schema = schema(self, cfg.environment, cfg.origin)
            return self.openapi_schema

    app = AdminAPI(
        title="LogsBee Admin",
        version="1.0.0",
        lifespan=lifespan,
        redirect_slashes=False,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # Authorize and instrument in the current ASGI task. This avoids a second task group
    # and memory stream per call while preserving the owner preflight and deadline.
    class RequestBoundary:
        def __init__(self, app: ASGIApp) -> None:
            self.upstream = app

        async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
            if scope["type"] != "http":
                await self.upstream(scope, receive, send)
                return
            request = Request(scope, receive)
            cfg = config()
            start = perf_counter()
            incoming = request.headers.get("X-Request-ID", "")
            rid = UUID(incoming) if canonical_id(incoming) else uuid4()
            request.state.rid = rid
            request.state.template = "unmatched"
            failure: Exception | None = None
            sent = False

            async def reply(message: Message) -> None:
                nonlocal sent
                if message["type"] == "http.response.start":
                    sent = True
                    header = Response(status_code=message["status"])
                    header.raw_headers = list(message.get("headers", []))
                    if (
                        request.method == "POST"
                        and getattr(request.state, "logout_verified", False)
                    ) or (
                        header.status_code == 401 and request.url.path == PUBLIC + "/auth/refresh"
                    ):
                        clear(header)
                    secure(header, rid, cfg.origin)
                    if local(request, cfg):
                        for key in (
                            "Strict-Transport-Security",
                            "Access-Control-Allow-Origin",
                            "Access-Control-Allow-Credentials",
                        ):
                            del header.headers[key]
                    if request.url.path in VIEWER and header.status_code == 200:
                        header.headers["Content-Security-Policy"] = DOC_POLICY
                    message["headers"] = header.raw_headers
                    event(
                        cfg,
                        rid,
                        request.method,
                        request.state.template,
                        start,
                        header.status_code,
                        failure=failure,
                    )
                await send(message)

            try:
                request.state.deadline = asyncio.get_running_loop().time() + cfg.budget_ms / 1000
                async with asyncio.timeout_at(request.state.deadline):
                    await boundary(request, cfg, app.state.limiter)
                request.state.verified = True
                if request.url.path in VIEWER:
                    if not cfg.swagger or cfg.environment != "dev":
                        raise Problem("RESOURCE_NOT_FOUND")
                    if request.method != "GET" or request.query_params or request.state.content:
                        raise Problem("INVALID_REQUEST")
                    response: Response = (
                        JSONResponse(app.openapi())
                        if request.url.path.endswith("/openapi.json")
                        else viewer(request.url.path, interactive=(
                            request.url.scheme == "https"
                            and cfg.origin == "https://admin.example.test:8010"
                            and request.client is not None
                            and request.client.host in {"127.0.0.1", "::1"}
                        ))
                    )
                elif request.method == "OPTIONS":
                    response = Response(
                        status_code=204,
                        headers={
                            "Access-Control-Allow-Methods": "GET, POST, PATCH, PUT",
                            "Access-Control-Allow-Headers": f"Content-Type, {ENV}, {SERVICE}, X-Request-ID, X-CSRF-Token, Idempotency-Key",
                        },
                    )
                else:
                    await self.upstream(scope, receive, reply)
                    return
            except Exception as exc:
                if sent:
                    raise
                failure = exc
                fault = (
                    exc
                    if isinstance(exc, Problem)
                    else Problem(
                        "UPSTREAM_TIMEOUT" if isinstance(exc, TimeoutError) else "INTERNAL_ERROR"
                    )
                )
                response = fault.response(rid)
            await response(scope, receive, reply)

    app.add_middleware(RequestBoundary)

    @app.exception_handler(404)
    @app.exception_handler(405)
    async def unknown(request: Request, exc: Any) -> Response:
        return Problem(
            "RESOURCE_NOT_FOUND" if exc.status_code == 404 else "METHOD_NOT_ALLOWED"
        ).response(request.state.rid)

    def endpoint(op: Operation) -> Callable[[Request], Awaitable[Response]]:
        async def dispatch(request: Request) -> Response:
            # Bound the actual handler task so cancellation also closes the transport.
            async with asyncio.timeout_at(request.state.deadline):
                return await handle(request)

        async def handle(request: Request) -> Response:
            request.state.template = op.path
            ctx = browser(request, op, config())
            request.state.logout_verified = op.path == "/auth/logout"
            owner: User = app.state.user
            if op is SUMMARY:
                data = await dashboard(owner, ctx)
                return JSONResponse(
                    Envelope[Dashboard](
                        code="DASHBOARD_RETRIEVED",
                        message="Dashboard summary retrieved.",
                        data=data,
                        request_id=ctx.rid,
                    ).model_dump(mode="json")
                )
            result = await owner.execute(ctx, op)
            return result.response(op)

        return dispatch

    for op in (*OPERATIONS, SUMMARY):
        app.add_api_route(PUBLIC + op.path, endpoint(op), methods=[op.method], name=op.name)

    @app.get(PUBLIC + "/health/live")
    @app.get(PUBLIC + "/health/ready")
    async def health(request: Request) -> Response:
        request.state.template = request.url.path
        if request.query_params or request.state.content:
            raise Problem("INVALID_REQUEST")
        if request.url.path.endswith("/ready"):
            cfg = config()
            ctx = Browser(
                request.state.rid,
                {},
                {
                    "Origin": cfg.origin,
                    ENV: cfg.environment,
                    "X-Request-ID": str(request.state.rid),
                },
                None,
                {},
            )
            try:
                # Fixed mTLS probe with no browser credentials and no writes.
                async with asyncio.timeout_at(request.state.deadline):
                    await app.state.user.call(ctx, READS["/auth/csrf"])
            except (Problem, TimeoutError):
                raise Problem("SERVICE_UNAVAILABLE") from None
        return JSONResponse(
            Envelope[dto.Done](
                code="ADMIN_AVAILABLE",
                message="Admin is available.",
                data=dto.Done(completed=True),
                request_id=request.state.rid,
            ).model_dump(mode="json")
        )

    return app


app = create_app()
