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

OFFSET = 397410304
SIZE = 1282439584
PREFIX = "e29f94d58eebf77a7c2d22c59873c193927a477f84bd3df17e1d671c27aa16bf"
TARGET = Path("qwen3-17-q4km.gguf")
SSH = """ssh -T -a -x -S none -oBatchMode=yes -oStrictHostKeyChecking=yes
-oUpdateHostKeys=no -oClearAllForwardings=yes -oPermitLocalCommand=no
-oConnectTimeout=8 -oServerAliveInterval=5 -oServerAliveCountMax=2 thinkpad""".split()


def check_file(fd, path, size, dest=True):
    s = os.fstat(fd)
    if (not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1
            or not os.path.samestat(s, path.lstat()) or s.st_size != size
            or stat.S_IMODE(s.st_mode) not in ((0o600,) if dest else (0o600, 0o644))):
        raise ValueError("unsafe file")


def sha(fd, length):
    h = hashlib.sha256()
    pos = 0
    while pos < length:
        data = os.pread(fd, min(length-pos, 1 << 20), pos)
        if not data:
            raise EOFError
        h.update(data)
        pos += len(data)
    return h.hexdigest()


def append(fd, stream):
    check_file(fd, TARGET, OFFSET)
    if sha(fd, OFFSET) != PREFIX:
        raise ValueError("prefix")
    check_file(fd, TARGET, OFFSET)
    print("READY", flush=True)
    pos = OFFSET
    while pos < SIZE:
        data = os.read(stream, min(32768, SIZE-pos))
        if not data:
            raise EOFError
        sleep(.09 * len(data) / 32768)
        check_file(fd, TARGET, pos)
        if os.write(fd, data) != len(data):
            raise IOError("short write")
        pos += len(data)
    if os.read(stream, 1):
        raise ValueError("extra data")
    os.fsync(fd)
    check_file(fd, TARGET, SIZE)
    if sha(fd, SIZE) != e.LARGE:
        raise ValueError("full digest")


def report(*args):
    print(*args, file=sys.stderr, flush=True)


def watch(base, s, gap=0):
    try:
        e.guard(base, s, gap, 0, 0, True)
    except RuntimeError:
        report("guard", gap, base, s)
        raise


def idle(base, duration):
    start = monotonic()
    for i in range(duration+1):
        if i:
            sleep(1)
        s = e.sample()
        watch(base, s)
        if i % 10 == 0:
            report(round(monotonic()-start, 2), s)
            e.health()


def transfer(base, fd):
    # Keep supervision independent of blocked pipe reads, disk I/O and hashing.
    pid = os.fork()
    if not pid:
        try:
            append(fd, 0)
        except BaseException as exc:
            report(type(exc).__name__, str(exc))
            os._exit(1)
        os._exit(0)
    with open(os.devnull, "rb") as null:
        os.dup2(null.fileno(), 0)
    pending = True
    start = last = probe = monotonic()
    try:
        while True:
            sleep(.045)
            if monotonic()-probe >= 2:
                e.health()
                probe = monotonic()
            s = e.sample()
            now = monotonic()
            watch(base, s, now-last)
            last = now
            if now-start > 3600:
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


def remote(mode):
    lock_host()
    if mode == "recover":
        idle(e.sample(), 10)
        return
    os.sched_setaffinity(0, {0})
    os.nice(10)
    resource.setrlimit(resource.RLIMIT_AS, (256 << 20, 256 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (SIZE, SIZE))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    base = e.sample()
    idle(base, 300)
    if mode != "resume":
        return
    fd = os.open(TARGET, os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        transfer(base, fd)
    finally:
        os.close(fd)
        sleep(2)
        idle(base, 10)
    print("VERIFIED", flush=True)


def send(cmd, source):
    with sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE) as proc:
        try:
            ready = proc.stdout.readline() == b"READY\n"
            if ready:
                source.seek(OFFSET)
                while data := source.read(65536):
                    proc.stdin.write(data)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        output = proc.stdout.read()
        code = proc.wait()
        if code:
            raise sp.CalledProcessError(code, ["ssh"])
        if not ready or output != b"VERIFIED\n":
            raise RuntimeError("no verification")


def main(mode):
    if mode not in ("resume", "idle", "recover"):
        raise ValueError(mode)
    runner = Path(e.__file__).read_text().split('if __name__ == "__main__":')[0]
    script = ("import types\ne=types.ModuleType('runner')\nexec(" + repr(runner)
              + ", e.__dict__)\n__name__='__remote__'\n" + Path(__file__).read_text()
              + "\nremote(" + repr(mode) + ")")
    cmd = SSH + ["cd ai-sysadmin/.local/e480 && exec python3 -IBu -c " + shlex.quote(script)]
    if mode != "resume":
        return sp.run(cmd, stdin=sp.DEVNULL, check=True)
    path = Path(".local/pilot/model.gguf")
    if path.resolve() != Path.cwd()/path:
        raise ValueError("source")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        fd = src.fileno()
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        check_file(fd, path, SIZE, False)
        if sha(fd, OFFSET) != PREFIX or sha(fd, SIZE) != e.LARGE:
            raise ValueError("source digest")
        send(cmd, src)
        print("SSH 0 verified")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except sp.CalledProcessError as exc:
        sys.exit(exc.returncode)
