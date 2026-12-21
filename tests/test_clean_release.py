"""Opt-in Linux guest only. The controller supplies a pinned kit in memory.

No operator paths, network fetches, live jobs or production restore commands.
"""
import fcntl
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not hasattr(sys, "_release_kit"), reason="requires isolated ARM64 guest kit")
TABLES = {"registry.sqlite": ("resources",), "decisions.sqlite": ("decisions", "sqlite_sequence"),
          "drill.sqlite": ("receipts", "audit"), "gateway.sqlite": ("periods", "attempts")}
ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return sha256(data).hexdigest()


def install(prefix, version):
    """Fresh pyvenv and site-packages from an app ZIP and flat, pinned wheels."""
    artifacts, pins = sys._release_kit
    assert set(artifacts) == set(pins)
    names = sorted(n for n in pins if n.endswith(".whl"))
    assert len(names) == 20 and version in ("good.zip", "fault.zip")
    python = prefix / "bin/python3"
    python.parent.mkdir(parents=True)
    base = Path(sys.executable).resolve()
    python.symlink_to(base)
    (prefix / "pyvenv.cfg").write_text(f"home = {base.parent}\ninclude-system-site-packages = false\n")
    lib = prefix / "lib" / ("python%d.%d" % sys.version_info[:2]) / "site-packages"
    lib.mkdir(parents=True)
    for name in [version, "probe.zip", *names]:
        body = artifacts[name]
        if digest(body) != pins[name]:
            raise ValueError("package mismatch")
        with zipfile.ZipFile(io.BytesIO(body)) as package:
            for entry in package.infolist():
                path = Path(entry.filename)
                assert not path.is_absolute() and ".." not in path.parts and path.suffix != ".pth"
                if entry.is_dir():
                    continue
                target = lib / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as out:
                    out.write(package.read(entry))
                assert target.read_bytes() == package.read(entry)
    return python


