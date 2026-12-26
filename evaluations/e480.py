"""Run via ssh thinkpad in ai-sysadmin/.local/e480, Python -IBu on stdin."""
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess as sp
import sys
from time import monotonic, sleep

MODEL = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
LARGE = "72c5c3cb38fa32d5256e2fe30d03e7a64c6c79e668ad84057e3bd66e250b24fb"
MANIFEST = "ea9497b2584aae2b2cbae4b6d4de3b22459942721e989e8ada26279b27bc47e0"
PROPERTIES = """MemoryMax=2G MemorySwapMax=0 CPUQuota=100% CPUAffinity=0
NoNewPrivileges=yes PrivateNetwork=yes PrivateDevices=yes ProtectSystem=strict
SystemCallFilter=~sched_setaffinity:EPERM RuntimeMaxSec=30 TimeoutStopSec=1
KillMode=control-group TasksMax=16 Nice=10""".split()

# Verify kernel state in the transient unit before exec.
CHECK = """
import os, sys, socket
from pathlib import Path
cg = Path('/sys/fs/cgroup' + Path('/proc/self/cgroup').read_text().strip().split('::')[1])
quota, period = map(int, (cg/'cpu.max').read_text().split())
if not (cg.name == sys.argv[1] and quota == period and
        int((cg/'memory.max').read_text()) == 2**31 and
        int((cg/'memory.swap.max').read_text()) == 0 and
        os.sched_getaffinity(0) == {0} and
        os.stat('/proc/self/ns/net').st_ino != int(sys.argv[2]) and
        [n for _, n in socket.if_nameindex()] == ['lo']):
    sys.exit('isolation')
try:
    os.sched_setaffinity(0, {0,1})
except PermissionError:
    pass
else:
    sys.exit('affinity unlocked')
# Pace only our own unreaped child. The external watcher can kill the
# entire unit even if the child is paused or this parent stalls.
import signal, subprocess, time
child = subprocess.Popen(sys.argv[3:])
if sys.argv[3:] == ['/bin/sleep', '5']:
    print('isolated', flush=True)
while child.poll() is None:
    time.sleep(.014)
    child.send_signal(signal.SIGSTOP)
    time.sleep(.006)
    child.send_signal(signal.SIGCONT)
sys.exit(child.returncode)
"""


def digest(path, expected):
    if path.is_symlink() or not path.is_file():
        raise ValueError("file")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("digest")


def verify_runtime():
    manifest = Path("SHA256CPU")
    digest(manifest, MANIFEST)
    files = set()
    for line in manifest.read_text().splitlines():
        expected, name = line.split()
        files.add(Path(name))
        digest(Path(name), expected)
    if Path("cpu").is_symlink() or files != set(Path("cpu").iterdir()) | {Path("frames.json")}:
        raise ValueError("runtime")



def timed_probe(args, timeout):
    start = monotonic()
    try:
        return sp.check_output(args, timeout=timeout)
    finally:
        print(args[0], round((monotonic()-start)*1000, 2), "ms", file=sys.stderr, flush=True)


def health():
    # Public status only. Discard HTTP body, locally answered DNS name.
    http = timed_probe(["curl", "-q", "--noproxy", "*", "-s", "-o", "/dev/null",
                            "-w", "%{http_code}", "http://127.0.0.1:8080/console/api/setup"],
                           timeout=.08)
    if http != b"200":
        raise RuntimeError("service")
    dns = timed_probe(["dig", "-r", "@127.0.0.1", "localhost", "A", "+tries=1"],
                          timeout=.06)
    if b"status: NOERROR" not in dns or not any(
            line.split()[-2:] == [b"A", b"127.0.0.1"] for line in dns.splitlines()):
        raise RuntimeError("service")


def sample():
    mem = {k: int(v) for k, v, *_ in map(str.split, Path("/proc/meminfo").read_text().splitlines())}
    psi = [Path("/proc/pressure", k).read_text().splitlines()[0].split()
           for k in ("cpu", "io", "memory")]
    vm = {k: int(v) for k, v in map(str.split, Path("/proc/vmstat").read_text().splitlines())
          if k in ("pswpin", "pswpout")}
    return dict(ram=mem["MemAvailable:"] // 1024, swap=mem["SwapTotal:"] - mem["SwapFree:"],
                load=os.getloadavg()[0], temp=max(int(p.read_text()) for p in
                Path("/sys/class/thermal").glob("thermal_zone*/temp")) / 1000,
                psi=[float(row[1].split("=")[1]) for row in psi],
                pressure=int(psi[2][-1].split("=")[1]),
                paging=vm["pswpin"] + vm["pswpout"], **vm,
                disk=os.statvfs(".").f_bavail * os.statvfs(".").f_frsize >> 30)


def guard(base, s, gap, elapsed, peak, idle=False):
    if gap > .2 or elapsed >= 30:
        raise RuntimeError("monitor lag or timeout")
    reasons = []
    if s["ram"] < (3584 if idle else 2048):
        reasons.append("MemAvailable")
    if s["swap"] > base["swap"]:
        reasons.append("swap_used")
    if s["paging"] != base["paging"]:
        reasons.append("paging")
    if s["pressure"] != base["pressure"]:
        reasons.append("memory_some_total")
    if peak >= 2000 * 2**20:
        reasons.append("peak")
    if reasons:
        raise RuntimeError("memory", reasons)
    cpu, io, memory = s["psi"]
    if not (cpu < 10 and io < 2 and memory == 0 and 0 < s["temp"] < (65 if idle else 75)
            and s["disk"] >= 5 and s["load"] < min(2 if idle else 4, base["load"] + 2)):
        raise RuntimeError("host", s)


