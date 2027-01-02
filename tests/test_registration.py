import sqlalchemy as sa
from models.user_model import User
from models.user_role_model import UserRole
from routers import employee_invitation_router as employees
from schemas.account_schema import AccountRegistrationCreate
from services import verification_service as verify
from services.account_registration_service import AccountRegistrationService
from services.auth_service import LoginService
from starlette.requests import Request


def test_public_signup(ctx, monkeypatch):
    codes = []

    def capture(*args, **kwargs):
        codes.append(args[1])

    monkeypatch.setattr(verify, "send_identity_otp", capture)
    monkeypatch.setattr(employees, "send_identity_otp", capture)
    db = ctx.db
    db.add(UserRole(name="admin", is_system_role=True))
    db.commit()
    reg = AccountRegistrationService.register_account(
        db,
        AccountRegistrationCreate.model_validate(
            {
                "name": "Example Legal",
                "admin": {
                    "first_name": "Sample",
                    "last_name": "Owner",
                    "email": "public@example.invalid",
                    "password": "ExampleTest123!",
                    "contact": "+919876543210",
                },
            }
        ),
    )
    assert reg["verification_email_sent"] and codes
    user = db.get(User, reg["admin_user_id"])
    verify.VerificationService.verify_otp(db, user.id, "email", codes[-1])
    assert user.is_active and user.account.is_active and user.is_email_verified
    assert LoginService.login(db, user.email, "ExampleTest123!", lambda u, v: u.id) == user.id
    req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/employees/invite",
            "headers": [],
            "client": ("127.0.0.1", 443),
        }
    )
    role = db.scalar(sa.select(UserRole).filter_by(name="user"))
    email = "worker@example.invalid"
    employees.invite(
        req,
        employees.Invite(role_id=role.id, email=email, first_name="Worker", last_name="Example"),
        db,
        user,
    )
    employees.accept(
        req, employees.Accept(email=email, otp=codes[-1], password="ExampleTest123!"), db
    )
    assert db.scalar(sa.select(User).filter_by(email=email)).account_id == user.account_id
