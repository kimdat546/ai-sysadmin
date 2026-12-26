"""Only the stateless JSON response profile of the Infrastructure capacity tool.

The HTTPS destination is explicitly supplied by the owner. Never use a URL or
tool name extracted from evidence, a model answer, a redirect or a response.
"""
import fcntl
import hashlib
import http.client
import io
import json
import os
import queue
import re
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import certifi

from app.json_input import strict_json
from app.machine_capacity import parse

TOOL = "get_machine_capacity"
SERVICE = "ai-sysadmin.infra-mcp"
WAIT = 300
MAX_RETRY = 3600
TIMEOUT = 5
# getaddrinfo cannot be cancelled portably. Bound outstanding DNS work per process.
_DNS_SLOT = threading.BoundedSemaphore(1)
LIMIT = 96 * 1024
CACHE = Path(__file__).resolve().parents[1] / ".local" / "capacity-mcp"
WIRE = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": TOOL, "arguments": {}}}, separators=(",", ":")).encode()


class Unavailable(Exception):
    """Only finite codes constructed here, never endpoint text or a child exception."""


@dataclass(frozen=True)
class _Identity:
    client_id: str = field(repr=False)
    secret: str = field(repr=False)


def login_identity():
    if sys.platform != "darwin":
        raise Unavailable("macos_login_keychain_required")
    values = []
    for account in ("cf-access-client-id", "cf-access-client-secret"):
        try:
            r = subprocess.run(
                ["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", account, "-w",
                 str(Path.home() / "Library/Keychains/login.keychain-db")],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=TIMEOUT, check=False, env={})
            value = r.stdout.removesuffix(b"\n") if not r.returncode else b""
            if not re.fullmatch(rb"[!-~]{1,4096}", value):
                raise ValueError()
            values.append(value.decode("ascii"))
        except (OSError, ValueError, subprocess.SubprocessError):
            break
    if len(values) != 2:
        raise Unavailable("keychain_unavailable")
    return _Identity(*values)


def endpoint(url):
    try:
        if type(url) is not str or len(url) > 2048 or not re.fullmatch(r"[!-~]+", url):
            raise ValueError()
        u = urlsplit(url)
        if (u.scheme != "https" or not u.hostname or u.hostname.endswith(".") or u.username is not None or u.password is not None
                or u.query or u.fragment or "\\" in url or "%" in u.netloc or u.port == 0
                or u.path != "/mcp" or not re.fullmatch(r"[a-zA-Z0-9.:-]+|\[[0-9a-fA-F:]+\](:[0-9]+)?", u.netloc)):
            raise ValueError()
        return u
    except ValueError:
        pass
    raise Unavailable("invalid_https_mcp_url")


class _DeadlineReader(io.RawIOBase):
    """Apply one overall deadline to every receive, including headers and chunk sizes."""
    def __init__(self, sock, remaining):
        self._raw = sock.makefile("rb", buffering=0)
        self._remaining = remaining

    def readable(self):
        return True

    def readinto(self, buffer):
        self._remaining()
        return self._raw.readinto(buffer)

    def close(self):
        self._raw.close()
        super().close()


def _remaining(end):
    seconds = end - time.monotonic()
    if seconds <= 0:
        raise TimeoutError()
    return seconds


def _resolve(host, port, end):
    # Only DNS runs here; a late result cannot connect, read a token, or send.
    # A daemon thread does not block process exit if the OS resolver hangs.
    result = queue.SimpleQueue()
    if not _DNS_SLOT.acquire(timeout=_remaining(end)):
        raise TimeoutError()

    def lookup():
        try:
            rows = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            result.put((rows, None))
        except Exception as exc:
            result.put((None, exc))
        finally:
            _DNS_SLOT.release()

    try:
        threading.Thread(target=lookup, daemon=True).start()
    except BaseException:
        _DNS_SLOT.release()
        raise
    try:
        rows, error = result.get(timeout=_remaining(end))
    except queue.Empty:
        raise TimeoutError() from None
    _remaining(end)
    if error is not None:
        raise error
    return rows


def _connect_tls(host, port, context, end):
    for family, kind, proto, _, address in _resolve(host, port, end):
        _remaining(end)
        try:
            raw = socket.socket(family, kind, proto)
        except OSError:
            continue
        try:
            raw.settimeout(_remaining(end))
            try:
                raw.connect(address)
            except OSError:
                continue
            raw.settimeout(_remaining(end))
            # Do not retry a failed certificate/hostname check on another IP.
            return context.wrap_socket(raw, server_hostname=host)
        finally:
            raw.close()  # SSLSocket owns the fd after a successful wrap.
    _remaining(end)
    raise OSError("no reachable address")


def _post(u, ident):
    # No redirect support, proxy or cookie jar; credentials go to exactly this TLS connection.
    end = time.monotonic() + TIMEOUT
    # Unlike create_default_context(), this never enables SSLKEYLOGFILE.
    # Load only the hash-locked Mozilla bundle, not OpenSSL's env-based paths.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN
    context.load_verify_locations(cafile=certifi.where())
    context.set_alpn_protocols(["http/1.1"])
    con = http.client.HTTPSConnection(u.hostname, u.port, timeout=TIMEOUT, context=context)
    con.auto_open = False
    try:
        con.sock = _connect_tls(u.hostname, con.port, context, end)
        con.sock.settimeout(_remaining(end))
        con.request("POST", "/mcp", WIRE, headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25", "CF-Access-Client-Id": ident.client_id,
            "CF-Access-Client-Secret": ident.secret})
        sock = con.sock
        def remaining():
            sock.settimeout(_remaining(end))
        remaining()
        # A socket timeout alone restarts on each byte of a slow status line or header.
        reader = SimpleNamespace(makefile=lambda _: io.BufferedReader(_DeadlineReader(sock, remaining)))
        con.response_class = lambda _, **kwargs: http.client.HTTPResponse(reader, **kwargs)
        with con.getresponse() as r:
            if r.status != 200:
                return r.status, r.getheader("Retry-After"), b""
            if r.getheader("Content-Type", "").partition(";")[0].strip().lower() != "application/json":
                raise Unavailable("invalid_response")
            data = bytearray()
            while len(data) <= LIMIT:
                remaining()
                part = r.read1(min(8192, LIMIT + 1 - len(data)))
                if not part:
                    return 200, None, bytes(data)
                data.extend(part)
            raise Unavailable("response_too_large")
    finally:
        con.close()


