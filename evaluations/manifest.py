"""Audit sanitized metadata, never open held-out examples or train a model."""
import hashlib
import json
from typing import Literal

from pydantic import Field

from app.contracts import Slug, Strict, UtcTimestamp
from app.json_input import strict_json
from app.registry import MAX_BYTES


class Case(Strict):
    case_id: Slug
    family: Slug
    domain: Slug
    source_ref: Slug
    license_ref: Slug
    rights_review: Slug
    label_review: Slug
    verification: Literal["human", "rule", "test"]
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    label_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_at: UtcTimestamp
    split: Literal["train", "dev", "test"]


class Manifest(Strict):
    version: Slug
    cases: tuple[Case, ...] = Field(min_length=3, max_length=1000)


def audit(raw, *, rights, labels):
    """Review sets are independent, trusted references, never loaded from raw."""
    manifest = Manifest.model_validate_json(strict_json(raw, max_bytes=MAX_BYTES))
    times = {name: [] for name in ("train", "dev", "test")}
    ids, inputs, families = set(), set(), {}
    for case in manifest.cases:
        if case.case_id in ids or case.input_sha256 in inputs:
            raise ValueError("duplicate id or content")
        ids.add(case.case_id)
        inputs.add(case.input_sha256)
        if families.setdefault(case.family, case.split) != case.split:
            raise ValueError("family leakage")
        if (case.source_ref, case.license_ref, case.input_sha256, case.rights_review) not in rights:
            raise ValueError("missing rights evidence")
        if (case.input_sha256, case.label_sha256, case.verification, case.label_review) not in labels:
            raise ValueError("missing label evidence")
        times[case.split].append(case.observed_at)
    if not all(times.values()) or not (
        max(times["train"]) < min(times["dev"]) and max(times["dev"]) < min(times["test"])
    ):
        raise ValueError("missing or overlapping split")
    data = json.dumps(manifest.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return dict(version=manifest.version, digest=hashlib.sha256(data.encode()).hexdigest(),
                counts={k: len(v) for k, v in times.items()}, training_authorized=False)


class Candidate(Strict):
    """Metadata for a proposed classifier, no artifact loading or promotion."""
    version: Slug
    rollback_version: Slug
    dataset_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    artifact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    code_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    hardware_ref: Slug
    parameters_ref: Slug
    evaluation_ref: Slug
    baseline_correct: int = Field(ge=0, le=1000)
    candidate_correct: int = Field(ge=0, le=1000)
    evaluated: int = Field(gt=0, le=1000)


def compare(candidate, *, manifest, current_version, artifact_sha256):
    if (candidate.version == current_version or candidate.rollback_version != current_version
            or candidate.artifact_digest != artifact_sha256
            or candidate.dataset_digest != manifest["digest"]
            or candidate.evaluated != manifest["counts"]["test"]
            or max(candidate.baseline_correct, candidate.candidate_correct) > candidate.evaluated):
        raise ValueError("inconsistent model card")
    delta = candidate.candidate_correct - candidate.baseline_correct
    return {"correct_delta": delta, "decision": "review" if delta > 0 else "retain",
            "active": current_version, "promoted": False}
