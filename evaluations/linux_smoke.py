"""Guest only. Inject this public source via python -I -B -S -c."""
import hashlib
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

ENGINE = Path("/opt/llama-completion")
MODEL = Path("/model.gguf")


def require(ok):
    if not ok:
        raise RuntimeError("Linux smoke precondition failed")


def verify_limits(read):
    require(read("memory.max") == "2147483648")
    require(read("memory.swap.max") == "0")
    require(read("pids.max") == "2")
    require(read("cpuset.cpus.effective") == "0")
    quota, period = map(int, read("cpu.max").split())
    require(0 < quota <= period)


def verify_file(path, digest, machine=None):
    with path.open("rb") as stream:
        header = stream.read(64)
        if machine is None:
            require(header.startswith(b"GGUF"))
        else:
            require(machine in (62, 183))
            require(len(header) == 64 and header.startswith(b"\x7fELF\x02\x01\x01"))
            require(int.from_bytes(header[16:18], "little") in (2, 3))
            require(int.from_bytes(header[18:20], "little") == machine)
        stream.seek(0)
        require(hashlib.file_digest(stream, "sha256").hexdigest() == digest)


def expired(*_):
    raise TimeoutError("guest deadline")


def main(machine, binary_digest, model_digest):
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(28)
    end = time.monotonic() + 25
    require(sys.platform == "linux" and os.getuid() == 65534)
    require({"x86_64": 62, "aarch64": 183}.get(os.uname().machine) == int(machine))
    require(os.sched_getaffinity(0) == {0})
    require({name for _, name in socket.if_nameindex()} <= {"lo"})
    verify_limits(lambda key: (Path("/sys/fs/cgroup") / key).read_text().strip())
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    require(int(status["NoNewPrivs"]) == 1 and int(status["Seccomp"]) == 2)
    require(all(int(status[key], 16) == 0 for key in ("CapEff", "CapBnd", "CapPrm")))
    for path in ("/", MODEL):
        require(os.statvfs(path).f_flag & os.ST_RDONLY)
    require(not any(Path("/dev").glob("nvidia*")) and not Path("/dev/dri").exists())
    verify_file(ENGINE, binary_digest, int(machine))
    verify_file(MODEL, model_digest)
    remaining = end - time.monotonic()
    require(remaining > 0)
    result = subprocess.run(
        [str(ENGINE), "--offline", "-m", str(MODEL), "-t", "1", "-tb", "1",
         "-ngl", "0", "--device", "none", "--no-repack", "--no-warmup",
         "--no-conversation", "--no-display-prompt", "--simple-io", "-c", "512",
         "-n", "8", "--temp", "0", "-p", "Public smoke test. Say OK."],
        env={"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=remaining, check=True)
    require(result.stdout.strip())
    print("Linux smoke OK")


if __name__ == "__main__":
    main(*sys.argv[1:])
