"""One fixed E480 resume. Run from project root with python -m evaluations.e480_transfer."""
import fcntl
import hashlib
import os
from pathlib import Path
import resource
import shlex
import signal
import stat
import subprocess as sp
import sys
from time import monotonic, sleep

if __name__ != "__remote__":
    from evaluations import e480 as e

READ_BLOCK = 64 << 10
READ_RATE = 3 << 20
WRITE_BLOCK = 32768
WRITE_DELAY = .09
WRITE_BATCH = 1 << 20
BATCH_REST = 2
TIMEOUT = 3600
PROGRESS = 8 << 20
OFFSET = 839090176
SIZE = 1282439584
PREFIX = "4ef0e6017b25b1792b44bdbbf5b03a602576ba90a4710a067df11adce8ec9baa"
TARGET = Path("qwen3-17-q4km.gguf")
SSH = """ssh -T -a -x -S none -oBatchMode=yes -oStrictHostKeyChecking=yes
-oProxyCommand=none -oControlMaster=no -oUpdateHostKeys=no -oClearAllForwardings=yes -oPermitLocalCommand=no
-oConnectTimeout=8 -oServerAliveInterval=5 -oServerAliveCountMax=2 thinkpad""".split()


def check_file(fd, path, size, dest=True):
    s = os.fstat(fd)
    if (not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1
            or not os.path.samestat(s, path.lstat()) or s.st_size != size
            or stat.S_IMODE(s.st_mode) not in ((0o600,) if dest else (0o600, 0o644))):
        raise ValueError("unsafe file")


def rest(seconds):
    deadline = monotonic() + seconds
    while (remaining := deadline - monotonic()) > 0:
        sleep(remaining)


def sha(fd, length, *, phase=None):
    # Only the local source uses the unpaced path.
    h = hashlib.sha256()
    pos = 0
    if phase:
        report(phase, "start", pos, length)
    try:
        while pos < length:
            data = os.pread(fd, min(length-pos, READ_BLOCK if phase else 1 << 20), pos)
            if not data:
                raise EOFError
            h.update(data)
            pos += len(data)
            if phase:
                if pos % PROGRESS < len(data):
                    report(phase, "hashed", pos)
                # A fresh rest after each block. Slow I/O never earns credit.
                rest(len(data) / READ_RATE)
        return h.hexdigest()
    except BaseException:
        if phase:
            report(phase, "incomplete", pos)
        raise


def verify_target(fd, length):
    if length == OFFSET:
        phase, expected = "prefix", PREFIX
    elif length == SIZE:
        phase, expected = "full", e.LARGE
    else:
        raise ValueError("unexpected size")
    check_file(fd, TARGET, length)
    digest = sha(fd, length, phase=phase)
    if digest != expected:
        report(phase, "sha256 mismatch", length)
        raise ValueError(phase)
    check_file(fd, TARGET, length)
    report(phase, "sha256 match", length)


def append(fd, stream):
    verify_target(fd, OFFSET)
    print("READY", flush=True)
    pos = OFFSET
    report("append start", 0)
    try:
        while pos < SIZE:
            left = WRITE_BATCH - (pos-OFFSET) % WRITE_BATCH
            data = os.read(stream, min(WRITE_BLOCK, SIZE-pos, left))
            if not data:
                raise EOFError
            rest(WRITE_DELAY * len(data) / WRITE_BLOCK)
            check_file(fd, TARGET, pos)
            written = os.write(fd, data)
            pos += written
            if written != len(data):
                raise IOError("short write")
            if (pos-OFFSET) % PROGRESS < written:
                report("append written", pos-OFFSET)
            # Scheduled pauses only. A guard failure kills this worker even at rest.
            if written == left or pos == SIZE:
                rest(BATCH_REST)
        if os.read(stream, 1):
            raise ValueError("extra data")
        os.fsync(fd)
    except BaseException:
        report("append incomplete", pos-OFFSET)
        raise
    report("append synced", pos-OFFSET)
    verify_target(fd, SIZE)


