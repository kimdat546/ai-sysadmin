"""One-shot guest for an independently authorized sbx Large shell. Stdlib only.

The caller owns instance identity, pricing, stop watchdog and TTL. No provider
access here. Stage this file alone in a fresh private directory, pass the six
reviewed public frames as JSON on stdin. Never accepts a command or a URL.
"""
import ctypes
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
from urllib.parse import urlsplit

MIB = 1 << 20
AS_LIMIT = 4096 * MIB
RSS_LIMIT = 3072 * MIB
CPU_SECONDS = 90
WALL_SECONDS = 120
MODEL = "Qwen_Qwen3-1.7B-Q4_K_M.gguf"
REVISION = "dcb19155b962dbb6389f4691a982043a8e651022"
GGUF = "72c5c3cb38fa32d5256e2fe30d03e7a64c6c79e668ad84057e3bd66e250b24fb"
ARCHIVE = "llama-b13545-bin-ubuntu-arm64.tar.gz"
ARCHIVE_SHA = "1ae88b7b1ef45ac8ef18ace50abafff9e8a297ff39b5b4cc7c805617fa89e415"
TOOLS = {
    "llama-completion": "aa5666db4c6d913a4394a1451c632aa77cfa19df773189bc6935872fba07d1aa",
    "llama-tokenize": "1e40c8b0d898a65026544fd39c4a46cd240782b1391ad869ba581e4e46841a6a",
}
FRAMES_SHA = "34d4e8a529a4301843bf6462a02b5e7c4e768e7ef7ecbdee351b10278c6f3833"
CG = Path("/sys/fs/cgroup")
NET = Path("/proc/self/ns/net")
# Debian 13 ARM64. Read single library members only if absent, never install.
LIBS = {
    "libgomp.so.1": ("libgomp1", ".0.0", 123520,
                     "43e84cb7971d8a4d8870cab6204e998ea4f23ee1339bb0ff556dd881bac82d25"),
    "libstdc++.so.6": ("libstdc++6", ".0.33", 637536,
                       "6669b0c52a2e7c6af9adfdabce3ff6e286065cdfbc7b85280862b5f799daebee"),
    "libgcc_s.so.1": ("libgcc-s1", "", 54104,
                      "1108bc87879833d6d9a145f22a4a15cddb34e065b4b5f4b97bee586adbac2851"),
}


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def report(**fields):
    print(json.dumps(fields), flush=True)


def topology(mountinfo, membership, controllers):
    mounts = []
    for line in mountinfo.splitlines():
        left, right = line.split(" - ", 1)
        fields = left.split()
        kind = right.split()[0]
        if kind in ("cgroup", "cgroup2") or fields[4] == str(CG):
            mounts.append((kind, fields[3], fields[4]))
    check(mounts == [("cgroup2", "/", str(CG))], "unexpected cgroup mount/root")
    check(membership.strip() == "0::/", "unexpected cgroup membership")
    check({"cpuset", "cpu", "memory", "pids"} <= set(controllers.split()), "controllers")


def status():
    return dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())


def no_privileges():
    s = status()
    check(len(set(os.getresuid())) == 1 and os.getuid() != 0, "uid")
    check(all(int(s[key], 16) == 0 for key in ("CapEff", "CapPrm", "CapAmb")), "capabilities")


def memory():
    info = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            number, unit = value.split()
            check(unit == "kB", "meminfo units")
            info[key] = int(number)
    check(15 * 1024**2 <= info["MemTotal"] <= 16 * 1024**2, "guest memory")
    check(info["MemAvailable"] >= 4096 * 1024, "memory pressure")
    check(info["SwapTotal"] == info["SwapFree"] >= 0, "swap used")
    return info


