"""Produce a closed OpenAPI projection from the same catalog used at runtime."""

from typing import Any

from fastapi import FastAPI

from app import dto
from app.catalog import ERROR, OPERATIONS, PUBLIC, SUCCESS, Operation
from app.dashboard import Dashboard
from app.security import ACCESS, CSRF, ENV, REFRESH, SERVICE
from app.user import Envelope, response_model


def sample(spec: dict[str, Any], models: dict[str, Any], env: str, key: str = "") -> Any:
    """Deterministic, non-working examples. Resolve only local DTO references."""
    if "$ref" in spec:
        return sample(models[spec["$ref"].split("/")[-1]], models, env, key)
    if "const" in spec:
        return spec["const"]
    if "enum" in spec:
        return env if env in spec["enum"] else spec["enum"][0]
    if "anyOf" in spec:
        branch = next(
            (item for item in spec["anyOf"] if item.get("type") == "null"), spec["anyOf"][0]
        )
        return sample(branch, models, env, key)
    kind = spec.get("type")
    if kind == "object":
        return {
            field: sample(item, models, env, field)
            for field, item in spec["properties"].items()
            if field in spec.get("required", ())
        }
    if kind == "array":
        if key == "codes":
            return [f"EXAMPLE{i:015d}" for i in range(10)]
        return [sample(spec["items"], models, env) for _ in range(spec.get("minItems", 0))]
    if kind == "string":
        if spec.get("format") == "uuid":
            return "00000000-0000-4000-8000-000000000001"
        if spec.get("format") == "date-time":
            return "2026-01-02T10:00:00Z"
        named = {
            "email": "example@example.invalid",
            "operation": "admin.roles.create",
            "operation_id": "admin.roles.create",
            "intent_digest": "a" * 64,
            "adapter": "user-v1",
            "endpoint_key": f"user.{env}.internal",
            "provisioning_uri": "otpauth://totp/Example:demo%40example.invalid?secret="
            + "A" * 32
            + "&issuer=Example&algorithm=SHA1&digits=6&period=30",
            "csrf_token": "exampleonly" * 4 + "abc",
            "action": "admin.roles.read",
            "key": "support",
        }
        return named.get(key, "example".ljust(spec.get("minLength", 0), "x"))
    if kind == "integer":
        return spec.get("minimum", 1)
    if kind == "boolean":
        return False
    return None


def parameters(op: Operation, env: str, origin: str) -> list[dict[str, Any]]:
    def header(name: str, **values: Any) -> dict[str, Any]:
        return {
            "name": name,
            "in": "header",
            "required": True,
            "schema": {"type": "string", **values},
        }

    result = [header(ENV, const=env), {**header("X-Request-ID", format="uuid"), "required": False}]
    result.append({**header("Origin", const=origin), "required": op.method != "GET"})
    if op.method != "GET":
        result.append(header("X-CSRF-Token", minLength=1, maxLength=160))
    if op.user_header:
        result.append(header(SERVICE, const="user"))
    if op.approval:
        result.append(header("Idempotency-Key", pattern="^[A-Za-z0-9_.:-]{16,128}$"))
    if "{id}" in op.path:
        result.append(
            {
                "name": "id",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            }
        )
    if op.query:
        for key, schema in op.query.model_json_schema()["properties"].items():
            result.append({"name": key, "in": "query", "required": False, "schema": schema})
    return result


