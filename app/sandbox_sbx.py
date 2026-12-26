"""Controlled sbx v0.57.0 adapter. Tests invoke only a synthetic executable."""
from collections.abc import Callable
from pathlib import Path
import os
import re
import selectors
import signal
import stat
import subprocess
import time

from app import sandbox_sbx_json as wire
from app.placement_priority import DOCKER_SIZES
from app.sandbox_driver import BRANCHES, COMMAND, REPO, Receipt, Spec

SBX_VERSION = "v0.57.0"
# Docker Official Image's linux/amd64 manifest (not a mutable tag or index).
IMAGE_REF = "docker.io/library/python@sha256:639364d4a5f8ea3f1385367ce81264561e3c007813f5a4f637a5ff6387341571"
PLATFORM = "linux/amd64"
NETWORK = ("github.com:443", "pypi.org:443", "files.pythonhosted.org:443")
WORKDIR = "/tmp/sys019-repo"
TTL_GUARD_SECONDS = 15
CLEANUP_RESERVE_SECONDS = 16
SIZES = {name: (cpus, gib * 1024) for name, cpus, gib in DOCKER_SIZES}
VERSION_LINE = re.compile(rb"sbx version " + re.escape(SBX_VERSION.encode("ascii"))
                          + rb" [0-9a-fA-F]{40} \(build [0-9]+\.[0-9]+\)(?:\r?\n)?")
GUEST_CHECK = "import platform,sys; print(f'{sys.version_info.major}.{sys.version_info.minor}/{platform.machine()}')"


class DriverFailure(OSError):
    def __init__(self, reason="sbx_command_failed"):
        super().__init__(reason)


class UntrustedCommit(DriverFailure):
    pass


class SbxOutputLimit(DriverFailure):
    pass


def _kill(proc):
    # Kill the complete group even if the direct process already exited.
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS reports EPERM when only an unreaped leader remains. Reap it, then
        # require the group to be gone; any other refusal still propagates.
        proc.wait(timeout=2)
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=2)