def _retry_at(header, now):
    # Retry-After permits delta-seconds or an HTTP-date. Invalid values cannot bypass the minimum.
    wait_until = now + WAIT
    if isinstance(header, str):
        s = header.strip()
        if s.isascii() and s.isdigit():
            if len(s.lstrip("0")) > 18:
                return now + MAX_RETRY
            return max(wait_until, now + min(MAX_RETRY, int(s.lstrip("0") or "0")))
        try:
            date = parsedate_to_datetime(s)
            if date.tzinfo is not None:
                return max(wait_until, min(now + MAX_RETRY, int(date.timestamp())))
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    return wait_until


def _extract(body):
    rpc = json.loads(strict_json(body, max_bytes=LIMIT))
    if (not isinstance(rpc, dict) or rpc.get("jsonrpc") != "2.0"
            or type(rpc.get("id")) is not int or rpc["id"] != 1):
        raise Unavailable("invalid_response")
    if "error" in rpc:
        error = rpc["error"]
        raise Unavailable("invalid_tool_params" if isinstance(error, dict) and error.get("code") == -32602 else "rpc_error")
    result = rpc.get("result")
    if not isinstance(result, dict) or result.get("isError") is not False:
        raise Unavailable("tool_unavailable")
    items = result.get("content")
    if (type(items) is not list or len(items) != 1 or type(items[0]) is not dict
            or items[0].get("type") != "text" or type(items[0].get("text")) is not str):
        raise Unavailable("invalid_response")
    return parse(items[0]["text"])


def _private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise Unavailable("unsafe_cache")


def _open(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    s = os.fstat(fd)
    if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1 or stat.S_IMODE(s.st_mode) != 0o600:
        os.close(fd)
        raise Unavailable("unsafe_cache")
    return fd


def _read(path):
    try:
        fd = _open(path, os.O_RDONLY)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        return json.loads(strict_json(f.read(LIMIT + 1), max_bytes=LIMIT))


def _write(path, state):
    fd, tmp = tempfile.mkstemp(dir=path.parent)  # 0600 before the first byte is written
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _fetch_locked(u, state_path, keychain, post, clock):
    now = int(clock())
    state = _read(state_path)
    if state is not None:
        if not isinstance(state, dict) or type(state.get("after")) is not int or state["after"] < 0:
            raise Unavailable("invalid_cache")
        # Clock rollback (or an older unbounded 429 deadline) must not
        # indefinitely block any cache state. Keep its contents/status and
        # shorten once under this endpoint's lock.
        window = MAX_RETRY if state.get("status") == "rate_limited" else WAIT
        if state["after"] > now + window:
            state["after"] = now + window
            _write(state_path, state)
        if now < state["after"]:
            if "report" in state:
                return parse(json.dumps(state["report"]), cached=True)
            if state.get("status") == "rate_limited":
                raise Unavailable("rate_limited")
            raise Unavailable("cooldown")
    ident = keychain()
    # Charge the local call window before sending, including on timeout or interruption.
    _write(state_path, {"after": now + WAIT, "status": "pending"})
    status, retry, body = post(u, ident)
    now = int(clock())
    if status == 429:
        _write(state_path, {"after": _retry_at(retry, now), "status": "rate_limited"})
        raise Unavailable("rate_limited")
    if status in (401, 403):
        raise Unavailable("access_denied")
    if 300 <= status < 400:
        raise Unavailable("redirect_refused")
    if status != 200:
        raise Unavailable("http_error")
    if len(body) > LIMIT:
        raise Unavailable("response_too_large")
    report = _extract(body)
    cache = report.model_dump(mode="json")
    # parse() already removed free text; only canonical pressure IDs can reach disk.
    _write(state_path, {"after": now + WAIT, "report": cache})
    return report


def fetch(url, *, allow_network=False, tool=TOOL, arguments=None, cache_dir=CACHE,
          keychain=login_identity, post=_post, clock=time.time):
    if allow_network is not True:
        raise Unavailable("network_disabled")
    if tool != TOOL or (arguments is not None and (type(arguments) is not dict or arguments)):
        raise Unavailable("tool_refused")
    u = endpoint(url)
    # Canonical cache key prevents equivalent spellings bypassing the same endpoint's cooldown.
    scope = f"{u.hostname.lower()}:{u.port or 443}/mcp".encode("ascii")
    key = hashlib.sha256(scope).hexdigest()
    try:
        _private_dir(cache_dir)
        with os.fdopen(_open(cache_dir / (key + ".lock"), os.O_CREAT | os.O_RDWR), "r+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return _fetch_locked(u, cache_dir / (key + ".json"), keychain, post, clock)
    except TimeoutError:
        code = "timeout"
    except (OSError, http.client.HTTPException):
        code = "transport_or_cache_error"
    except (ValueError, OverflowError):
        code = "invalid_response_or_cache"
    # Raise outside the except block; do not retain the raw cause/response with credentials.
    raise Unavailable(code)