def schema(app: FastAPI, env: str, origin: str) -> dict[str, Any]:
    models: dict[str, Any] = {}

    def ref(model: type[dto.Model]) -> dict[str, str]:
        if model.__name__ not in models:
            value = model.model_json_schema(ref_template="#/components/schemas/{model}")
            models.update(value.pop("$defs", {}))
            models[model.__name__] = value
        return {"$ref": "#/components/schemas/" + model.__name__}

    paths: dict[str, Any] = {}
    for op in OPERATIONS:
        details: dict[str, Any] = {
            "summary": op.summary,
            "operationId": op.name,
            "tags": [op.path.split("/")[1]],
            "parameters": parameters(op, env, origin),
            "x-permission": op.scope,
            "x-approval": op.approval,
            "x-service": "user",
            "x-environment": env,
            "security": []
            if op.scope == "challenge"
            else [{"Refresh": []} if op.scope == "refresh" else {"AdminSession": []}],
        }
        details["description"] = (
            f"{op.summary}. Scope: {env}, User, {op.scope}. Verified by User on every call. "
            + (
                "Requires an independent decision, reason, expected revision where applicable, idempotency key and fresh action-bound MFA. 202 is pending. Reconcile by operation ID before retrying."
                if op.approval
                else "Use same-origin Secure cookies. No automatic write retries."
            )
            + (
                " Opaque keyset cursor bound to filters. Default 20, maximum 100. UI choices 10, 20, 50, 100."
                if op.query
                else ""
            )
            + " Browser and owner limits apply. Respect Retry-After. Owner dependencies can fail closed."
        )
        if op.method != "GET":
            for rule in details["security"]:
                rule["CSRF"] = []
            if op.scope == "challenge":
                details["security"] = [{"CSRF": []}]
        if op.body:
            details["requestBody"] = {
                "required": True,
                "content": {"application/json": {"schema": ref(op.body)}},
            }
        responses: dict[str, Any] = {}
        for code in op.codes:
            status, message, _ = SUCCESS[code]
            reply = response_model(op, code)
            entry = responses.setdefault(
                str(status),
                {
                    "description": "",
                    "headers": {"X-Request-ID": {"schema": {"type": "string", "format": "uuid"}}},
                    "content": {"application/json": {"schema": {"anyOf": []}, "examples": {}}},
                },
            )
            entry["description"] += code + " — " + message + " "
            media = entry["content"]["application/json"]
            variant = {
                "allOf": [
                    ref(reply),
                    {"properties": {"code": {"const": code}, "message": {"const": message}}},
                ]
            }
            media["schema"]["anyOf"].append(variant)
            media["examples"][code] = {
                "summary": message,
                "value": {
                    "code": code,
                    "message": message,
                    "request_id": "00000000-0000-4000-8000-000000000001",
                    "data": sample(ref(reply), models, env)["data"],
                },
            }
            if op.approval:
                entry["headers"].update(
                    {
                        "Location": {"schema": {"type": "string"}},
                        "X-Operation-ID": {"schema": {"type": "string", "format": "uuid"}},
                    }
                )
        for response in responses.values():
            media = response["content"]["application/json"]
            for code, entry in media["examples"].items():
                payload = entry["value"]["data"]
                if payload and isinstance(payload, dict) and "environment" in payload:
                    payload["environment"] = env
                if code in {"APPROVAL_REQUIRED", "APPROVAL_ACCEPTED", "APPROVAL_REJECTED"}:
                    payload["status"] = {
                        "APPROVAL_REQUIRED": "pending",
                        "APPROVAL_ACCEPTED": "approved",
                        "APPROVAL_REJECTED": "rejected",
                    }[code]
                if (
                    code in {"ADMIN_TOTP_REQUIRED", "ADMIN_MFA_ENROLLMENT_REQUIRED"}
                    and "stage" in payload
                ):
                    payload["stage"] = (
                        "totp" if code == "ADMIN_TOTP_REQUIRED" else "totp_enrollment"
                    )
                if code == "ADMIN_OTP_REQUIRED":
                    payload["stage"] = "email_otp"
        for name, (status, message) in ERROR.items():
            entry = responses.setdefault(
                str(status),
                {
                    "description": "Validated error. No raw upstream detail.",
                    "content": {"application/json": {"schema": ref(dto.Failure), "examples": {}}},
                },
            )
            if status == 429:
                entry["headers"] = {"Retry-After": {"schema": {"type": "integer"}}}
            entry["content"]["application/json"]["examples"][name] = {
                "value": {
                    "code": name,
                    "message": message,
                    "request_id": "00000000-0000-4000-8000-000000000001",
                    "errors": [],
                }
            }
        details["responses"] = responses
        paths.setdefault(PUBLIC + op.path, {})[op.method.lower()] = details
    for path, _, summary in [
        ("/dashboard", Dashboard, "Authorized bounded component summary"),
        ("/health/live", dto.Done, "Process liveness"),
        ("/health/ready", dto.Done, "Required dependency reachability"),
    ]:
        info: dict[str, Any] = {
            "summary": summary,
            "description": summary
            + ". Same-origin HTTPS. Dependency problems fail closed. Rate limited per verified source.",
            "operationId": path.strip("/").replace("/", "_"),
            "tags": ["Monitoring"],
            "parameters": parameters(Operation("GET", path, "active", summary, ()), env, origin)
            if path != "/health/live"
            else [],
            "security": [{"AdminSession": []}] if path == "/dashboard" else [],
            "responses": {},
        }
        success_model = Envelope[Dashboard] if path == "/dashboard" else Envelope[dto.Done]
        example = {
            "code": "DASHBOARD_RETRIEVED" if path == "/dashboard" else "ADMIN_AVAILABLE",
            "message": "Dashboard summary retrieved."
            if path == "/dashboard"
            else "Admin is available.",
            "data": sample(ref(success_model), models, env)["data"],
            "request_id": "00000000-0000-4000-8000-000000000001",
        }
        info["responses"]["200"] = {
            "description": summary,
            "content": {"application/json": {"schema": ref(success_model), "example": example}},
        }
        for code, (status, message) in ERROR.items():
            info["responses"][str(status)] = {
                "description": message,
                "content": {
                    "application/json": {
                        "schema": ref(dto.Failure),
                        "example": {
                            "code": code,
                            "message": message,
                            "errors": [],
                            "request_id": example["request_id"],
                        },
                    }
                },
            }
        paths[PUBLIC + path] = {"get": info}
    return {
        "openapi": "3.1.0",
        "info": {"title": app.title, "version": app.version},
        "paths": paths,
        "components": {
            "schemas": models,
            "securitySchemes": {
                k: {"type": "apiKey", "in": "cookie", "name": v}
                for k, v in [("AdminSession", ACCESS), ("Refresh", REFRESH), ("CSRF", CSRF)]
            },
        },
    }