def baseline(base):
    for i in range(11):
        if i:
            sleep(1)
        s = sample()
        guard(base, s, 0, 0, 0, True)
        if i in (0, 10):
            health()
            print(json.dumps(s))
    return s


def missing_ok(code, done, elapsed):
    # systemd may retire the cgroup while the final read is in progress.
    return (done and code in (errno.ENOENT, errno.ENODEV, errno.ESRCH)) or (
        code == errno.ENOENT and elapsed <= 1)


def worker(base, args, dummy=False):
    name = "ai-e480-" + secrets.token_hex(12) + ".service"
    cg = Path(f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/app.slice", name)
    cmd = ["systemd-run", "--user", "--pipe", "--wait", "--collect", "--quiet",
           "--unit", name, "--working-directory", str(Path.cwd()),
           *["--property=" + p for p in PROPERTIES], "/usr/bin/env", "-i",
           "HOME=" + str(Path.cwd()), "PATH=/usr/bin:/bin", "OMP_NUM_THREADS=1",
           "LD_LIBRARY_PATH=" + str(Path.cwd() / "cpu"), "/usr/bin/python3",
           "-IB", "-c", CHECK, name, str(os.stat("/proc/self/ns/net").st_ino), *args]
    health()
    guard(base, sample(), 0, 0, 0)
    start = last = probe = monotonic()
    peak = rss = hottest = max_gap = 0
    stopped = False
    proc = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE)
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=.075)
                done = True
            except sp.TimeoutExpired:
                done = False
            try:
                peak = max(peak, int((cg / "memory.peak").read_text()))
                for pid in (cg / "cgroup.procs").read_text().split():
                    try:
                        pages = Path("/proc", pid, "statm").read_text().split()
                        if pages:
                            rss = max(rss, int(pages[1]) * os.sysconf("SC_PAGE_SIZE"))
                    except (FileNotFoundError, ProcessLookupError):
                        pass
            except OSError as exc:
                if not missing_ok(exc.errno, done, monotonic() - start):
                    raise RuntimeError("missing cgroup")
            if monotonic() - probe >= 2:
                health()
                probe = monotonic()
            s = sample()
            hottest = max(hottest, s['temp'])
            now = monotonic()
            max_gap = max(max_gap, now - last)
            guard(base, s, now - last, now - start, max(peak, rss))
            last = now
            if done:
                break
            if dummy and peak and now - start > .5:
                stopped = True
                break
    finally:
        if proc.poll() is None:
            sp.run(["systemctl", "--user", "kill", "--signal=KILL", name], timeout=2)
        captured, diagnostics = proc.communicate(timeout=3)
        if proc.returncode and not dummy:
            print(json.dumps(dict(partial=captured.decode(errors="replace")[:500],
                                  diagnostic=diagnostics.decode(errors="replace")[-500:])))
        for _ in range(20):
            if not cg.exists():
                break
            sleep(.05)
        if cg.exists():
            raise RuntimeError("cleanup")
        print(json.dumps(dict(tool=args[0], ms=round((last-start)*1000), peak_bytes=peak, rss_bytes=rss,
                              max_gap_ms=round(max_gap*1000, 2), exit=proc.returncode, dummy_stop=stopped, max_c=hottest)))
    health()
    if dummy and stopped and proc.returncode and captured.strip() == b"isolated":
        return
    if dummy or proc.returncode:
        raise RuntimeError(diagnostics.decode(errors="replace")[-400:])
    print(json.dumps([line for line in err.decode(errors="replace").splitlines()
                      if "eval time" in line or "load time" in line]))
    return out.decode().strip()


def main():
    if Path.cwd() != Path.home() / "ai-sysadmin/.local/e480" or os.getuid() == 0:
        raise RuntimeError("location")
    with open("pilot.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        base = baseline(sample())
        try:
            worker(base, ["/bin/sleep", "5"], True)
            if sys.argv[1:] == ["--dummy"]:
                return
            verify_runtime()
            if sys.argv[1:] == ["--runtime"]:
                for tool in ("llama-tokenize", "llama-completion"):
                    worker(base, ["cpu/" + tool, "--version"])
                return
            large = sys.argv[1:] == ["--six-17"]
            model = "qwen3-17-q4km.gguf" if large else "small.gguf"
            digest(Path(model), LARGE if large else MODEL)
            sleep(10)
            base = baseline(base)
            if not large and sys.argv[1:] not in (["--six"], ["--last-two"]):
                return
            for i, prompt in enumerate(json.loads(Path("frames.json").read_text()), 1):
                if sys.argv[1:] == ["--last-two"] and i < 5:
                    continue
                common = ["--offline", "-m", model, "-t", "1", "-tb", "1",
                          "-c", "2048", "-ngl", "0", "--device", "none", "--no-escape", "-p", prompt]
                ids = json.loads(worker(base, ["cpu/llama-tokenize", *common, "--ids"]))
                if (type(ids) is not list or not 1 <= len(ids) <= 1792 or
                        any(type(n) is not int or n < 0 for n in ids)):
                    raise ValueError("tokens")
                answer = worker(base, ["cpu/llama-completion", *common, "-n", "96", "-b", "64",
                    "-ub", "64", "--seed", "42", "--temp", "0", "--no-warmup", "--no-kv-offload",
                    "--no-op-offload", "--no-context-shift", "--no-conversation",
                    "--no-display-prompt", "--simple-io", "--perf"])
                print(json.dumps(dict(index=i, tokens=len(ids), answer=answer), ensure_ascii=False))
        finally:
            sleep(2)
            baseline(base)


if __name__ == "__main__":
    main()
