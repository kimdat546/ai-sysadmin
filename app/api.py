"""Authenticated in-process REST prototype; no listener or execution tools."""
import secrets
import sqlite3
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException

from app.contracts import capabilities, checked_costs, checked_policies, full_report, load_context
from app.registry import query_resources


def create_app(db: Path, *, read_token: str, context_path: Path | None = None) -> FastAPI:
    if (not isinstance(read_token, str) or len(read_token) < 32 or len(read_token) > 256
            or not read_token.isascii() or not read_token.isprintable() or any(c.isspace() for c in read_token)):
        raise ValueError("explicit read token required")
    expected = ("Bearer " + read_token).encode("ascii")
    try:
        context = load_context(context_path)
    except (OSError, ValueError):
        raise ValueError("invalid registry context") from None

    def authorize(authorization: list[str] | None = Header(default=None)):
        if (authorization is None or len(authorization) != 1 or len(authorization[0]) > 263
                or not secrets.compare_digest(authorization[0].encode("utf-8"), expected)):
            raise HTTPException(401, "unauthorized", headers={"WWW-Authenticate": "Bearer"})

    api = FastAPI(title="AI-001 offline registry", docs_url=None, redoc_url=None,
                  openapi_url=None, redirect_slashes=False, dependencies=[Depends(authorize)])

    def safe(fn, *args):
        try:
            return fn(*args)
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(503, "registry unavailable") from None

    @api.get("/health")
    def health():
        safe(query_resources, db)
        return {"status": "ok", "execution_enabled": False}

    @api.get("/resources")
    def resources():
        return safe(query_resources, db)

    @api.get("/resources/{resource_id}")
    def detail(resource_id: str):
        rows = safe(query_resources, db, resource_id)
        if not rows:
            raise HTTPException(404, "resource not found")
        return rows[0]

    @api.get("/capabilities")
    def read_capabilities():
        return safe(capabilities, db)

    @api.get("/costs")
    def read_costs():
        return safe(checked_costs, db, context)

    @api.get("/policies")
    def read_policies():
        return safe(checked_policies, db, context)

    @api.get("/report")
    def status_report():
        return safe(full_report, db, context)

    return api
