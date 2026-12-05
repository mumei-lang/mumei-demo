"""Iteration-2 generation policy / evidence package validation machinery.

Validates `mumei-demo.iteration2-generation-policy/v0` policy documents and
`mumei-demo.iteration2-generation-evidence/v0` evidence packages as fail-closed
shape evidence. This module never generates candidates, never executes an LLM,
and never observes or adjusts measurement outcomes.

Trust boundaries (verbatim, never paraphrased): everything in these artifacts
is a producer declaration until an independent consumer re-checks digests
against real bytes. The policy document binds intentions; the evidence package
binds workspace/access claims. Neither proves that generation was honest —
digest chains verify byte integrity only. Optional timestamped-commitment
references (sigsum/TSA) are opaque references here: presence is never a
verified-authenticity claim in this lane.

Secrets are structurally prohibited: any key or value fragment resembling a
credential (token/key/secret/password/auth) fails closed. A generation policy
never needs credentials in evidence form.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

POLICY_SCHEMA = "mumei-demo.iteration2-generation-policy/v0"
EVIDENCE_SCHEMA = "mumei-demo.iteration2-generation-evidence/v0"

# verbatim pinned boundary text — changing these strings is a schema change
POLICY_LLM_BOUNDARY = (
    "live LLM output is untrusted draft bytes: model identity, prompt digests, and decode "
    "parameters pin what was declared, never the quality, honesty, or correctness of the output"
)
POLICY_UNIFORM_BLIND_DECLARATION = (
    "uniform-blind generation: no iteration-1 outcome knowledge is used for any row, "
    "including visible/training rows; visibility partitioning is trivially satisfied"
)
POLICY_COHORT_INDEPENDENCE_DECLARATION = (
    "candidates are generated per defect-row without consulting cohort assignment; "
    "assignment is a pure function of defect ids applied after generation completes"
)
EVIDENCE_TRUST_BOUNDARY = (
    "workspace manifest completeness, access log completeness, and declared timestamps are "
    "producer declarations, not machine-verified; digest chains verify byte integrity only; "
    "optional timestamped-commitment references are opaque here — their authenticity is never "
    "verified in this lane and presence is never a verified claim"
)

REQUIRED_FORBIDDEN_INPUTS = [
    "iteration-1 outcome fields for any row",
    "iteration-2 evaluation plan or cohort assignments",
    "decision table contents or classification feedback",
    "any prior measurement artifacts",
]
REQUIRED_INPUTS_ALLOWLIST = [
    "original benchmark defect metadata",
    "baseline contract text",
    "reference port signatures",
    "defect-agnostic strengthening principles",
]

_SECRET_LOOKING = re.compile(r"(?i)(token|secret|password|api[-_]?key|credential|bearer|authorization)")


def _sha256(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _exact_keys(obj, expected: set, path: str, problems: list) -> bool:
    if not isinstance(obj, dict):
        problems.append(f"{path}: expected object")
        return False
    keys = set(obj)
    if keys != expected:
        problems.append(f"{path}: exact keys violation — missing={sorted(expected - keys)} unexpected={sorted(keys - expected)}")
        return False
    return True


def _scan_secrets(obj, path: str, problems: list) -> None:
    """Fail closed on any key or string value fragment resembling a credential —
    a generation policy never needs credentials in evidence form."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(key, str) and _SECRET_LOOKING.search(key):
                problems.append(f"{path}: secret-looking key {key!r} prohibited — evidence never carries credentials")
            _scan_secrets(value, f"{path}.{key}", problems)
    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            _scan_secrets(item, f"{path}[{index}]", problems)
    elif isinstance(obj, str) and len(obj) > 20 and _SECRET_LOOKING.search(obj):
        problems.append(f"{path}: secret-looking string value prohibited")


def _scan_floats(obj, path: str, problems: list) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            _scan_floats(value, f"{path}.{key}", problems)
    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            _scan_floats(item, f"{path}[{index}]", problems)
    elif isinstance(obj, float):
        problems.append(f"{path}: floats prohibited — canonicalization requires implementation-independent representation")


