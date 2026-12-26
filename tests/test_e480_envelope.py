"""Offline counterfactuals only. No runner, host inspection or launch decision."""
from dataclasses import dataclass, replace
from fractions import Fraction

import pytest


@dataclass(frozen=True)
class Domain:
    quota: int
    period: int
    memory: int
    swap: int = 0
    burst: int = 0


@dataclass(frozen=True)
class Root:
    # A trusted launch boundary for an entire subtree, including fork/exec.
    domain: str
    mask: tuple[int, ...]
    deny_setaffinity: bool = True
    confined_from_start: bool = True
    immutable: bool = True
    tasks_max: int | None = None


# Logical roles, including separately launched helpers. A role can cover
# multiple processes. The inference leaf contains only the worker.
ROLES = {"ssh_setup", "ssh_transport", "monitor", "http", "dns", "transfer",
         "hash", "pacer", "worker", "cleanup"}


def fits(domains, roots):
    """Disjoint top-level budgets. Count each once, even across phases."""
    if set(roots) != ROLES or {r.domain for r in roots.values()} != set(domains):
        return False
    cpu = Fraction()
    memory = 0
    for d in domains.values():
        if any(type(v) is not int or v <= 0 for v in (d.quota, d.period, d.memory)):
            return False
        if type(d.swap) is not int or d.swap != 0 or type(d.burst) is not int or d.burst != 0:
            return False
        cpu += Fraction(d.quota, d.period)
        memory += d.memory
    if cpu > 1 or memory > 2**31:
        return False
    worker = roots["worker"]
    if type(worker.tasks_max) is not int or worker.tasks_max != 1:
        return False
    for root in roots.values():
        if (root.confined_from_start is not True or root.immutable is not True
                or root.deny_setaffinity is not True or len(root.mask) != 1
                or type(root.mask[0]) is not int or not 0 <= root.mask[0] < 8
                or root.mask != worker.mask):
            return False
    return True


@pytest.fixture
def bounded():
    domains = {"job": Domain(100000, 100000, 2**31)}
    roots = {role: Root("job", (3,)) for role in ROLES}
    roots["worker"] = replace(roots["worker"], tasks_max=1)
    return domains, roots


@pytest.mark.parametrize("role", sorted(ROLES))
def test_every_role_needs_lifetime_controls(bounded, role):
    domains, roots = bounded
    assert fits(domains, roots)
    for change in (dict(mask=(0,)), dict(mask=(3, 4)), dict(deny_setaffinity=False),
                   dict(confined_from_start=False), dict(immutable=None)):
        assert not fits(domains, roots | {role: replace(roots[role], **change)})
    del roots[role]
    assert not fits(domains, roots)


@pytest.mark.parametrize("limit", [None, 2, True])
def test_single_cpu_does_not_limit_threads(bounded, limit):
    domains, roots = bounded
    roots["worker"] = replace(roots["worker"], tasks_max=limit)
    assert not fits(domains, roots)


@pytest.mark.parametrize("change", [dict(memory=None), dict(memory=2**31 + 1),
                                    dict(swap=1), dict(swap=None), dict(burst=1),
                                    dict(quota="max"), dict(period=0), dict(quota=100001)])
def test_hard_caps(bounded, change):
    domains, roots = bounded
    assert not fits({"job": replace(domains["job"], **change)}, roots)


def test_separate_transport_consumes_both_budgets(bounded):
    domains, roots = bounded
    for role in ("ssh_setup", "ssh_transport"):
        roots[role] = replace(roots[role], domain="transport")
    assert not fits(domains, roots)
    domains["transport"] = Domain(10000, 100000, 128 << 20)
    assert not fits(domains, roots)
    job = Domain(90000, 100000, 1920 << 20)
    domains["job"] = job
    assert fits(domains, roots)
    for change in (dict(memory=job.memory + 1), dict(quota=job.quota + 1)):
        assert not fits(domains | {"job": replace(job, **change)}, roots)
