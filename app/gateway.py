"""Offline, fixed-price call simulation. No prompts, provider clients or credentials."""
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum
import fcntl
import os
from pathlib import Path
import sqlite3
from types import MappingProxyType
from typing import Literal

from pydantic import Field, model_validator

from app import _gateway_worker, drill
from app._gateway_worker import FixtureCase
from app.contracts import Amount, Slug, Strict, UtcTimestamp


# A model identity is not a grant to use any particular channel.
MODELS = MappingProxyType({"demo": "synthetic-model", "lookup": "deterministic"})
CHANNELS = MappingProxyType({"fixture-api": "api", "local-quote": "local",
                             "subscription": "subscription"})


class Offer(drill.Route):
    source_ref: Slug
    allowed: bool = False
    expires: UtcTimestamp

    @model_validator(mode="after")
    def check_offer(self):
        if self.model not in MODELS:
            raise ValueError("unknown model")
        # A subscription is observable only. It never supplies an API allowance.
        if self.provider == "subscription":
            if self.allowed:
                raise ValueError("subscription has no adapter")
        else:
            bound = drill.OFFERS[self.provider]
            if (self.model != bound.model
                    or self.cost_per_call_microusd not in (None, bound.cost_per_call_microusd)
                    or (self.remaining_calls is not None and self.remaining_calls > bound.remaining_calls)):
                raise ValueError("offer exceeds fixture authority")
        return self


class Period(Strict):
    id: Slug
    source: Literal["fixture"]
    start: UtcTimestamp
    end: UtcTimestamp
    observed_at: UtcTimestamp
    budget_microusd: Amount = 0
    offers: tuple[Offer, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def check_period(self):
        if not self.start <= self.observed_at < self.end:
            raise ValueError("invalid period")
        if len({o.provider for o in self.offers}) != len(self.offers):
            raise ValueError("duplicate quota pool")
        if any(o.expires <= self.observed_at for o in self.offers):
            raise ValueError("invalid expiry")
        return self


class Result(Enum):
    USED = "used"          # One call at the registered fixed price.
    UNUSED = "unused"      # Explicit confirmation of zero cost AND zero quota use.
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Attempt:
    key: str
    scope: str
    period: str
    provider: str
    model: str
    estimate_microusd: int


def simulate(attempt: Attempt) -> Result:
    """Default supervised fixture. The gateway never invokes a model."""
    return FixtureAdapter()(attempt)


class _RestoreConnection(sqlite3.Connection):
    """Identify inspection sessions before any worker lock or routing decision."""


@contextmanager
def open_restore(path: Path):
    """Inspect a trusted fixture copy with pending, statement and read-only SQL.

    Balances describe this copy only. No local check proves completeness or
    fences other writers. Never promote the copy or reopen it as a worker DB.
    """
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, factory=_RestoreConnection)) as db:
        yield db


def _require_operational(db):
    if isinstance(db, _RestoreConnection):
        raise PermissionError("gateway restore is read-only")


@contextmanager
def _transaction(db, *, write=True):
    if write:
        _require_operational(db)
    if db.in_transaction:
        raise ValueError("requires an idle connection")
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def initialize(db):
    """Create a dedicated simulation ledger. Never initialize over older history."""
    with _transaction(db):
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table'").fetchone():
            raise ValueError("requires an empty gateway database")
        db.execute("CREATE TABLE periods (id TEXT PRIMARY KEY, data TEXT NOT NULL) STRICT")
        db.execute("""CREATE TABLE attempts (
            request TEXT NOT NULL, scope TEXT NOT NULL, period TEXT NOT NULL,
            provider TEXT NOT NULL, model TEXT NOT NULL, estimate INTEGER NOT NULL CHECK(estimate>=0),
            state TEXT NOT NULL CHECK(state IN ('reserved','unknown','used','unused')),
            PRIMARY KEY(request,provider)) STRICT""")
        db.execute("""CREATE UNIQUE INDEX one_charge ON attempts(request)
                      WHERE state != 'unused'""")


def _period(db, now=None):
    period = None
    for key, data in db.execute("SELECT id,data FROM periods ORDER BY rowid DESC"):
        period = Period.model_validate_json(data)
        if key != period.id:
            raise ValueError("inconsistent period")
        if now is None or period.start <= now:
            break
    return period


def register(db, period: Period):
    """Trusted fixture setup only. Requests cannot replace a price or reset a period."""
    period = Period.model_validate(period.model_dump())
    with _transaction(db):
        last = _period(db)
        if last and period.start < last.end:
            raise ValueError("overlapping period")
        db.execute("INSERT INTO periods VALUES (?,?)", (period.id, period.model_dump_json()))


def _usage(db, period):
    used, held = Counter(), Counter()
    spent = reserved = 0
    offers = {o.provider: o for o in period.offers}
    for provider, model, price, state in db.execute(
            "SELECT provider,model,estimate,state FROM attempts WHERE period=?", (period.id,)):
        offer = offers.get(provider)
        if (not offer or not offer.allowed or not offer.available or offer.model != model
                or offer.cost_per_call_microusd != price or offer.remaining_calls is None):
            raise ValueError("invalid gateway ledger")
        if state == "used":
            used[provider] += 1
            spent += price
        elif state in ("reserved", "unknown"):
            held[provider] += 1
            reserved += price
        if used[provider] + held[provider] > offer.remaining_calls:
            raise ValueError("quota exceeded")
    if spent + reserved > period.budget_microusd:
        raise ValueError("budget exceeded")
    return used, held, spent, reserved


