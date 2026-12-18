"""Mock-only contract for existing Infrastructure MCP status; no network transport."""
import json
from typing import Literal

from pydantic import field_validator

from app.contracts import Amount, Strict
from app.registry import Slug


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
        if len(response.encode()) > 4096:
            raise ValueError("mock response too large")
        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result

        self._status = Status.model_validate(json.loads(response, object_pairs_hook=unique_pairs))

    def call(self, name: str, arguments: dict):
        if name != "get_system_status" or type(arguments) is not dict or arguments:
            raise PermissionError("tool or arguments denied")
        return {**self._status.model_dump(), "source": "mock", "authorization": False}
