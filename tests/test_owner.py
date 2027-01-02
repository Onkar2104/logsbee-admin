"""Owner-backed acceptance tests. TLS peer and time are synthetic, policy is live."""

from datetime import timedelta
from uuid import uuid4

from conftest import CSRF, PUBLIC, SYNTHETIC, api, current, onboard, sign_in
from services.admin import policy
from services.admin.management_config import Options
from test_admin_foundation import rationale

from app import dto


def test_browser_session(ctx, web, signed, caplog):
    assert api(web, "/me") == signed[2]
    assert api(web, "/environments")[0]["key"] == "dev"
    api(web, "/environments/switch", {"environment": "prod", "confirm": True}, 409)
    before = web.cookies[CSRF]
    api(web, "/environments/switch", {"environment": "dev", "confirm": True})
    assert web.cookies[CSRF] != before
    previous = dict(web.cookies)
    assert api(web, "/auth/refresh", {})["session_id"]
    assert web.cookies[CSRF] != previous[CSRF]
    current_session = dict(web.cookies)
    web.cookies.clear()
    web.cookies.update(previous)
    api(web, "/auth/refresh", {}, 401)
    web.cookies.update(current_session)
    api(web, "/me", status=401)
    assert SYNTHETIC not in caplog.text and signed[0].email not in caplog.text


def test_management(ctx, web):
    web.owner.state.admin_options = Options(True)
    user, seed, _ = onboard(ctx, 1)
    onboard(ctx, 2)
    me = sign_in(ctx, web, user, seed)
    assert api(web, "/readiness")["status"] == "ready"
    assert api(web, "/capabilities")["invitation_transport"] == "unavailable"
    for page in [
        "team",
        "accounts",
        "organizations",
        "services",
        "services/discovery-candidates",
        "audit-events",
        "team/invitations",
        "accounts/invitations",
        "approvals",
        "roles",
        "permissions",
    ]:
        assert api(web, "/" + page)["page_size"] == 20
    assert api(web, "/team/" + me["id"])["id"] == me["id"]
    assert api(web, "/team/" + me["id"] + "/sessions")["items"]
    for area in ("team", "accounts", "organizations", "services", "services/discovery-candidates"):
        api(web, f"/{area}/{uuid4()}", status=404)
    audit = api(web, "/audit-events?page_size=1")
    event = audit["items"][0]
    assert api(web, "/audit-events/" + event["id"]) == event
    assert api(web, "/audit-events?page_size=1&cursor=" + audit["next_cursor"])["items"] != [event]
    page = api(web, "/permissions?page_size=2")
    assert page["has_more"] and len(page["items"]) == 2
    role = api(web, "/roles")["items"][0]
    assert api(web, "/roles/" + role["id"])["protected"]
    summary = api(web, "/dashboard")
    assert summary["administrators"]["value"] == 2 and summary["health"][0]["state"] == "healthy"
    assert api(web, "/auth/logout", {})["completed"]
    assert not list(web.cookies)
    api(web, "/me", status=401)


def elevate(ctx, web, party, operation, target, body):
    _user, seed = party
    ctx.time += timedelta(seconds=61)
    stage = api(
        web,
        "/auth/step-up",
        {
            "operation_id": operation,
            "target_id": target,
            "expected_revision": body.get("expected_revision"),
            "intent_digest": policy.digest(body),
            "environment": ctx.env,
            "service_key": "user",
            "password": SYNTHETIC,
        },
    )
    challenge = {"challenge_id": stage["challenge_id"]}
    url = "/auth/step-up/verify"
    assert (
        api(web, url, dict(challenge, stage="email_otp", code=web.sent[-1][1]))["stage"] == "totp"
    )
    assert (
        api(web, url, dict(challenge, stage="totp", code=current(ctx, seed)))["operation_id"]
        == operation
    )


import pytest


