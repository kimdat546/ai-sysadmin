"""Read-only E480 diagnostic. Ship only the checks, never the transfer runner."""
import inspect
import json
import subprocess as sp
from time import monotonic, sleep

from evaluations import e480 as e, e480_transfer as t


def window(seconds, base=None):
    start = monotonic()
    first = e.sample()
    if base is None:
        base = first
    for i in range(seconds + 1):
        if i:
            # Absolute schedule avoids accumulating probe and sampling times.
            target = min(i, 299.95)
            sleep(max(0, start + target - monotonic()))
        if monotonic() - start >= 300:
            raise TimeoutError("idle deadline")
        s = e.sample() if i else first
        row = dict(seconds=round(monotonic()-start, 4), sample=s,
                   delta={k: s[k]-base[k] for k in ("swap", "pswpin", "pswpout", "pressure")})
        try:
            e.guard(base, s, 0, 0, 0, True)
        except RuntimeError as exc:
            row["stop"] = exc.args[0]
            row["conditions"] = exc.args[1] if exc.args[0] == "memory" else []
            if s["psi"][2] != 0:
                row["conditions"].append("memory_some_avg10")
            raise
        finally:
            print(json.dumps(row), flush=True)
        if i % 10 == 0 and i < 300:
            e.health()
            print("probes ok", flush=True)
    if seconds == 300:
        sleep(max(0, start + 300 - monotonic()))
    print("complete", seconds, flush=True)
    return base


def script(recovery_only):
    checks = (e.sample, e.guard, e.timed_probe, e.health, t.report, t.lock_host, window)
    return """import fcntl, json, os, subprocess as sp, sys
from pathlib import Path
from time import monotonic, sleep
e = sys.modules[__name__]
""" + "\n".join(map(inspect.getsource, checks)) + """
lock = lock_host()
base = window(10)
""" + ("" if recovery_only else "window(300, base)\n")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] not in (["recover"], ["check-idle"]):
        sys.exit("choose recover or check-idle")
    sp.run(t.SSH + ["cd ai-sysadmin/.local/e480 && exec python3 -IBu -"],
           input=script(sys.argv[1] == "recover").encode(), check=True)
