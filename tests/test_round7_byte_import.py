"""Round7 byte-import closure tests (consumer-pilot#320 follow-through)."""

import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
R7 = REPO_ROOT / "evidence/iteration2/round7"

HEX64 = re.compile(r"[0-9a-f]{64}")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def collect_refs(obj, out):
    if isinstance(obj, dict):
        ref = obj.get("reference") or obj.get("artifact_reference") or obj.get("path")
        sha = obj.get("sha256")
        if isinstance(ref, str) and isinstance(sha, str) and len(sha) == 64:
            out.add((ref, sha))
        for v in obj.values():
            collect_refs(v, out)
    elif isinstance(obj, list):
        for x in obj:
            collect_refs(x, out)


def lane_refs(lane):
    refs = set()
    for jf in sorted((R7 / lane).glob("*.json")):
        collect_refs(json.loads(jf.read_text(encoding="utf-8")), refs)
    return refs


def resolve(lane, ref):
    path = ref.replace("artifact://", "")
    for candidate in (R7 / lane / path, R7 / path, Path(path)):
        if candidate.is_file():
            return candidate
    return None


def test_byte_bearing_directories_present():
    for lane in ("naturalistic", "protection"):
        for sub in ("generation", "candidates", "inputs", "iteration2"):
            assert (R7 / lane / sub).is_dir(), f"{lane}/{sub} missing"
        assert any((R7 / lane / "generation/prompts").rglob("*"))


def test_all_file_references_verify_zero_missing_zero_mismatch():
    for lane in ("naturalistic", "protection"):
        refs = lane_refs(lane)
        assert len(refs) > 100, f"{lane} reference count suspiciously low: {len(refs)}"
        unresolved = []
        mismatches = []
        for ref, sha in refs:
            if ref.startswith("round7-freeze-input-sha256:"):
                continue  # synthetic commitment marker, not an artifact file
            hit = resolve(lane, ref)
            if hit is None:
                # directory references (vacuity/retention dirs) are not files; skip dir-shaped refs
                if (R7 / lane / ref.replace("artifact://", "")).is_dir():
                    continue
                unresolved.append(ref)
                continue
            if sha256(hit) != sha:
                mismatches.append(ref)
        assert not unresolved, f"{lane} unresolved: {unresolved[:3]}"
        assert not mismatches, f"{lane} mismatches: {mismatches[:3]}"


def test_chain_byte_reverification_residual_is_only_synthetic_marker():
    for lane in ("naturalistic", "protection"):
        chain = json.loads((R7 / "chain_assembly" / f"{lane}.chain.json").read_text(encoding="utf-8"))
        summary = chain["summary"]
        assert summary["byte_reverification_mismatches"] == 0
        assert summary["byte_reverification_absent"] <= 1, lane


def test_chain_closure_complete():
    nat = json.loads((R7 / "chain_assembly/naturalistic.chain.json").read_text(encoding="utf-8"))
    prot = json.loads((R7 / "chain_assembly/protection.chain.json").read_text(encoding="utf-8"))
    assert nat["generation_to_measurement_closure"]["referenced_in_measurement"] == 58
    assert prot["generation_to_measurement_closure"]["referenced_in_measurement"] == 29


def test_llm_request_id_remains_null_marker_gap():
    """The permanent residual: llm_request_id was never captured and stays an honest gap."""
    report = json.loads((R7 / "byte_import_verification.json").read_text(encoding="utf-8"))
    assert any("llm_request_id" in x for x in report["never_captured"])


def test_import_verification_report_schema():
    report = json.loads((R7 / "byte_import_verification.json").read_text(encoding="utf-8"))
    assert report["schema"] == "mumei-demo/round7-byte-import-verification@1"
    assert set(report["lanes"]) == {"naturalistic", "protection"}
