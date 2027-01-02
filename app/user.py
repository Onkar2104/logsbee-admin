"""The fixed User target enforces live session and object policy on every operation."""

import re
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Any
from uuid import UUID

import httpx2 as httpx
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app import dto
from app.catalog import ERROR, FIELDS, INTERNAL, PUBLIC, READS, SUCCESS, Operation
from app.common import Problem, document, event
from app.config import Settings
from app.security import (
    ACCESS,
    BAD,
    BROWSER,
    CLEAR,
    CSRF,
    FLOW,
    REFRESH,
    STEP,
    Browser,
    authorize,
    clear,
    translate,
)


class Envelope[T](dto.Model):
    code: str
    message: str
    request_id: UUID
    data: T


@dataclass(repr=False)
class Result:
    status: int
    envelope: Envelope[Any]
    cookies: dict[str, tuple[str, int]]
    operation: UUID | None = None

    def response(self, op: Operation) -> JSONResponse:
        response = JSONResponse(self.envelope.model_dump(mode="json"), self.status)
        if self.operation:
            response.headers["X-Operation-ID"] = str(self.operation)
            response.headers["Location"] = PUBLIC + "/approvals/" + str(self.operation)
        if op.path in CLEAR:
            clear(response)
        for name, (value, age) in self.cookies.items():
            response.set_cookie(
                name, value, max_age=age, secure=True, httponly=True, samesite="strict"
            )
            if name == CSRF and value:
                response.headers["X-CSRF-Token"] = value
        return response


REPLIES: dict[str, type[Envelope[Any]]] = {
    "DELEGATION_ISSUED": Envelope[dto.Grant],
    "ACCOUNTS_RETRIEVED": Envelope[dto.Page_Account_],
    "INVITATIONS_RETRIEVED": Envelope[dto.Page_Invitation_],
    "APPROVAL_REQUIRED": Envelope[dto.Approval],
    "OPERATION_RETRIEVED": Envelope[dto.OperationStatus],
    "ACCOUNT_RETRIEVED": Envelope[dto.Account],
    "APPROVALS_RETRIEVED": Envelope[dto.Page_Approval_],
    "APPROVAL_RETRIEVED": Envelope[dto.ApprovalDetail],
    "ADMIN_ROLES_ASSIGNED": Envelope[dto.Execution],
    "ADMIN_ROLE_CREATED": Envelope[dto.Execution],
    "ADMIN_ROLE_DELETED": Envelope[dto.Execution],
    "ADMIN_ROLE_UPDATED": Envelope[dto.Execution],
    "APPROVAL_ACCEPTED": Envelope[dto.Approval],
    "OWNER_CHANGE_APPLIED": Envelope[dto.Execution],
    "APPROVAL_REJECTED": Envelope[dto.Approval],
    "ADMIN_AUDIT_RETRIEVED": Envelope[dto.Page_Event_],
    "ADMIN_AUDIT_EVENT_RETRIEVED": Envelope[dto.Event],
    "CSRF_TOKEN_ISSUED": Envelope[dto.Csrf],
    "ADMIN_OTP_REQUIRED": Envelope[dto.ChallengeResponse],
    "ADMIN_LOGOUT_SUCCESS": Envelope[dto.Done],
    "ADMIN_MFA_ENROLLED": Envelope[dto.RecoverySet],
    "ADMIN_MFA_ENROLLMENT_REQUIRED": Envelope[dto.ChallengeResponse],
    "ADMIN_MFA_RECOVERY_STARTED": Envelope[dto.ChallengeResponse],
    "ADMIN_RECOVERY_CODES_REGENERATED": Envelope[dto.RecoverySet],
    "ADMIN_SESSION_REFRESHED": Envelope[dto.SessionResult],
    "ADMIN_REAUTHENTICATED": Envelope[dto.Proof],
    "ADMIN_TOTP_REQUIRED": Envelope[dto.ChallengeResponse],
    "INVITATION_ACCEPTED": Envelope[dto.Accepted],
    "ADMIN_LOGIN_SUCCESS": Envelope[dto.Identity],
    "OWNER_CAPABILITIES_RETRIEVED": Envelope[dto.Capabilities],
    "ENVIRONMENTS_RETRIEVED": Envelope[list[dto.Environment]],
    "ADMIN_ENVIRONMENT_SWITCHED": Envelope[dto.Identity],
    "ADMIN_PROFILE_RETRIEVED": Envelope[dto.Identity],
    "ORGANIZATIONS_RETRIEVED": Envelope[dto.Page_Organization_],
    "ORGANIZATION_RETRIEVED": Envelope[dto.Organization],
    "ADMIN_PERMISSIONS_RETRIEVED": Envelope[dto.Page_Permission_],
    "OWNER_READY": Envelope[dto.Readiness],
    "ADMIN_ROLES_RETRIEVED": Envelope[dto.Page_Role_],
    "ADMIN_ROLE_RETRIEVED": Envelope[dto.Role],
    "SERVICES_RETRIEVED": Envelope[dto.Page_ServiceEntry_],
    "DISCOVERY_CANDIDATES_RETRIEVED": Envelope[dto.Page_ServiceEntry_],
    "SERVICE_RETRIEVED": Envelope[dto.ServiceEntry],
    "ADMIN_TEAM_RETRIEVED": Envelope[dto.Page_TeamMember_],
    "ADMIN_SESSIONS_RETRIEVED": Envelope[dto.Page_AdminSession_],
}