def report(*args):
    print(" ".join(map(str, args)), file=sys.stderr, flush=True)


def watch(base, s, gap=0):
    try:
        e.guard(base, s, gap, 0, 0, True)
    except RuntimeError:
        report("guard", gap, base, s)
        raise


def session_guard(proc=Path("/proc"), root=Path("/sys/fs/cgroup")):
    """Require an already bounded v2 leaf shared with the SSH transport."""
    transport = os.getppid()
    supervisor = os.getpid()
    entry = (proc/"self/cgroup").read_text().strip()
    relative = entry.removeprefix("0::/")
    if (entry == relative or not relative or "\n" in entry
            or any(part in ("", ".", "..") for part in relative.split("/"))):
        raise RuntimeError("cgroup path")
    group = root/relative

    def check(worker=None):
        members = set(map(int, (group/"cgroup.procs").read_text().split()))
        quota, period = (group/"cpu.max").read_text().split()
        if ((proc/str(transport)/"comm").read_text().strip() not in ("sshd", "sshd-session")
                or not {transport, supervisor, os.getpid()} <= members
                or (proc/"self/cgroup").read_text().strip() != entry
                or not quota.isdecimal() or not 0 < int(quota) <= int(period)
                or (group/"cpuset.cpus.effective").read_text().strip() != "0"
                or not 0 < int((group/"memory.max").read_text()) <= 2**31
                or (group/"memory.swap.max").read_text().strip() != "0"
                or os.sched_getaffinity(0) != {0}):
            raise RuntimeError("unbounded session")
        # A zombie disappears from cgroup.procs before waitpid reaps it.
        if worker is not None and worker not in members:
            state = (proc/str(worker)/"stat").read_text().rsplit(")", 1)[1].split()[0]
            if state != "Z":
                raise RuntimeError("worker left session")

    check()
    return check


def idle(base, duration, *, check=None):
    start = monotonic()
    for i in range(duration+1):
        if i:
            sleep(1)
        if check is not None:
            check()
        s = e.sample()
        watch(base, s)
        if i % 10 == 0:
            report(round(monotonic()-start, 2), s)
            e.health()


def transfer(base, fd, *, check, audit=False):
    # Keep supervision independent of blocked pipe reads, disk I/O and hashing.
    check()
    pid = os.fork()
    if not pid:
        try:
            check()
            if audit:
                verify_target(fd, OFFSET)
            else:
                append(fd, 0)
        except BaseException as exc:
            report(type(exc).__name__, str(exc))
            os._exit(1)
        os._exit(0)
    pending = True
    try:
        start = last = probe = monotonic()
        with open(os.devnull, "rb") as null:
            os.dup2(null.fileno(), 0)
        while True:
            sleep(.045)
            check(pid)
            if monotonic()-probe >= 2:
                e.health()
                probe = monotonic()
            s = e.sample()
            now = monotonic()
            watch(base, s, now-last)
            last = now
            if now-start >= TIMEOUT:
                raise TimeoutError
            done, status = os.waitpid(pid, os.WNOHANG)
            if done:
                pending = False
                if status:
                    raise RuntimeError("writer failed")
                return
    finally:
        if pending:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)


def lock_host():
    cwd = Path.cwd()
    if (os.getuid() == 0 or cwd != Path.home()/"ai-sysadmin/.local/e480"
            or "ThinkPad E480" not in Path("/sys/class/dmi/id/product_version").read_text()
            or "i5-8250U" not in Path("/proc/cpuinfo").read_text()
            or (cwd.parent/".gitignore").read_text().strip() != "*"):
        raise RuntimeError("identity")
    for folder in [cwd, cwd.parent, cwd.parent.parent]:
        if folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o022:
            raise RuntimeError("directory")
    lock = os.open("pilot.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if sp.check_output(["systemctl", "--user", "list-units", "--all", "--no-legend",
                        "ai-e480-*"], timeout=3).strip():
        raise RuntimeError("unit")
    report("E480 locked, no units")
    return lock


