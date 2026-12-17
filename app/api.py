"""In-process REST prototype; no network listener is started here."""
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException

from app.registry import query_resources, report


def create_app(db: Path) -> FastAPI:
    api = FastAPI(title="AI-001 offline registry", docs_url=None, redoc_url=None, openapi_url=None)

    def read(resource_id=None):
        try:
            return query_resources(db, resource_id)
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(503, "registry unavailable") from None

    @api.get("/health")
    def health():
        read()
        return {"status": "ok", "execution_enabled": False}

    @api.get("/resources")
    def resources():
        return read()

    @api.get("/resources/{resource_id}")
    def detail(resource_id: str):
        rows = read(resource_id)
        if not rows:
            raise HTTPException(404, "resource not found")
        return rows[0]

    @api.get("/report")
    def status_report():
        try:
            return report(db)
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(503, "registry unavailable") from None

    return api
