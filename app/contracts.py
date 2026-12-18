"""Strict offline observations; none of these records grants authority."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.registry import MAX_BYTES, Slug, now_utc, query_resources, report

Amount = Annotated[int, Field(ge=0, le=2**63 - 1)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Observation(Strict):
    id: Slug
    source: Literal["fixture", "sanitized-export"]
    source_ref: Slug
    observed_at: datetime

    @field_validator("observed_at")
    @classmethod
    def utc(cls, value):
        if value.utcoffset() != timedelta(0):
            raise ValueError("UTC required")
        return value.astimezone(timezone.utc)


class PeriodObservation(Observation):
    provider: Slug
    project: Slug | None
    period_start: datetime
    period_end: datetime

    @field_validator("period_start", "period_end")
    @classmethod
    def period_utc(cls, value):
        return Observation.utc(value)

    @model_validator(mode="after")
    def period_order(self):
        if self.period_start >= self.period_end or self.observed_at < self.period_start:
            raise ValueError("invalid period")
        return self


class Cost(PeriodObservation):
    currency: Currency
    category: Literal["fixed", "variable", "unknown"]
    billed_microunits: Amount | None
    accrued_microunits: Amount | None
    estimated_microunits: Amount | None
    credit_microunits: Amount | None
    credit_expires_at: datetime | None

    @field_validator("credit_expires_at")
    @classmethod
    def expiry_utc(cls, value):
        return Observation.utc(value) if value is not None else None


class Quota(PeriodObservation):
    unit: Slug
    included: Amount | None
    used: Amount | None


class Permission(Observation):
    resource_id: Slug
    access: Literal["read-only", "denied", "unknown"]


class Context(Strict):
    costs: tuple[Cost, ...] = Field(default=(), max_length=1000)
    quotas: tuple[Quota, ...] = Field(default=(), max_length=1000)
    permissions: tuple[Permission, ...] = Field(default=(), max_length=1000)

    @model_validator(mode="after")
    def unique(self):
        for rows in (self.costs, self.quotas, self.permissions):
            if len({row.id for row in rows}) != len(rows):
                raise ValueError("duplicate observation id")
        return self


def load_context(path: Path | None, *, now=None):
    if path is None:
        return Context()
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("context too large")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    context = Context.model_validate_json(json.dumps(json.loads(raw, object_pairs_hook=unique_pairs), allow_nan=False))
    current = now if now is not None else now_utc()
    if any(row.observed_at > current for rows in (context.costs, context.quotas, context.permissions) for row in rows):
        raise ValueError("future observation")
    return context


def view(row, current):
    freshness = ("unknown" if row.observed_at > current else
                 "stale" if current - row.observed_at > timedelta(hours=24) else "fresh")
    result = {**row.model_dump(mode="json"), "freshness": freshness}
    if isinstance(row, PeriodObservation):
        result["period_status"] = ("upcoming" if current < row.period_start else
                                   "ended" if current >= row.period_end else "active")
    if isinstance(row, Cost):
        result["credit_expiry_status"] = ("unknown" if row.credit_expires_at is None else
                                          "expired" if current >= row.credit_expires_at else "not_expired")
    return result


def costs(context, *, now=None):
    current = now if now is not None else now_utc()
    return {"as_of": current.isoformat(), "costs": [view(r, current) for r in context.costs],
            "quotas": [view(r, current) for r in context.quotas], "billing_verified": False,
            "aggregate": None}


def policies(context, *, now=None):
    current = now if now is not None else now_utc()
    return {"as_of": current.isoformat(), "mode": "read_only", "execution_enabled": False,
            "default_action": "deny", "incremental_cash_budget_microusd": 0,
            "unknown_cost_action": "deny", "permissions": [view(r, current) for r in context.permissions],
            "permissions_are_authorization": False, "source": "offline-prototype-guard"}


def capabilities(db, *, now=None):
    rows = query_resources(db, now=now)
    return [{"id": r["id"], "capabilities": r["capabilities"], "source": r["source"],
             "source_ref": r["source_ref"], "observed_at": r["observed_at"],
             "freshness": r["freshness"], "effective_status": r["effective_status"],
             "execution_enabled": False} for r in rows]


def validate_references(context, resources):
    types = {row["id"]: row["type"] for row in resources}
    if any(row.resource_id not in types for row in context.permissions):
        raise ValueError("unknown permission resource")
    if any(types.get(row.provider) != "provider" for row in (*context.costs, *context.quotas)):
        raise ValueError("unknown or invalid financial provider")


def checked_costs(db, context, *, now=None):
    current = now if now is not None else now_utc()
    validate_references(context, query_resources(db, now=current))
    return costs(context, now=current)


def checked_policies(db, context, *, now=None):
    current = now if now is not None else now_utc()
    validate_references(context, query_resources(db, now=current))
    return policies(context, now=current)


def full_report(db, context, *, now=None):
    current = now if now is not None else now_utc()
    base = report(db, now=current)
    validate_references(context, base["resources"])
    return {**base, "financial_observations": costs(context, now=current),
            "policy": policies(context, now=current)}