def validate_generation_policy(policy: object) -> list:
    problems: list = []
    expected = {
        "schema_version", "policy_id", "inputs_allowlist", "forbidden_inputs",
        "uniform_blind_declaration", "cohort_independence_declaration",
        "llm_identity", "output_artifact_rule", "candidate_artifact_format",
        "llm_output_boundary",
    }
    # compatible optional addition (schema versioning rules): guidance_variant
    # records the round-7 lane identity — protection carries the R3 copy
    # prohibition, naturalistic does not. absent in pre-round-7 policies.
    optional = {"guidance_variant"}
    if not isinstance(policy, dict) or not set(policy) <= expected | optional or not expected <= set(policy):
        keys = set(policy) if isinstance(policy, dict) else set()
        problems.append(f"policy: exact keys violation — missing={sorted(expected - keys)} unexpected={sorted(keys - expected - optional)}")
        return problems
    assert isinstance(policy, dict)
    if "guidance_variant" in policy and policy["guidance_variant"] not in ("protection", "naturalistic"):
        problems.append("policy.guidance_variant: must be exactly protection or naturalistic — lane identity is closed-set")
    if policy["schema_version"] != POLICY_SCHEMA:
        problems.append("policy.schema_version: unknown schema")
    if not isinstance(policy["policy_id"], str) or not policy["policy_id"]:
        problems.append("policy.policy_id: required non-empty string")

    allowlist = policy["inputs_allowlist"]
    if not isinstance(allowlist, list) or not allowlist or not all(isinstance(i, str) and i for i in allowlist):
        problems.append("policy.inputs_allowlist: required non-empty array of strings")
    else:
        for required in REQUIRED_INPUTS_ALLOWLIST:
            if required not in allowlist:
                problems.append(f"policy.inputs_allowlist: missing required verbatim input {required!r}")

    forbidden = policy["forbidden_inputs"]
    if not isinstance(forbidden, list) or not all(isinstance(i, str) and i for i in forbidden):
        problems.append("policy.forbidden_inputs: required array of strings")
    else:
        for required in REQUIRED_FORBIDDEN_INPUTS:
            if required not in forbidden:
                problems.append(f"policy.forbidden_inputs: missing required verbatim forbidden input {required!r}")
        if len(forbidden) != len(set(forbidden)):
            problems.append("policy.forbidden_inputs: duplicates prohibited")
    # contradiction guard: forbidden concepts must never appear in the allowlist.
    # detection is limited to clear verbatim/near-verbatim phrasings — paraphrase
    # evasion is undetectable, and that limit is part of the trust boundary.
    if isinstance(allowlist, list):
        forbidden_concepts = (
            "iteration-1 outcome", "iteration-2 evaluation plan", "cohort assignment",
            "cohort", "measurement", "decision table", "classification feedback",
        )
        for item in allowlist:
            lowered = str(item).lower()
            for concept in forbidden_concepts:
                if concept in lowered:
                    problems.append(f"policy.inputs_allowlist: forbidden concept {concept!r} in allowlist item {item!r} — contradicts forbidden_inputs declarations")
                    break

    if policy["uniform_blind_declaration"] != POLICY_UNIFORM_BLIND_DECLARATION:
        problems.append("policy.uniform_blind_declaration: must match the pinned verbatim uniform-blind declaration")
    if policy["cohort_independence_declaration"] != POLICY_COHORT_INDEPENDENCE_DECLARATION:
        problems.append("policy.cohort_independence_declaration: must match the pinned verbatim cohort-independence declaration")

    llm = policy["llm_identity"]
    if _exact_keys(llm, {"provider", "model", "prompt_template_sha256", "decode_parameters"}, "policy.llm_identity", problems):
        assert isinstance(llm, dict)
        if not isinstance(llm["provider"], str) or not llm["provider"]:
            problems.append("policy.llm_identity.provider: required non-empty string")
        if not isinstance(llm["model"], str) or not llm["model"]:
            problems.append("policy.llm_identity.model: required non-empty string")
        if not _sha256(llm["prompt_template_sha256"]):
            problems.append("policy.llm_identity.prompt_template_sha256: malformed sha256 — the prompt template bytes must be digest-pinned")
        decode = llm["decode_parameters"]
        if not isinstance(decode, dict) or not decode:
            problems.append("policy.llm_identity.decode_parameters: required non-empty object (seed/temperature declarations)")
        elif not all(isinstance(k, str) and isinstance(v, (str, int, bool)) for k, v in decode.items()):
            problems.append("policy.llm_identity.decode_parameters: values must be strings, integers, or booleans — canonicalization-safe scalars only")

    rule = policy["output_artifact_rule"]
    if _exact_keys(rule, {"artifact_format", "digest_algorithm", "per_row_artifacts"}, "policy.output_artifact_rule", problems):
        assert isinstance(rule, dict)
        if rule["artifact_format"] != "mumei-demo.iteration2-candidate/v1":
            problems.append("policy.output_artifact_rule.artifact_format: must pin iteration2-candidate/v1 — the candidate artifact format is fixed by policy, the manifest schema itself is unchanged")
        if rule["digest_algorithm"] != "sha256":
            problems.append("policy.output_artifact_rule.digest_algorithm: must be sha256")
        if rule["per_row_artifacts"] is not True:
            problems.append("policy.output_artifact_rule.per_row_artifacts: must be true — generation is per cohort key, byte reuse is recorded never forced")

    if policy["candidate_artifact_format"] != "mumei-demo.iteration2-candidate/v1":
        problems.append("policy.candidate_artifact_format: must be exactly mumei-demo.iteration2-candidate/v1")
    if policy["llm_output_boundary"] != POLICY_LLM_BOUNDARY:
        problems.append("policy.llm_output_boundary: must match the pinned verbatim untrusted-draft-bytes boundary")

    _scan_secrets(policy, "policy", problems)
    _scan_floats(policy, "policy", problems)
    return problems


