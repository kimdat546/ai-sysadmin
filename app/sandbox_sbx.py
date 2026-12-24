"""Unwired sbx v0.57.0 adapter. Tests invoke only a synthetic executable.

No production CLI path instantiates this class. Verify the assumed response
schemas, provider isolation and lifecycle semantics before any live wiring.
"""
from collections.abc import Callable
from pathlib import Path
import os
import selectors
import signal
import stat
import subprocess
import time

from app import sandbox_sbx_json as wire
from app.sandbox_driver import COMMAND, REPO, Receipt, Spec

SBX_VERSION = "v0.57.0"
# Docker Official Image's linux/amd64 manifest (not a mutable tag or index).
IMAGE_REF = "docker.io/library/python@sha256:639364d4a5f8ea3f1385367ce81264561e3c007813f5a4f637a5ff6387341571"
PLATFORM = "linux/amd64"
NETWORK = ("github.com:443", "pypi.org:443", "files.pythonhosted.org:443")
WORKDIR = "/tmp/sys019-repo"
TTL_GUARD_SECONDS = 15


class DriverFailure(OSError):
    def __init__(self, reason="sbx_command_failed"):
        super().__init__(reason)


class SbxOutputLimit(DriverFailure):
    pass


def _kill(proc):
    # Kill the complete group even if the direct process already exited.
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait(timeout=2)


