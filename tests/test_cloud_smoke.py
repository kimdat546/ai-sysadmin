"""Public synthetic checks. Can be staged alongside just cloud_smoke.py."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluations import cloud_smoke as guest


MOUNT = "23 19 0:21 / /sys/fs/cgroup rw,nosuid - cgroup2 none rw"
CONTROLLERS = "cpu cpuset pids memory io"


class CloudSmoke(unittest.TestCase):
    def test_root(self):
        guest.topology(MOUNT, "0::/\n", CONTROLLERS)

    def test_mismatched_hierarchy(self):
        for mount, group, controllers in [
            ("", "0::/", CONTROLLERS),
            (MOUNT.replace(" / ", " /other "), "0::/", CONTROLLERS),
            (MOUNT.replace("cgroup2", "cgroup"), "0::/", CONTROLLERS),
            (MOUNT + "\n" + MOUNT, "0::/", CONTROLLERS),
            (MOUNT, "0::/child", CONTROLLERS),
            (MOUNT, "0::/", "memory cpu"),
        ]:
            with self.subTest(mount=mount, group=group), self.assertRaises(RuntimeError):
                guest.topology(mount, group, controllers)

    def test_context(self):
        self.assertEqual(guest.tokens("[0, 1]"), 2)
        for raw in ("[]", "[-1]", "[true]", json.dumps([0] * 1793)):
            with self.assertRaises(RuntimeError):
                guest.tokens(raw)

    def test_unknown_frames(self):
        with self.assertRaisesRegex(RuntimeError, "public frames"):
            guest.public_frames(b'["other"]')

    def test_digest_and_machine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stub"
            for machine in (183, 62):
                data = b"\x7fELF\x02\x01\x01".ljust(16, b"\0") + bytes([3, 0, machine, 0])
                path.write_bytes(data.ljust(64, b"\0"))
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if machine == 183:
                    guest.verify(path, digest, elf=True)
                else:
                    with self.assertRaisesRegex(RuntimeError, "ARM64"):
                        guest.verify(path, digest, elf=True)
            with self.assertRaisesRegex(RuntimeError, "sha256"):
                guest.verify(path, "0" * 64)

    def test_plaintext_or_unrelated_redirect(self):
        for url in ("http://github.com/file", "https://github.com.invalid/file"):
            with self.assertRaises(RuntimeError):
                guest.PublicRedirect().redirect_request(None, None, 302, "", {}, url)

    def test_no_loopback_or_same_namespace(self):
        with patch.object(guest, "no_privileges"), patch.object(guest.os, "uname") as uname, \
                patch.object(guest, "NET") as net, patch.object(guest.socket, "if_nameindex") as interfaces, \
                patch.object(guest.sys, "platform", "linux"):
            uname.return_value.machine = "aarch64"
            net.stat.return_value.st_ino = 1
            for outer, names in [(1, ["lo"]), (2, []), (2, ["lo", "eth0"])]:
                interfaces.return_value = list(enumerate(names))
                with self.assertRaisesRegex(RuntimeError, "loopback"):
                    guest.worker(outer, 1, 3, "probe")

    def test_pressure_or_swap(self):
        for available, free in [(4096, 0), (5000000, 0), (1000, 10)]:
            with patch.object(Path, "read_text", return_value=(
                f"MemTotal: 16407244 kB\nMemAvailable: {available} kB\n"
                f"SwapTotal: 10 kB\nSwapFree: {free} kB\n"
            )), self.assertRaises(RuntimeError):
                guest.memory()

    def test_empty_smoke_stops_before_questions(self):
        with patch.object(guest, "public_frames", return_value=["public"]), \
                patch.object(guest.sys, "stdin"), patch.object(guest, "preflight", return_value=3), \
                patch.object(guest, "runtime"), patch.object(guest, "fetch"), \
                patch.object(guest.os, "chmod"), patch.object(guest, "report"), \
                patch.object(guest, "run", side_effect=["isolated", "", ""]) as run:
            with self.assertRaisesRegex(RuntimeError, "empty smoke"):
                guest.main()
            self.assertEqual([call.args[1] for call in run.call_args_list],
                             ["probe", "version", "smoke"])

    @unittest.skipUnless(sys.platform == "linux", "requires Linux process groups")
    def test_timeout_reaps(self):
        original = subprocess.Popen
        seen = []

        def sleeper(args, **kwargs):
            seen.append(original([sys.executable, "-I", "-S", "-c", "import time; time.sleep(5)"],
                                 **kwargs))
            return seen[-1]

        with patch.object(guest.subprocess, "Popen", sleeper), patch.object(guest, "WALL_SECONDS", 0):
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                guest.run(3, "probe")
        self.assertEqual(seen[0].returncode, -9)
