"""Deterministic, in-memory packaging of reviewed public inputs for the Linux drill.

The controller verifies app/fixture bytes against Git and pins the returned ZIPs
and flat wheels outside the guest filesystem. Never patch a checkout or a DB.
"""
from io import BytesIO
from zipfile import ZipFile, ZipInfo


def archive(entries):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as output:
        for name, body in sorted(entries.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            output.writestr(entry, body)
    return buffer.getvalue()


def packages(public_files, hook):
    good = {k: v for k, v in public_files.items() if k.startswith(("app/", "fixtures/"))}
    api = good["app/api.py"]
    health = 'return {"status": "ok", "execution_enabled": False}'
    if api.count(health) != 1:
        raise ValueError("review the health endpoint")
    bad = api.replace(health, 'raise HTTPException(503, "fixture fault")')
    compile(bad, "api.py", "exec")
    return {
        "good.zip": archive(good),
        "fault.zip": archive({**good, "app/api.py": bad}),
        "probe.zip": archive({"release_probe.py": public_files["tests/release_probe.py"],
                              "sitecustomize.py": hook}),
    }
