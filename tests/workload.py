"""Explicit synthetic benchmark. No writes to the owner checkout or lifecycle DB."""

import json
import math
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from threading import Lock
from uuid import uuid4

from conftest import httpx
from services.admin.management_config import Options
from sqlalchemy import event

from app.catalog import PUBLIC


def distribution(values):
    ordered = sorted(values)
    return {str(n): round(ordered[math.ceil(len(values) * n / 100) - 1], 2) for n in (50, 95, 99)}


def test_latency(web, signed, ctx, sessions=None):
    results = []
    calls = {}
    guard = Lock()
    db = ctx.db.get_bind()
    web.owner.state.admin_options = Options(True)

    def statement(conn, cursor, sql, values, context, many):
        nonlocal statements
        if sql.lstrip().upper().startswith("SELECT"):
            statements += 1

    event.listen(db, "before_cursor_execute", statement)
    statements = 0
    cases = (
        ("/me", 1, 40),
        ("/team?page_size=20", 1, 40),
        ("/dashboard", 1, 30),
        ("/team?page_size=20", 4, 40),
    )
    if db.dialect.name == "postgresql":
        from models.user_model import User
        from models.user_role_model import UserRole
        from sqlalchemy import insert, select
        from test_admin_management import organization

        org = organization(ctx)
        role = ctx.db.scalar(select(UserRole).filter_by(name="user"))
        assert role and db.url.host == "127.0.0.1" and db.url.username == "m3_local"
        for batch in range(10):
            ctx.db.execute(
                insert(User),
                [
                    {
                        "id": uuid4(),
                        "account_id": org.account_id,
                        "user_role_id": role.id,
                        "first_name": "Synthetic",
                        "last_name": f"Load{i}",
                        "email": f"sample-{i}@example.invalid",
                        "password_hash": "disabled",
                        "is_active": True,
                        "is_email_verified": True,
                    }
                    for i in range(batch * 1000, (batch + 1) * 1000)
                ],
            )
        ctx.db.commit()
        cases += tuple((f"/accounts?page_size={size}", 1, 30) for size in (10, 20, 100))
        cases += (("/team?page_size=20", 25, 50),)
    if sessions:
        assert len(sessions) == 25 and db.dialect.name == "postgresql"
        cases = (("/team?page_size=20", 25, 50),)
    high_water = 0

    def checkout(*args):
        nonlocal high_water
        if hasattr(db.pool, "checkedout"):
            high_water = max(high_water, db.pool.checkedout())

    event.listen(db, "checkout", checkout)
    adapter = web.app.state.user
    pool = adapter.pool

    class Timing(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            rid = request.headers["X-Request-ID"]
            start = time.perf_counter()
            response = await pool.handle_async_request(request)
            with guard:
                calls.setdefault(rid, []).append((start, time.perf_counter()))
            return response

    def measure(path, client=web):
        rid = str(uuid4())
        begin = time.perf_counter()
        response = client.get(PUBLIC + path, headers={"X-Request-ID": rid})
        full = (time.perf_counter() - begin) * 1000
        ranges = sorted(calls.pop(rid, []))
        elapsed = 0.0
        previous = 0.0
        for start, end in ranges:
            elapsed += max(0, end - max(previous, start)) * 1000
            previous = max(end, previous)
        return full, elapsed, full - elapsed, len(ranges), response.status_code

    adapter.pool = Timing()
    try:
        for path, workers, n in cases:
            clients = sessions or [web]
            warm = len(clients) if sessions else 4
            for i in range(warm):
                assert measure(path, clients[i % len(clients)])[-1] == 200
            statements = 0
            first = time.perf_counter()
            with ThreadPoolExecutor(workers) as executor:
                rows = list(
                    executor.map(measure, [path] * n, (clients[i % len(clients)] for i in range(n)))
                )
            time_elapsed = time.perf_counter() - first
            results.append(
                {
                    "engine": db.dialect.name,
                    "transport": "https"
                    if hasattr(web, "base_url")
                    and str(web.base_url).startswith("https://127.0.0.1")
                    else "asgi",
                    "peak_db_checkout": high_water,
                    "owner_connections": len(getattr(web.owner.state, "seen", set())),
                    "requests_per_s": round(n / time_elapsed, 2),
                    "path": path,
                    "concurrency": workers,
                    "samples": n,
                    "warmup": warm,
                    "actors": len(clients),
                    "end_to_end_ms": distribution([r[0] for r in rows]),
                    "upstream_union_ms": distribution([r[1] for r in rows]),
                    "residual_ms": distribution([r[2] for r in rows]),
                    "requests": sorted({r[3] for r in rows}),
                    "selects_per_request": round(statements / n, 2),
                    "status_counts": dict(Counter(r[-1] for r in rows)),
                    "error_rate": mean(r[-1] != 200 for r in rows),
                }
            )
            print(json.dumps(results[-1]))
    finally:
        event.remove(db, "checkout", checkout)
        adapter.pool = pool
        event.remove(db, "before_cursor_execute", statement)
        if results:
            name = f"{db.dialect.name}-{results[0]['transport']}"
            if sessions:
                name += "-actors"
            Path("build", name + ".json").write_text(json.dumps(results, indent=2))
    assert all(row["error_rate"] == 0 for row in results)
