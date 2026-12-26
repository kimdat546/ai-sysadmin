"""Check direct requirements and target pins without resolving over the network."""
import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("target,minor", [("linux-py313", 13)] + [
    ("macos-arm64", n) for n in range(11, 16)
])
def test_lock_pins(target, minor):
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    project = config["project"]
    pins = {}
    for line in (ROOT / f"requirements-{target}.lock").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        spec, digest = line.split(" --hash=sha256:")
        assert re.fullmatch("[0-9a-f]{64}", digest)
        req = Requirement(spec)
        if req.marker and not req.marker.evaluate({"python_version": f"3.{minor}"}):
            continue
        name = canonicalize_name(req.name)
        assert name not in pins and re.fullmatch(r"==[0-9.]+", str(req.specifier))
        pins[name] = str(req.specifier)[2:]
    for spec in project["dependencies"] + project["optional-dependencies"]["test"]:
        req = Requirement(spec)
        assert pins[canonicalize_name(req.name)] in req.specifier
    if target == "linux-py313":
        constraints = dict(line.split("==") for line in
                           (ROOT / "constraints-py313.txt").read_text().splitlines() if "==" in line)
        assert constraints.pop("setuptools") in Requirement(config["build-system"]["requires"][0]).specifier
        assert pins == constraints
