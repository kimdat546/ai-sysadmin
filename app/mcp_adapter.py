"""Mock-only contract for existing Infrastructure MCP status; no network transport."""
from typing import Literal

from pydantic import field_validator

from app.contracts import Amount, Strict
from app.registry import Slug
from app.json_input import strict_json


class Status(Strict):
    service: Literal["infrastructure-mcp"]
    mode: Literal["read_only"]
    execution_enabled: Literal[False]
    development_builder: Slug
    credit_reserve_microusd: Amount
    credit_balance_microusd: Amount | None

    @field_validator("execution_enabled", mode="before")
    @classmethod
    def disabled_only(cls, value):
        if value is not False:
            raise ValueError("execution must be disabled")
        return value


class MockStatusAdapter:
    """Injected JSON is a fixture, never a permission or a live observation."""

    def __init__(self, response: str):
        self._status = Status.model_validate_json(strict_json(response, max_bytes=4096))

    def call(self, name: str, arguments: dict):
        if name != "get_system_status" or type(arguments) is not dict or arguments:
            raise PermissionError("tool or arguments denied")
        return {**self._status.model_dump(), "source": "mock", "authorization": False}
