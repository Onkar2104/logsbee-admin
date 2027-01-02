"""Check every approved browser edge against the running owner router."""

import json
import re
from typing import get_args

from services.admin import contracts

from app.catalog import ERROR, INTERNAL, OPERATIONS, PUBLIC, SUCCESS
from app.user import response_model


def test_contract(web):
    upstream = web.owner.openapi()
    schema = web.app.openapi()
    assert ERROR == contracts.ERROR
    assert schema["openapi"].startswith("3.1")
    assert len(schema["paths"]) == 68
    assert sum(map(len, schema["paths"].values())) == 77
    models = schema["components"]["schemas"]
    ids = set()
    for route in OPERATIONS:
        method = route.method.lower()
        browser = schema["paths"][PUBLIC + route.path][method]
        owner = upstream["paths"][INTERNAL + route.path][method]
        assert browser["operationId"] not in ids
        ids.add(browser["operationId"])
        assert browser["x-permission"] == owner["x-permission"] == route.scope
        assert route.approval == owner["x-idempotency"]
        assert route.summary == owner["summary"]
        for code in route.codes:
            status, message, _ = SUCCESS[code]
            assert message == contracts.SUCCESS[code]
            response = browser["responses"][str(status)]
            example = response["content"]["application/json"]["examples"][code]["value"]
            response_model(route, code).model_validate_json(json.dumps(example))
            assert example["code"] == code and example["message"] == message
        assert all(str(s) in browser["responses"] for s, m in ERROR.values())
        assert {p["name"] for p in owner["parameters"]} == {
            p["name"] for p in browser["parameters"]
        }
        for p in owner["parameters"]:
            if p["in"] == "query":
                assert route.query and p["name"] in route.query.model_fields
        if route.body:
            ref = owner["requestBody"]["content"]["application/json"]["schema"]["$ref"]
            fields = upstream["components"]["schemas"][ref.split("/")[-1]]["properties"]
            assert set(route.body.model_fields) == set(fields)
    for name in re.findall(r'"\\$ref": "#/components/schemas/([^"]+)"', json.dumps(schema)):
        assert name in models
    for path in schema["paths"]:
        assert path.startswith(PUBLIC + "/")
        assert not any(
            segment in path
            for segment in (
                "delegations",
                "authorizations",
                "bootstrap",
                "documents",
                "cases",
                "impersonate",
                "storage",
                "templates",
                "preview",
                "password-reset",
                "auth/accounts/",
                "internal/",
            )
        )


def test_edge_graph(web):
    upstream = web.owner.openapi()
    models = upstream["components"]["schemas"]

    def resolve(spec):
        return models[spec["$ref"].split("/")[-1]] if "$ref" in spec else spec

    def shapes(node):
        if "anyOf" in node:
            return {s for variant in node["anyOf"] for s in shapes(variant)}
        if node.get("type") == "array":
            return {"list[" + k + "]" for k in shapes(node["items"])}
        if "$ref" in node:
            return {node["$ref"].split("/")[-1]}
        return {node["type"]}

    def check_fields(typed):
        schema = typed.model_json_schema()
        for name, value in {**schema.get("$defs", {}), typed.__name__: schema}.items():
            expected = models[name]
            assert set(value.get("required", [])) == set(expected.get("required", [])), name
            assert set(value["properties"]) == set(expected["properties"]), name
            assert (
                value["additionalProperties"] is False and expected["additionalProperties"] is False
            )
            for key, field in value["properties"].items():
                source = expected["properties"][key]
                assert shapes(field) == shapes(source), (name, key)
                for prop in (
                    "format",
                    "minLength",
                    "maxLength",
                    "const",
                    "enum",
                    "pattern",
                    "minimum",
                    "maximum",
                ):
                    if prop in source:
                        assert field[prop] == source[prop], (name, key, prop)

    seen = set()
    for op in OPERATIONS:
        owner = upstream["paths"][INTERNAL + op.path][op.method.lower()]
        if op.body and op.body not in seen:
            check_fields(op.body)
            seen.add(op.body)
        for name in op.codes:
            status = SUCCESS[name][0]
            response = owner["responses"][str(status)]
            assert name in response["description"]
            projection = response_model(op, name).model_fields["data"].annotation
            item = get_args(projection)[0] if get_args(projection) else projection
            if item not in seen:
                check_fields(item)
                seen.add(item)
            if op.approval:
                # Receipt replay and independent decisions have operation-specific envelope variants.
                continue
            data = resolve(response["content"]["application/json"]["schema"])["properties"]["data"]
            assert item.__name__ in shapes(data) or f"list[{item.__name__}]" in shapes(data), (
                op.path,
                name,
            )
