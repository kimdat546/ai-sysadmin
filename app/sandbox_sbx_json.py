"""Single boundary for the *assumed* v0.57.0 response schema.

These field mappings are fixture contracts, not observations from a real CLI.
Until the owner verifies them, the production entry point stays locked.
"""
from dataclasses import dataclass
import json
import re

from app.json_input import strict_json

MAX_OUTPUT = 64 * 1024
SID = re.compile(r"sbx_[A-Za-z0-9_]{1,64}\Z")
NAME = re.compile(r"sys019-[0-9a-f]{32}\Z")
SIZES = {"micro", "small", "medium", "large", "xl"}
STATES = {"starting", "running", "stopping", "stopped"}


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
    if type(data) is not dict or set(data) != set(keys):
        raise Uncertain()
    return data


def _seconds(value):
    if type(value) is not int or not 0 <= value <= 3600:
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
    size: str
    platform: str
    image_ref: str
    network_default: str
    allowed_network: tuple[str, ...]


def inspect(raw, *, expected):
    d = _object(raw, ("id", "name", "state", "type", "platform", "image_ref", "network_default", "allowed_network"))
    sid = sandbox_id(d["id"])
    name = d["name"]
    if type(name) is not str or not NAME.fullmatch(name) or expected not in (sid, name):
        raise Uncertain()
    if type(d["image_ref"]) is not str:
        raise Uncertain()
    destinations = d["allowed_network"]
    if type(destinations) is not list or any(type(x) is not str for x in destinations) or len(set(destinations)) != len(destinations):
        raise Uncertain()
    return Inspection(sid, name, _enum(d["state"], STATES), _enum(d["type"], SIZES),
                      _enum(d["platform"], {"linux/amd64", "linux/arm64"}), d["image_ref"],
                      _enum(d["network_default"], {"deny", "allow"}), tuple(destinations))


def ttl(raw, *, expected):
    d = _object(raw, ("id", "ttl_seconds", "remaining_seconds", "on_timeout"))
    if sandbox_id(d["id"]) != expected:
        raise Uncertain()
    seconds = _seconds(d["ttl_seconds"])
    remaining = _seconds(d["remaining_seconds"])
    if remaining > seconds:
        raise Uncertain()
    return seconds, remaining, _enum(d["on_timeout"], {"stop", "restart", "delete"})


def stop(raw, *, expected):
    d = _object(raw, ("id", "accepted"))
    if sandbox_id(d["id"]) != expected or d["accepted"] is not True:
        raise Uncertain()
