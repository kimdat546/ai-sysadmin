"""Bounded v0.57.0 response parsing.

Fields follow the owner-observed running and stopped v0.57.0 schemas.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re

from app.json_input import strict_json

MAX_OUTPUT = 64 * 1024
SID = re.compile(r"sbx_[A-Za-z0-9_]{1,64}\Z")
NAME = re.compile(r"sys019-[0-9a-f]{32}\Z")
STATES = {"starting", "running", "stopping", "stopped"}
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|\+00:00)\Z")


class Uncertain(ValueError):
    def __init__(self):
        super().__init__("sbx_response_unverified")


def sandbox_id(value):
    if type(value) is not str or not SID.fullmatch(value):
        raise Uncertain()
    return value


def name_for(intent):
    if type(intent) is not str or not re.fullmatch("[0-9a-f]{32}", intent):
        raise Uncertain()
    return "sys019-" + intent


def _object(raw, keys):
    try:
        data = json.loads(strict_json(raw, max_bytes=MAX_OUTPUT))
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise Uncertain() from None
    if type(data) is not dict or not set(keys) <= data.keys():
        raise Uncertain()
    return data


def shape(raw):
    """Only top-level schema, bounded; no provider values or nested keys."""
    try:
        d = _object(raw, ())
    except Uncertain:
        return {"<unparsed>": "unknown"}
    return {k: type(v).__name__ for k, v in list(d.items())[:64]
            if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,62}", k)}


def identity(raw, expected):
    d = _object(raw, ("name", "id"))
    sid, name = sandbox_id(d["id"]), d["name"]
    if type(name) is not str or not NAME.fullmatch(name) or expected not in (sid, name):
        raise Uncertain()
    return name, sid


def _integer(value):
    if type(value) is not int or not 0 < value <= 2**31-1:
        raise Uncertain()
    return value


def _boolean(value):
    if type(value) is not bool:
        raise Uncertain()
    return value


def _enum(value, allowed):
    if type(value) is not str or value not in allowed:
        raise Uncertain()
    return value


@dataclass(frozen=True)
class Inspection:
    id: str
    name: str
    state: str
    image: str
    agent: str | None
    cpus: int
    memory_mib: int
    on_timeout: str
    ttl_paused: bool | None
    auto_resume: bool


def inspect(raw, *, expected):
    d = _object(raw, ("id", "name", "state", "image", "cpus", "memory_mib", "on_timeout", "auto_resume"))
    sid = sandbox_id(d["id"])
    name = d["name"]
    if type(name) is not str or not NAME.fullmatch(name) or expected not in (sid, name):
        raise Uncertain()
    if type(d["image"]) is not str or not d["image"]:
        raise Uncertain()
    agent = d.get("agent")
    if "agent" in d and (type(agent) is not str or not agent):
        raise Uncertain()
    state = _enum(d["state"], STATES)
    paused = _boolean(d["ttl_paused"]) if "ttl_paused" in d else None
    if state == "running" and paused is True:
        raise Uncertain()
    return Inspection(sid, name, state, d["image"], agent,
                      _integer(d["cpus"]), _integer(d["memory_mib"]),
                      _enum(d["on_timeout"], {"stop", "restart", "delete"}), paused, _boolean(d["auto_resume"]))


@dataclass(frozen=True)
class Lifetime:
    stopped: bool
    paused: bool
    expires_at: datetime | None


def ttl(raw, *, expected):
    d = _object(raw, ("id", "stopped", "ttl_paused", "expires_at"))
    if sandbox_id(d["id"]) != expected:
        raise Uncertain()
    stopped = _boolean(d["stopped"])
    paused = _boolean(d["ttl_paused"])
    if "no_deadline" in d and _boolean(d["no_deadline"]):
        raise Uncertain()
    if not stopped and not paused and d.get("no_deadline") is not False:
        raise Uncertain()
    expires = d["expires_at"]
    if expires == "" and (stopped or paused):
        return Lifetime(stopped, paused, None)
    if type(expires) is not str or not UTC_TIMESTAMP.fullmatch(expires):
        raise Uncertain()
    try:
        expires_at = datetime.fromisoformat(expires)
    except ValueError:
        raise Uncertain() from None
    return Lifetime(stopped, paused, expires_at)


def remaining_seconds(lifetime, duration, *, now=None):
    """max_remaining_seconds controls extension, NOT the current expiry."""
    if lifetime.stopped or lifetime.paused or lifetime.expires_at is None:
        raise Uncertain()
    now = datetime.now(timezone.utc) if now is None else now
    remaining = (lifetime.expires_at - now).total_seconds()
    if not 0 < remaining <= duration + 60:
        raise Uncertain()
    return int(remaining)
