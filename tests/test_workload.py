"""Private BFF only. User signs, binds and consumes the exact workload permission."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from conftest import api, sign_in
from models.user_model import User
from schemas.admin_schema import AuthorityCheck
from services.admin import delegation, policy, registry, tokens
from services.admin.management_config import Options
from test_admin_foundation import pair
from test_admin_management import apply, auth_context, change

from app.catalog import PUBLIC
from app.common import Problem
from app.delegation import issue_health
from app.dto import SessionResult
from app.security import CSRF, ENV, Browser


def test_issue_and_consume(ctx, web, monkeypatch):
    ctx.time = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=6)
    web.owner.state.admin_options = Options(True)
    first, other = pair(ctx)
    _actor, _ = first
    operator = auth_context(ctx, first[0])
    operator.owner_options = Options(True)
    service = policy.SERVICES[1]
    candidate = change(
        operator,
        "registry.candidate",
        service=service,
        environment="dev",
        name="Synthetic Service",
        adapter=service + "-v1",
        endpoint_key=registry.endpoint(operator, service),
    )
    candidate.requester_id = auth_context(ctx, other[0]).actor.id
    row = apply(operator, candidate)
    row = apply(operator, change(operator, "registry.approve", row.id, row.revision))
    ctx.config.clients[service] = "a" * 64
    row = apply(operator, change(operator, "registry.enable", row.id, row.revision))
    ctx.db.commit()
    username = ctx.db.get(User, operator.actor.user_id)
    ctx.time = datetime.now(UTC).replace(tzinfo=None)
    sign_in(ctx, web, username, first[1])
    session = SessionResult.model_validate_json(json.dumps(api(web, "/auth/refresh", {})))
    rid = uuid4()
    headers = {
        "X-Request-ID": str(rid),
        "Origin": ctx.config.origin,
        ENV: ctx.env,
        "X-CSRF-Token": web.cookies[CSRF],
    }
    browser = Browser(rid, dict(web.cookies), headers, None, {})

    def issue(b, s):
        return web.portal.call(issue_health, web.app.state.user, b, s, service)

    with pytest.raises(Problem):
        issue(browser, session.model_copy(update={"environment": "prod"}))
    with pytest.raises(Problem):
        issue(browser, session.model_copy(update={"session_id": uuid4()}))
    grant = issue(browser, session)
    from app import delegation as workload

    class Skewed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(minutes=1)

    with monkeypatch.context() as overrides:
        overrides.setattr(workload, "datetime", Skewed)
        with pytest.raises(Problem) as expired:
            issue(browser, session)
        assert expired.value.status == 502
    who = policy.Context(ctx.db, ctx.env, ctx.config, time=ctx.time, owner_options=Options(True))
    claims = tokens.decode(who, grant.grant, "admin_delegation", "logsbee-admin-" + service)
    assert claims["registry_revision"] == row.revision and claims["exp"] - claims["iat"] <= 30
    data = dict(
        **claims["scope"],
        actor_id=claims["sub"],
        grant_id=claims["jti"],
        session_id=claims["sid"],
        authority_version=claims["sv"],
        target_digest=claims["target_digest"],
    )
    check = AuthorityCheck.model_validate_json(json.dumps(data))
    who.request_id = rid
    with pytest.raises(policy.Denied):
        delegation.check(who, "email", check, grant.grant)
    with pytest.raises(policy.Denied):
        delegation.check(who, service, check, grant.grant + "x")
    assert delegation.check(who, service, check, grant.grant).authorized
    ctx.db.commit()
    with pytest.raises(policy.Denied):
        delegation.check(who, service, check, grant.grant)
    ctx.db.rollback()
    assert web.get(PUBLIC + "/delegations").status_code == 404
