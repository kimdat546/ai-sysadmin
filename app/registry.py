"""Offline registry; no network clients or host execution."""
import argparse
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.json_input import strict_json

Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Count = Annotated[int, Field(ge=0, le=2**31 - 1)]
MAX_BYTES = 1_000_000
MAX_RESOURCES = 1000
MAX_PAYLOAD_BYTES = 4096
SCHEMA_VERSION = 1
REGISTRY_SQL = "CREATE TABLE resources (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"


def _utc_timestamp(value):
    if isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)", value
    ):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("explicit UTC timestamp required")
    return value.astimezone(timezone.utc)


UtcTimestamp = Annotated[datetime, BeforeValidator(_utc_timestamp)]


class Resource(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    id: Slug
    type: Literal["host", "service", "provider", "model"]
    source: Literal["fixture", "sanitized-export"]
    source_ref: Slug
    observed_at: UtcTimestamp
    status: Literal["online", "offline", "unknown"]
    capabilities: tuple[Slug, ...] = Field(max_length=32)
    cpu_threads: Count | None
    ram_total_mib: Count | None
    ram_available_mib: Count | None

    @model_validator(mode="after")
    def capacity_check(self):
        if (self.ram_total_mib is not None and self.ram_available_mib is not None
                and self.ram_available_mib > self.ram_total_mib):
            raise ValueError("available RAM exceeds total")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("duplicate capabilities")
        return self


class Snapshot(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    resources: list[Resource] = Field(min_length=1, max_length=1000)


def now_utc():
    return datetime.now(timezone.utc)


def read_snapshot(path: Path, *, now=None):
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("snapshot too large")
    snapshot = Snapshot.model_validate_json(strict_json(raw, max_bytes=MAX_BYTES))
    if len({r.id for r in snapshot.resources}) != len(snapshot.resources):
        raise ValueError("duplicate resource id")
    current = now if now is not None else now_utc()
    if any(r.observed_at > current for r in snapshot.resources):
        raise ValueError("future observation")
    return snapshot.resources


def create_private(path: Path):
    """Create a missing database as 0600 before SQLite applies the umask. Keep existing modes."""
    os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))


def _check_schema(conn, *, initialize=False):
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    objects = conn.execute("SELECT sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' LIMIT 2").fetchall()
    if initialize and version == 0 and not objects:
        conn.execute(REGISTRY_SQL)
        conn.execute("PRAGMA user_version=1")
    elif version != SCHEMA_VERSION or objects != [(REGISTRY_SQL,)]:
        raise ValueError("unsupported database schema")


def _check_registry_size(conn):
    count = conn.execute("SELECT count(*) FROM (SELECT 1 FROM resources LIMIT ?)",
                         (MAX_RESOURCES + 1,)).fetchone()[0]
    if count > MAX_RESOURCES:
        raise ValueError("registry resource limit exceeded")


def _decode_resource(key, payload):
    if not isinstance(payload, str):
        raise ValueError("invalid or oversized registry payload")
    resource = Resource.model_validate_json(strict_json(payload, max_bytes=MAX_PAYLOAD_BYTES))
    if resource.id != key:
        raise ValueError("registry id mismatch")
    return resource


PAYLOAD_SELECT = "CASE WHEN typeof(payload) = 'text' AND length(CAST(payload AS BLOB)) <= ? THEN payload END"


def import_snapshot(db: Path, snapshot: Path, *, now=None):
    resources = read_snapshot(snapshot, now=now)
    counts = {"inserted": 0, "updated": 0, "unchanged": 0}
    create_private(db)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        _check_schema(conn, initialize=True)
        _check_registry_size(conn)
        for resource in resources:
            row = conn.execute("SELECT " + PAYLOAD_SELECT + " FROM resources WHERE id=?",
                               (MAX_PAYLOAD_BYTES, resource.id)).fetchone()
            payload = resource.model_dump_json()
            if row:
                old = _decode_resource(resource.id, row[0])
                if old == resource:
                    counts["unchanged"] += 1
                    continue
                if resource.observed_at <= old.observed_at:
                    raise ValueError("older or conflicting observation")
            conn.execute("INSERT INTO resources VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (resource.id, payload))
            counts["updated" if row else "inserted"] += 1
        _check_registry_size(conn)
    return counts


def query_resources(db: Path, resource_id=None, *, now=None):
    current = now if now is not None else now_utc()
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        _check_schema(conn)
        _check_registry_size(conn)
        select = "SELECT id, " + PAYLOAD_SELECT + " FROM resources"
        rows = (conn.execute(select + " ORDER BY id", (MAX_PAYLOAD_BYTES,)) if resource_id is None
                else conn.execute(select + " WHERE id=?", (MAX_PAYLOAD_BYTES, resource_id)))
        output = []
        for key, payload in rows:
            resource = _decode_resource(key, payload)
            freshness = ("unknown" if resource.observed_at > current else
                         "stale" if current - resource.observed_at > timedelta(hours=24) else "fresh")
            output.append({**resource.model_dump(mode="json"), "freshness": freshness,
                           "effective_status": resource.status if freshness == "fresh" else "unknown"})
        return output


def report(db: Path, *, now=None):
    current = now if now is not None else now_utc()
    rows = query_resources(db, now=current)
    return {"as_of": current.isoformat(), "resources": rows, "count": len(rows),
            "billing": None, "execution_enabled": False}


class RegistryParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid registry arguments. Use --help.\n")


def main(argv=None):
    parser = RegistryParser(allow_abbrev=False, description="AI-001 offline registry")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--context", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("import")
    ingest.add_argument("snapshot", type=Path)
    commands.add_parser("list")
    detail = commands.add_parser("get")
    detail.add_argument("id")
    commands.add_parser("report")
    commands.add_parser("health")
    commands.add_parser("capabilities")
    commands.add_parser("costs")
    commands.add_parser("policies")
    args = parser.parse_args(argv)
    try:
        if args.command == "import":
            result = import_snapshot(args.db, args.snapshot)
        elif args.command in {"report", "capabilities", "costs", "policies"}:
            from app.contracts import capabilities, full_report, load_context, checked_costs, checked_policies
            context = load_context(args.context)
            result = {"report": lambda: full_report(args.db, context),
                      "capabilities": lambda: capabilities(args.db),
                      "costs": lambda: checked_costs(args.db, context),
                      "policies": lambda: checked_policies(args.db, context)}[args.command]()
        elif args.command == "health":
            query_resources(args.db)
            result = {"status": "ok", "schema_version": SCHEMA_VERSION, "execution_enabled": False}
        else:
            rows = query_resources(args.db, getattr(args, "id", None))
            if args.command == "get" and not rows:
                print(json.dumps({"error": "not_found"}))
                return 1
            result = rows[0] if args.command == "get" else rows
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, sqlite3.Error):
        print(json.dumps({"error": "invalid_snapshot_or_database"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
