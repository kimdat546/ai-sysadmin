"""Bounded local replay. Run from the repository root, without live inputs."""
import io
import json
import resource
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from time import perf_counter_ns, process_time_ns

PYTHON = [sys.executable, "-B", "-W", "error"]
REPEATS = 50
CASES = ("monitor", "capacity", "history")
MONITOR = ["fixtures/monitor.json", "--now", "2026-12-19T06:00:00Z"]
CAPACITY = ["--fixture", "fixtures/dashboard.json", "--evidence", "fixtures/capacity-limits.json",
            "--finance", "fixtures/capacity-finance.json", "--ram-decimal-gb", "4",
            "--minutes", "30", "--now", "2026-12-20T06:00:00Z"]


def peak_mib(usage):
    return usage.ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)


def check(case, output):
    if case == "monitor":
        ok = "4096/8192 MiB" in output and "còn lại 30" in output
    else:
        result = json.loads(output)
        ok = result["selected"] == "lab" and not result["executed"]
    if not ok:
        raise ValueError("unexpected fixture result")


def measure(case, directory):
    # Each worker has exactly one child, so CHILDREN gives that CLI's peak
    # and CPU including interpreter startup and teardown.
    module = "app.monitor" if case == "monitor" else "app.capacity"
    args = MONITOR if case == "monitor" else CAPACITY
    db = directory / "decisions.sqlite"
    if case == "history":
        args = [*args, "--history", str(db)]
    start = perf_counter_ns()
    output = subprocess.run([*PYTHON, "-m", module, *args], check=True, timeout=5,
                            capture_output=True, text=True).stdout
    elapsed = perf_counter_ns() - start
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    check(case, output)
    initial = db.stat().st_size if db.exists() else 0
    cold = dict(wall_ms=elapsed / 1e6, cpu_ms=1000 * (usage.ru_utime + usage.ru_stime),
                peak_mib=peak_mib(usage), db_bytes=initial)

    if case == "monitor":
        from app.monitor import main
    else:
        from app.capacity import main

    def once():
        with redirect_stdout(io.StringIO()) as stream:
            if main(args) not in (None, 0):
                raise ValueError("reader failed")
        return stream.getvalue()

    check(case, once())
    before = db.stat().st_size if db.exists() else 0
    start = perf_counter_ns()
    cpu = process_time_ns()
    for _ in range(REPEATS):
        output = once()
    cpu = process_time_ns() - cpu
    elapsed = perf_counter_ns() - start
    peak = peak_mib(resource.getrusage(resource.RUSAGE_SELF))
    check(case, output)
    after = db.stat().st_size if db.exists() else 0
    if case == "history":
        from app.advisor import read_history
        if len(read_history(db)) != REPEATS + 2:
            raise ValueError("missing receipt")
    return dict(case=case, cold=cold, repeats=REPEATS, wall_ms_each=elapsed / REPEATS / 1e6,
                cpu_ms_each=cpu / REPEATS / 1e6, worker_peak_mib=peak,
                db_bytes_before=before, db_bytes_after=after)


def run():
    if sys.platform not in ("linux", "darwin"):
        raise RuntimeError("unsupported RSS unit")
    if len(sys.argv) == 1:
        for case in CASES:
            subprocess.run([*PYTHON, "-m", "evaluations.reader_cost", case], check=True, timeout=10)
    elif len(sys.argv) == 2 and sys.argv[1] in CASES:
        root = Path(__file__).resolve().parents[1]
        local = root / ".local"
        if root != Path.cwd() or local.is_symlink():
            raise RuntimeError("expected project-local workspace")
        local.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=local) as scratch:
            print(json.dumps(measure(sys.argv[1], Path(scratch))))
    else:
        raise SystemExit(2)


if __name__ == "__main__":
    run()
