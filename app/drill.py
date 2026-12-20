"""Offline approval drill. No remote adapters, commands, arbitrary prompts or live grants."""
import json
import sqlite3
from datetime import timedelta
from hashlib import sha256
from types import MappingProxyType
from typing import Literal

from pydantic import Field, TypeAdapter

from app.consult import consult
from app.contracts import Amount, Slug, Strict, UtcTimestamp
from app.placement import Request, schedule
from app.retrieval import DIGEST

UTC = TypeAdapter(UtcTimestamp)


class Route(Strict):
    provider: Literal["fixture-api", "local-quote", "subscription"]
    model: Slug
    available: bool
    cost_per_call_microusd: Amount | None
    remaining_calls: Amount | None


# Only these two synthetic offers exist. Caller hints can narrow but never
# increase quota or reduce prices. One database represents one quota period.
OFFERS = MappingProxyType({
    "fixture-api": Route(provider="fixture-api", model="demo", available=True,
                         cost_per_call_microusd=3, remaining_calls=2),
    "local-quote": Route(provider="local-quote", model="lookup", available=True,
                         cost_per_call_microusd=0, remaining_calls=2),
})


class Task(Strict):
    key: Slug
    action: Literal["quote-handover"]
    placement: Request
    target: Slug
    routes: tuple[Route, ...] = Field(min_length=1, max_length=8)

    def scope(self):
        data = json.dumps(self.model_dump(mode="json"), sort_keys=True)
        return sha256((DIGEST + data).encode()).hexdigest()


class MockApproval(Strict):
    scope: str = Field(pattern=r"^[a-f0-9]{64}$")
    issued: UtcTimestamp
    expires: UtcTimestamp
    limit_microusd: Amount


def initialize(db: sqlite3.Connection):
    db.executescript("""
    CREATE TABLE receipts (
        id TEXT PRIMARY KEY, scope TEXT NOT NULL, provider TEXT NOT NULL,
        model TEXT NOT NULL, cost INTEGER NOT NULL, source TEXT NOT NULL, stamp TEXT NOT NULL
    ) STRICT;
    CREATE TABLE audit (
        id TEXT NOT NULL, scope TEXT NOT NULL, stamp TEXT NOT NULL, outcome TEXT NOT NULL
    ) STRICT;
    """)


def route_for(db, task, limit, per_call):
    spent, = db.execute("SELECT coalesce(sum(cost),0) FROM receipts").fetchone()
    for route in task.routes:
        offer = OFFERS.get(route.provider)
        if not offer or not offer.available or not route.available or offer.model != route.model:
            continue
        if route.cost_per_call_microusd != offer.cost_per_call_microusd:
            continue
        if route.provider == "fixture-api" and task.placement.privacy != "public":
            continue
        if route.remaining_calls is None or route.remaining_calls > offer.remaining_calls:
            continue
        if route.cost_per_call_microusd > per_call:
            continue
        used, = db.execute("SELECT count(*) FROM receipts WHERE provider=?", (route.provider,)).fetchone()
        if used < route.remaining_calls and spent + route.cost_per_call_microusd <= limit:
            return route
    return None


def execute(db, task: Task, approval: MockApproval, clock, *, budget_microusd=0):
    """Caller supplies trusted simulation clock, isolated database and cumulative cap."""
    if type(budget_microusd) is not int or not 0 <= budget_microusd < 2**63:
        raise ValueError("invalid simulation budget")
    if db.in_transaction:
        raise ValueError("requires an idle connection")
    scope = task.scope()
    with db:
        db.execute("BEGIN IMMEDIATE")
        start = UTC.validate_python(clock())

        def finish(outcome, answer=None):
            db.execute("INSERT INTO audit VALUES (?,?,?,?)",
                       (task.key, scope, start.isoformat(), outcome))
            return dict(mode="fixture", live=False, outcome=outcome, answer=answer)

        if (approval.scope != scope or not approval.issued <= start < approval.expires
                or approval.expires - approval.issued > timedelta(minutes=5)):
            return finish("denied")
        prior = db.execute("SELECT scope FROM receipts WHERE id=?", (task.key,)).fetchone()
        if prior:
            return finish("duplicate" if prior[0] == scope else "conflict")
        placement = schedule(task.placement, start)
        job = task.placement.job
        if (placement["selected"] != task.target or job.max_cost_microunits != 0
                or job.max_cost_currency != "USD"
                or any(n.source != "fixture" for n in task.placement.nodes)):
            return finish("unplaced")
        route = route_for(db, task, budget_microusd, approval.limit_microusd)
        if not route:
            return finish("no_route")
        # Both adapters replay the same fixed public request. No network or model.
        answer = consult("Bàn giao ca", start.isoformat()).final
        if answer.kind != "quote" or answer.id != "hd-01":
            return finish("unhealthy")
        db.execute("SAVEPOINT result")
        db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?,?)",
                   (task.key, scope, route.provider, route.model,
                    route.cost_per_call_microusd, answer.id, start.isoformat()))
        end = UTC.validate_python(clock())
        if (end < start or end >= approval.expires or end - start >= timedelta(seconds=5)
                or schedule(task.placement, end)["selected"] != task.target):
            db.execute("ROLLBACK TO result")
            return finish("timeout")
        return finish("recorded", answer.text)
