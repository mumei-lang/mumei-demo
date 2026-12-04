"""Iteration-2 measurement manifest / invalidation record validation machinery.

Validates `mumei-demo.iteration2-measurement-manifest/v0` completion/access
manifests and `mumei-demo.iteration2-invalidation-record/v0` invalidation
records as fail-closed shape/digest evidence. This module never executes
measurement, never observes or adjusts real outcomes, and never generates
candidates. It is a separate concern from the freeze-plan generator and the
v2 plan/report schema validators — the schemas here cover the measurement
operational boundary: who ran what, what was accessed, and whether any
invalidation event occurred.

Wholesale demotion semantics (frozen design principle): a single valid
invalidation record bound to a plan digest demotes EVERY outcome bound to
that plan digest to not_established. Cohort-level or row-level salvage is
structurally impossible — invalidation_effect is the single pinned value
"entire_measurement" and salvage_performed must be false. Report bytes may
remain in a bundle as preserved evidence, but they never become verified.

Trust boundaries are pinned verbatim in the schemas: actor_identity and
declared_timestamp are producer declarations, never machine-verified. Digest
chains verify byte integrity only — never the truth of a declaration, the
time, or the identity. Access log omissions are undetectable; the log's
completeness is a producer declaration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

MANIFEST_SCHEMA = "mumei-demo.iteration2-measurement-manifest/v0"
INVALIDATION_RECORD_SCHEMA = "mumei-demo.iteration2-invalidation-record/v0"

COHORT_NAMES = ("training", "confirmatory", "held_out", "auxiliary")
COHORT_SCOPES = {"training", "confirmatory", "held_out", "auxiliary", "all"}
ACCESS_PHASES = {"pre_measurement", "measurement", "post_measurement"}

# verbatim pinned trust-boundary text — changing these strings is a schema change
MANIFEST_TRUST_BOUNDARY = (
    "actor_identity, declared_timestamp, executor_identity declarations, and "
    "artifact_access_log completeness and access_phase declarations are producer declarations, "
    "not machine-verified; "
    "digest chains verify byte integrity only — never the truth of a declaration, "
    "the time, or the identity; access log omissions are undetectable; "
    "a measurement-phase declaration is honest only because pre-measurement access "
    "would be a self-defeating false declaration pinned in a permanent artifact"
)
RECORD_TRUST_BOUNDARY = (
    "actor_identity and declared_timestamp are producer declarations, not machine-verified; "
    "digest chains verify byte integrity only — never the truth of the declaration, the time, "
    "or the identity; trigger_scope records where the invalidation was detected, never its "
    "effect scope — the effect is always the entire measurement"
)
COMPLETION_DECLARATION = (
    "measurement completion is declared for the cohorts_measured only; "
    "absence of this manifest means measurement is not complete and no outcomes are evidence"
)
PINNED_PIN_DECLARATION = (
    "binary identity is pinned by sha256 digest — the executing binary bytes are byte-identical "
    "to the pinned digest; anything else is a declaration"
)
UNPINNED_PIN_DECLARATION = (
    "binary identity is honestly declared unpinned: the executing binary was not digest-pinned, "
    "and measurement outcomes are executor-identity-unverifiable — binary_version and source_commit "
    "remain producer declarations only"
)

INVALIDATION_EFFECT = "entire_measurement"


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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# invalidation record v0
# ---------------------------------------------------------------------------

def validate_invalidation_record(record: object) -> list:
    problems: list = []
    expected = {
        "schema_version", "evaluation_plan_digest", "trigger_verbatim", "trigger_source",
        "trigger_scope", "invalidation_effect", "evidence_reference",
        "actor_identity", "declared_timestamp", "trust_boundary", "salvage_performed",
    }
    if not _exact_keys(record, expected, "record", problems):
        return problems
    assert isinstance(record, dict)
    if record["schema_version"] != INVALIDATION_RECORD_SCHEMA:
        problems.append("record.schema_version: unknown schema")
    if not _sha256(record["evaluation_plan_digest"]):
        problems.append("record.evaluation_plan_digest: malformed sha256 — must bind the frozen plan")
    if not isinstance(record["trigger_verbatim"], str) or not record["trigger_verbatim"]:
        problems.append("record.trigger_verbatim: required non-empty string — verbatim quote of the plan invalidation rule")
    if not isinstance(record["trigger_source"], str) or not record["trigger_source"]:
        problems.append("record.trigger_source: required non-empty declared string")

    scope = record["trigger_scope"]
    if _exact_keys(scope, {"cohorts", "entire_measurement"}, "record.trigger_scope", problems):
        assert isinstance(scope, dict)
        cohorts = scope["cohorts"]
        if not isinstance(cohorts, list) or not cohorts:
            problems.append("record.trigger_scope.cohorts: required non-empty array")
        elif not all(c in COHORT_NAMES for c in cohorts) or len(set(cohorts)) != len(cohorts):
            problems.append(f"record.trigger_scope.cohorts: must be unique members of {sorted(COHORT_NAMES)}")
        else:
            covers_all = set(cohorts) == set(COHORT_NAMES)
            if scope["entire_measurement"] is not True and scope["entire_measurement"] is not False:
                problems.append("record.trigger_scope.entire_measurement: boolean required")
            elif scope["entire_measurement"] != covers_all:
                problems.append(
                    "record.trigger_scope: entire_measurement must exactly reflect whether cohorts covers all cohorts — "
                    "detection position is recorded honestly, never narrowed to hide spread"
                )

    if record["invalidation_effect"] != INVALIDATION_EFFECT:
        problems.append(
            "record.invalidation_effect: must be exactly 'entire_measurement' — wholesale demotion, "
            "cohort-level or row-level invalidation is structurally impossible"
        )
    if record["salvage_performed"] is not False:
        problems.append("record.salvage_performed: must be false — partial salvage is prohibited")

    evidence = record["evidence_reference"]
    if _exact_keys(evidence, {"reference", "sha256"}, "record.evidence_reference", problems):
        assert isinstance(evidence, dict)
        if not isinstance(evidence["reference"], str) or not evidence["reference"]:
            problems.append("record.evidence_reference.reference: required non-empty string")
        if not _sha256(evidence["sha256"]):
            problems.append("record.evidence_reference.sha256: malformed sha256 — evidence artifact must be digest-pinned")

    if not isinstance(record["actor_identity"], str) or not record["actor_identity"]:
        problems.append("record.actor_identity: required non-empty declared string")
    if not isinstance(record["declared_timestamp"], str) or not record["declared_timestamp"]:
        problems.append("record.declared_timestamp: required non-empty declared string — never machine-verified")
    if record["trust_boundary"] != RECORD_TRUST_BOUNDARY:
        problems.append("record.trust_boundary: must match the pinned verbatim trust boundary")
    return problems


# ---------------------------------------------------------------------------
# measurement manifest v0
# ---------------------------------------------------------------------------

def validate_measurement_manifest(manifest: object) -> list:
    problems: list = []
    expected = {
        "schema_version", "evaluation_plan_digest", "executor_identity", "cohorts_measured",
        "artifact_access_log", "invalidation_declaration", "completion_declaration",
        "actor_identity", "declared_timestamp", "trust_boundary",
    }
    if not _exact_keys(manifest, expected, "manifest", problems):
        return problems
    assert isinstance(manifest, dict)
    if manifest["schema_version"] != MANIFEST_SCHEMA:
        problems.append("manifest.schema_version: unknown schema")
    if not _sha256(manifest["evaluation_plan_digest"]):
        problems.append("manifest.evaluation_plan_digest: malformed sha256 — must bind the frozen plan")

    executor = manifest["executor_identity"]
    if _exact_keys(executor, {"binary_version", "source_commit", "binary_sha256", "pin_status", "pin_declaration"}, "manifest.executor_identity", problems):
        assert isinstance(executor, dict)
        if not isinstance(executor["binary_version"], str) or not executor["binary_version"]:
            problems.append("manifest.executor_identity.binary_version: required non-empty string")
        commit = executor["source_commit"]
        if not isinstance(commit, str) or len(commit) != 40 or not all(c in "0123456789abcdef" for c in commit):
            problems.append("manifest.executor_identity.source_commit: must be exact 40-char lowercase hex commit")
        status = executor["pin_status"]
        if status == "pinned":
            if not _sha256(executor["binary_sha256"]):
                problems.append("manifest.executor_identity.binary_sha256: pinned executor requires a valid sha256")
            if executor["pin_declaration"] != PINNED_PIN_DECLARATION:
                problems.append("manifest.executor_identity.pin_declaration: pinned executor requires the verbatim pinned declaration")
        elif status == "unpinned":
            if executor["binary_sha256"] is not None:
                problems.append("manifest.executor_identity.binary_sha256: unpinned executor must declare null — honest absence, not a fabricated digest")
            if executor["pin_declaration"] != UNPINNED_PIN_DECLARATION:
                problems.append("manifest.executor_identity.pin_declaration: unpinned executor requires the verbatim honest unpinned declaration")
        else:
            problems.append("manifest.executor_identity.pin_status: must be exactly 'pinned' or 'unpinned' — a single executor identity only, mixed executors are unrepresentable")

    measured = manifest["cohorts_measured"]
    if not isinstance(measured, list) or not measured:
        problems.append("manifest.cohorts_measured: required non-empty array")
    elif not all(c in COHORT_NAMES for c in measured) or len(set(measured)) != len(measured):
        problems.append(f"manifest.cohorts_measured: must be unique members of {sorted(COHORT_NAMES)}")

    log = manifest["artifact_access_log"]
    if not isinstance(log, list):
        problems.append("manifest.artifact_access_log: array required — empty array is a declaration of no access")
    elif not log and isinstance(measured, list) and measured:
        problems.append("manifest.artifact_access_log: empty log contradicts non-empty cohorts_measured — measurement necessarily accesses cohort artifacts")
    else:
        for index, entry in enumerate(log):
            epath = f"manifest.artifact_access_log[{index}]"
            if not _exact_keys(entry, {"script_identity", "artifact_reference", "artifact_sha256", "cohort_scope", "access_phase"}, epath, problems):
                continue
            assert isinstance(entry, dict)
            if not isinstance(entry["script_identity"], str) or not entry["script_identity"]:
                problems.append(f"{epath}.script_identity: required non-empty string")
            if not isinstance(entry["artifact_reference"], str) or not entry["artifact_reference"]:
                problems.append(f"{epath}.artifact_reference: required non-empty string")
            if not _sha256(entry["artifact_sha256"]):
                problems.append(f"{epath}.artifact_sha256: malformed sha256")
            if entry["cohort_scope"] not in COHORT_SCOPES:
                problems.append(f"{epath}.cohort_scope: must be one of {sorted(COHORT_SCOPES)} — timestamps are deliberately absent, never declared-precision theater")
            if entry["access_phase"] not in ACCESS_PHASES:
                problems.append(f"{epath}.access_phase: must be one of {sorted(ACCESS_PHASES)} — measurement-phase held_out access is legitimate; only pre-measurement access is forbidden")

    if isinstance(log, list) and isinstance(measured, list):
        for cohort in measured:
            if cohort in COHORT_NAMES and not any(
                isinstance(entry, dict)
                and entry.get("access_phase") == "measurement"
                and entry.get("cohort_scope") in (cohort, "all")
                for entry in log
            ):
                problems.append(f"manifest.artifact_access_log: no measurement-phase entry covers measured cohort {cohort!r} — measurement without access is impossible")

    declaration = manifest["invalidation_declaration"]
    if _exact_keys(declaration, {"invalidation_occurred", "record_digests"}, "manifest.invalidation_declaration", problems):
        assert isinstance(declaration, dict)
        occurred = declaration["invalidation_occurred"]
        digests = declaration["record_digests"]
        if occurred is not True and occurred is not False:
            problems.append("manifest.invalidation_declaration.invalidation_occurred: boolean required")
        if not isinstance(digests, list) or not all(_sha256(d) for d in digests):
            problems.append("manifest.invalidation_declaration.record_digests: array of sha256 required")
        elif occurred is False and digests:
            problems.append(
                "manifest.invalidation_declaration: invalidation_occurred false requires empty record_digests — "
                "this declaration is the ONLY legitimate evidence of no invalidation; file absence proves nothing"
            )
        elif occurred is True and not digests:
            problems.append("manifest.invalidation_declaration: invalidation_occurred true requires non-empty record_digests")

    if manifest["completion_declaration"] != COMPLETION_DECLARATION:
        problems.append("manifest.completion_declaration: must match the pinned verbatim completion declaration")
    if not isinstance(manifest["actor_identity"], str) or not manifest["actor_identity"]:
        problems.append("manifest.actor_identity: required non-empty declared string")
    if not isinstance(manifest["declared_timestamp"], str) or not manifest["declared_timestamp"]:
        problems.append("manifest.declared_timestamp: required non-empty declared string — never machine-verified")
    if manifest["trust_boundary"] != MANIFEST_TRUST_BOUNDARY:
        problems.append("manifest.trust_boundary: must match the pinned verbatim trust boundary")
    return problems


# ---------------------------------------------------------------------------
# cross-validation against the frozen plan and bundle bytes
# ---------------------------------------------------------------------------

def plan_invalidation_rule_strings(plan: dict) -> set:
    """Exact members of the frozen plan's post_outcome_invalidation.rules array —
    byte-for-byte, never paraphrased. Only the pinned array shape is read;
    legacy single-rule objects or stray strings elsewhere in the structure are
    never collected."""
    if not isinstance(plan, dict):
        return set()
    inv = plan.get("post_outcome_invalidation")
    if not isinstance(inv, dict) or not isinstance(inv.get("rules"), list):
        return set()
    return {rule for rule in inv["rules"] if isinstance(rule, str)}


def _strict_parse(data: bytes):
    """Parse bytes as strict JSON (duplicate keys rejected). None when unparseable."""
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
    except (ValueError, UnicodeDecodeError):
        return None


def valid_records_in_bundle(bundle_bytes: dict, plan_digest_value: str, rule_strings: set) -> dict:
    """Digest → parsed record for every bundle byte-string that parses as a
    shape-valid invalidation record binding this plan digest with an exact-rule
    trigger. Random files whose bytes merely hash to a declared digest never
    count — the bytes must parse and validate as a record."""
    found: dict = {}
    for raw in bundle_bytes.values():
        obj = _strict_parse(raw)
        if not isinstance(obj, dict):
            continue
        if validate_invalidation_record(obj):
            continue
        if obj.get("evaluation_plan_digest") != plan_digest_value:
            continue
        if obj.get("trigger_verbatim") not in rule_strings:
            continue
        found[sha256_bytes(raw)] = obj
    return found


def validate_manifests_against_plan(
    plan: dict,
    plan_digest_value: str,
    manifest: dict | None,
    records: list,
    bundle_bytes: dict,
) -> list:
    """Cross-validate measurement operational artifacts against the frozen plan.

    The plan itself must be schema-valid (validate_plan_v2) — binding a manifest
    or record to a schema-invalid plan fails closed. Then:
    - manifest/record evaluation_plan_digest must equal the frozen plan digest
    - every record's trigger_verbatim must be an exact member of the plan's
      post_outcome_invalidation.rules array
    - when invalidation_occurred is true, the declared digest set must EXACTLY
      equal the sha256 set of shape-valid plan-bound records found in the
      bundle bytes — undeclared valid records and declared-but-missing digests
      both fail closed
    - every record's evidence_reference must exist in the bundle bytes and its
      sha256 must match the raw bytes — a digest pin without byte presence is
      meaningless
    """
    problems: list = []
    try:
        from validate_iteration2_v2_schemas import validate_plan_v2  # noqa: PLC0415
    except ImportError:
        problems.append("cross: v2 plan schema validator unavailable — cannot bind to an unvalidated plan")
        return problems
    plan_problems = validate_plan_v2(plan)
    if plan_problems:
        problems.append(f"cross: frozen plan is schema-invalid — binding to it is meaningless ({len(plan_problems)} plan problems)")
        return problems

    rule_strings = plan_invalidation_rule_strings(plan)
    valid_records = []
    for index, record in enumerate(records):
        if isinstance(record, dict) and not validate_invalidation_record(record):
            valid_records.append((index, record))

    if manifest is not None:
        if manifest.get("evaluation_plan_digest") != plan_digest_value:
            problems.append("cross: manifest evaluation_plan_digest does not match the frozen plan digest")
        plan_executor = plan.get("measurement_executor") or {}
        plan_mode = plan_executor.get("mode")
        if plan_mode == "synthetic_no_measurement":
            problems.append(
                "cross: plan declares synthetic_no_measurement — no measurement exists, so binding a "
                "completion manifest to it is impossible; record-only validation is unaffected"
            )
        elif plan_mode == "pinned_binary":
            executor = manifest.get("executor_identity") or {}
            if executor.get("pin_status") != "pinned":
                problems.append(
                    "cross: plan pins a binary executor but the manifest declares unpinned — "
                    "an honest unpinned declaration cannot satisfy a pinned plan"
                )
            else:
                if executor.get("binary_sha256") != plan_executor.get("binary_sha256"):
                    problems.append("cross: manifest executor binary_sha256 does not exactly match the frozen plan measurement_executor")
                if executor.get("source_commit") != plan_executor.get("source_commit"):
                    problems.append("cross: manifest executor source_commit does not exactly match the frozen plan measurement_executor")
                if executor.get("binary_version") != plan_executor.get("version"):
                    problems.append("cross: manifest executor binary_version does not exactly match the frozen plan measurement_executor version")
        declaration = manifest.get("invalidation_declaration") or {}
        declared_digests = declaration.get("record_digests") or []
        bundle_found = valid_records_in_bundle(bundle_bytes, plan_digest_value, rule_strings) if bundle_bytes else {}
        if declaration.get("invalidation_occurred") is False and (valid_records or bundle_found):
            problems.append(
                "cross: manifest declares no invalidation but valid invalidation records exist — "
                "declaration contradiction, fail closed"
            )
        if held_out_access_fail_closed(manifest):
            if declaration.get("invalidation_occurred") is False:
                problems.append(
                    "cross: pre-measurement held_out/all access is an invalidation trigger but the manifest "
                    "declares no invalidation — the trigger cannot be silently ignored"
                )
            else:
                trigger_rule = "pre-evaluation access to held_out rows or artifacts invalidates the plan"
                held_out_records = [
                    obj for obj in bundle_found.values()
                    if obj.get("trigger_verbatim") == trigger_rule
                ] if bundle_found else []
                passed_records = [
                    record for _, record in valid_records
                    if record.get("trigger_verbatim") == trigger_rule
                ]
                if not held_out_records and not passed_records:
                    problems.append(
                        "cross: pre-measurement held_out/all access is an invalidation trigger — invalidation_occurred "
                        "true requires a valid record quoting the exact held_out access rule"
                    )
        if declaration.get("invalidation_occurred") is True:
            if not bundle_bytes:
                problems.append("cross: invalidation_occurred true requires bundle bytes — declared digests are unverifiable without byte presence")
            else:
                found = bundle_found
                declared_set = set(declared_digests)
                if declared_set != set(found):
                    missing = declared_set - set(found)
                    undeclared = set(found) - declared_set
                    problems.append(
                        "cross: declared record digests must exactly equal the shape-valid plan-bound records in the bundle — "
                        f"declared-but-not-valid-present={sorted(d[:12] for d in missing)} undeclared-valid-present={sorted(d[:12] for d in undeclared)}"
                    )
                else:
                    for digest, obj in found.items():
                        evidence = obj.get("evidence_reference") or {}
                        reference = evidence.get("reference")
                        if reference not in bundle_bytes:
                            problems.append(f"cross: bundle record {digest[:12]}… evidence_reference {reference!r} not present in bundle bytes")
                        elif sha256_bytes(bundle_bytes[reference]) != evidence.get("sha256"):
                            problems.append(f"cross: bundle record {digest[:12]}… evidence_reference sha256 does not match the raw bundle bytes")

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        if validate_invalidation_record(record):
            continue  # shape errors already reported by the shape validator
        if record.get("evaluation_plan_digest") != plan_digest_value:
            problems.append(f"cross: record[{index}] evaluation_plan_digest does not match the frozen plan digest")
        if record.get("trigger_verbatim") not in rule_strings:
            problems.append(
                f"cross: record[{index}] trigger_verbatim is not an exact member of the plan's "
                "post_outcome_invalidation.rules array — paraphrased or invented triggers are rejected"
            )
        evidence = record.get("evidence_reference") or {}
        reference = evidence.get("reference")
        if bundle_bytes:
            if reference not in bundle_bytes:
                problems.append(f"cross: record[{index}] evidence_reference {reference!r} not present in bundle bytes — a digest pin without byte presence is meaningless")
            elif sha256_bytes(bundle_bytes[reference]) != evidence.get("sha256"):
                problems.append(f"cross: record[{index}] evidence_reference sha256 does not match the raw bundle bytes — digest binding broken")
        else:
            problems.append(f"cross: record[{index}] evidence_reference cannot be verified without bundle bytes — fail closed")
    return problems


def wholesale_demotion_verdict(records: list, plan_digest_value: str) -> bool:
    """True when at least one shape-valid invalidation record binds this plan digest —
    in which case EVERY outcome bound to the plan is not_established regardless
    of any other evidence. Report bytes may remain as preserved evidence but are
    never verified."""
    for record in records:
        if isinstance(record, dict) and not validate_invalidation_record(record) and record.get("evaluation_plan_digest") == plan_digest_value:
            return True
    return False


def held_out_access_fail_closed(manifest: dict) -> bool:
    """True when the access log contains even a single held_out-scoped entry —
    timestamp-independent fail-closed trigger. held_out evidence is never
    admissible once any such entry exists."""
    if not isinstance(manifest, dict):
        return False
    log = manifest.get("artifact_access_log")
    if not isinstance(log, list):
        return False
    return any(
        isinstance(entry, dict)
        and entry.get("cohort_scope") in ("held_out", "all")
        and entry.get("access_phase") == "pre_measurement"
        for entry in log
    )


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
    parser = argparse.ArgumentParser(description="iteration-2 measurement manifest / invalidation record validator")
    parser.add_argument("--plan", help="path to the frozen v2 evaluation plan JSON")
    parser.add_argument("--manifest", help="path to a measurement manifest JSON")
    parser.add_argument("--record", action="append", default=[], help="path to an invalidation record JSON (repeatable)")
    parser.add_argument("--bundle-dir", help="directory whose files are hashed as bundle bytes for record digest cross-checks")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if not args.manifest and not args.record:
        print("error: at least one of --manifest or --record is required", file=sys.stderr)
        return 2
    problems: list = []
    manifest = None
    records: list = []
    plan = None
    digest = None
    try:
        if args.plan:
            plan = _load_json(args.plan)
            from validate_iteration2_v2_schemas import plan_digest as compute_plan_digest  # noqa: PLC0415
            digest = compute_plan_digest(plan)
        if args.manifest:
            manifest = _load_json(args.manifest)
            problems.extend(validate_measurement_manifest(manifest))
        for path in args.record:
            record = _load_json(path)
            records.append(record)
            problems.extend(validate_invalidation_record(record))
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1

    bundle_bytes: dict = {}
    if args.bundle_dir:
        for file in sorted(Path(args.bundle_dir).rglob("*")):
            if file.is_file():
                bundle_bytes[str(file.relative_to(args.bundle_dir))] = file.read_bytes()
    for path in args.record:
        bundle_bytes[f"record:{path}"] = Path(path).read_bytes()

    if plan is not None and digest is not None and not problems:
        problems.extend(validate_manifests_against_plan(plan, digest, manifest, records, bundle_bytes))
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    if digest is not None and wholesale_demotion_verdict(records, digest):
        print("PASS: shape/digest validation clean — WHOLESALE DEMOTION: valid invalidation record binds this plan; all outcomes are not_established")
        return 0
    print("PASS: iteration-2 measurement manifest validation clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