def preflight():
    check(sys.platform == "linux" and os.uname().machine == "aarch64", "Linux ARM64")
    no_privileges()
    topology(Path("/proc/self/mountinfo").read_text(), Path("/proc/self/cgroup").read_text(),
             (CG / "cgroup.controllers").read_text())
    # A visible hierarchy root proves neither unlimited resources nor delegation.
    limits = {}
    for name in ("cpu.max", "memory.max", "memory.swap.max", "pids.max"):
        try:
            limits[name] = (CG / name).read_text().strip()
        except FileNotFoundError:
            limits[name] = None
    cpus = os.sched_getaffinity(0)
    effective = (CG / "cpuset.cpus.effective").read_text().strip()
    report(arch="aarch64", uid=os.getuid(), affinity=sorted(cpus), cpuset=effective,
           cgroup2_root="/", membership="0::/", visible_limits=limits, memory_kib=memory())
    check(all(value is None for value in limits.values()), "unexpected cgroup limits, review")
    check(len(cpus) == 8 and effective == f"{min(cpus)}-{max(cpus)}"
          and max(cpus) - min(cpus) == 7, "guest CPU set")
    check(not any(Path("/dev").glob("nvidia*")) and not Path("/dev/dri").exists(), "GPU")
    check(shutil.disk_usage(".").free > 3 * 1024**3, "scratch space")
    return min(cpus)


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        check(url.scheme == "https" and not url.username and url.port in (None, 443)
              and (url.hostname in ("github.com", "release-assets.githubusercontent.com",
                                    "huggingface.co", "deb.debian.org")
                   or url.hostname.endswith(".xethub.hf.co")
                   or url.hostname.endswith(".hf.co")), "download redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verify(path, digest, elf=False):
    with path.open("rb") as stream:
        header = stream.read(64)
        if elf:
            check(len(header) == 64 and header.startswith(b"\x7fELF\x02\x01\x01")
                  and header[16:20] in (b"\x02\0\xb7\0", b"\x03\0\xb7\0"), "ELF ARM64")
        elif path.name == MODEL:
            check(header.startswith(b"GGUF"), "GGUF")
        stream.seek(0)
        check(hashlib.file_digest(stream, "sha256").hexdigest() == digest, "sha256 " + path.name)


def fetch(url, name, size, digest):
    path = Path(name)
    report(fetch=name)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), PublicRedirect())
    with opener.open(url, timeout=30) as response, path.open("xb") as out:
        check(response.status == 200, "download status")
        while chunk := response.read(MIB):
            check(out.tell() + len(chunk) <= size, "oversized download")
            out.write(chunk)
        check(out.tell() == size, "short download")
    verify(path, digest)
    report(verified=name, size=size, sha256=digest)
    return path


def library(soname, package, suffix, size, digest):
    if (Path("/usr/lib/aarch64-linux-gnu") / soname).is_file():
        return
    name = package + "_14.2.0-19_arm64.deb"
    data = fetch("https://deb.debian.org/debian/pool/main/g/gcc-14/" + name,
                 name, size, digest).read_bytes()
    offset = data.index(b"data.tar.xz ") + 60
    with tarfile.open(fileobj=io.BytesIO(data[offset:]), mode="r:xz") as archive:
        member = archive.getmember("./usr/lib/aarch64-linux-gnu/" + soname + suffix)
        check(member.isfile(), "library member")
        with open(soname, "xb") as out:
            shutil.copyfileobj(archive.extractfile(member), out)


def runtime():
    archive = fetch("https://github.com/ggml-org/llama.cpp/releases/download/b13545/" + ARCHIVE,
                    ARCHIVE, 20210332, ARCHIVE_SHA)
    with tarfile.open(archive) as bundle:
        for item in bundle:
            name = Path(item.name).name
            if not item.isfile() or not (name in TOOLS or (
                    ".so" in name and name.startswith(("libggml-cpu-", "libggml-base.",
                    "libggml.so", "libllama.", "libllama-common.", "libllama-completion-impl.",
                    "libmtmd.")))):
                continue
            # Write only regular files with flat names, never archive links.
            dest = name.split(".so.1.")[0] + ".so.1" if ".so.1." in name else name
            with open(dest, "xb") as out:
                shutil.copyfileobj(bundle.extractfile(item), out)
            os.chmod(dest, 0o500 if name in TOOLS else 0o400)
    for name, digest in TOOLS.items():
        verify(Path(name), digest, elf=True)
    for name, details in LIBS.items():
        library(name, *details)