def response_model(op: Operation, code: str) -> type[Envelope[Any]]:
    if op.path == "/auth/mfa/enroll":
        return Envelope[dto.Enrollment]
    if op.path == "/team/{id}" and op.method == "GET":
        return Envelope[dto.TeamDetail]
    return REPLIES[code]


def validate_error(raw: bytes, status: int, rid: UUID, op: Operation) -> Problem:
    failure = dto.Failure.model_validate_json(raw)
    if (
        ERROR[failure.code] != (status, failure.message)
        or failure.request_id != rid
        or len(failure.errors) > 10
    ):
        raise Problem(BAD)
    known = set(FIELDS.values()) | {("INVALID_FORMAT", "Enter a valid value.")}
    fields = {"id", "key", "service"} | {
        field for model in (op.body, op.query) if model for field in model.model_fields
    }
    for issue in failure.errors:
        if (
            (issue.code, issue.message) not in known
            or issue.field is not None
            and issue.field not in fields
        ):
            raise Problem(BAD)
    return Problem(failure.code, failure.errors)


def verify_data(data: Any, code: str, env: str, identifier: str, params: dict[str, str]) -> None:
    if isinstance(data, list):
        for entry in data:
            if not isinstance(entry, dto.Environment) or entry.key != env:
                raise Problem(BAD)
    if isinstance(data, dto.ApprovalDetail) and any(
        a.environment != env for a in data.summary.assignments or []
    ):
        raise Problem(BAD)
    if isinstance(data, dto.TeamDetail) and any(a.environment != env for a in data.assignments):
        raise Problem(BAD)
    if isinstance(data, dto.Role) and len(set(data.permissions)) != len(data.permissions):
        raise Problem(BAD)
    if isinstance(data, dto.OperationStatus) and data.approval_id != data.id:
        raise Problem(BAD)
    if (
        isinstance(data, (dto.Approval, dto.ApprovalDetail))
        and data.approver_id == data.requester_id
    ):
        raise Problem(BAD)
    if getattr(data, "environment", env) != env:
        raise Problem(BAD)
    if isinstance(data, dto.Identity) and (
        env not in data.allowed_environments or any(r.environment != env for r in data.roles)
    ):
        raise Problem(BAD)
    if (
        isinstance(data, dto.Approval)
        and {
            "APPROVAL_REQUIRED": "pending",
            "APPROVAL_ACCEPTED": "approved",
            "APPROVAL_REJECTED": "rejected",
        }.get(code, data.status)
        != data.status
    ):
        raise Problem(BAD)
    if (
        identifier
        and not isinstance(data, (dto.Approval, dto.OperationStatus, dto.Execution))
        and hasattr(data, "id")
        and str(data.id) != identifier
    ):
        raise Problem(BAD)
    if hasattr(data, "next_cursor"):
        if (
            data.page_size != int(params.get("page_size", "20"))
            or len(data.items) > data.page_size
            or data.has_more != bool(data.next_cursor)
        ):
            raise Problem(BAD)
        for item in data.items:
            verify_data(item, code, env, "", {})
    if isinstance(data, dto.RecoverySet) and len(set(data.codes)) != 10:
        raise Problem(BAD)
    if isinstance(data, dto.Execution):
        verify_data(data.result, code, env, "", {})
    if isinstance(data, dto.ServiceEntry) and (
        data.endpoint_key != f"{data.service}.{env}.internal"
        or data.adapter != data.service + "-v1"
    ):
        raise Problem(BAD)
    if isinstance(data, dto.Event) and any(
        not re.fullmatch("[a-zA-Z0-9._-]{1,80}", value)
        for value in (data.outcome, data.reason_code)
        if value is not None
    ):
        raise Problem(BAD)
    if (
        isinstance(data, dto.OperationStatus)
        and data.result_code
        and data.result_code not in SUCCESS
        and data.result_code not in ERROR
    ):
        raise Problem(BAD)


