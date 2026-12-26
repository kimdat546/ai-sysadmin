"""Explicit local-only Linux smoke. No daemon discovery or image acquisition."""
import argparse
import fcntl
import json
from pathlib import Path
import platform
import re
import subprocess
from uuid import uuid4

from evaluations import linux_smoke
from evaluations.pilot import MODELS, ROOT

# Reviewed Linux CPU image ID and executable SHA-256 by architecture.
PINS = {}
ARCH = {"arm64": ("arm64", 183), "aarch64": ("arm64", 183),
        "x86_64": ("amd64", 62), "amd64": ("amd64", 62)}
SOCKET = Path("/var/run/docker.sock")
MODEL = ROOT / "model.gguf"
DIGEST = MODELS["1.7B"][1]


def plan(info, image, host, pins):
    arch, machine = ARCH[host]
    image_id, binary = pins[arch]
    if not all(re.fullmatch("[0-9a-f]{64}", h) for h in (image_id, binary)):
        raise ValueError("missing trusted digest")
    config = image["Config"]
    if not isinstance(config, dict):
        raise ValueError("missing image metadata")
    if (info["OSType"] != "linux" or info["CgroupVersion"] != "2"
            or ARCH[info["Architecture"]][0] != arch
            or info["DefaultRuntime"] != "runc"
            or image["Os"] != "linux" or image["Architecture"] != arch
            or image["Id"] != "sha256:" + image_id or config.get("Volumes")
            or config.get("ExposedPorts") or config.get("Healthcheck")
            or any(not item.startswith("PATH=") for item in config.get("Env") or [])):
        raise ValueError("unexpected runtime or image")
    return [
        "run", "--rm", "--pull=never", "--runtime=runc", "--network=none",
        "--read-only", "--user=65534:65534", "--cap-drop=ALL",
        "--security-opt=no-new-privileges", "--cgroupns=private", "--ipc=none",
        "--cpuset-cpus=0", "--cpus=1", "--memory=2g", "--memory-swap=2g",
        "--pids-limit=2", "--ulimit=core=0", "--log-driver=none", "--no-healthcheck",
        "--mount", f"type=bind,src={MODEL},dst=/model.gguf,readonly",
        "--entrypoint=/usr/bin/python3", image["Id"], "-I", "-B", "-S", "-c",
        Path(linux_smoke.__file__).read_text(), str(machine), binary, DIGEST]


def docker(*args, timeout=5):
    return subprocess.run(
        ["/usr/local/bin/docker", "--host", "unix://" + str(SOCKET), *args],
        env={"HOME": "/nonexistent", "DOCKER_CONFIG": "/nonexistent",
             "PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, check=True
    ).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", required=True)
    parser.parse_args()
    host = platform.machine()
    arch = ARCH[host][0]
    if arch not in PINS or not SOCKET.is_socket():
        raise SystemExit("No approved local image or socket")
    with (ROOT / "pilot.lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = json.loads(docker("info", "--format", "{{json .}}"))
        image, = json.loads(docker("image", "inspect", "sha256:" + PINS[arch][0]))
        args = plan(info, image, host, PINS)
        if MODEL.resolve(strict=True) != MODEL or not MODEL.is_file() or "," in str(MODEL):
            raise ValueError("unsafe mount")
        linux_smoke.verify_file(MODEL, DIGEST)
        name = "qwen-smoke-" + uuid4().hex
        args.insert(1, "--name=" + name)
        try:
            reply = docker(*args, timeout=35)
        finally:
            if docker("ps", "-aq", "--filter", f"name=^/{name}$").strip():
                raise RuntimeError(f"verify sandbox cleanup: {name}")
        if reply.strip() != b"Linux smoke OK":
            raise RuntimeError("missing guest confirmation")
        print("Linux smoke OK")


if __name__ == "__main__":
    main()