def statement(db, now):
    """Read simulation balances for the period at now. Inactive limits are unavailable."""
    now = drill.UTC.validate_python(now)
    with _transaction(db, write=False):
        period = _period(db, now)
        if not period:
            raise ValueError("missing period")
        used, held, spent, reserved = _usage(db, period)
        active = period.observed_at <= now < period.end
        rows = []
        for offer in period.offers:
            key = offer.provider
            fresh = active and now < offer.expires
            remaining = offer.remaining_calls
            rows.append(dict(provider=key, channel=CHANNELS[key], model=offer.model,
                             model_kind=MODELS[offer.model],
                             source_ref=offer.source_ref, expires=offer.expires.isoformat(),
                             allowed=fresh and offer.allowed, available=fresh and offer.available,
                             fresh=fresh,
                             cost_per_call_microusd=offer.cost_per_call_microusd if fresh else None,
                             used_calls=used[key], held_calls=held[key],
                             remaining_calls=(remaining - used[key] - held[key]
                                              if fresh and remaining is not None else None)))
        return dict(mode="fixture", live=False, billing_verified=False, period=period.id,
                    start=period.start.isoformat(), end=period.end.isoformat(),
                    observed_at=period.observed_at.isoformat(), as_of=now.isoformat(),
                    budget_microusd=period.budget_microusd, used_microusd=spent,
                    held_microusd=reserved, remaining_microusd=(
                        period.budget_microusd - spent - reserved if active else None), offers=rows)


def _select(db, task, approval, now, *, exclude=()):
    if not drill.approved(task, approval, now):
        return "denied", None
    if not exclude:
        previous = _previous(db, task)
        if previous:
            return previous
    if not drill.placed(task, now):
        return "unplaced", None
    period = _period(db, now)
    if not period or not period.observed_at <= now < period.end:
        return "inactive", None
    used, held, spent, reserved = _usage(db, period)
    offers = {o.provider: o for o in period.offers}
    eligible = []
    for route in task.routes:
        key = route.provider
        offer = offers.get(key)
        if (key in exclude or not offer or not offer.allowed or not offer.available
                or now >= offer.expires or offer.cost_per_call_microusd is None
                or offer.remaining_calls is None or used[key] + held[key] >= offer.remaining_calls):
            continue
        eligible.append(route)
    if eligible:
        narrowed = task.model_copy(update={"routes": tuple(eligible)})
        route = drill.route_for(narrowed, period.budget_microusd, approval.limit_microusd,
                                spent + reserved, used + held)
        if route:
            return "eligible", Attempt(task.key, task.scope(), period.id, route.provider,
                                       route.model, route.cost_per_call_microusd)
    return "no_route", None


def _previous(db, task):
    prior = db.execute("""SELECT scope,period,provider,model,estimate,state FROM attempts
                          WHERE request=? ORDER BY rowid DESC LIMIT 1""", (task.key,)).fetchone()
    if prior is None:
        return None
    if prior[0] != task.scope():
        return "conflict", None
    return prior[-1], Attempt(task.key, *prior[:-1])


def _reserve(db, attempt):
    db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,'reserved')",
               (attempt.key, attempt.scope, attempt.period, attempt.provider,
                attempt.model, attempt.estimate_microusd))


def _transition(db, attempt, before, after):
    changed = db.execute("""UPDATE attempts SET state=? WHERE request=? AND scope=? AND period=?
                            AND provider=? AND model=? AND estimate=? AND state=?""",
                         (after, attempt.key, attempt.scope, attempt.period, attempt.provider,
                          attempt.model, attempt.estimate_microusd, before))
    if changed.rowcount != 1:
        raise ValueError("unmatched gateway receipt")


def pending(db):
    """Read outstanding calls in every period, including active workers."""
    with _transaction(db, write=False):
        rows = db.execute("""SELECT state,request,scope,period,provider,model,estimate
                             FROM attempts WHERE state IN ('reserved','unknown')
                             ORDER BY period,request,provider""")
        return [(state, Attempt(*fields)) for state, *fields in rows]


@contextmanager
def _workers(db, *, recovery=False):
    _require_operational(db)
    # SQLite releases its writer lock during adapter work. Keep a separate shared
    # lock through settlement AND the lifetime of any surviving fixture child.
    path = next(row[2] for row in db.execute("PRAGMA database_list") if row[1] == "main")
    if not path:
        if recovery:
            raise ValueError("recovery requires a file-backed ledger")
        yield
        return
    if os.stat(path).st_nlink != 1:
        raise ValueError("ambiguous ledger path")
    access = os.O_RDWR if recovery else os.O_RDONLY
    fd = os.open(path + ".workers", os.O_CREAT | access | os.O_NOFOLLOW, 0o600)
    try:
        mode = fcntl.LOCK_EX if recovery else fcntl.LOCK_SH
        fcntl.flock(fd, mode | fcntl.LOCK_NB)
        yield fd
    finally:
        # No explicit LOCK_UN: the child shares this open file description.
        os.close(fd)


