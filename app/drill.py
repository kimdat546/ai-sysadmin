"""Offline approval drill. No remote adapters, commands, arbitrary prompts or live grants."""
import json
import re
import sqlite3
from collections import Counter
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


def ledger_usage(db):
    """Reconcile successful writes before trusting restored counters, under the writer lock."""
    pending = set()
    counts = Counter()
    spent = 0
    for key, scope, provider, model, cost, source, stamp in db.execute(
            "SELECT id, scope, provider, model, cost, source, stamp FROM receipts"):
        offer = OFFERS.get(provider)
        counts[provider] += 1
        if (not offer or model != offer.model or cost != offer.cost_per_call_microusd
                or counts[provider] > offer.remaining_calls or source != "hd-01"
                or not re.fullmatch(r"[a-f0-9]{64}", scope)):
            raise ValueError("invalid ledger receipt")
        try:
            if UTC.validate_python(stamp).isoformat() != stamp:
                raise ValueError
        except ValueError:
            raise ValueError("invalid ledger timestamp") from None
        pending.add((key, scope, stamp))
        spent += cost
    for key, scope, stamp in db.execute("SELECT id, scope, stamp FROM audit WHERE outcome='recorded'"):
        entry = (key, scope, stamp)
        if entry not in pending:
            raise ValueError("unmatched ledger audit")
        pending.remove(entry)
    if pending:
        raise ValueError("missing ledger audit")
    return spent, counts


def route_for(task, limit, per_call, spent, counts):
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
        if counts[route.provider] < route.remaining_calls and spent + route.cost_per_call_microusd <= limit:
            return route
    return None


def approved(task: Task, approval: MockApproval, now):
    return (approval.scope == task.scope() and approval.issued <= now < approval.expires
            and approval.expires - approval.issued <= timedelta(minutes=5))


def placed(task: Task, now):
    job = task.placement.job
    return (job.max_cost_microunits == 0 and job.max_cost_currency == "USD"
            and all(n.source == "fixture" for n in task.placement.nodes)
            and schedule(task.placement, now)["selected"] == task.target)


def execute(db, task: Task, approval: MockApproval, clock, *, budget_microusd=0):
    """Caller supplies trusted simulation clock, isolated database and cumulative cap."""
    if type(budget_microusd) is not int or not 0 <= budget_microusd < 2**63:
        raise ValueError("invalid simulation budget")
    if db.in_transaction:
        raise ValueError("requires an idle connection")
    scope = task.scope()
    with db:
        db.execute("BEGIN IMMEDIATE")
        spent, counts = ledger_usage(db)
        start = UTC.validate_python(clock())

        def finish(outcome, answer=None):
            db.execute("INSERT INTO audit VALUES (?,?,?,?)",
                       (task.key, scope, start.isoformat(), outcome))
            return dict(mode="fixture", live=False, outcome=outcome, answer=answer)

        if not approved(task, approval, start):
            return finish("denied")
        prior = db.execute("SELECT scope FROM receipts WHERE id=?", (task.key,)).fetchone()
        if prior:
            return finish("duplicate" if prior[0] == scope else "conflict")
        if not placed(task, start):
            return finish("unplaced")
        route = route_for(task, budget_microusd, approval.limit_microusd, spent, counts)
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
