"""Regressions from the offline V1.0 security review. No real network, sbx or Keychain."""
import os
import socket
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest

from app import advisor, capacity_mcp as client, machine_capacity, registry, sandbox_sbx as sx
from app.api import create_app

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "t" * 40


def serve(monkeypatch, chunks, *, delay=0.0):
    """Answer over a local socket pair. No listener, DNS or TLS."""
    near, far = socket.socketpair()

    class Connection(client.http.client.HTTPConnection):
        def connect(self):
            self.sock = near

    def reply():
        with far:
            try:
                far.recv(65536)
                for chunk in chunks:
                    far.sendall(chunk)
                    time.sleep(delay)
            except OSError:
                pass  # the client gave up first

    monkeypatch.setattr(client.http.client, "HTTPSConnection", Connection)
    thread = threading.Thread(target=reply, daemon=True)
    thread.start()
    return thread


def post():
    return client._post(client.endpoint("https://fixture.invalid/mcp"), client._Identity("id", "secret"))


HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"


@pytest.mark.parametrize("prefix,slow", [
    (b"HTTP/1.1 200 OK\r\nX-Slow: ", b"a"),
    (b"", b"HTTP/1.1 100 Continue\r\n\r\n"),
    (HEAD + b"Transfer-Encoding: chunked\r\n\r\n", b"0"),
], ids=["header", "continue", "chunk-size"])
def test_mcp_deadline_covers_slow_framing(monkeypatch, prefix, slow):
    monkeypatch.setattr(client, "TIMEOUT", 0.3)
    thread = serve(monkeypatch, [prefix, *[slow] * 40], delay=0.05)
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        post()
    assert time.monotonic() - start < 1.2
    thread.join(5)
    assert not thread.is_alive()


@pytest.mark.parametrize("framing,body", [
    (b"Content-Length: 2\r\n\r\n", b"{}"),
    (b"Transfer-Encoding: chunked\r\n\r\n", b"1\r\n{\r\n1\r\n}\r\n0\r\n\r\n"),
    (b"Connection: close\r\n\r\n", b"{}"),
], ids=["length", "chunked", "close"])
def test_mcp_normal_framing_still_read(monkeypatch, framing, body):
    serve(monkeypatch, [HEAD + framing, body]).join(0)
    assert post() == (200, None, b"{}")


def test_capacity_cli_never_echoes_arguments(capsys):
    private = "https://private-host.invalid/mcp"
    with pytest.raises(SystemExit) as stop:
        machine_capacity.main(["4 GB trong 30 phút", "--file", "x", "--mcp-ulr", private])
    shown = capsys.readouterr()
    assert stop.value.code == 2 and "private-host" not in shown.out + shown.err


@pytest.mark.anyio
async def test_no_redirect_before_authentication(tmp_path, asgi_client):
    db = tmp_path / "registry.sqlite"
    registry.import_snapshot(db, ROOT / "fixtures/resources.json")
    async with asgi_client(create_app(db, read_token=TOKEN)) as http:
        for path in ("/health/", "/resources/", "/costs/"):
            reply = await http.get(path, headers={"Host": "other.invalid"})
            assert reply.status_code == 404 and "location" not in reply.headers


@pytest.fixture
def open_umask():
    old = os.umask(0)
    yield
    os.umask(old)


def test_new_databases_are_owner_only(tmp_path, open_umask):
    db, history = tmp_path / "registry.sqlite", tmp_path / "history.sqlite"
    registry.import_snapshot(db, ROOT / "fixtures/resources.json")
    result = {"as_of": "2026-12-25T00:00:00+00:00", "decision": "no_candidate", "selected": None}
    advisor.record_decision(history, result)
    assert [stat.S_IMODE(p.stat().st_mode) for p in (db, history)] == [0o600, 0o600]
    # Reopening keeps the mode chosen by the owner.
    history.chmod(0o640)
    advisor.record_decision(history, result)
    assert stat.S_IMODE(history.stat().st_mode) == 0o640


def test_kill_reaps_group_with_only_an_exited_leader():
    proc = subprocess.Popen(["/bin/sh", "-c", "exit 0"], start_new_session=True)
    try:
        # Wait for exit without reaping, the state seen when output overflows at exit.
        deadline = time.monotonic() + 5
        while not subprocess.run(["/bin/ps", "-p", str(proc.pid), "-o", "stat="], timeout=2,
                                 capture_output=True, text=True).stdout.strip().startswith("Z"):
            assert time.monotonic() < deadline
            time.sleep(0.02)
        sx._kill(proc)
        assert proc.returncode == 0
    finally:
        proc.wait(timeout=2)


def test_kill_does_not_hide_a_group_it_cannot_signal(monkeypatch):
    def denied(*_):
        raise PermissionError
    proc = subprocess.Popen(["/bin/sh", "-c", "exit 0"], start_new_session=True)
    monkeypatch.setattr(sx.os, "killpg", denied)
    with pytest.raises(PermissionError):
        sx._kill(proc)
    assert proc.returncode == 0


@pytest.mark.parametrize("mode", [0o720, 0o702])
def test_sbx_binary_writable_by_others_refused(tmp_path, mode):
    root = tmp_path.resolve()
    home, binary = root / "home", root / "sbx"
    home.mkdir(mode=0o700)
    binary.write_text("#!/bin/sh\nexit 1\n")
    binary.chmod(0o700)
    sx.SbxDriver(binary, home)
    binary.chmod(mode)
    with pytest.raises(sx.DriverFailure, match="trusted_sbx_binary_required"):
        sx.SbxDriver(binary, home)
