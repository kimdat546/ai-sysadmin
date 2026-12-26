"""No connection, macOS Keychain, subprocess secret or production endpoint involved."""
import io
import json
import multiprocessing
import stat
import traceback
from email.utils import formatdate
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import capacity_mcp as client, machine_capacity as reader

URL = "https://fixture.invalid/mcp"
EX = Path(__file__).resolve().parents[1] / "fixtures/machine-capacity-v1.example.json"
NOW = 1800000000
ID = "ID-fake-sensitive-test"
SECRET = "SECRET-fake-sensitive-test"


def identity():
    return client._Identity(ID, SECRET)


def envelope(report=None):
    report = json.loads(EX.read_bytes()) if report is None else report
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"isError": False, "content": [
        {"type": "text", "text": json.dumps(report)}]}}).encode()


class Server:
    def __init__(self, status=200, after=None, body=None):
        self.response = status, after, envelope() if body is None else body
        self.requests = 0

    def post(self, u, ident):
        assert u.hostname == "fixture.invalid" and ident.secret == SECRET and ident.client_id == ID
        self.requests += 1
        return self.response


def read(cache, s, now=NOW, **kwargs):
    return client.fetch(URL, allow_network=True, cache_dir=cache, keychain=identity,
                        post=s.post, clock=lambda: now, **kwargs)


def test_implicit_network_forbidden_and_tool_whitelisted(tmp_path):
    def forbidden(*a): pytest.fail("must not open keychain or connection")
    opts = dict(keychain=forbidden, post=forbidden, cache_dir=tmp_path/"cache")
    for kw in ({}, {"allow_network": True, "tool": "arbitrary"},
               {"allow_network": True, "arguments": {"side_effect": True}}):
        with pytest.raises(client.Unavailable):
            client.fetch(URL, **opts, **kw)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("url", ["http://fixture.invalid/mcp", "https://a@fixture.invalid/mcp",
    URL+"?x=1", URL+"#x", URL+"\n", "https://fixture.invalid/other"])
def test_bad_url(url, tmp_path):
    with pytest.raises(client.Unavailable, match="invalid_https"):
        client.fetch(url, allow_network=True, cache_dir=tmp_path, keychain=lambda: pytest.fail("secret read"))


def test_cache_ttl_recomputes_age_and_mode(tmp_path):
    s = Server()
    r = read(tmp_path, s, NOW+200)
    assert reader.advise(r, "4 GB trong 30 phút", now=NOW+200)["candidates"][0]["freshness"] == "fresh"
    cached = read(tmp_path, s, NOW+421)
    assert reader.advise(cached, "4 GB trong 30 phút", now=NOW+421)["candidates"][0]["freshness"] == "stale"
    read(tmp_path, s, NOW+499)
    assert s.requests == 1
    read(tmp_path, s, NOW+500)
    assert s.requests == 2
    for f in tmp_path.iterdir():
        assert stat.S_IMODE(f.stat().st_mode) == 0o600


@pytest.mark.parametrize("retry", ["690", formatdate(NOW+690, usegmt=True)])
def test_429_honors_deadline_across_calls(tmp_path, retry):
    s = Server(429, retry)
    with pytest.raises(client.Unavailable, match="rate_limited"):
        read(tmp_path, s)
    for delta in (1, 300, 689):
        with pytest.raises(client.Unavailable, match="rate_limited"):
            read(tmp_path, s, NOW+delta)
    assert s.requests == 1
    s.response = 200, None, envelope()
    read(tmp_path, s, NOW+690)
    assert s.requests == 2


@pytest.mark.parametrize("status,body,code", [
    (401,b"", "access_denied"), (403,b"", "access_denied"), (307,b"", "redirect_refused"),
    (200,b"x"*(client.LIMIT+1), "response_too_large"),
    (200,json.dumps({"jsonrpc":"2.0","id":1,"error":{"code":-32602,"message":SECRET}}).encode(), "invalid_tool_params"),
    (200,b'{"jsonrpc":"2.0","id":false,"result":{}}', "invalid_response"),
    (200,b'{"id":1,"id":2}', "invalid_response_or_cache"),
], ids=["unauthorized","forbidden","redirect","oversize","params","id","duplicate"])
def test_transport_refusals(tmp_path,status,body,code):
    s = Server(status, body=body)
    with pytest.raises(client.Unavailable, match=code) as info:
        read(tmp_path, s)
    assert SECRET not in str(info.value) and s.requests == 1
    with pytest.raises(client.Unavailable, match="cooldown"):
        read(tmp_path, s)
    assert s.requests == 1


