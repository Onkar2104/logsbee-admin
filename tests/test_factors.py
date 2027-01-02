from base64 import b32decode
from datetime import timedelta

from conftest import SYNTHETIC, api, current, onboard, sign_in

from app.security import ACCESS, CSRF


def test_recovery_is_not_a_session(ctx, web, caplog):
    user, seed, codes = onboard(ctx, 1)
    actor = sign_in(ctx, web, user, seed)
    stolen = dict(web.cookies)
    web.cookies.clear()
    ctx.time += timedelta(seconds=64)
    api(web, "/auth/csrf")
    stage = api(
        web, "/auth/login", {"email": user.email, "environment": ctx.env, "password": SYNTHETIC}
    )
    challenge = {"challenge_id": stage["challenge_id"]}

    def email():
        return dict(challenge, stage="email_otp", code=web.sent[-1][1])

    api(web, "/auth/verify", email())
    assert (
        api(web, "/auth/mfa/recover", dict(challenge, recovery_code=codes[0]))["stage"]
        == "totp_enrollment"
    )
    assert ACCESS not in web.cookies
    enrollment = api(web, "/auth/mfa/enroll", challenge)
    uri = enrollment["provisioning_uri"]
    new = b32decode(uri.split("secret=")[1].split("&")[0])
    assert new != seed
    replacement = api(web, "/auth/mfa/confirm", dict(challenge, totp=current(ctx, new)))
    assert len(set(replacement["codes"])) == 10 and not set(codes).intersection(
        replacement["codes"]
    )
    assert ACCESS not in web.cookies
    assert codes[0] not in caplog.text and uri not in caplog.text
    web.cookies.update(stolen)
    api(web, "/me", status=401)
    web.cookies.clear()
    ctx.time += timedelta(seconds=64)
    assert sign_in(ctx, web, user, new)["id"] == actor["id"]
    bad = dict(web.cookies)
    bad[CSRF] = "wrong"
    web.cookies.clear()
    web.cookies.update(bad)
    api(web, "/auth/refresh", {}, 403)


def test_expired_and_revoked(ctx, web, signed):
    from services.admin.management_config import Options

    web.owner.state.admin_options = Options(True)
    from app.catalog import PUBLIC
    from app.security import REFRESH

    assert (
        web.get(PUBLIC + "/me", headers={"Cookie": ACCESS + "=fake.customer.jwt"}).status_code
        == 401
    )
    assert (
        web.get(PUBLIC + "/me", headers={"Cookie": ACCESS + "=" + web.cookies[REFRESH]}).status_code
        == 401
    )
    api(web, "/team?page_size=1", status=200)
    ctx.time += timedelta(minutes=11)
    api(web, "/me", status=401)
    api(web, "/auth/refresh", {})
    ctx.time += timedelta(minutes=31)
    api(web, "/auth/refresh", {}, 401)
    assert ACCESS not in web.cookies