class FixtureReceipt(Strict):
    source: Literal["fixture"]
    key: Slug
    scope: str = Field(pattern=r"^[a-f0-9]{64}$")
    period: Slug
    provider: Slug
    model: Slug
    estimate_microusd: Amount
    used_calls: Amount
    charged_microusd: Amount


def recover(db, receipt: FixtureReceipt):
    """Settle an interrupted simulation only with a matching final fixture receipt."""
    receipt = FixtureReceipt.model_validate(receipt.model_dump())
    attempt = Attempt(receipt.key, receipt.scope, receipt.period, receipt.provider,
                      receipt.model, receipt.estimate_microusd)
    if receipt.used_calls > 1 or receipt.charged_microusd != receipt.used_calls * attempt.estimate_microusd:
        raise ValueError("inconsistent final usage")
    result = Result.USED if receipt.used_calls else Result.UNUSED
    with _workers(db, recovery=True):
        _settle(db, attempt, result, "reserved")


def reconcile(db, attempt: Attempt, result: Result):
    """Trusted synthetic evidence for the exact ambiguous attempt. Never redispatch."""
    _settle(db, attempt, result, "unknown")


def _settle(db, attempt, result, before):
    if result is not Result.USED and result is not Result.UNUSED:
        raise ValueError("final receipt required")
    with _transaction(db):
        entry = db.execute("SELECT data FROM periods WHERE id=?", (attempt.period,)).fetchone()
        if not entry:
            raise ValueError("missing receipt period")
        period = Period.model_validate_json(entry[0])
        if period.id != attempt.period:
            raise ValueError("inconsistent period")
        _usage(db, period)
        row = db.execute("""SELECT scope,period,model,estimate,state FROM attempts
                            WHERE request=? AND provider=?""",
                         (attempt.key, attempt.provider)).fetchone()
        if row and tuple(row) == (attempt.scope, attempt.period, attempt.model,
                                 attempt.estimate_microusd, result.value):
            return
        _transition(db, attempt, before, result.value)


def _reply(outcome, attempt):
    return dict(mode="fixture", live=False, billing_verified=False,
                outcome=outcome, attempt=attempt)


def _validate(task, approval):
    # model_copy(update=...) bypasses Pydantic validation, including nested fields.
    return (drill.Task.model_validate(task.model_dump()),
            drill.MockApproval.model_validate(approval.model_dump()))


def estimate(db, task: drill.Task, approval: drill.MockApproval, now):
    """Read-only preview. Dispatch always rechecks under the write lock."""
    _require_operational(db)
    task, approval = _validate(task, approval)
    with _transaction(db, write=False):
        return _reply(*_select(db, task, approval, drill.UTC.validate_python(now)))


def execute(db, task: drill.Task, approval: drill.MockApproval, clock, *, adapter=simulate):
    """Run the default or a FixtureAdapter under a real per-call deadline.

    Legacy Python callbacks are synchronous trusted test hooks only. They run
    in the parent and must return on their own.
    """
    with _workers(db) as guard, _gateway_worker.inherit_guard(guard):
        return _execute(db, task, approval, clock, adapter)


def _execute(db, task, approval, clock, adapter):
    task, approval = _validate(task, approval)
    with _transaction(db):
        start = drill.UTC.validate_python(clock())
        status, attempt = _select(db, task, approval, start)
        if status != "eligible":
            return _reply(status, attempt)
        _reserve(db, attempt)

    tried = set()
    while True:
        tried.add(attempt.provider)
        try:
            result = adapter(attempt)
        except Exception:
            result = Result.UNKNOWN
        if type(result) is not Result:
            result = Result.UNKNOWN
        with _transaction(db):
            _transition(db, attempt, "reserved", result.value)
            if result is not Result.UNUSED:
                return _reply(result.value, attempt)
            # This replay-clock gate controls fallback only, not worker lifetime.
            now = drill.UTC.validate_python(clock())
            if now < start or now - start >= timedelta(seconds=5):
                return _reply("unused", attempt)
            _, fallback = _select(db, task, approval, now, exclude=tried)
            if not fallback or fallback.period != attempt.period:
                return _reply("unused", attempt)
            _reserve(db, fallback)
            attempt = fallback


@dataclass(frozen=True)
class FixtureAdapter:
    """Trusted synthetic setup per channel, independent of caller-supplied tasks."""
    api: FixtureCase = FixtureCase.USED
    local: FixtureCase = FixtureCase.USED

    def __post_init__(self):
        if type(self.api) is not FixtureCase or type(self.local) is not FixtureCase:
            raise ValueError("expected fixed fixture cases")

    def __call__(self, attempt: Attempt) -> Result:
        case = {"fixture-api": self.api, "local-quote": self.local}[attempt.provider]
        return Result(_gateway_worker.run(case))
