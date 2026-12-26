import hashlib
import json

import pytest

from evaluations import e480 as e, pilot

BASE = dict(ram=4096, swap=0, paging=0, pressure=10, psi=[0, 0, 0],
            load=.1, temp=45, disk=190)


@pytest.mark.parametrize("change", [
    dict(ram=2047), dict(swap=1), dict(paging=1), dict(pressure=11),
    dict(psi=[0, 0, .01]), dict(psi=[10, 0, 0]), dict(psi=[0, 2, 0]),
    dict(load=2.1), dict(temp=75), dict(temp=0), dict(disk=4),
])
def test_host_stop(change):
    with pytest.raises(RuntimeError):
        e.guard(BASE, BASE | change, .1, 1, 0)


@pytest.mark.parametrize("gap,elapsed,peak", [(.201, 1, 0), (.1, 30, 0), (.1, 1, 2000 << 20)])
def test_worker_stop(gap, elapsed, peak):
    with pytest.raises(RuntimeError):
        e.guard(BASE, BASE, gap, elapsed, peak)


def test_headroom():
    e.guard(BASE, BASE, .1, 1, 0, True)
    with pytest.raises(RuntimeError):
        e.guard(BASE, BASE | dict(ram=3583), .1, 1, 0, True)


def test_digest_and_public_frames(tmp_path):
    assert e.MODEL == pilot.MODELS["0.6B"][1]
    assert e.LARGE == pilot.MODELS["1.7B"][1]
    frames = json.dumps([pilot.frame(q) for q in pilot.QUESTIONS], ensure_ascii=False)
    path = tmp_path / "frames.json"
    path.write_text(frames)
    expected = "34d4e8a529a4301843bf6462a02b5e7c4e768e7ef7ecbdee351b10278c6f3833"
    e.digest(path, expected)
    path.write_text("[]")
    with pytest.raises(ValueError):
        e.digest(path, expected)
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        e.digest(link, hashlib.sha256(b"[]").hexdigest())


@pytest.mark.parametrize("http,dns", [(b"500", b"status: NOERROR 127.0.0.1"), (b"200", b"")])
def test_service_stop(monkeypatch, http, dns):
    replies = iter([http, dns])
    monkeypatch.setattr(e.sp, "check_output", lambda *a, **kw: next(replies))
    with pytest.raises(RuntimeError):
        e.health()


def test_manifest():
    path = e.Path(e.__file__).with_name("SHA256CPU")
    e.digest(path, e.MANIFEST)
    assert path.read_text().splitlines()[-1].endswith("  frames.json")


def test_unit_constraints():
    assert {"MemoryMax=2G", "MemorySwapMax=0", "CPUQuota=100%", "CPUAffinity=0",
            "PrivateNetwork=yes", "PrivateDevices=yes", "RuntimeMaxSec=30",
            "SystemCallFilter=~sched_setaffinity:EPERM", "KillMode=control-group"} <= set(e.PROPERTIES)


def test_cgroup_retirement():
    assert e.missing_ok(e.errno.ENODEV, True, 13)
    assert e.missing_ok(e.errno.ENOENT, False, .2)
    assert not e.missing_ok(e.errno.ENODEV, False, 13)
    assert not e.missing_ok(e.errno.ENOENT, False, 13)
    assert not e.missing_ok(e.errno.EACCES, True, 13)


def test_large_incomplete_stops_before_tokenizer(tmp_path, monkeypatch):
    directory = tmp_path / "ai-sysadmin/.local/e480"
    directory.mkdir(parents=True)
    monkeypatch.chdir(directory)
    monkeypatch.setattr(e.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(e.os, "getuid", lambda: 1000)
    monkeypatch.setattr(e.sys, "argv", ["-", "--six-17"])
    monkeypatch.setattr(e, "sample", lambda: BASE)
    monkeypatch.setattr(e, "baseline", lambda base: base)
    monkeypatch.setattr(e, "sleep", lambda _: None)
    monkeypatch.setattr(e, "verify_runtime", lambda: None)
    calls = []
    monkeypatch.setattr(e, "worker", lambda base, args, dummy=False: calls.append((args, dummy)))
    (directory / "qwen3-17-q4km.gguf").write_bytes(b"incomplete")
    with pytest.raises(ValueError, match="digest"):
        e.main()
    assert calls == [(["/bin/sleep", "5"], True)]