def restrict_worker(parent):
    """Linux AArch64 seccomp. Keep pthreads, prevent process descendants."""
    libc = ctypes.CDLL(None, use_errno=True)

    def prctl(option, value):
        check(libc.prctl(option, value, 0, 0, 0) == 0, f"prctl {option} errno {ctypes.get_errno()}")

    prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    check(os.getppid() == parent, "lost supervisor")
    prctl(38, 1)  # PR_SET_NO_NEW_PRIVS

    class Insn(ctypes.Structure):
        _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte),
                    ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint32)]

    class Program(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ushort), ("filter", ctypes.POINTER(Insn))]

    deny = Insn(6, 0, 0, 0x50001)  # EPERM
    allow = Insn(6, 0, 0, 0x7fff0000)
    rules = [Insn(0x20, 0, 0, 4), Insn(0x15, 1, 0, 0xc00000b7), deny,
             Insn(0x20, 0, 0, 0)]
    # unshare, ptrace, sched_setaffinity, socket, setns, io_uring_setup
    for nr in (97, 117, 122, 198, 268, 425):
        rules.extend([Insn(0x15, 0, 1, nr), deny])
    # clone3 -> ENOSYS so libc can fall back to clone with CLONE_THREAD.
    rules.extend([Insn(0x15, 0, 1, 435), Insn(6, 0, 0, 0x50026),
                  Insn(0x15, 0, 3, 220), Insn(0x20, 0, 0, 16),
                  Insn(0x45, 1, 0, 0x10000), deny, allow])
    filters = (Insn * len(rules))(*rules)
    program = Program(len(rules), filters)
    check(libc.prctl(22, 2, ctypes.byref(program), 0, 0) == 0, "seccomp")
    s = status()
    check(int(s["Seccomp"]) == 2 and int(s["NoNewPrivs"]) == 1, "worker security")


def worker(outer, parent, cpu, action):
    check(sys.platform == "linux" and os.uname().machine == "aarch64", "worker arch")
    no_privileges()
    check(NET.stat().st_ino != int(outer) and [n for _, n in socket.if_nameindex()] == ["lo"],
          "private loopback")
    os.sched_setaffinity(0, {int(cpu)})
    check(os.sched_getaffinity(0) == {int(cpu)}, "affinity")
    for key, limit in ((resource.RLIMIT_AS, AS_LIMIT), (resource.RLIMIT_CPU, CPU_SECONDS),
                       (resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 0)):
        resource.setrlimit(key, (limit, limit))
        check(resource.getrlimit(key) == (limit, limit), "rlimit")
    restrict_worker(int(parent))
    if action == "probe":
        try:
            socket.socket().close()
        except PermissionError:
            print("isolated")
            return
        raise RuntimeError("socket guard")
    if action == "version":
        command = ["./llama-completion", "--version"]
    else:
        prompt = sys.stdin.read(8192)
        diagnostics = {"tokens-no-bos": "--no-bos", "tokens-literal": "--no-parse-special"}
        tokenize = action == "tokens" or action in diagnostics
        smoke = action in ("smoke", "trace-smoke")
        check((tokenize or smoke or action in ("answer", "trace-answer")) and prompt,
              "worker action")
        command = ["./llama-tokenize" if tokenize else "./llama-completion",
                   "--offline", "-m", MODEL, "-t", "1", "-tb", "1",
                   "-c", "512" if smoke else "2048", "-ngl", "0", "--device", "none",
                   "--no-escape", "-p", prompt]
        command += ["--ids"] if tokenize else [
            "-n", "8" if smoke else "96", "-b", "64", "-ub", "64", "--seed", "42",
            "--temp", "0", "--no-repack", "--no-warmup", "--no-kv-offload",
            "--no-op-offload", "--no-context-shift", "--no-conversation",
            "--no-display-prompt", "--simple-io", "--perf"]
        if action in diagnostics:
            command.append(diagnostics[action])
        if action in ("trace-smoke", "trace-answer"):
            command.append("--verbose-prompt")
    os.execve(command[0], command, {"LD_LIBRARY_PATH": str(Path.cwd()), "HOME": "/nonexistent",
                                  "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"})


def prompt_ids(stderr):
    # b13545 --verbose-prompt. Never export raw stderr or guess missing IDs.
    header = re.search(rb"number of tokens in prompt = (\d+)", stderr)
    check(header, "missing prompt count")
    ids = [int(n) for n in re.findall(rb"(\d+) -> '", stderr[header.end():])]
    check(len(ids) == int(header[1]) > 0, "incomplete prompt IDs")
    return ids