def lower_limit(kind, ceiling):
    soft, hard = resource.getrlimit(kind)
    limits = tuple(ceiling if n == resource.RLIM_INFINITY else min(n, ceiling)
                   for n in (soft, hard))
    resource.setrlimit(kind, limits)


def check_workers():
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if (process/"comm").read_text().startswith(("llama-", "ai-e480-")):
                raise RuntimeError("pilot worker")
        except FileNotFoundError:
            continue


def remote(mode):
    check = session_guard() if mode in ("audit", "resume") else None
    lock_host()
    if mode == "recover":
        idle(e.sample(), 10)
        return
    os.sched_setaffinity(0, {0})
    os.nice(10)
    lower_limit(resource.RLIMIT_AS, 256 << 20)
    lower_limit(resource.RLIMIT_FSIZE, SIZE)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    check_workers()
    base = e.sample()
    idle(base, 300, check=check)
    report("baseline passed")
    if mode not in ("resume", "audit"):
        return
    check()
    check_workers()
    audit = mode == "audit"
    flags = os.O_RDONLY if audit else os.O_RDWR | os.O_APPEND
    fd = os.open(TARGET, flags | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        os.close(fd)
        raise
    try:
        check_file(fd, TARGET, OFFSET)
        transfer(base, fd, check=check, audit=audit)
    except BaseException:
        report("supervised operation failed")
        raise
    finally:
        os.close(fd)
        report("recovery start")
        try:
            sleep(2)
            idle(base, 10, check=check)
        except BaseException:
            report("recovery failed")
            raise
        report("recovery passed")
    print("AUDITED" if audit else "VERIFIED", flush=True)


def verify_source(fd, path):
    check_file(fd, path, SIZE, False)
    if sha(fd, OFFSET) != PREFIX or sha(fd, SIZE) != e.LARGE:
        raise ValueError("source digest")
    check_file(fd, path, SIZE, False)


def send(cmd, source, *, path=None):
    with sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE) as proc:
        ready = broken = False
        try:
            ready = proc.stdout.readline() == b"READY\n"
            if ready:
                if path is not None:
                    verify_source(source.fileno(), path)
                source.seek(OFFSET)
                while data := source.read(65536):
                    proc.stdin.write(data)
        except BrokenPipeError:
            broken = True
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                broken = True
        output = proc.stdout.read()
        code = proc.wait()
        report("ready", ready, "verified marker", output == b"VERIFIED\n", "ssh exit", code)
        if code:
            raise sp.CalledProcessError(code, ["ssh"], output=output)
        if broken or not ready or output != b"VERIFIED\n":
            raise RuntimeError("no verification")


def main(mode):
    if mode not in ("resume", "idle", "recover", "audit"):
        raise ValueError(mode)
    runner = Path(e.__file__).read_text().split('if __name__ == "__main__":')[0]
    script = ("import types\ne=types.ModuleType('runner')\nexec(" + repr(runner)
              + ", e.__dict__)\n__name__='__remote__'\n" + Path(__file__).read_text()
              + "\nremote(" + repr(mode) + ")")
    cmd = SSH + ["cd ai-sysadmin/.local/e480 && exec python3 -IBu -c " + shlex.quote(script)]
    if mode not in ("resume", "audit"):
        return sp.run(cmd, stdin=sp.DEVNULL, check=True)
    path = Path(".local/pilot/model.gguf")
    if path.resolve() != Path.cwd()/path:
        raise ValueError("source")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        fd = src.fileno()
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        verify_source(fd, path)
        if mode == "audit":
            result = sp.run(cmd, stdin=sp.DEVNULL, stdout=sp.PIPE, check=True)
            if result.stdout != b"AUDITED\n":
                raise RuntimeError("no audit confirmation")
            verify_source(fd, path)
            report("SSH 0 audit complete")
            return
        send(cmd, src, path=path)
        print("SSH 0 verified")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except sp.CalledProcessError as exc:
        sys.exit(exc.returncode)
