import hashlib
import sys

import pytest

from evaluations import docker_smoke as host, linux_smoke as guest

PINS = {"arm64": ("a" * 64, "b" * 64)}
INFO = dict(OSType="linux", Architecture="aarch64", CgroupVersion="2", DefaultRuntime="runc")
IMAGE = dict(Os="linux", Architecture="arm64", Id="sha256:" + "a" * 64,
             Config=dict(Volumes=None, ExposedPorts=None, Env=["PATH=/bin"]))


def test_isolation():
    args = host.plan(INFO, IMAGE, "arm64", PINS)
    flags = args[:args.index(IMAGE["Id"])]
    assert flags.count("--mount") == 1
    assert flags[flags.index("--mount")+1] == f"type=bind,src={host.MODEL},dst=/model.gguf,readonly"
    assert set("""--rm --pull=never --runtime=runc --network=none --read-only
        --user=65534:65534 --cap-drop=ALL --security-opt=no-new-privileges
        --cpuset-cpus=0 --cpus=1 --memory=2g --memory-swap=2g --pids-limit=2
        --log-driver=none --ipc=none --cgroupns=private""".split()) <= set(flags)
    assert not any(x.startswith(("--privileged", "--publish", "--device", "--env",
                                 "--volume", "--gpus", "-v", "-p")) for x in flags)
    assert args[-3:] == ["183", "b"*64, host.DIGEST]


@pytest.mark.parametrize("change", [
    dict(Architecture="amd64"), dict(Os="darwin"), dict(Id="sha256:"+"c"*64),
    *[dict(Config=dict(IMAGE["Config"], **{k: ["unexpected"]}))
      for k in ("Volumes", "ExposedPorts", "Healthcheck", "Env")]])
def test_bad_image(change):
    with pytest.raises(ValueError):
        host.plan(INFO, IMAGE | change, "arm64", PINS)


@pytest.mark.parametrize("change", [dict(OSType="windows"), dict(CgroupVersion="1"),
                                    dict(Architecture="amd64"), dict(DefaultRuntime="nvidia")])
def test_bad_runtime(change):
    with pytest.raises(ValueError):
        host.plan(INFO | change, IMAGE, "arm64", PINS)


def test_unapproved_never_calls_docker(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["smoke", "--smoke"])
    monkeypatch.setattr(host, "PINS", {})
    monkeypatch.setattr(host, "docker", lambda *a: pytest.fail("daemon contacted"))
    with pytest.raises(SystemExit):
        host.main()


def test_hash_and_elf(tmp_path):
    path = tmp_path / "fixture"
    for machine in (62, 183, 40):
        header = b"\x7fELF\x02\x01\x01".ljust(16, b"\0") + bytes([3, 0, machine, 0])
        for data in (header, header.ljust(64, b"\0"), b"\xcf\xfa\xed\xfe"):
            path.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            if len(data) == 64 and machine in (62, 183):
                guest.verify_file(path, digest, machine)
            else:
                with pytest.raises(RuntimeError):
                    guest.verify_file(path, digest, machine)
            with pytest.raises(RuntimeError):
                guest.verify_file(path, digest, 183 if machine == 62 else 62)
            with pytest.raises(RuntimeError):
                guest.verify_file(path, "0"*64, machine)
    path.write_bytes(b"GGUFtest")
    guest.verify_file(path, hashlib.sha256(b"GGUFtest").hexdigest())
    with pytest.raises(RuntimeError):
        guest.verify_file(path, host.DIGEST)


def test_effective_limits():
    limits = {"memory.max": "2147483648", "memory.swap.max": "0", "pids.max": "2",
              "cpuset.cpus.effective": "0", "cpu.max": "100000 100000"}
    guest.verify_limits(limits.__getitem__)
    for key in limits:
        bad = limits | {key: "200000 100000" if key == "cpu.max" else "max"}
        with pytest.raises(RuntimeError):
            guest.verify_limits(bad.__getitem__)


@pytest.mark.parametrize("failure", ["digest", "residual", "timeout", None])
def test_local_sequence(monkeypatch, tmp_path, failure):
    import json

    model = tmp_path / "model.gguf"
    model.write_bytes(b"GGUFfixture")
    (tmp_path / "pilot.lock").touch()
    calls = []

    def fake(*args, **kwargs):
        calls.append(args[0])
        if args[0] == "info":
            return json.dumps(INFO)
        if args[0] == "image":
            return json.dumps([IMAGE])
        if args[0] == "run":
            assert kwargs == {"timeout": 35}
            assert args[1].startswith("--name=qwen-smoke-")
            if failure == "timeout":
                raise TimeoutError
            return b"Linux smoke OK\n"
        assert args[0] == "ps"
        return b"leftover" if failure == "residual" else b""

    monkeypatch.setattr(sys, "argv", ["smoke", "--smoke"])
    monkeypatch.setattr(host.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(host, "ROOT", tmp_path)
    monkeypatch.setattr(host, "MODEL", model)
    monkeypatch.setattr(host, "PINS", PINS)
    monkeypatch.setattr(host, "docker", fake)
    monkeypatch.setattr(host.Path, "is_socket", lambda _: True)
    if failure != "digest":
        monkeypatch.setattr(host, "DIGEST", hashlib.sha256(model.read_bytes()).hexdigest())
    if failure:
        with pytest.raises(TimeoutError if failure == "timeout" else RuntimeError):
            host.main()
    else:
        host.main()
    assert calls == ["info", "image"] + ([] if failure == "digest" else ["run", "ps"])