def monitor(proc, start, action):
    out, err = bytearray(), bytearray()
    peak = 0
    previous = start
    first = None
    for stream in (proc.stdout, proc.stderr):
        os.set_blocking(stream.fileno(), False)
    while True:
        now = time.monotonic()
        check(now - previous <= 0.5, "monitor lag")
        previous = now
        check(now - start < WALL_SECONDS, "wall timeout")
        done = proc.poll() is not None
        for stream, buf in ((proc.stdout, out), (proc.stderr, err)):
            buf.extend(stream.read(65537) or b"")
            check(len(buf) <= 65536, "worker output")
        if first is None and out:
            first = round((time.monotonic() - start) * 1000)
        memory()
        if done:
            break
        try:
            pages = int(Path(f"/proc/{proc.pid}/statm").read_text().split()[1])
        except ProcessLookupError:
            continue
        except FileNotFoundError:
            if proc.poll() is None:
                raise
            continue
        peak = max(peak, pages * os.sysconf("SC_PAGE_SIZE"))
        check(peak < RSS_LIMIT, "worker RSS")
        time.sleep(0.05)
    elapsed = time.monotonic() - start
    report(action=action, exit=proc.returncode, ms=round(elapsed * 1000),
           first_output_ms=first, sampled_peak_mib=round(peak / MIB, 1))
    check(elapsed < WALL_SECONDS, "wall timeout")
    if proc.returncode:
        # Only fixed diagnostic categories leave the VM.
        for marker in (b"private loopback", b"capabilities", b"seccomp", b"rlimit",
                       b"Operation not permitted", b"error while loading shared libraries",
                       b"invalid argument", b"illegal instruction", b"failed to load model"):
            check(marker not in err, marker.decode())
        raise RuntimeError("worker failed")
    if action not in ("probe", "version"):
        check(peak > 0, "missing RSS")
    text = out.decode().strip().removesuffix("[end of text]").strip()
    if action in ("trace-smoke", "trace-answer"):
        return text, prompt_ids(err)
    return text


def run(cpu, action, prompt=""):
    args = ["/usr/bin/unshare", "--map-current-user", "--net", sys.executable,
            "-I", "-B", "-S", str(Path(__file__).resolve()), "worker",
            str(NET.stat().st_ino), str(os.getpid()), str(cpu), action]
    start = time.monotonic()
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, start_new_session=True,
                          env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}) as proc:
        try:
            os.set_blocking(proc.stdin.fileno(), False)
            data = prompt.encode()
            check(os.write(proc.stdin.fileno(), data) == len(data), "prompt size")
            proc.stdin.close()
            return monitor(proc, start, action)
        finally:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            proc.wait()


def tokens(raw):
    ids = json.loads(raw)
    check(type(ids) is list and 1 <= len(ids) <= 2048 - 256
          and all(type(i) is int and i >= 0 for i in ids), "context")
    return len(ids)


def public_frames(raw):
    check(hashlib.sha256(raw).hexdigest() == FRAMES_SHA, "public frames")
    return json.loads(raw)


def prepare():
    cpu = preflight()
    check(run(cpu, "probe") == "isolated", "probe")
    report(private_net="lo", seccomp=2, no_new_privs=True, cpu=cpu)
    runtime()
    run(cpu, "version")
    fetch(f"https://huggingface.co/bartowski/Qwen_Qwen3-1.7B-GGUF/resolve/{REVISION}/{MODEL}",
          MODEL, 1282439584, GGUF)
    os.chmod(MODEL, 0o400)
    check(preflight() == cpu, "guest changed")
    return cpu


def main():
    frames = public_frames(sys.stdin.buffer.read(8192))
    cpu = prepare()
    smoke = run(cpu, "smoke", "Public smoke test. Say OK.")
    check(smoke, "empty smoke")
    report(smoke=smoke)
    for index, prompt in enumerate(frames, 1):
        count = tokens(run(cpu, "tokens", prompt))
        answer = run(cpu, "answer", prompt)
        check(answer, "empty answer")
        report(index=index, tokens=count, answer=answer)
    report(completed=len(frames), memory_kib=memory())


def locked(job):
    with open("/tmp/arm64-public-smoke.lock", "a", opener=lambda p, f:
              os.open(p, f | os.O_NOFOLLOW, 0o600)) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        job()


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        worker(*sys.argv[2:])
    elif sys.argv[1:] == ["--smoke"]:
        locked(main)
    else:
        raise SystemExit("explicit --smoke required")