def validate_generation_evidence(evidence: object) -> list:
    problems: list = []
    expected = {
        "schema_version", "policy_document", "workspace_manifest", "access_log",
        "completion_declaration", "trust_boundary", "timestamped_commitment", "row_artifact_chain",
    }
    if not _exact_keys(evidence, expected, "evidence", problems):
        return problems
    assert isinstance(evidence, dict)
    if evidence["schema_version"] != EVIDENCE_SCHEMA:
        problems.append("evidence.schema_version: unknown schema")

    policy_ref = evidence["policy_document"]
    if _exact_keys(policy_ref, {"reference", "sha256"}, "evidence.policy_document", problems):
        assert isinstance(policy_ref, dict)
        if not isinstance(policy_ref["reference"], str) or not policy_ref["reference"]:
            problems.append("evidence.policy_document.reference: required non-empty string")
        if not _sha256(policy_ref["sha256"]):
            problems.append("evidence.policy_document.sha256: malformed sha256 — the policy document must be digest-pinned")

    workspace = evidence["workspace_manifest"]
    if not isinstance(workspace, list):
        problems.append("evidence.workspace_manifest: array required — empty array is a declaration of an empty workspace")
    else:
        seen_paths: set = set()
        for index, entry in enumerate(workspace):
            epath = f"evidence.workspace_manifest[{index}]"
            if not _exact_keys(entry, {"path", "sha256", "byte_count"}, epath, problems):
                continue
            assert isinstance(entry, dict)
            p = entry["path"]
            if not isinstance(p, str) or not p:
                problems.append(f"{epath}.path: required non-empty string")
            elif p.startswith("/") or p.startswith("~") or "\\" in p:
                problems.append(f"{epath}.path: absolute paths prohibited — repo-relative paths only")
            elif any(part == ".." for part in p.split("/")):
                problems.append(f"{epath}.path: path traversal prohibited — workspace evidence must stay inside the workspace")
            elif p in seen_paths:
                problems.append(f"{epath}.path: duplicate path {p!r}")
            else:
                seen_paths.add(p)
            if not _sha256(entry["sha256"]):
                problems.append(f"{epath}.sha256: malformed sha256")
            bc = entry["byte_count"]
            if not isinstance(bc, int) or isinstance(bc, bool) or bc < 0:
                problems.append(f"{epath}.byte_count: must be non-negative integer")

    log = evidence["access_log"]
    if not isinstance(log, list):
        problems.append("evidence.access_log: array required — empty array is a declaration of no access")
    else:
        for index, entry in enumerate(log):
            epath = f"evidence.access_log[{index}]"
            if not _exact_keys(entry, {"artifact_reference", "artifact_sha256", "declared_purpose"}, epath, problems):
                continue
            assert isinstance(entry, dict)
            if not isinstance(entry["artifact_reference"], str) or not entry["artifact_reference"]:
                problems.append(f"{epath}.artifact_reference: required non-empty string")
            if not _sha256(entry["artifact_sha256"]):
                problems.append(f"{epath}.artifact_sha256: malformed sha256")
            if not isinstance(entry["declared_purpose"], str) or not entry["declared_purpose"]:
                problems.append(f"{epath}.declared_purpose: required non-empty declared string")
            ref = entry.get("artifact_reference", "")
            purpose = entry.get("declared_purpose", "")
            haystack = f"{ref} {purpose}".lower()
            if "iteration-2" in haystack and ("outcome" in haystack or "report" in haystack):
                problems.append(f"{epath}: generation must never access iteration-2 outcomes or reports — forbidden input violation")
            if "cohort" in haystack and "assignment" in haystack:
                problems.append(f"{epath}: generation must never access cohort assignments — cohort-independence violation")

    completion = evidence["completion_declaration"]
    if _exact_keys(completion, {"declared_timestamp", "candidate_manifest_digest", "actor_identity"}, "evidence.completion_declaration", problems):
        assert isinstance(completion, dict)
        if not isinstance(completion["declared_timestamp"], str) or not completion["declared_timestamp"]:
            problems.append("evidence.completion_declaration.declared_timestamp: required non-empty declared string — never machine-verified")
        if not _sha256(completion["candidate_manifest_digest"]):
            problems.append("evidence.completion_declaration.candidate_manifest_digest: malformed sha256 — must bind the emitted candidate manifest")
        if not isinstance(completion["actor_identity"], str) or not completion["actor_identity"]:
            problems.append("evidence.completion_declaration.actor_identity: required non-empty declared string")

    chain = evidence["row_artifact_chain"]
    if not isinstance(chain, list):
        problems.append("evidence.row_artifact_chain: array required — empty array declares no rows generated")
    else:
        chain_keys = {"cohort_key", "prompt_reference", "prompt_sha256", "draft_reference", "draft_sha256", "candidate_reference", "candidate_sha256"}
        seen_chain = set()
        for index, entry in enumerate(chain):
            epath = f"evidence.row_artifact_chain[{index}]"
            if not _exact_keys(entry, chain_keys, epath, problems):
                continue
            assert isinstance(entry, dict)
            ck = entry["cohort_key"]
            if not isinstance(ck, dict) or set(ck) != {"id", "run"} or not isinstance(ck.get("id"), str) or not isinstance(ck.get("run"), int):
                problems.append(f"{epath}.cohort_key: malformed")
            else:
                rendered = f"{ck['id']}/run{ck['run']}"
                if rendered in seen_chain:
                    problems.append(f"{epath}.cohort_key: duplicate {rendered}")
                seen_chain.add(rendered)
            for field in ("prompt_reference", "draft_reference", "candidate_reference"):
                value = entry[field]
                if not isinstance(value, str) or not value or value.startswith("/") or ".." in value.split("/"):
                    problems.append(f"{epath}.{field}: repo-relative non-empty reference required")
            for field in ("prompt_sha256", "draft_sha256", "candidate_sha256"):
                if not _sha256(entry[field]):
                    problems.append(f"{epath}.{field}: malformed sha256")
            if isinstance(entry.get("candidate_sha256"), str) and isinstance(entry.get("draft_sha256"), str):
                # draft is the raw provider output; candidate is its normalized form — digests may
                # legitimately differ (normalization) or coincide (already-canonical drafts).
                pass

    if evidence["trust_boundary"] != EVIDENCE_TRUST_BOUNDARY:
        problems.append("evidence.trust_boundary: must match the pinned verbatim trust boundary")

    commitment = evidence["timestamped_commitment"]
    if commitment is not None:
        if not isinstance(commitment, dict):
            problems.append("evidence.timestamped_commitment: null or object required")
        elif _exact_keys(commitment, {"kind", "reference", "note"}, "evidence.timestamped_commitment", problems):
            if commitment["kind"] not in ("sigsum", "tsa", "other"):
                problems.append("evidence.timestamped_commitment.kind: must be sigsum, tsa, or other")
            if not isinstance(commitment["reference"], str) or not commitment["reference"]:
                problems.append("evidence.timestamped_commitment.reference: required non-empty string")
            if not isinstance(commitment["note"], str):
                problems.append("evidence.timestamped_commitment.note: string required")
            else:
                note = commitment["note"].lower()
                if "verified" in note and ("authentic" in note or "proves" in note or "verified timestamp" in note):
                    problems.append(
                        "evidence.timestamped_commitment.note: must never claim verified authenticity — "
                        "timestamped-commitment references are opaque in this lane, consumer re-verification is a separate concern"
                    )

    _scan_secrets(evidence, "evidence", problems)
    _scan_floats(evidence, "evidence", problems)
    return problems


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _reject_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON object key {key!r} — rejected fail closed")
        obj[key] = value
    return obj