def test_secret_not_in_repr_cache_trace_or_cli(tmp_path, capsys, monkeypatch):
    obj = json.loads(EX.read_bytes())
    obj["machines"][0]["window_24h"]["pressure_reasons"] = [SECRET]
    obj["machines"][0]["window_24h"]["unknown_signals"] = [ID]
    s = Server(body=envelope(obj))
    r = read(tmp_path, s)
    # Transport never exposes input strings in rendered advice, cache, or exception.
    data = str(reader.advise(r, "4 GB trong 30 phút", now=NOW))
    data += repr(r) + repr(identity()) + "".join(f.read_text() for f in tmp_path.iterdir())
    def timeout(*a): raise TimeoutError(SECRET)
    def failing(url, **kw):
        return orig(url, **kw, cache_dir=tmp_path, keychain=identity, post=timeout, clock=lambda:NOW+300)
    orig = client.fetch
    monkeypatch.setattr(client, "fetch", failing)
    assert reader.main(["4 GB trong 30 phút", "--mcp-url", URL, "--allow-network"]) == 2
    msg = capsys.readouterr()
    assert "timeout" in msg.out
    data += msg.out + msg.err
    with pytest.raises(client.Unavailable) as info:
        orig(URL, allow_network=True, cache_dir=tmp_path, keychain=identity, post=timeout, clock=lambda:NOW+700)
    assert info.value.__context__ is None
    data += "".join(traceback.format_exception(info.value))
    assert ID not in data and SECRET not in data


def test_keychain_arguments_only_metadata(monkeypatch):
    calls = []
    def security(cmd, **opts):
        calls.append((cmd, opts))
        assert opts["env"] == {} and opts["stderr"] == client.subprocess.DEVNULL
        assert cmd[:2] == ["/usr/bin/security", "find-generic-password"]
        assert cmd[2:4] == ["-s", client.SERVICE] and cmd[-1].endswith("/Library/Keychains/login.keychain-db")
        return SimpleNamespace(returncode=0, stdout=(ID if cmd[5].endswith("-id") else SECRET).encode()+b"\n")
    monkeypatch.setattr(client.sys, "platform", "darwin")
    monkeypatch.setattr(client.subprocess, "run", security)
    assert client.login_identity() == identity()
    assert [c[0][5] for c in calls] == ["cf-access-client-id", "cf-access-client-secret"]
    assert SECRET not in repr(calls) and ID not in repr(calls)
    monkeypatch.setattr(client.sys, "platform", "linux")
    with pytest.raises(client.Unavailable, match="macos_login_keychain_required"):
        client.login_identity()


def _process(path, barrier, outputs):
    def fake(u, ident):
        with (path/"calls").open("ab") as f: f.write(b"1\n")
        return 200, None, envelope()
    barrier.wait(timeout=10)
    report = client.fetch(URL, allow_network=True, cache_dir=path/"cache", keychain=identity,
                          post=fake, clock=lambda:NOW)
    outputs.put(report.version)


