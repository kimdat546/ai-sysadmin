"""Offline transport contracts. Fake resolution, TCP and TLS; no real endpoint/credentials."""
import socket
import ssl
import threading
from email.utils import formatdate

import certifi
import pytest

from app import capacity, capacity_mcp as client, dashboard

HOST = "example.invalid"
URL = f"https://{HOST}/mcp"


def post():
    return client._post(client.endpoint(URL), client._Identity("fixture", "fixture"))


def test_no_dashboard_browser_or_cli_path(capsys):
    with pytest.raises(SystemExit):
        capacity.main(["--help"])
    assert "--live-ardia" not in capsys.readouterr().out
    assert not any(hasattr(dashboard, n) for n in ("read_machines", "_browse", "_READ", "_ORIGIN"))


def test_tls_uses_only_packaged_roots_without_keylog(monkeypatch, tmp_path):
    keylog = tmp_path / "unused"
    # Use an empty directory and nonexistent cafile, not a real private CA.
    monkeypatch.setenv("SSLKEYLOGFILE", str(keylog))
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "absent.pem"))
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path))
    reference = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    reference.load_verify_locations(cafile=certifi.where())
    contexts = []
    original = client.http.client.HTTPSConnection.__init__
    def capture(conn, *args, **kwargs):
        original(conn, *args, **kwargs)
        contexts.append(conn._context)
        raise OSError("fixture")
    monkeypatch.setattr(client.http.client.HTTPSConnection, "__init__", capture)
    with pytest.raises(OSError):
        post()
    ctx, = contexts
    assert not keylog.exists() and ctx.keylog_filename is None
    assert ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED
    assert set(ctx.get_ca_certs(binary_form=True)) == set(reference.get_ca_certs(binary_form=True))


def test_slow_dns_returns_before_resolver_finishes(monkeypatch):
    release, finished = threading.Event(), threading.Event()
    def stalled(*a, **kw):
        release.wait(2)
        finished.set()
        raise socket.gaierror("fixture")
    monkeypatch.setattr(socket, "getaddrinfo", stalled)
    monkeypatch.setattr(client, "TIMEOUT", 0.15)
    try:
        with pytest.raises(TimeoutError):
            post()
        assert not finished.is_set()
    finally:
        release.set()
        assert finished.wait(3)


def test_shared_dns_address_tls_deadline_no_early_write(monkeypatch):
    # Virtual time, two candidates. DNS uses 1s, first IP uses 2s,
    # second IP uses 1s, TLS consumes the last second. Never send HTTP.
    now, attempts, tls, sent, closed = [100.0], [], [], [], []
    def resolve(*a, **kw):
        now[0] += 1
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (k, 443))
                for k in ("192.0.2.1", "192.0.2.2")]
    class Sock:
        timeout = None
        def settimeout(self, seconds): self.timeout = seconds
        def setsockopt(self, *args): pass
        def connect(self, address):
            attempts.append(self.timeout)
            if len(attempts) == 1:
                now[0] += 2
                raise OSError("fixture")
            now[0] += 1
        def close(self): closed.append(self)
        def sendall(self, *args):
            sent.append(True)
            raise AssertionError("HTTP write after deadline")
    def handshake(ctx, sock, *, server_hostname):
        assert ctx.check_hostname and server_hostname == HOST
        tls.append(sock.timeout)
        now[0] += 1
        return sock
    monkeypatch.setattr(client.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(socket, "socket", lambda *a, **kw: Sock())
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", handshake)
    with pytest.raises(TimeoutError):
        post()
    assert attempts == [4, 2] and tls == [1]
    assert not sent and len(set(closed)) == 2


@pytest.mark.parametrize("retry", ["99999", "9"*5000, formatdate(2000000000, usegmt=True)],
                         ids=["seconds", "oversize", "http-date"])
def test_cooldown_capped_at_one_hour(retry):
    now = 1800000000
    assert client._retry_at(retry, now) == now + 3600


def test_absolute_dns_name_rejected_before_keychain(tmp_path):
    with pytest.raises(client.Unavailable, match="invalid_https"):
        client.fetch(f"https://{HOST}./mcp", allow_network=True, cache_dir=tmp_path,
                     keychain=lambda: pytest.fail("unexpected credential read"))
    assert not list(tmp_path.iterdir())


def test_failed_tls_never_sends_or_retries_another_address(monkeypatch):
    opened, writes, closes = [], [], []
    class TCP:
        def __init__(self, *args): opened.append(self)
        def settimeout(self, value): pass
        def connect(self, address): pass
        def sendall(self, *args): writes.append(self)
        def close(self): closes.append(self)
    def reject(ctx, raw, *, server_hostname):
        assert server_hostname == HOST
        raise ssl.SSLCertVerificationError("fixture")
    addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
                 for ip in ("192.0.2.1", "192.0.2.2")]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: addresses)
    monkeypatch.setattr(socket, "socket", TCP)
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", reject)
    with pytest.raises(ssl.SSLCertVerificationError):
        post()
    assert len(opened) == 1 and closes == opened and not writes
