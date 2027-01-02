"""Closed DTOs pinned to the User 0007 wire contract."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Issue(Model):
    code: str
    field: str | None
    message: str


class Failure(Model):
    code: str
    errors: list[Issue]
    message: str
    request_id: UUID


class Account(Model):
    email: str
    first_name: str
    id: UUID
    last_name: str
    organization_id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    status: Literal["active", "suspended", "deleted", "unverified"]


class Page_Account_(Model):
    has_more: bool
    items: Annotated[list[Account], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class Invitation(Model):
    expires_at: datetime
    id: UUID
    kind: Literal["accounts", "team"]
    recipient_hint: Annotated[str, Field(max_length=255, pattern=r"^[^\s@]\*{3}@[a-zA-Z0-9.-]+$")]
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    status: Literal["pending", "issued", "revoked", "expired", "accepted", "failed"]


class Page_Invitation_(Model):
    has_more: bool
    items: Annotated[list[Invitation], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class AccountInvite(Model):
    confirm: Literal[True]
    email: Annotated[
        str,
        Field(
            min_length=5,
            max_length=254,
            pattern="^[a-zA-Z0-9_+.-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,63}$",
        ),
    ]
    membership: Literal["user"]
    organization_id: UUID
    product_key: Literal["user"]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class Target(Model):
    id: UUID
    type: Literal[
        "admin_role",
        "admin_profile",
        "account_user",
        "service",
        "invitation",
        "admin_session",
        "customer_session",
    ]


class Approval(Model):
    approver_id: UUID | None
    decision_at: datetime | None
    environment: Literal["dev", "staging", "prod"]
    execution_code: str | None
    expires_at: datetime
    id: UUID
    operation: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    requester_id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    service_key: Literal["user"]
    status: Literal[
        "pending",
        "approved",
        "executing",
        "executed",
        "rejected",
        "expired",
        "superseded",
        "failed",
    ]
    target: Target


class OperationStatus(Model):
    approval_id: UUID
    id: UUID
    result_code: str | None
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    status: Literal[
        "pending",
        "approved",
        "executing",
        "executed",
        "rejected",
        "expired",
        "superseded",
        "failed",
    ]


class Decision(Model):
    confirm: Literal[True]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class AccountPatch(Model):
    confirm: Literal[True]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    first_name: Annotated[
        str, Field(min_length=1, max_length=70, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._'-]*$")
    ]
    last_name: Annotated[
        str, Field(min_length=1, max_length=70, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._'-]*$")
    ]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class Page_Approval_(Model):
    has_more: bool
    items: Annotated[list[Approval], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class Assignment(Model):
    environment: Literal["dev", "staging", "prod"]
    role_id: UUID
    service_key: Literal["user", "docsbee", "email"] | None


class ChangeSummary(Model):
    adapter: str | None = None
    assignments: list[Assignment] | None
    changed_fields: list[str]
    description: str | None
    display_name: str | None = None
    endpoint_key: str | None = None
    first_name: str | None = None
    key: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")] | None
    last_name: str | None = None
    name: str | None
    organization_id: UUID | None = None
    permission_keys: list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]] | None
    reason_code: str
    recipient_hint: (
        Annotated[str, Field(max_length=255, pattern=r"^[^\s@]\*{3}@[a-zA-Z0-9.-]+$")] | None
    ) = None
    service: Literal["user", "docsbee", "email"] | None = None
    subject_id: UUID | None = None


class ApprovalDetail(Model):
    approver_id: UUID | None
    decision_at: datetime | None
    environment: Literal["dev", "staging", "prod"]
    execution_code: str | None
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)] | None
    expires_at: datetime
    id: UUID
    intent_digest: Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
    operation: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    requester_id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    service_key: Literal["user"]
    status: Literal[
        "pending",
        "approved",
        "executing",
        "executed",
        "rejected",
        "expired",
        "superseded",
        "failed",
    ]
    summary: ChangeSummary
    target: Target


class Role(Model):
    description: str | None
    environment: Literal["dev", "staging", "prod"]
    id: UUID
    key: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    name: str
    permissions: Annotated[
        list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]], Field(max_length=100)
    ]
    protected: bool
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    updated_at: datetime


class Identity(Model):
    allowed_environments: list[Literal["dev", "staging", "prod"]]
    display_name: str
    effective_permission_keys: list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]]
    email: str
    id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    roles: Annotated[list[Assignment], Field(max_length=50)]
    status: Literal["active"]
    user_id: UUID


class Result(Model):
    effective_at: datetime
    id: UUID
    request_id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    status: Literal[
        "retired",
        "applied",
        "issued",
        "revoked",
        "candidate",
        "enabled",
        "disabled",
        "suspended",
        "active",
        "deleted",
        "unverified",
        "recovery_locked",
        "pending_enrollment",
    ]


class Execution(Model):
    approval_id: UUID
    result: Role | Identity | Result
    status: Literal["executed"]


class Event(Model):
    action: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    actor_id: UUID | None
    environment: Literal["dev", "staging", "prod"]
    id: UUID
    occurred_at: datetime
    outcome: str
    reason_code: str | None
    request_id: UUID
    service: Literal["user"]
    target_id: UUID | None


class Page_Event_(Model):
    has_more: bool
    items: Annotated[list[Event], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class Csrf(Model):
    csrf_token: str
    expires_at: datetime


class Login(Model):
    email: Annotated[
        str, Field(min_length=3, max_length=255, pattern="^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$")
    ]
    environment: Literal["dev", "staging", "prod"]
    password: Annotated[
        str,
        Field(
            min_length=1,
            max_length=128,
            repr=False,
            json_schema_extra={"writeOnly": True, "format": "password"},
        ),
    ]


class ChallengeResponse(Model):
    challenge_id: UUID
    expires_in: Annotated[int, Field(ge=1, le=600)]
    resend_after: int | None
    stage: Literal["email_otp", "totp", "totp_enrollment", "recovery"]


class Scope(Model):
    environment: Literal["dev", "staging", "prod"]
    operation_id: Literal["admin.services.health.read"] = "admin.services.health.read"
    service_key: Literal["user", "docsbee", "email"]
    request_id: UUID
    resource_type: Literal["health"] = "health"
    resource_id: None = None


class Delegate(Scope):
    session_id: UUID
    scope_digest: str = Field(pattern="^[0-9a-f]{64}$")


class Grant(Model):
    grant: str = Field(
        repr=False, max_length=4096, pattern=r"^[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+$"
    )
    expires_at: datetime


class Empty(Model):
    pass


class Done(Model):
    completed: Literal[True]


class Confirm(Model):
    challenge_id: UUID
    totp: Annotated[str, Field(pattern="^[0-9]{6}$")]


class Enrollment(Model):
    challenge_id: UUID
    expires_at: datetime
    provisioning_uri: Annotated[
        str,
        Field(
            repr=False,
            min_length=60,
            max_length=1024,
            pattern=r"^otpauth://totp/[^/?#]+\?secret=[A-Z2-7]{32}&issuer=[^&#]+&algorithm=SHA1&digits=6&period=30$",
        ),
    ]


class RecoverySet(Model):
    codes: Annotated[
        list[Annotated[str, Field(pattern="^[A-Za-z0-9_-]{22}$")]],
        Field(min_length=10, max_length=10, repr=False),
    ]
    issued_at: datetime


class ChallengeRef(Model):
    challenge_id: UUID


class Recover(Model):
    challenge_id: UUID
    recovery_code: Annotated[
        str,
        Field(
            min_length=22,
            max_length=22,
            repr=False,
            json_schema_extra={"writeOnly": True, "format": "password"},
        ),
    ]


class SessionResult(Model):
    absolute_expires_at: datetime
    access_expires_at: datetime
    environment: Literal["dev", "staging", "prod"]
    idle_expires_at: datetime
    reauthenticated_at: datetime | None
    session_id: UUID


class StepStart(Model):
    environment: Literal["dev", "staging", "prod"]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)] | None
    intent_digest: Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
    operation_id: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    password: Annotated[
        str,
        Field(
            min_length=1,
            max_length=128,
            repr=False,
            json_schema_extra={"writeOnly": True, "format": "password"},
        ),
    ]
    service_key: Literal["user", "docsbee", "email"]
    target_id: UUID | None


class Verify(Model):
    challenge_id: UUID
    code: Annotated[str, Field(pattern="^[0-9]{6}$")]
    stage: Literal["email_otp", "totp"]


class Proof(Model):
    expires_at: datetime
    operation_id: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    target_id: UUID | None


class AcceptTeam(Model):
    email: Annotated[
        str,
        Field(
            min_length=5,
            max_length=254,
            pattern="^[a-zA-Z0-9_+.-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,63}$",
        ),
    ]
    environment: Literal["dev", "staging", "prod"]
    invitation_id: UUID
    password: Annotated[
        str,
        Field(
            min_length=1,
            max_length=128,
            repr=False,
            json_schema_extra={"writeOnly": True, "format": "password"},
        ),
    ]
    token: Annotated[
        str,
        Field(
            min_length=43,
            max_length=43,
            repr=False,
            json_schema_extra={"writeOnly": True, "format": "password"},
        ),
    ]


class Accepted(Model):
    status: Literal["pending_enrollment", "activated"]


class Capabilities(Model):
    actions: list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]]
    environment: Literal["dev", "staging", "prod"]
    external_integrity: Literal["unavailable"]
    invitation_transport: Literal["configured", "unavailable"]
    permissions: list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]]
    service_key: Literal["user"]


class Environment(Model):
    display_name: str
    key: Literal["dev", "staging", "prod"]
    service_keys: list[Literal["user", "docsbee", "email"]]


class Switch(Model):
    confirm: Literal[True]
    environment: Literal["dev", "staging", "prod"]


class TeamDetail(Model):
    assignments: Annotated[list[Assignment], Field(max_length=50)]
    display_name: str
    eligible_until: datetime
    email: str
    id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    status: Literal["active", "pending_enrollment", "suspended", "deleted", "recovery_locked"]


class Organization(Model):
    id: UUID
    name: str
    status: Literal["active", "suspended", "deleted"]


class Page_Organization_(Model):
    has_more: bool
    items: Annotated[list[Organization], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class Permission(Model):
    assignable: bool
    description: str
    key: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]
    service_key: Literal["user", "docsbee", "email", "*"]


class Page_Permission_(Model):
    has_more: bool
    items: Annotated[list[Permission], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class Readiness(Model):
    environment: Literal["dev", "staging", "prod"]
    invitation_transport: Literal["configured", "unavailable"]
    service_key: Literal["user"]
    status: Literal["ready"]


class Page_Role_(Model):
    has_more: bool
    items: Annotated[list[Role], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class RoleCreate(Model):
    confirm: Literal[True]
    description: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    key: Annotated[str, Field(pattern="^[a-z][a-z0-9_]{1,59}$")]
    name: Annotated[
        str, Field(min_length=2, max_length=80, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._()-]+$")
    ]
    permission_keys: Annotated[
        list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]], Field(max_length=100)
    ]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class RolePatch(Model):
    confirm: Literal[True]
    description: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    name: (
        Annotated[
            str, Field(min_length=2, max_length=80, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._()-]+$")
        ]
        | None
    ) = None
    permission_keys: (
        Annotated[
            list[Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")]], Field(max_length=100)
        ]
        | None
    ) = None
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class ServiceEntry(Model):
    adapter: str
    endpoint_key: str
    environment: Literal["dev", "staging", "prod"]
    id: UUID
    name: str
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    service: Literal["user", "docsbee", "email"]
    status: Literal["candidate", "enabled", "disabled"]
    updated_at: datetime


class Page_ServiceEntry_(Model):
    has_more: bool
    items: Annotated[list[ServiceEntry], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class ServiceCreate(Model):
    adapter: Literal["user-v1", "docsbee-v1", "email-v1"]
    confirm: Literal[True]
    endpoint_key: Annotated[
        str, Field(pattern="^(user|docsbee|email)\\.(dev|staging|prod)\\.internal$")
    ]
    environment: Literal["dev", "staging", "prod"]
    name: Annotated[
        str, Field(min_length=2, max_length=80, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._()-]+$")
    ]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]
    service: Literal["user", "docsbee", "email"]


class ServiceUpdate(Model):
    confirm: Literal[True]
    endpoint_key: Annotated[
        str, Field(pattern="^(user|docsbee|email)\\.(dev|staging|prod)\\.internal$")
    ]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    name: Annotated[
        str, Field(min_length=2, max_length=80, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._()-]+$")
    ]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class TeamMember(Model):
    display_name: str
    eligible_until: datetime
    email: str
    id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    status: Literal["active", "pending_enrollment", "suspended", "deleted", "recovery_locked"]


class Page_TeamMember_(Model):
    has_more: bool
    items: Annotated[list[TeamMember], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class TeamInvite(Model):
    assignments: Annotated[list[Assignment], Field(min_length=1, max_length=50)]
    confirm: Literal[True]
    email: Annotated[
        str,
        Field(
            min_length=5,
            max_length=254,
            pattern="^[a-zA-Z0-9_+.-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,63}$",
        ),
    ]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]
    subject_id: UUID


class SessionDecision(Model):
    confirm: Literal[True]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]
    subject_id: UUID


class Rename(Model):
    confirm: Literal[True]
    display_name: Annotated[
        str, Field(min_length=2, max_length=80, pattern="^[\\p{L}\\p{N}][\\p{L}\\p{N} ._()-]+$")
    ]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class Assign(Model):
    assignments: Annotated[list[Assignment], Field(max_length=50)]
    confirm: Literal[True]
    expected_revision: Annotated[int, Field(ge=1, le=2147483647)]
    reason: Annotated[str, Field(min_length=10, max_length=500)]
    reason_code: Literal[
        "access_review", "staff_change", "policy_change", "security_incident", "other"
    ]


class AdminSession(Model):
    activity_at: datetime
    authenticated_at: datetime
    environment: Literal["dev", "staging", "prod"]
    expires_at: datetime
    id: UUID
    revision: Annotated[int, Field(ge=1, le=2147483647)]
    subject_id: UUID


class Page_AdminSession_(Model):
    has_more: bool
    items: Annotated[list[AdminSession], Field(max_length=100)]
    next_cursor: str | None
    page_size: Annotated[int, Field(ge=1, le=100)]


class AccountsQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    q: Annotated[str, Field(min_length=1, max_length=80, pattern="^[\\w ._-]+$")] | None = None
    status: Literal["active", "suspended", "deleted", "unverified"] | None = None
    organization_id: UUID | None = None
    product_key: Literal["user", "docsbee", "email"] | None = None


class AccountsInvitationsQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None


class ApprovalsQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    status: (
        Literal[
            "pending",
            "approved",
            "executing",
            "executed",
            "rejected",
            "expired",
            "superseded",
            "failed",
        ]
        | None
    ) = None
    operation: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")] | None = None


class AuditEventsQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    environment: Literal["dev", "staging", "prod"] | None = None
    service: Literal["user", "docsbee", "email"] = "user"
    actor_id: UUID | None = None
    action: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")] | None = None
    outcome: Annotated[str, Field(pattern="^[a-z][a-z0-9_.-]{1,79}$")] | None = None
    start: datetime | None = None
    end: datetime | None = None


class OrganizationsQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    q: Annotated[str, Field(min_length=1, max_length=80, pattern="^[\\w ._-]+$")] | None = None
    status: Literal["active", "suspended", "deleted"] | None = None


class PermissionsQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    q: Annotated[str, Field(min_length=1, max_length=80, pattern="^[\\w ._-]+$")] | None = None


class ServicesQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    q: Annotated[str, Field(min_length=1, max_length=80, pattern="^[\\w ._-]+$")] | None = None
    status: Literal["enabled", "disabled"] | None = None


class TeamQuery(Model):
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    q: Annotated[str, Field(min_length=1, max_length=80, pattern="^[\\w ._-]+$")] | None = None
    status: (
        Literal["active", "pending_enrollment", "suspended", "deleted", "recovery_locked"] | None
    ) = None
    sort: Literal["id", "-id"] = "id"