class SbxDriver:
    def __init__(self, binary: Path, private_home: Path, *, control_seconds=5, command_seconds=120):
        binary = Path(binary)
        private_home = Path(private_home)
        if not binary.is_absolute() or binary.resolve() != binary or not binary.is_file():
            raise DriverFailure("absolute_sbx_binary_required")
        if not private_home.is_absolute() or private_home.resolve() != private_home:
            raise DriverFailure("private_home_required")
        st = private_home.stat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise DriverFailure("private_home_required")
        if not (0 < control_seconds <= 5 and 0 < command_seconds <= 120):
            raise DriverFailure("invalid_timeout")
        self.binary = str(binary)
        self.home = str(private_home)
        # Dedicated local config dir; never use os.environ or the user's HOME.
        self.env = dict(HOME=self.home, PATH="/usr/bin:/bin", LANG="C", LC_ALL="C")
        self.control_seconds = control_seconds
        self.command_seconds = command_seconds
        self.checked = False
        self.conflicting_intents = set()
        self.known = {}
        self.ready = {}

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
            # Assumption: one of these exact displays; don't scan substrings.
            if code or raw.strip() not in (b"v0.57.0", b"sbx v0.57.0"):
                raise DriverFailure("sbx_version_mismatch")
            self.checked = True

    def _call(self, args, *, work=False, output=None, ttl_remaining=None):
        self._version()
        seconds = self.command_seconds if work else self.control_seconds
        if ttl_remaining is not None:
            seconds = min(seconds, ttl_remaining - TTL_GUARD_SECONDS)
        if seconds <= 0:
            raise TimeoutError
        return self._raw(["--cloud", *args], seconds=seconds, output=output)

    def _inspect(self, target):
        code, raw = self._call(["inspect", target, "--format", "json"])
        if code:
            raise wire.Uncertain()
        return wire.inspect(raw, expected=target)

    @staticmethod
    def _result(i):
        return Receipt(i.name.removeprefix("sys019-"), i.id, i.state if i.state != "starting" else "unknown")

    def create(self, intent, size, ttl_seconds, *, on_timeout):
        name = wire.name_for(intent)
        if size not in wire.SIZES or type(ttl_seconds) is not int or not 60 <= ttl_seconds <= 3600 or ttl_seconds % 60 or on_timeout != "stop":
            raise DriverFailure("sbx_create_limits")
        args = ["create", "--name", name, "--type", size, "--ttl", f"{ttl_seconds // 60}m",
                "--on-timeout", "stop", "--platform", PLATFORM, "--image-ref", IMAGE_REF, "--no-progress"]
        for host in NETWORK:
            args.extend(("--allow-network", host))
        # Account deny-all plus precisely these exceptions is a separate live gate.
        # The CLI does not document an enforceable per-create default-deny override.
        code, raw = self._call([*args, "shell"], work=True)
        if code:
            raise DriverFailure("sbx_create_unconfirmed")
        # Only a standalone ID is accepted; a changed display is a lost receipt.
        target = wire.sandbox_id(raw.decode("ascii", errors="replace").strip())
        i = self._inspect(name)
        if i.id != target:
            self.conflicting_intents.add(intent)
            raise wire.Uncertain()
        # After discovery, all CLI operations use the exact recorded ID.
        self.known[intent] = i.id
        configured, remaining, action = self._ttl(target)
        if (i.state != "running" or i.size != size or i.platform != PLATFORM or i.image_ref != IMAGE_REF
                or configured != ttl_seconds or remaining <= TTL_GUARD_SECONDS or action != "stop"
                or not self._network_ok(i)):
            raise DriverFailure("sbx_configuration_unverified")
        self.ready[target] = (name, size, ttl_seconds)
        return self._result(i)

    @staticmethod
    def _network_ok(i):
        return i.network_default == "deny" and set(i.allowed_network) == set(NETWORK)

    def _ttl(self, sid):
        code, raw = self._call(["ttl", wire.sandbox_id(sid), "--format", "json"])
        if code:
            raise wire.Uncertain()
        return wire.ttl(raw, expected=sid)

    def receipt(self, intent):
        if intent in self.conflicting_intents:
            return None
        try:
            name = wire.name_for(intent)
            i = self._inspect(self.known.get(intent, name))
            if i.name != name:
                return None
            self.known[intent] = i.id
            return self._result(i)
        except wire.Uncertain:
            return None

    def inspect(self, sandbox_id):
        try:
            return self._result(self._inspect(wire.sandbox_id(sandbox_id)))
        except wire.Uncertain:
            return None

    def stop(self, sandbox_id):
        sid = wire.sandbox_id(sandbox_id)
        code, raw = self._call(["stop", sid, "--format", "json"])
        if code:
            raise DriverFailure("sbx_stop_unconfirmed")
        wire.stop(raw, expected=sid)  # acceptance != provider stopped

    def run(self, sandbox_id, spec, output):
        sid = wire.sandbox_id(sandbox_id)
        if (spec.repository != REPO or spec.argv != COMMAND or spec.env != () or type(spec.commit) is not str
                or len(spec.commit) != 40 or any(c not in "0123456789abcdef" for c in spec.commit)):
            raise DriverFailure("sbx_workload_not_allowed")
        if sid not in self.ready:
            raise DriverFailure("sbx_not_created_in_this_run")
        name, size, duration = self.ready[sid]
        used = 0
        def count(buf):
            nonlocal used
            used += len(buf)
            if used > wire.MAX_OUTPUT:
                raise SbxOutputLimit("sbx_output_limit")
            output(buf)

        def step(*args, inside=True, final=False):
            # exec can resume a stopped sandbox. Never knowingly exec one.
            i = self._inspect(sid)
            if (i.name != name or i.size != size or i.state != "running"
                    or i.image_ref != IMAGE_REF or i.platform != PLATFORM or not self._network_ok(i)):
                raise DriverFailure("sbx_not_running_or_policy_changed")
            ttl, remaining, action = self._ttl(sid)
            if ttl != duration or remaining <= TTL_GUARD_SECONDS or action != "stop":
                raise DriverFailure("sbx_expiring")
            code, raw = self._call(["exec", "--workdir", WORKDIR if inside else "/tmp", sid, *args],
                                   work=True, output=count, ttl_remaining=remaining)
            if code in (125, 127) or code != 0 and not final:
                raise DriverFailure("sbx_exec_unavailable")
            return code, raw

        # Fixed argv only. No shell, URL from user, extra dependency sources, or
        # editable install/build dependencies. Lockfile includes all runtime/test deps.
        step("git", "init", WORKDIR, inside=False)
        step("git", "-c", "credential.helper=", "fetch", "--depth=1", "--no-tags",
             "https://github.com/kimdat546/ai-sysadmin.git", spec.commit)
        step("git", "checkout", "--detach", "FETCH_HEAD")
        _, actual = step("git", "rev-parse", "HEAD")
        if actual.strip() != spec.commit.encode("ascii"):
            raise DriverFailure("sbx_commit_mismatch")
        step("python", "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
             "--require-hashes", "--only-binary=:all:", "--no-deps",
             "--index-url", "https://pypi.org/simple", "-r", "requirements-linux-py313.lock")
        code, _ = step(*COMMAND, final=True)
        return code
