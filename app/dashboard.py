"""Read-only Infrastructure Machines boundary. No access to browser credentials."""
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from app.advisor import BYTES_PER_MIB, Strict
from app.json_input import strict_json
from app.registry import UtcTimestamp

# apps/dashboard/src/lib/{machine,operations}.ts at 1f8d2a3.
Safe = Annotated[int, Field(ge=0, le=2**53 - 1)]
Bp = Annotated[int, Field(ge=0, le=10000)]
Load = Annotated[int, Field(ge=0, le=100_000_000)]
Pair = tuple[Safe, Safe]
LIMIT = 8192


class Psi(Strict):
    cpu: tuple[Bp, Bp, Bp] | None
    memory: tuple[Bp, Bp, Bp, Bp, Bp, Bp] | None
    io: tuple[Bp, Bp, Bp, Bp, Bp, Bp] | None


class Sample(Strict):
    version: int = Field(alias="schema", ge=1, le=2)
    node: Literal["vps", "thinkpad-e480", "mac", "lab"]
    observed: int = Field(ge=1700000000, le=2**53 - 1)
    cpu_bp: Bp | None
    memory_bytes: Pair | None
    root_bytes: Pair | None
    network_bps: Pair | None
    uptime_s: Safe | None

    @model_validator(mode="after")
    def check(self):
        if all(x is None for x in (self.cpu_bp, self.memory_bytes, self.uptime_s)):
            raise ValueError("empty sample")
        if self.uptime_s is not None and self.uptime_s > self.observed:
            raise ValueError("uptime")
        for pair in (self.memory_bytes, self.root_bytes):
            if pair and (not pair[0] or pair[1] > pair[0]):
                raise ValueError("invalid storage")
        return self

    @property
    def observed_at(self):
        return datetime.fromtimestamp(self.observed, timezone.utc)


class SampleV2(Sample):
    load_x100: tuple[Load, Load, Load] | None
    swap_bytes: Pair | None
    psi_bp: Psi | None
    temp_dc: int | None = Field(ge=-400, le=1500)
    mem_pressure: Literal["normal", "warn", "critical"] | None
    thermal: Literal["nominal", "fair", "serious", "critical"] | None
    cpu_limit_pct: int | None = Field(ge=0, le=100)

    @model_validator(mode="after")
    def swap(self):
        if self.swap_bytes and self.swap_bytes[0] > self.swap_bytes[1]:
            raise ValueError("invalid swap")
        return self


def available_mib(pair):
    return None if pair is None else pair[1] // BYTES_PER_MIB


def devices(raw, now, *, local=False):
    now = TypeAdapter(UtcTimestamp).validate_python(now)
    # Avoid floating point rounding into the next second near a UTC boundary.
    latest_second = (now - datetime(1970, 1, 1, tzinfo=timezone.utc)) // timedelta(seconds=1)
    rows = json.loads(strict_json(raw, max_bytes=LIMIT))
    if not isinstance(rows, list) or not 1 <= len(rows) <= 3:
        raise ValueError("no usable readings")
    result = {}
    for row in rows:
        body = json.dumps(row, separators=(",", ":"))
        if not isinstance(row, dict) or len(body) > 1024:
            raise ValueError("invalid sample")
        cls = SampleV2 if row.get("schema") == 2 else Sample
        sample = cls.model_validate_json(body)
        if (sample.node in result or (not local and sample.node == "lab")
                or sample.observed > latest_second):
            raise ValueError("unexpected device or timestamp")
        result[sample.node] = sample
    return result


# No URL, JavaScript, headers or shell arguments from telemetry or user input.
_ORIGIN = "https://infra.hypercoding.dev/"
_READ = """(async () => {
  if (location.origin !== "https://infra.hypercoding.dev") return null;
  const r = await fetch("/api/v1/machines", {
    method:"GET", credentials:"same-origin", cache:"no-store", redirect:"error",
    mode:"same-origin", signal:AbortSignal.timeout(5000)
  });
  if (r.status !== 200 || r.redirected ||
      r.headers.get("content-type")?.split(";")[0] !== "application/json") return null;
  const text = await r.text();
  return text.length <= 8192 ? text : null;
})()"""


def _browse(*args):
    reply = subprocess.run(
        ["ardia", "browse", "--session", "ai-sysadmin-capacity", "--json", *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=10, check=True,
    )
    msg = json.loads(strict_json(reply.stdout, max_bytes=32768))
    if (not isinstance(msg, dict) or msg.get("success") is not True
            or msg.get("error") is not None or not isinstance(msg.get("data"), dict)):
        raise ValueError("browser unavailable")
    return msg["data"]


def read_machines(tab):
    """Borrow an existing dashboard tab. Never navigate, retry, or follow a login."""
    if not re.fullmatch(r"t[1-9][0-9]{0,8}", tab):
        raise ValueError("invalid tab")
    _browse("tab", tab)
    data = _browse("--pin-tab", "eval", "--isolated", _READ)
    if data.get("origin") != _ORIGIN or not isinstance(data.get("result"), str):
        raise ValueError("dashboard unavailable")
    return data["result"]
