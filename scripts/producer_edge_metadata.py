"""Cross-check producer-declared edge-classification metadata on evidence packs.

Contract: mumei `docs/analysis/2026-12-03-producer-edge-metadata-contract.md`.
Producer metadata is `producer_declared` input whose entire value is semantic
drift detection: it can never upgrade or replace consumer-pinned edge
classifications, and consumers that implement no cross-check are unaffected.

The vocabulary is owned by the consumer taxonomy in
`scripts/evidence_edges.py` — this module imports it directly rather than
copying strings, so a taxonomy change is a single-file event. The strength
ordering is pinned by the design contract (section 5):
weakest-to-strongest `assumed_correspondence` < `producer_declared` <
`content_identity` < `finite_observation` < `translation_validation` <
`semantic_equality`; `unsupported`/`not_established` are terminal absence
classes, not strengths.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evidence_edges import EDGE_CLASSES  # noqa: E402

# Strength ordering per the design contract — do not reorder casually; the
# consumer mismatch matrix depends on it.
STRENGTH_ORDER = [
    "assumed_correspondence",
    "producer_declared",
    "content_identity",
    "finite_observation",
    "translation_validation",
    "semantic_equality",
]

def producer_metadata_taxonomy_version() -> str:
    """Content-derived taxonomy version pin, per the design contract (section 4.3).

    The pin is a sha256 digest over the sorted pipe-joined pinned vocabulary,
    so any taxonomy change is visible in the pin itself. It is a compatibility
    and drift pin only — never evidence, approval, business adequacy, or host
    semantic equivalence."""
    import hashlib

    digest = hashlib.sha256("|".join(sorted(EDGE_CLASSES)).encode("utf-8")).hexdigest()[:16]
    return f"consumer-taxonomy-sha256:{digest}"


TERMINAL_ABSENCE_CLASSES = ("unsupported", "not_established")


def validate_emitted_taxonomy_version(pack_path: Path) -> list[str]:
    """Validate a pack's emitted ``producer_metadata_taxonomy_version`` against the
    shared pinned vocabulary derivation. Absence is tolerated with no error (the
    field is additive-optional); a mismatch is a drift failure because the
    emission must be regenerated, never edited by hand."""
    try:
        pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, FileNotFoundError, OSError):
        return []  # unreadable packs are already fail-closed in the cross-check
    declared = pack.get("producer_metadata_taxonomy_version") if isinstance(pack, dict) else None
    if declared is None:
        return []
    if not isinstance(declared, str):
        return ["producer_metadata_taxonomy_version is not a string — malformed emission"]
    expected = producer_metadata_taxonomy_version()
    if declared != expected:
        return [f"producer_metadata_taxonomy_version drift: pack declares '{declared}' but pinned vocabulary derives '{expected}' — regenerate emission, never edit by hand"]
    return []


def crosscheck_producer_metadata(pack_path: Path, expected_classes: dict[str, str]) -> tuple[list[str], list[str]]:
    """Cross-check per-artifact ``producer_classification`` claims in *pack_path*.

    *expected_classes* maps artifact id to the strongest honest class the
    producer may claim for it. Verdicts follow the contract mismatch matrix:

    - same class: agree (pass)
    - strictly weaker claim: agree_conservative (pass with note)
    - strictly stronger claim: producer_overclaim (fail)
    - class outside the pinned vocabulary: unsupported (fail closed)
    - terminal absence class as a positive claim: invalid claim (fail)
    - absent claim: not_established (pass with note)
    - malformed metadata (unparseable pack, wrong types): malformed (fail closed)

    Returns (errors, notes)."""
    errors: list[str] = []
    notes: list[str] = []
    try:
        pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, FileNotFoundError, OSError) as exc:
        return [f"pack unreadable for metadata cross-check — malformed evidence fails closed: {exc}"], notes
    if not isinstance(pack, dict):
        return ["pack root is not an object — malformed metadata fails closed"], notes
    artifacts = pack.get("artifacts")
    if not isinstance(artifacts, list):
        return ["pack artifacts missing or not a list — malformed metadata fails closed"], notes
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            errors.append("artifact entry is not an object — malformed metadata fails closed")
            continue
        artifact_id = artifact.get("id")
        claim = artifact.get("producer_classification")
        if claim is None:
            notes.append(f"{artifact_id}: no producer_classification — metadata optional, absence is not_established")
            continue
        if not isinstance(claim, str):
            errors.append(f"{artifact_id}: producer_classification is not a string — malformed metadata fails closed")
            continue
        if claim not in EDGE_CLASSES:
            errors.append(f"{artifact_id}: producer_classification '{claim}' is outside the pinned vocabulary — unsupported, failing closed")
            continue
        if claim in TERMINAL_ABSENCE_CLASSES:
            errors.append(f"{artifact_id}: terminal absence class '{claim}' is not a meaningful producer claim for a committed artifact")
            continue
        expected = expected_classes.get(artifact_id)
        if expected is None:
            notes.append(f"{artifact_id}: no expectation defined — claim recorded but not cross-checked")
            continue
        if claim == expected:
            continue
        if STRENGTH_ORDER.index(claim) < STRENGTH_ORDER.index(expected):
            notes.append(f"{artifact_id}: producer claims weaker class '{claim}' than expected '{expected}' — agree_conservative")
        else:
            errors.append(f"{artifact_id}: producer_overclaim — claims '{claim}', stronger than honest expectation '{expected}'")
    return errors, notes