class SbxDriver:
    def __init__(self, binary: Path, owner_home: Path, *, control_seconds=5, command_seconds=120):
        binary = Path(binary)
        owner_home = Path(owner_home)
        if not binary.is_absolute() or binary.resolve() != binary or not binary.is_file() or not os.access(binary, os.X_OK):
            raise DriverFailure("absolute_sbx_binary_required")
        st = binary.stat()
        if st.st_uid not in (0, os.getuid()) or st.st_mode & 0o022:
            raise DriverFailure("trusted_sbx_binary_required")
        if not owner_home.is_absolute() or owner_home.resolve() != owner_home:
            raise DriverFailure("owner_home_required")
        st = owner_home.stat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
            raise DriverFailure("owner_home_required")
        if not (0 < control_seconds <= 5 and 0 < command_seconds <= 120):
            raise DriverFailure("invalid_timeout")
        self.binary = str(binary)
        self.home = str(owner_home)
        # Explicit owner HOME for local CLI authentication; never copy host env.
        self.env = dict(HOME=self.home, PATH="/usr/bin:/bin", LANG="C", LC_ALL="C")
        self.control_seconds = control_seconds
        self.command_seconds = command_seconds
        self.checked = False
        self.known = {}
        self.ready = {}
        self.pytest_output = bytearray()
        self.schemas = {}
        self.last_shape = {}

    def _raw(self, args, *, seconds, output: Callable[[bytes], None] | None = None):
        """Drain both pipes together; cap their combined bytes, never log them."""
        deadline = time.monotonic() + seconds
        stdout = bytearray()
        seen = 0
        proc = None
        pending = []
        def defer(signum, _):
            pending.append(signum)
        # Python's process creation itself is not interruptible on every OS.
        # Defer cancellation until Popen has handed us the process group handle.
        try:
            handlers = {}
            try:
                for sig in (signal.SIGINT, signal.SIGALRM):
                    handlers[sig] = signal.signal(sig, defer)
                proc = subprocess.Popen([self.binary, "--no-input", *args], shell=False,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        env=self.env, cwd=self.home, start_new_session=True, close_fds=True)
            finally:
                for sig, handler in handlers.items():
                    signal.signal(sig, handler)
            if signal.SIGINT in pending:
                raise KeyboardInterrupt
            if signal.SIGALRM in pending:
                raise TimeoutError
            with selectors.DefaultSelector() as sel:
                for stream in (proc.stdout, proc.stderr):
                    sel.register(stream, selectors.EVENT_READ)
                while sel.get_map():
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError
                    for key, _ in sel.select(left):
                        data = os.read(key.fd, 8192)
                        if not data:
                            sel.unregister(key.fileobj)
                            continue
                        seen += len(data)
                        if seen > wire.MAX_OUTPUT:
                            raise SbxOutputLimit("sbx_output_limit")
                        if output is not None:
                            output(data)
                        if key.fileobj is proc.stdout:
                            stdout.extend(data)
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            try:
                code = proc.wait(timeout=left)
            except subprocess.TimeoutExpired:
                raise TimeoutError from None
            return code, bytes(stdout)
        finally:
            # On SIGALRM or Ctrl-C as well as timeout/output overflow.
            if proc is not None:
                try:
                    _kill(proc)
                finally:
                    proc.stdout.close()
                    proc.stderr.close()

    def _version(self):
        if not self.checked:
            code, raw = self._raw(["version"], seconds=self.control_seconds)
            # Exact owner-observed version display, not a substring match.
            if code or not VERSION_LINE.fullmatch(raw):
                raise DriverFailure("sbx_version_mismatch")
            self.checked = True

    def _call(self, args, *, work=False, output=None, ttl_remaining=None, deadline=None, final=False):
        self._version()
        seconds = self.command_seconds if work else self.control_seconds
        if final:
            if deadline is None or ttl_remaining is None:
                raise DriverFailure("sbx_deadline_required")
            seconds = deadline - time.monotonic()
        elif deadline is not None:
            seconds = min(seconds, deadline - time.monotonic())
        if ttl_remaining is not None:
            seconds = min(seconds, ttl_remaining - TTL_GUARD_SECONDS)
        if seconds <= 0:
            raise TimeoutError
        return self._raw(["--cloud", *args], seconds=seconds, output=output)

    def _inspect(self, target):
        code, raw = self._call(["inspect", target, "--format", "json"])
        if code:
            raise wire.Uncertain()
        self.last_shape["inspect"] = wire.shape(raw)
        try:
            name, sid = wire.identity(raw, target)
            if target == name:
                self.known[name.removeprefix("sys019-")] = sid
            return wire.inspect(raw, expected=target)
        except wire.Uncertain:
            self.schemas["inspect"] = wire.shape(raw)
            raise

    @staticmethod
    def _result(i):
        return Receipt(i.name.removeprefix("sys019-"), i.id, i.state if i.state != "starting" else "unknown")

    def create(self, intent, size, ttl_seconds, *, on_timeout):
        name = wire.name_for(intent)
        if size not in SIZES or type(ttl_seconds) is not int or not 60 <= ttl_seconds <= 3600 or ttl_seconds % 60 or on_timeout != "stop":
            raise DriverFailure("sbx_create_limits")
        deadline = time.monotonic() + ttl_seconds - CLEANUP_RESERVE_SECONDS
        args = ["create", "--name", name, "--type", size, "--ttl", f"{ttl_seconds // 60}m",
                "--on-timeout", "stop", "--platform", PLATFORM, "--image-ref", IMAGE_REF, "--no-progress"]
        for host in NETWORK:
            args.extend(("--allow-network", host))
        # Owner observed allow-all at account level; exceptions are not isolation.
        code, _ = self._call([*args, "shell"], work=True, deadline=deadline)
        if code:
            raise DriverFailure("sbx_create_unconfirmed")
        # Output format is unverified. Discover by the exact nonce name only.
        i = self._inspect(name)
        target = i.id
        self.known[intent] = target
        self._check_running(i, name, size)
        remaining = self._remaining(target, ttl_seconds)
        if remaining <= TTL_GUARD_SECONDS:
            raise DriverFailure("sbx_expiring")
        self.ready[target] = (name, size, ttl_seconds, deadline)
        return self._result(i)

    def _check_running(self, i, name, size):
        if (i.name != name or i.state != "running" or i.agent != "shell"
                or (i.cpus, i.memory_mib) != SIZES[size]
                or i.on_timeout != "stop" or i.ttl_paused):
            self.schemas["inspect"] = self.last_shape["inspect"]
            raise DriverFailure("sbx_configuration_unverified")

    def _remaining(self, sid, duration):
        lifetime = self._ttl(sid)
        try:
            return wire.remaining_seconds(lifetime, duration)
        except wire.Uncertain:
            self.schemas["ttl"] = self.last_shape["ttl"]
            raise

    def _ttl(self, sid):
        code, raw = self._call(["ttl", wire.sandbox_id(sid), "--format", "json"])
        if code:
            raise wire.Uncertain()
        self.last_shape["ttl"] = wire.shape(raw)
        try:
            return wire.ttl(raw, expected=sid)
        except wire.Uncertain:
            self.schemas["ttl"] = wire.shape(raw)
            raise

    def receipt(self, intent):
        try:
            name = wire.name_for(intent)
            i = self._inspect(self.known.get(intent, name))
            if i.name != name:
                return None
            self.known[intent] = i.id
            return self._result(i)
        except wire.Uncertain:
            # Exact name + validated ID may prove ownership even when the
            # lifecycle schema is unknown. Only cleanup uses this receipt.
            sid = self.known.get(intent)
            return Receipt(intent, sid, "unknown") if sid else None

    def inspect(self, sandbox_id):
        try:
            return self._result(self._inspect(wire.sandbox_id(sandbox_id)))
        except wire.Uncertain:
            return None

    def stop(self, sandbox_id):
        sid = wire.sandbox_id(sandbox_id)
        code, _ = self._call(["stop", sid, "--format", "json"])
        if code:
            raise DriverFailure("sbx_stop_unconfirmed")
        # Stop stdout schema unverified. Exact inspect readback settles, not ack.

    def run(self, sandbox_id, spec, output):
        sid = wire.sandbox_id(sandbox_id)
        if (spec.branch not in BRANCHES or spec.repository != REPO or spec.argv != COMMAND or spec.env != () or type(spec.commit) is not str
                or len(spec.commit) != 40 or any(c not in "0123456789abcdef" for c in spec.commit)):
            raise DriverFailure("sbx_workload_not_allowed")
        if sid not in self.ready:
            raise DriverFailure("sbx_not_created_in_this_run")
        name, size, duration, deadline = self.ready[sid]
        used = 0
        def count(buf):
            nonlocal used
            used += len(buf)
            if used > wire.MAX_OUTPUT:
                raise SbxOutputLimit("sbx_output_limit")
            output(buf)

        def step(*args, inside=True, final=False, ancestry=False):
            # exec can resume a stopped sandbox. Never knowingly exec one.
            i = self._inspect(sid)
            self._check_running(i, name, size)
            remaining = self._remaining(sid, duration)
            if remaining <= TTL_GUARD_SECONDS:
                raise DriverFailure("sbx_expiring")
            def capture(buf):
                if final:
                    self.pytest_output.extend(buf[:wire.MAX_OUTPUT - len(self.pytest_output)])
                count(buf)
            code, raw = self._call(["exec", "--workdir", WORKDIR if inside else "/tmp", sid, *args],
                                   work=True, output=capture, ttl_remaining=remaining, deadline=deadline, final=final)
            if ancestry and code not in (0, 125, 127):
                raise UntrustedCommit("commit_not_on_approved_branch")
            if code in (125, 127) or code != 0 and not final:
                raise DriverFailure("sbx_exec_unavailable")
            return code, raw

        # Fixed argv only. No shell, URL from user, extra dependency sources, or
        # editable install/build dependencies. Lockfile includes all runtime/test deps.
        _, guest = step("python", "-c", GUEST_CHECK, inside=False)
        if guest.strip() != b"3.13/x86_64":
            raise DriverFailure("sbx_guest_mismatch")
        step("git", "init", WORKDIR, inside=False)
        step("git", "-c", "credential.helper=", "fetch", "--no-tags",
             "https://github.com/kimdat546/ai-sysadmin.git", "refs/heads/" + spec.branch)
        step("git", "merge-base", "--is-ancestor", spec.commit, "FETCH_HEAD", ancestry=True)
        step("git", "checkout", "--detach", spec.commit)
        _, actual = step("git", "rev-parse", "HEAD")
        if actual.strip() != spec.commit.encode("ascii"):
            raise DriverFailure("sbx_commit_mismatch")
        step("python", "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
             "--require-hashes", "--only-binary=:all:", "--no-deps",
             "--index-url", "https://pypi.org/simple", "-r", "requirements-linux-py313.lock")
        code, _ = step(*COMMAND, final=True)
        return code