def rows(directory):
    result = {}
    for name, tables in TABLES.items():
        with closing(sqlite3.connect((directory / name).as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert set(db.execute("SELECT name FROM sqlite_schema WHERE type='table'")) == {(t,) for t in tables}
            result[name] = (db.execute("PRAGMA user_version").fetchone(), tuple(db.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY type, name")))
            for table in tables:
                result[table] = tuple(db.execute(f"SELECT rowid,* FROM {table} ORDER BY rowid"))
    return result


@contextmanager
def exclusive(path):
    with path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


@dataclass(frozen=True)
class Cut:
    image: dict
    hashes: dict
    reference: dict


def checkpoint(state):
    # Only between processes, under the common writer lock. A surviving gateway
    # worker must also have released its own lock before the first DB is read.
    with exclusive(state / "gateway.sqlite.workers"):
        reference = rows(state)
        image = {}
        with tempfile.TemporaryDirectory(dir=state.parent) as tmp:
            for name in TABLES:
                path = Path(tmp) / name
                with closing(sqlite3.connect((state / name).as_uri() + "?mode=ro", uri=True)) as db:
                    with closing(sqlite3.connect(path)) as dest:
                        db.backup(dest)
                image[name] = path.read_bytes()
            assert rows(Path(tmp)) == reference == rows(state)
    return Cut(image, {n: digest(b) for n, b in image.items()}, reference)


def restore(cut, state, latest):
    if set(cut.image) != set(TABLES) or {n: digest(b) for n, b in cut.image.items()} != cut.hashes:
        raise ValueError("unsealed")
    state.mkdir()
    for name, body in cut.image.items():
        path = state / name
        path.write_bytes(body)
        path.chmod(0o400)
    state.chmod(0o500)
    if {n: digest((state / n).read_bytes()) for n in TABLES} != cut.hashes:
        raise ValueError("copy")
    observed = rows(state)
    if observed != cut.reference:
        raise ValueError("conflict")
    return latest is not None and observed == latest


@dataclass
class Lab:
    root: Path
    source: Path
    early: Cut | None = None
    latest: Cut | None = None

    @property
    def fence(self):
        return self.root / "writer.lock"

    def run(self, python, state, mode):
        # Only hide the disposable guest's staged tree. No project checkout
        # or source path is accepted from the environment or a command line.
        assert ROOT == self.root.parent / "checkout" and ROOT.parent.name == ".local"
        assert not (ROOT / ".git").exists() and os.getuid() != 0
        assert (ROOT / "runtime/pyvenv.cfg").is_file()
        env = dict(HOME=str(state.parent), TMPDIR=str(state.parent), PATH="/usr/bin:/bin", LANG="C.UTF-8")
        original = ROOT.stat().st_mode & 0o777
        ROOT.chmod(0)
        try:
            result = subprocess.run(
                [python, "-I", "-B", "-m", "release_probe", mode, ROOT, self.source, self.fence],
                env=env, cwd=state, capture_output=True, timeout=18, close_fds=True)
        finally:
            ROOT.chmod(original)
        assert result.returncode == 0 and not result.stdout and not result.stderr


@pytest.fixture(scope="module")
def lab():
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
        root = Path(tmp)
        with tempfile.TemporaryDirectory(dir=root) as src:
            source = Path(src)
            state = source / "state"
            state.mkdir()
            python = install(source / "original", "good.zip")
            fence = root / "writer.lock"
            with exclusive(fence):
                # The child also tries to acquire this lock via a separate fd.
                lab = Lab(root, source)
                lab.run(python, state, "seed")
                lab.early = checkpoint(state)
                lab.run(python, state, "advance")
                with exclusive(state / "gateway.sqlite.workers"), pytest.raises(BlockingIOError):
                    checkpoint(state)
                lab.latest = checkpoint(state)
                assert lab.early.reference != lab.latest.reference
        assert not source.exists()
        yield lab


def test_chain(lab):
    result = lab.latest.reference
    assert [r[3] for r in result["decisions"]] == ["queue", "recommend", "queue"]
    assert [r[-1] for r in result["attempts"]] == ["used", "unknown", "reserved"]
    receipt, = result["receipts"]
    audit, = result["audit"]
    assert receipt[1:3] == audit[1:3] == result["attempts"][0][1:3]
    assert audit[-1] == "recorded" and receipt[-2] == "hd-01"


@pytest.mark.parametrize("mode", ["early", "latest"])
def test_new_runtime(lab, mode):
    cut = getattr(lab, mode)
    with exclusive(lab.fence), tempfile.TemporaryDirectory(dir=lab.root) as tmp:
        state = Path(tmp) / "state"
        python = install(Path(tmp) / "runtime", "good.zip")
        assert restore(cut, state, lab.latest.reference) == (mode == "latest")
        lab.run(python, state, mode)
        assert {p.name: digest(p.read_bytes()) for p in state.iterdir()} == cut.hashes


@pytest.mark.parametrize("damage", [*TABLES, "corrupt", "mixed", "resealed", "missing-reference"])
def test_deny(lab, damage):
    cut = lab.latest
    image = dict(cut.image)
    hashes = cut.hashes
    if damage in TABLES:
        del image[damage]
    elif damage == "corrupt":
        image["registry.sqlite"] = image["registry.sqlite"][:-1]
    elif damage in ("mixed", "resealed"):
        image["gateway.sqlite"] = lab.early.image["gateway.sqlite"]
        if damage == "resealed":
            hashes = {n: digest(b) for n, b in image.items()}
    with tempfile.TemporaryDirectory(dir=lab.root) as tmp:
        state = Path(tmp) / "state"
        if damage == "missing-reference":
            assert not restore(cut, state, None)
        else:
            with pytest.raises(ValueError, match="conflict" if damage == "resealed" else "unsealed"):
                restore(Cut(image, hashes, cut.reference), state, cut.reference)
        if state.exists():
            assert not os.access(state, os.W_OK)
            for name in TABLES:
                with pytest.raises(PermissionError):
                    (state / name).open("r+b")


def test_rollback(lab):
    # Disposable fork only. Never reopen a restore session as a worker.
    with exclusive(lab.fence), tempfile.TemporaryDirectory(dir=lab.root) as tmp:
        root = Path(tmp)
        state = root / "state"
        assert not lab.source.exists()
        assert restore(lab.latest, state, lab.latest.reference)
        with pytest.raises(BlockingIOError), exclusive(lab.fence):
            pytest.fail("second writer")
        state.chmod(0o700)
        for name in TABLES:
            (state / name).chmod(0o600)
        good = install(root / "baseline", "good.zip")
        lab.run(good, state, "latest")
        faulty = install(root / "candidate", "fault.zip")
        assert sys._release_kit[1]["good.zip"] != sys._release_kit[1]["fault.zip"]
        lab.run(faulty, state, "upgrade")
        after = checkpoint(state)
        assert after.reference["attempts"][-1][1] == "during"
        for table, before in lab.latest.reference.items():
            current = after.reference[table]
            assert current[:len(before)] == before
            assert len(current) == len(before) + int(table in ("attempts", "audit", "receipts"))
        assert after.reference["audit"][-1][1:3] == after.reference["receipts"][-1][1:3] == (
            after.reference["attempts"][-1][1:3])
        # Reinstall the original package. Do not replace any DB with its older snapshot.
        recovered = install(root / "recovered", "good.zip")
        lab.run(recovered, state, "rollback")
        assert rows(state) == after.reference


@pytest.mark.parametrize("name", ["good.zip", "wheel"])
def test_reject_damaged_package(lab, monkeypatch, name):
    artifacts, pins = sys._release_kit
    if name == "wheel":
        name = min(n for n in pins if n.endswith(".whl"))
    monkeypatch.setattr(sys, "_release_kit", ({**artifacts, name: artifacts[name][:-1]}, pins))
    with tempfile.TemporaryDirectory(dir=lab.root) as tmp, pytest.raises(ValueError, match="package mismatch"):
        install(Path(tmp) / "broken", "good.zip")