def test_two_processes_share_only_one_read(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    barrier, outputs = ctx.Barrier(2), ctx.Queue()
    p = [ctx.Process(target=_process, args=(tmp_path, barrier, outputs)) for _ in range(2)]
    for child in p: child.start()
    for child in p:
        child.join(12)
        assert child.exitcode == 0
    assert [outputs.get(timeout=1) for _ in p] == [1, 1]
    assert (tmp_path/"calls").read_bytes() == b"1\n"


def test_exact_http_request_timeout_no_redirect(monkeypatch):
    calls = []
    class Response(io.BytesIO):
        status = 200
        def getheader(self, k, default=None): return "application/json"
    class Connection:
        sock = SimpleNamespace(settimeout=lambda seconds: calls.append(seconds))
        def __init__(self, host, port, timeout, context):
            assert (host, port, timeout) == ("fixture.invalid", None, 5)
            self.port = 443
        def request(self, method,path,body,headers):
            assert (method,path) == ("POST","/mcp")
            assert json.loads(body) == {"jsonrpc":"2.0","id":1,"method":"tools/call",
                                        "params":{"name":"get_machine_capacity","arguments":{}}}
            assert headers["CF-Access-Client-Id"] == ID and headers["CF-Access-Client-Secret"] == SECRET
            assert "text/event-stream" in headers["Accept"] and "MCP-Protocol-Version" in headers
            assert "Mcp-Session-Id" not in headers
        def getresponse(self): return Response(envelope())
        def close(self): pass
    monkeypatch.setattr(client, "_connect_tls", lambda *args: Connection.sock)
    monkeypatch.setattr(client.http.client, "HTTPSConnection", Connection)
    assert client._post(client.endpoint(URL), identity()) == (200,None,envelope())
    assert all(0 < val <= 5 for val in calls)
    monkeypatch.setattr(Response, "status", 302)
    assert client._post(client.endpoint(URL), identity())[0] == 302


def test_bad_cache_mode_not_used(tmp_path):
    s = Server()
    read(tmp_path,s)
    p = next(tmp_path.glob("*.json"))
    p.chmod(0o644)
    with pytest.raises(client.Unavailable, match="unsafe_cache"):
        read(tmp_path,s)
    assert s.requests == 1


def test_allowlisted_history_codes_only_on_both_cache_paths(tmp_path):
    obj = json.loads(EX.read_bytes())
    m = obj["machines"][0]
    m["latest"]["ram_available_bytes"] = 6 * 2**30
    m["window_24h"].update(pressure_at_reference="high", window_pressure="high", pressure_reasons=[
        "minimum free disk < 20 GB", "average CPU % 85.25 ≥ 70", "CPU speed limit 80% < 100",
        "disk_lt50", "minimum free disk < 20 GB " + SECRET, "average CPU % 85 ≥ 40"])
    s = Server(body=envelope(obj))
    for n in range(2):
        r = read(tmp_path, s, NOW+n)
        out = reader.advise(r, "4 GB trong 30 phút", now=NOW+n)
        assert out["candidates"][0]["pressure_reasons"] == ["disk_lt20", "cpu_high", "mac_cpu_limit", "other"]
        assert "lý do khác" in out["text"] and "đĩa từng còn dưới 20 GB" in out["text"]
        data = json.dumps(out, ensure_ascii=False) + repr(r) + next(tmp_path.glob("*.json")).read_text()
        assert SECRET not in data and "85.25" not in data and "disk_lt50" not in data
    assert s.requests == 1


def test_old_unbounded_429_does_not_block_forever(tmp_path):
    server = Server(429, "300")
    with pytest.raises(client.Unavailable, match="rate_limited"):
        read(tmp_path, server)
    entry, = tmp_path.glob("*.json")
    client._write(entry, {"after": 2**63 - 1, "status": "rate_limited"})
    for delta in (1, 3600):
        with pytest.raises(client.Unavailable, match="rate_limited"):
            read(tmp_path, server, NOW + delta)
    assert server.requests == 1
    server.response = 200, None, envelope()
    read(tmp_path, server, NOW + 3601)
    assert server.requests == 2


@pytest.mark.parametrize("status",[200,403,429])
def test_review_8_rollback_caps_all_cached_deadlines(tmp_path,status):
    s=Server(status,"300",envelope())
    if status==200:
        read(tmp_path,s,NOW+7200)
    else:
        with pytest.raises(client.Unavailable):
            read(tmp_path,s,NOW+7200)
    window=client.MAX_RETRY if status==429 else client.WAIT
    if status==200:
        read(tmp_path,s,NOW)
    else:
        with pytest.raises(client.Unavailable):
            read(tmp_path,s,NOW)
    entry,=tmp_path.glob("*.json")
    assert json.loads(entry.read_text())["after"]==NOW+window
    s.response=200,None,envelope()
    read(tmp_path,s,NOW+window)
    assert s.requests==2