def validate_reply(
    op: Operation, ctx: Browser, status: int, h: httpx.Headers, raw: bytes, env: str
) -> Result:
    try:
        if (
            len(h.get_list("content-type")) != 1
            or h.get("X-Request-ID") != str(ctx.rid)
            or h.get("content-type", "").split(";")[0] != "application/json"
        ):
            raise Problem(BAD)
        parsed = document(raw)
        if status >= 400:
            raise validate_error(raw, status, ctx.rid, op)
        code = parsed["code"]
        if (
            code not in op.codes
            or status != SUCCESS[code][0]
            or parsed["message"] != SUCCESS[code][1]
        ):
            raise Problem(BAD)
        envelope = response_model(op, code).model_validate_json(raw)
        if envelope.request_id != ctx.rid:
            raise Problem(BAD)
        data = envelope.data
        verify_data(
            data,
            code,
            env,
            ctx.identifier if "{id}" in op.path else "",
            ctx.params if op.query else {},
        )
        operation = None
        if op.approval:
            operation = data.id if isinstance(data, dto.Approval) else data.approval_id
            if op.path.startswith("/approvals/") and str(operation) != ctx.identifier:
                raise Problem(BAD)
            if code != "OPERATION_RETRIEVED" and (
                h.get("X-Operation-ID") != str(operation)
                or h.get("Location") != f"{INTERNAL}/approvals/{operation}"
            ):
                raise Problem(BAD)
        cookies = translate(h.get_list("set-cookie"), op, code, data)
        return Result(status, envelope, cookies, operation)
    except (ValueError, TypeError, KeyError, RecursionError, ValidationError):
        raise Problem(BAD) from None


def allowed_credentials(ctx: Browser, op: Operation) -> str:
    if op.path == "/delegations":
        return f"{ACCESS}={ctx.cookies[ACCESS]}"
    if op.path == "/auth/csrf":
        return ""
    if op.scope == "challenge":
        keys = {CSRF, FLOW, BROWSER}
        if op.path == "/auth/resend":
            keys.add(ACCESS)
    elif op.scope == "refresh":
        keys = {REFRESH, CSRF, ACCESS}
    else:
        keys = {ACCESS, CSRF}
        if op.approval or op.path.endswith("/regenerate"):
            keys.add(STEP)
        if op.path == "/auth/step-up/verify":
            keys.add(FLOW)
    return "; ".join(f"{k}={v}" for k, v in ctx.cookies.items() if k in keys)


class User:
    """Shared async HTTPX pool. Use raw transport to avoid a cross-user cookie jar."""

    def __init__(self, cfg: Settings, pool: httpx.AsyncBaseTransport):
        self.cfg = cfg
        self.pool = pool
        self.url = f"https://{cfg.user_ip}:{cfg.user_port}{INTERNAL}"
        self.timeout = httpx.Timeout(
            cfg.read_ms / 1000, connect=cfg.connect_ms / 1000, pool=cfg.connect_ms / 1000
        )

    async def call(
        self, ctx: Browser, op: Operation, params: dict[str, str] | None = None
    ) -> Result:
        headers = {
            k: v
            for k, v in ctx.headers.items()
            if op.method != "GET" or k in ("Origin", "X-LogsBee-Environment", "X-Request-ID")
        }
        if op.user_header:
            headers["X-LogsBee-Service"] = "user"
        headers["Accept-Encoding"] = "identity"
        cookies = allowed_credentials(ctx, op)
        if cookies:
            headers["Cookie"] = cookies
        if op.body:
            headers["Content-Type"] = "application/json"
        path = op.path.replace("{id}", ctx.identifier)
        if params is not None:
            ctx = replace(ctx, params=params)
        request = httpx.Request(
            op.method,
            self.url + path,
            params=ctx.params,
            headers=headers,
            content=ctx.body if op.body else None,
            extensions={"timeout": self.timeout.as_dict()},
        )
        start = perf_counter()
        status = 503
        try:
            response = await self.pool.handle_async_request(request)
            try:
                status = response.status_code
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise Problem(BAD)
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(content) + len(chunk) > self.cfg.response_bytes:
                        raise Problem(BAD)
                    content.extend(chunk)
                return validate_reply(
                    op, ctx, status, response.headers, bytes(content), self.cfg.environment
                )
            finally:
                await response.aclose()
        except (httpx.TimeoutException, TimeoutError):
            status = 504
            raise Problem("UPSTREAM_TIMEOUT") from None
        except (httpx.RequestError, OSError):
            raise Problem("SERVICE_UNAVAILABLE") from None
        finally:
            event(self.cfg, ctx.rid, op.method, op.path, start, status, True)

    async def authority(self, ctx: Browser, scope: str) -> dto.Identity:
        reply = await self.call(ctx, READS["/me"], {})
        identity: dto.Identity = reply.envelope.data
        authorize(identity, scope, self.cfg.environment)
        return identity

    async def execute(self, ctx: Browser, op: Operation) -> Result:
        if op.scope.startswith("admin."):
            await self.authority(ctx, op.scope)
        return await self.call(ctx, op)