def _load_json(path: str):
    return json.loads(Path(path).read_text(), object_pairs_hook=_reject_duplicate_keys)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="iteration-2 generation policy / evidence package validator")
    parser.add_argument("--policy", help="path to a generation policy document JSON")
    parser.add_argument("--evidence", help="path to a generation evidence package JSON")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if not args.policy and not args.evidence:
        print("error: at least one of --policy or --evidence is required", file=sys.stderr)
        return 2
    problems: list = []
    try:
        policy = None
        policy_bytes = None
        evidence = None
        if args.policy:
            policy_bytes = Path(args.policy).read_bytes()
            policy = json.loads(policy_bytes.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
            problems.extend(validate_generation_policy(policy))
        if args.evidence:
            evidence = _load_json(args.evidence)
            problems.extend(validate_generation_evidence(evidence))
        # digest chain: the evidence package's policy_document pin binds the raw
        # policy file bytes (sha256 of the exact bytes, never canonical re-serialization)
        if policy_bytes is not None and isinstance(evidence, dict) and isinstance(evidence.get("policy_document"), dict):
            import hashlib
            actual = hashlib.sha256(policy_bytes).hexdigest()
            pinned = evidence["policy_document"].get("sha256")
            if _sha256(pinned) and actual != pinned:
                problems.append("cross: evidence policy_document.sha256 does not match the raw policy file bytes — digest chain broken")
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print("PASS: iteration-2 generation policy/evidence validation clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
