"""Opt-in attribution of team-list latency. Clocks and SQL hooks stay in the synthetic harness."""

import json
import os
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from uuid import uuid4

from conftest import httpx
from services.admin import tokens
from sqlalchemy import event
from workload import distribution

from app.catalog import PUBLIC


def install_trace(service, monkeypatch, db):
    # Only timings for request IDs, SQL counts, and route labels are retained.
    ids = ContextVar("active_call", default=None)
    data = defaultdict(dict)
    active_count = 0
    highest = 0
    guard = Lock()
    clock = time.perf_counter

    @service.middleware("http")
    async def owner_elapsed(request, next_handler):
        key = (request.headers["X-Request-ID"], request.url.path.rsplit("/", 1)[-1])
        token = ids.set(key)
        begin = clock()
        try:
            return await next_handler(request)
        finally:
            data[key].update(owner=(clock() - begin) * 1000)
            ids.reset(token)

    delegated = tokens.authenticate

    def session_check(*args, **kw):
        start = clock()
        try:
            return delegated(*args, **kw)
        finally:
            data[ids.get()]["auth"] = (clock() - start) * 1000

    monkeypatch.setattr(tokens, "authenticate", session_check)

    def checkout(*args):
        nonlocal active_count, highest
        with guard:
            active_count += 1
            highest = max(highest, active_count)

    def checkin(*args):
        nonlocal active_count
        with guard:
            active_count -= 1

    def begin(conn, cursor, sql, params, context, multi):
        context.started = clock()

    def end(conn, cursor, sql, params, context, multi):
        d = data[ids.get()]
        d["sql"] = d.get("sql", 0.0) + (clock() - context.started) * 1000
        if sql.strip().upper().startswith("SELECT"):
            d["reads"] = d.get("reads", 0) + 1

    hooks = [
        ("checkout", checkout),
        ("checkin", checkin),
        ("before_cursor_execute", begin),
        ("after_cursor_execute", end),
    ]
    for name, handler in hooks:
        event.listen(db, name, handler)

    def close():
        for name, handler in hooks:
            event.remove(db, name, handler)

    return data, lambda: highest, close


def profile(web, db, log, peak):
    base = web.app.state.user
    pool = base.pool
    clock = time.perf_counter

    class Observe(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            rid = request.headers["X-Request-ID"]
            key = (rid, request.url.path.rsplit("/", 1)[-1])

            async def trace(name, info):
                if name.endswith("connect_tcp.started"):
                    log[key]["connect"] = 1
                elif name.endswith("send_request_headers.started"):
                    log[key]["acquired"] = clock()

            request.extensions["trace"] = trace
            start = clock()
            response = await pool.handle_async_request(request)
            stats = log[key]
            stats.update(
                network_call=(clock() - start) * 1000,
                pool_connect=(stats.get("acquired", start) - start) * 1000,
            )
            return response

    def hit(_):
        rid = str(uuid4())
        begin = clock()
        response = web.get(PUBLIC + "/team?page_size=20", headers={"X-Request-ID": rid})
        total = (clock() - begin) * 1000
        me = log.pop((rid, "me"), {})
        team = log.pop((rid, "team"), {})
        if response.status_code != 200:
            return {"status": response.status_code, "end_to_end": total}
        assert me["reads"] == 5 and team["reads"] <= 4 and me["auth"] > 0 and team["auth"] > 0
        rounds = me["network_call"] + team["network_call"]
        owner = me["owner"] + team["owner"]
        sql = me["sql"] + team["sql"]
        return {
            "status": 200,
            "end_to_end": total,
            "live_me": me["network_call"],
            "team": team["network_call"],
            "owner": owner,
            "sql": sql,
            "auth": me["auth"] + team["auth"],
            "residual": total - rounds,
            "upstream": rounds,
            "wire_and_queue": rounds - owner,
            "pool_connect": me["pool_connect"] + team["pool_connect"],
            "connects": me.get("connect", 0) + team.get("connect", 0),
            "checks": me["reads"],
            "list_reads": team["reads"],
        }

    base.pool = Observe()
    results = []
    try:
        for workers, count in ((1, 30), (4, 48), (25, 75)):
            with ThreadPoolExecutor(max_workers=workers) as clients:
                warmed = list(clients.map(hit, range(workers)))
                assert all(r["status"] == 200 for r in warmed)
                rows = list(clients.map(hit, range(count)))
            successes = [r for r in rows if r["status"] == 200]
            stats = {
                name: distribution([r[name] for r in successes])
                for name in successes[0]
                if name not in {"connects", "status"}
            }
            stats.update(
                peak_connections=peak(),
                concurrency=workers,
                samples=count,
                warmup=workers,
                errors=count - len(successes),
                new_connections=sum(r["connects"] for r in successes),
                unique_peers=len(web.owner.state.seen),
            )
            stats["status_counts"] = dict(Counter(row["status"] for row in rows))
            stats["pool_bound"] = base.cfg.connections
            results.append(stats)
            print(
                workers,
                [
                    (k, stats[k]["95"])
                    for k in (
                        "end_to_end",
                        "auth",
                        "sql",
                        "owner",
                        "pool_connect",
                        "wire_and_queue",
                        "residual",
                    )
                ],
            )
    finally:
        base.pool = pool
        prefix = os.environ.get("M3_RUN_LABEL", "sample")
        assert prefix in {"before", "after", "sample", "pool12", "final"}
        Path("build", db.dialect.name + "-" + prefix + "-trace.json").write_text(
            json.dumps(results, indent=2)
        )
    assert len(results) == 3 and sum(r["errors"] for r in results) == 0