@pytest.mark.parametrize("withdraw_review", [False, True])
def test_independent(ctx, web, withdraw_review):
    first = onboard(ctx, 1)[:2]
    second = onboard(ctx, 2)[:2]
    sign_in(ctx, web, *first)
    body = dto.RoleCreate(
        key="support", name="Synthetic Team", permission_keys=["admin.roles.read"], **rationale()
    ).model_dump(mode="json", exclude_unset=True)
    key = {"Idempotency-Key": str(uuid4())}
    api(web, "/roles", body, 403, **key)
    elevate(ctx, web, first, "admin.roles.create", None, body)
    reply = web.post(
        PUBLIC + "/roles", json=body, headers={**key, "X-CSRF-Token": web.cookies[CSRF]}
    )
    assert reply.status_code == 202, reply.json()["code"]
    assert reply.json()["code"] == "APPROVAL_REQUIRED"
    pending = reply.json()["data"]
    assert pending["status"] == "pending" and reply.headers["X-Operation-ID"] == pending["id"]
    path = "/approvals/" + pending["id"]
    assert reply.headers["Location"] == PUBLIC + path
    assert api(web, "/roles", body, 200, **key)["status"] == "pending"
    item = api(web, path)
    assert api(web, "/approvals?status=pending")["items"][0]["id"] == pending["id"]
    decision = dto.Decision(expected_revision=item["revision"], **rationale()).model_dump(
        mode="json"
    )
    for action in ("approve", "reject", "confirm-execution"):
        api(web, path + "/" + action, decision, 403, **{"Idempotency-Key": str(uuid4())})
    api(web, "/auth/logout", {})
    sign_in(ctx, web, *second)
    elevate(ctx, web, second, "admin.approvals.approve", item["id"], decision)
    response = api(web, path + "/approve", decision, 202, **{"Idempotency-Key": str(uuid4())})
    assert response["status"] == "approved"
    assert api(web, "/operations/" + item["id"])["status"] == "approved"
    if withdraw_review:
        api(web, "/auth/logout", {})
    web.cookies.clear()
    ctx.time += timedelta(seconds=61)
    sign_in(ctx, web, *first)
    decision["expected_revision"] = response["revision"]
    elevate(ctx, web, first, "admin.approvals.confirm_execution", item["id"], decision)
    if withdraw_review:
        pending_again = api(
            web, path + "/confirm-execution", decision, 202, **{"Idempotency-Key": str(uuid4())}
        )
        assert pending_again["status"] == "approved"
        assert not any(role["key"] == "support" for role in api(web, "/roles")["items"])
        return
    result = api(
        web, path + "/confirm-execution", decision, 201, **{"Idempotency-Key": str(uuid4())}
    )
    assert result["status"] == "executed"
    assert api(web, "/operations/" + item["id"])["status"] == "executed"


def test_privacy_and_live_revocation(ctx, web, caplog):
    import uuid

    from models import admin_model as models
    from services.admin import tokens
    from sqlalchemy import select
    from test_admin_management import organization, person

    web.owner.state.admin_options = Options(True)
    actor, seed, _ = onboard(ctx, 1)
    onboard(ctx, 2)
    org = organization(ctx)
    customer = person(ctx, "client")
    customer.account_id = org.account_id
    ctx.db.commit()
    identity = sign_in(ctx, web, actor, seed)
    record = api(web, "/accounts/" + str(customer.id))
    assert set(record) == set(dto.Account.model_fields)
    assert api(web, "/organizations/" + str(org.account_id))["id"] == str(org.account_id)
    assert customer.email not in caplog.text
    for action in ("delete", "suspend", "revoke-sessions"):
        path = "/team/" + identity["id"] + "/" + action
        api(
            web,
            path,
            dict(expected_revision=identity["revision"], **rationale()),
            403,
            **{"Idempotency-Key": str(uuid4())},
        )
    assert api(web, "/me")["id"] == identity["id"]
    for feature in (
        "documents",
        "document-activity",
        "custom-templates",
        "cases",
        "storage",
        "impersonate",
        "password",
        "email",
        "session-tokens",
    ):
        api(web, "/accounts/" + str(customer.id) + "/" + feature, status=404)
    for k in (
        "password",
        "email",
        "organization_id",
        "permission_keys",
        "access_token",
        "reset_url",
        "storage",
    ):
        api(
            web,
            "/accounts/" + str(customer.id),
            {k: "untrusted"},
            422,
            method="PATCH",
            **{"Idempotency-Key": str(uuid4())},
        )
    row = ctx.db.scalar(
        select(models.Assignment).where(models.Assignment.profile_id == uuid.UUID(identity["id"]))
    )
    assert row is not None
    ctx.db.delete(row)
    ctx.db.commit()
    rejection = web.get(PUBLIC + "/roles")
    assert rejection.status_code in (401, 403)
    assert "data" not in rejection.json()
    assert actor.email not in caplog.text and tokens.ACCESS not in caplog.text


def test_lost_write_is_not_retried(ctx, web, signed):
    from conftest import httpx

    onboard(ctx, 2)
    action = dto.RoleCreate(
        key="review", name="Review Team", permission_keys=["admin.roles.read"], **rationale()
    ).model_dump(mode="json", exclude_unset=True)
    headers = {"Idempotency-Key": str(uuid4())}
    elevate(ctx, web, signed[:2], "admin.roles.create", None, action)
    adapter = web.app.state.user
    live = adapter.pool

    class Lost(httpx.AsyncBaseTransport):
        writes = 0

        async def handle_async_request(self, request):
            response = await live.handle_async_request(request)
            if request.method == "POST":
                self.writes += 1
                assert response.status_code == 202
                await response.aclose()
                raise httpx.ReadTimeout("simulated post-commit disconnect")
            return response

    broken = Lost()
    adapter.pool = broken
    try:
        api(web, "/roles", action, 504, **headers)
        assert broken.writes == 1
    finally:
        adapter.pool = live
    operation = api(web, "/roles", action, **headers)
    assert operation["status"] == "pending"
    assert api(web, "/operations/" + operation["id"])["approval_id"] == operation["approval_id"]
    assert [item["id"] for item in api(web, "/approvals")["items"]] == [operation["approval_id"]]
