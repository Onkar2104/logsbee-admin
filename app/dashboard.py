"""Bounded projections. Absence of a complete page never implies zero."""

import asyncio
from typing import Any, Literal

from app import dto
from app.catalog import READS
from app.common import Problem
from app.security import Browser
from app.user import User


class Metric(dto.Model):
    state: Literal["available", "unavailable"]
    value: int | None


class Health(dto.Model):
    service: Literal["user", "docsbee", "email"]
    state: Literal["healthy", "degraded", "unavailable", "disabled", "not_integrated", "unknown"]


class Dashboard(dto.Model):
    registered: Metric
    enabled: Metric
    disabled: Metric
    administrators: Metric
    customers: Metric
    organizations: Metric
    activity: list[dto.Event] | None
    health: list[Health]
    partial: bool


def count(value: int | None = None) -> Metric:
    return Metric(state="unavailable" if value is None else "available", value=value)


# No workload URL is derived from registry data.
ADAPTERS: dict[Literal["user", "docsbee", "email"], str] = {
    "user": "user-v1",
    "docsbee": "docsbee-v1",
    "email": "email-v1",
}
COMPONENTS = {
    "registry": "/services",
    "administrators": "/team",
    "customers": "/accounts",
    "organizations": "/organizations",
    "activity": "/audit-events",
    "health": "/readiness",
}


async def dashboard(owner: User, ctx: Browser) -> Dashboard:
    identity = await owner.authority(ctx, "active")
    permissions = set(identity.effective_permission_keys)

    async def fetch(name: str, path: str) -> Any:
        op = READS[path]
        params = {"page_size": "5" if name == "activity" else "100"} if op.query else {}
        try:
            return (await owner.call(ctx, op, params)).envelope.data
        except Problem as exc:
            return exc if exc.status < 500 else None

    async with asyncio.TaskGroup() as group:
        jobs = {
            k: group.create_task(fetch(k, path))
            for k, path in COMPONENTS.items()
            if READS[path].scope in permissions
        }
    parts = {name: task.result() for name, task in jobs.items()}
    for result in parts.values():
        if isinstance(result, Problem):
            raise result
    registry = parts.get("registry")
    complete = registry is not None and not registry.has_more
    entries = registry.items if registry else []
    enabled = sum(row.status == "enabled" for row in entries)
    disabled = sum(row.status == "disabled" for row in entries)
    health = []
    if "health" in parts:
        for key in ADAPTERS:
            row = next((item for item in entries if item.service == key), None)
            state: Health
            if row and row.status == "disabled":
                state = Health(service=key, state="disabled")
            elif key == "user":
                state = Health(
                    service="user", state="healthy" if parts["health"] else "unavailable"
                )
            elif row:
                state = Health(service=key, state="not_integrated")
            else:
                continue
            health.append(state)

    def total(name: str) -> Metric:
        page = parts.get(name)
        return count(len(page.items) if page and not page.has_more else None)

    activity = parts.get("activity")
    return Dashboard(
        registered=total("registry"),
        enabled=count(enabled if complete else None),
        disabled=count(disabled if complete else None),
        administrators=total("administrators"),
        customers=total("customers"),
        organizations=total("organizations"),
        activity=activity.items if activity else None,
        health=health,
        partial=len(parts) != len(COMPONENTS)
        or any(
            v is None or getattr(v, "has_more", False) and k != "activity" for k, v in parts.items()
        ),
    )
