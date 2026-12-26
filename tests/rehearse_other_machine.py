"""Manual SYS-020 fixture drill only. Run a phase from its checkout as documented.
No live data paths, providers, listeners or execution adapters.
"""
import json
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from time import monotonic

if __name__ == "__main__" and not __debug__:
    raise SystemExit("requires assertions")

# Imports resolve to the current checkout even during rollback, not the
# checkout from which this small driver was copied.
repo = Path.cwd()
sys.path.insert(0, str(repo / "tests"))
import release_probe as p
import test_clean_release as kit

lab = repo / ".local/sys020"
state = lab / "state"
backup = lab / "backup"
evidence = lab / "reference.json"


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def observe():
    """Every app CLI is a new isolated process using the active venv."""
    p.inspect(False)  # includes ASGI (in process), audit and held/used calls
    report = p.cli("registry", "--db", p.REG, "--context", p.FIX / "context.json", "report")
    for part in (report, report["policy"], report["financial_observations"]):
        del part["as_of"]  # generated at read time
    history = p.cli("advisor", "--show-history", "--history", p.HISTORY, "--json")
    with p.gateway.open_restore(p.LEDGER) as conn:
        balance = p.gateway.statement(conn, p.NOW)
    with closing(sqlite3.connect(p.DRILL.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        usage = p.drill.ledger_usage(conn)
    return {"report": report, "history": history, "drill": usage, "balance": balance}


def seed():
    lab.mkdir(parents=True, exist_ok=False)
    state.mkdir()
    backup.mkdir()
    os.chdir(state)
    with kit.exclusive(lab / "writer.lock"):
        p.seed()
        p.advance()
        observed = observe()
        cut = kit.checkpoint(state)
    for name, data in cut.image.items():
        (backup / name).write_bytes(data)
    evidence.write_text(canonical({"hashes": cut.hashes, "rows": cut.reference,
                                   "observed": observed}), encoding="utf-8")


def tuples(obj):
    return tuple(tuples(v) for v in obj) if isinstance(obj, list) else obj


def cut_from(directory, ref):
    names = set(kit.TABLES)
    if directory.is_symlink() or {f.name for f in directory.iterdir()} != names:
        raise ValueError("unsealed")
    if any(p.is_symlink() or not p.is_file() for p in directory.iterdir()):
        raise ValueError("unsealed")
    return kit.Cut({n: (directory / n).read_bytes() for n in names}, ref["hashes"],
                   {k: tuples(v) for k, v in ref["rows"].items()})


def verify(ref):
    hashes = {n: kit.digest((state / n).read_bytes()) for n in kit.TABLES}
    assert hashes == ref["hashes"] and canonical(kit.rows(state)) == canonical(ref["rows"])
    os.chdir(state)
    actual = canonical(observe())
    assert actual == canonical(ref["observed"])
    print("read-result sha256:", sha256(actual.encode()).hexdigest())
    assert {n: kit.digest((state / n).read_bytes()) for n in kit.TABLES} == hashes


def deny(ref):
    """Reject into fresh quarantine dirs, never writing into good state."""
    for case in ("damaged", "missing", "wrong-version", "already-exists"):
        candidate = lab / ("candidate-" + case)
        shutil.copytree(backup, candidate)
        target = lab / ("quarantine-" + case)
        hashes = dict(ref["hashes"])
        dbpath = candidate / "registry.sqlite"
        expected = "unsealed"
        if case == "damaged":
            dbpath.write_bytes(dbpath.read_bytes()[:-1])
        elif case == "missing":
            dbpath.unlink()
        elif case == "wrong-version":
            with closing(sqlite3.connect(dbpath)) as db:
                db.execute("PRAGMA user_version=99")
                assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            # Reseal bytes deliberately: rejection must come from the
            # independently retained schema/row reference, not the byte hash.
            hashes[dbpath.name] = kit.digest(dbpath.read_bytes())
            expected = "conflict"
        else:
            target = state
        try:
            cut = cut_from(candidate, {**ref, "hashes": hashes})
            kit.restore(cut, target, cut.reference)
        except FileExistsError:
            assert case == "already-exists"
        except ValueError as exc:
            assert case != "already-exists" and str(exc) == expected
        else:
            raise AssertionError("accepted " + case)
        verify(ref)
        print(case, "refused; existing state unchanged")


def main(mode):
    if not __debug__ or not p.FIX.is_relative_to(repo) or Path(sys.prefix) != repo / ".venv":
        raise SystemExit("run from the checkout with its own .venv and assertions")
    if mode == "seed":
        return seed()
    ref = json.loads(evidence.read_text(encoding="utf-8"))
    if mode == "restore":
        cut = cut_from(backup, ref)
        assert kit.restore(cut, state, cut.reference)
    elif mode == "negative":
        return deny(ref)
    elif mode != "read":
        raise SystemExit("expected seed, restore, negative or read")
    verify(ref)
    for name, tables in kit.TABLES.items():
        print(name, ref["hashes"][name], {t: len(ref["rows"][t]) for t in tables})


if __name__ == "__main__":
    start = monotonic()
    main(*sys.argv[1:])
    print(sys.argv[1], "PASS", round(monotonic() - start, 3), "s")
