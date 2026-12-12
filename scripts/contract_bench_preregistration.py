"""Contract-benchmark additional-measurement pre-registration machinery.

Template/freeze machinery only — this module never executes a measurement,
never calls an LLM, and never selects positive-control targets. It provides:

- cohort content-hash pinning: every corpus entry is pinned by relpath, byte
  length and sha256; the corpus digest is the sha256 of the canonical entry
  list, so any corpus mutation (content, membership, ordering) invalidates
  the pre-registration and is machine-detectable.
- strict arm pinning: exactly one control arm, unique arm ids, intervention
  artifacts pinned by sha256 when frozen.
- strict fail-closed validation of the pre-registration document, including
  the operational-failure / measurement-outcome vocabulary separation, the
  whole-round retry ceiling, and the correctness/adequacy non-promotion
  boundary statements (exact membership, machine-checkable).

A document in state ``template`` carries the pinned cohort but null harness
pins; transition to ``frozen`` happens exactly once, before any measurement
execution, by filling the harness pins and a UTC timestamp. No field may be
edited after freezing except through a transparent pre-execution amendment
recorded outside the frozen document (the frozen bytes never change).
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = "mumei-demo.contract-bench-preregistration/v1"

ISO_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
MEASUREMENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{2,80}$")

POPULATION_RULE = (
    "corpus entries are the recursive file listing of the pinned corpus directory, sorted by "
    "relative POSIX path; no entry is added, removed or reweighted after any measurement outcome "
    "is observed"
)

OPERATIONAL_FAILURE_STATES = (
    "runner_exit_nonzero",
    "artifact_missing",
    "artifact_malformed",
    "provider_transport_error",
    "preflight_probe_failure",
)

MEASUREMENT_OUTCOME_STATES = (
    "proven",
    "refuted",
    "malformed_output",
    "weak_contract",
    "solver_timeout",
    "extraction_unsupported",
    "not_measured",
)

MAX_WHOLE_ROUND_RETRIES = 1
SECOND_FAILURE_TERMINAL_STATE = "not_measured"

NON_PROMOTION_STATEMENTS = (
    "this is a generation-quality measurement; it is not evidence of correctness",
    "this is not evidence of adequacy, approval, productivity or outcome quality",
    "this is not evidence of production acceptance",
    "non-recurrence in a single or few rounds is not proof of causation or impossibility of recurrence",
    "human adjudication items remain pending_independent_human and are never machine-substituted",
    "provider determinism is not assumed, including at temperature zero",
)

TOP_KEYS = {
    "schema", "measurement_id", "state", "created_at_utc", "hypothesis", "cohort",
    "arms", "harness_pins", "execution_rules", "artifact_closure", "boundary",
    "amendment_rules", "void_rules",
}
HYPOTHESIS_KEYS = {"statement", "primary_endpoint", "secondary_endpoints"}
COHORT_KEYS = {"corpus_entries", "corpus_digest", "population_rule"}
ENTRY_KEYS = {"path", "sha256", "bytes"}
ARM_KEYS = {"arm_id", "role", "intervention"}
INTERVENTION_KEYS = {"description", "artifact_relpath", "artifact_sha256"}
HARNESS_KEYS = {
    "mumei_demo_commit", "mumei_version", "verifier_binary_sha256", "z3_version",
    "model", "endpoint", "temperature", "api_key_presence_rule",
}
EXECUTION_KEYS = {
    "rounds", "interleaving", "operational_failure_states", "measurement_outcome_states",
    "whole_round_retry_max", "second_failure_terminal_state", "false_acceptance_definition",
    "reclassification_prohibited", "outcome_extension_prohibited",
}
CLOSURE_KEYS = {
    "vendoring_rule", "preflight_required", "digest_pin_table_required", "pin_fields",
    "capture_state_attribution_required",
}
BOUNDARY_KEYS = {"non_promotion_statements", "human_adjudication_rule", "provider_determinism_assumed"}
AMENDMENT_KEYS = {"pre_execution_only", "outcome_independence_required", "frozen_bytes_immutable"}

API_KEY_PRESENCE_RULE = (
    "only whether the API key is set is recorded; the key value never appears in any artifact"
)
VENDORING_RULE = (
    "each round artifact is vendored byte-for-byte immediately after generation, before any "
    "regenerable path is overwritten; the vendored bytes are the pinned measurement evidence"
)
HUMAN_ADJUDICATION_RULE = (
    "any item requiring human judgment stays pending_independent_human until an independent "
    "human adjudication artifact exists; machine output never substitutes for it"
)
VOID_RULES = (
    "cohort mutation after freezing voids the measurement",
    "arm intervention drift from the pinned artifact voids the measurement",
    "reclassification of any observed outcome voids comparability with prior rounds",
    "preflight probe failure voids the round before measurement start",
)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_json(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def strict_loads(raw: bytes):
    def no_dupes(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate object key: {key}")
            obj[key] = value
        return obj

    def no_nonfinite(value):
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            raise ValueError("non-finite constant")
        return result

    text = raw.decode("utf-8")

    def no_constant(token):
        raise ValueError(f"non-finite constant: {token}")

    return json.loads(
        text,
        object_pairs_hook=no_dupes,
        parse_float=no_nonfinite,
        parse_constant=no_constant,
    )


def strict_load(path: Path):
    return strict_loads(path.read_bytes())


def valid_iso_utc(value) -> bool:
    if not isinstance(value, str) or not ISO_UTC_RE.fullmatch(value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _unsafe_relpath(rel: str) -> bool:
    if rel.startswith("/") or "\\" in rel or not rel:
        return True
    parts = rel.split("/")
    return any(part in ("", ".", "..") for part in parts)


def scan_corpus(corpus_dir: Path) -> list[dict]:
    """Pin every regular file under corpus_dir by relpath/bytes/sha256.

    Symlinks are rejected fail-closed; ordering is deterministic (sorted
    relpath). Pure scan — no measurement content interpretation.
    """
    entries = []
    for path in sorted(corpus_dir.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symlink in corpus is not allowed: {path}")
        if not path.is_file():
            continue
        rel = path.relative_to(corpus_dir).as_posix()
        if _unsafe_relpath(rel):
            raise ValueError(f"unsafe corpus relpath: {rel}")
        raw = path.read_bytes()
        entries.append({"path": rel, "sha256": sha256_bytes(raw), "bytes": len(raw)})
    if not entries:
        raise ValueError("corpus is empty")
    return entries


def corpus_digest(entries: list[dict]) -> str:
    return sha256_bytes(canonical_json(entries))


def build_cohort(corpus_dir: Path) -> dict:
    entries = scan_corpus(corpus_dir)
    return {
        "corpus_entries": entries,
        "corpus_digest": corpus_digest(entries),
        "population_rule": POPULATION_RULE,
    }


def build_template(
    measurement_id: str,
    corpus_dir: Path,
    rounds: int,
    arm_ids: list[str],
    interleaving: str = "round-robin",
) -> dict:
    """Template-state document: cohort pinned from real corpus bytes, harness pins null."""
    arms = []
    for index, arm_id in enumerate(arm_ids):
        arms.append({
            "arm_id": arm_id,
            "role": "control" if index == 0 else "treatment",
            "intervention": {"description": "", "artifact_relpath": None, "artifact_sha256": None},
        })
    return {
        "schema": SCHEMA,
        "measurement_id": measurement_id,
        "state": "template",
        "created_at_utc": None,
        "hypothesis": {"statement": "", "primary_endpoint": "", "secondary_endpoints": []},
        "cohort": build_cohort(corpus_dir),
        "arms": arms,
        "harness_pins": {
            "mumei_demo_commit": None,
            "mumei_version": None,
            "verifier_binary_sha256": None,
            "z3_version": None,
            "model": None,
            "endpoint": None,
            "temperature": None,
            "api_key_presence_rule": API_KEY_PRESENCE_RULE,
        },
        "execution_rules": {
            "rounds": rounds,
            "interleaving": interleaving,
            "operational_failure_states": list(OPERATIONAL_FAILURE_STATES),
            "measurement_outcome_states": list(MEASUREMENT_OUTCOME_STATES),
            "whole_round_retry_max": MAX_WHOLE_ROUND_RETRIES,
            "second_failure_terminal_state": SECOND_FAILURE_TERMINAL_STATE,
            "false_acceptance_definition": "",
            "reclassification_prohibited": True,
            "outcome_extension_prohibited": True,
        },
        "artifact_closure": {
            "vendoring_rule": VENDORING_RULE,
            "preflight_required": True,
            "digest_pin_table_required": True,
            "pin_fields": ["path", "bytes", "sha256"],
            "capture_state_attribution_required": True,
        },
        "boundary": {
            "non_promotion_statements": list(NON_PROMOTION_STATEMENTS),
            "human_adjudication_rule": HUMAN_ADJUDICATION_RULE,
            "provider_determinism_assumed": False,
        },
        "amendment_rules": {
            "pre_execution_only": True,
            "outcome_independence_required": True,
            "frozen_bytes_immutable": True,
        },
        "void_rules": list(VOID_RULES),
    }


def validate_preregistration(doc, repo_root: Path, corpus_dir: Path | None = None) -> list[str]:
    problems: list[str] = []

    def exact_keys(obj, expected: set, where: str):
        if not isinstance(obj, dict):
            problems.append(f"{where}: not an object")
            return False
        if set(obj) != expected:
            problems.append(f"{where}: key set mismatch: {sorted(set(obj) ^ expected)}")
            return False
        return True

    if not exact_keys(doc, TOP_KEYS, "root"):
        return problems
    if doc.get("schema") != SCHEMA:
        problems.append("schema: mismatch")
    if not isinstance(doc.get("measurement_id"), str) or not MEASUREMENT_ID_RE.fullmatch(doc.get("measurement_id") or ""):
        problems.append("measurement_id: must be lowercase slug 3-81 chars")
    state = doc.get("state")
    if state not in ("template", "frozen"):
        problems.append("state: must be template or frozen")
    if state == "template" and doc.get("created_at_utc") is not None:
        problems.append("created_at_utc: template state must carry null")
    if state == "frozen" and not valid_iso_utc(doc.get("created_at_utc")):
        problems.append("created_at_utc: frozen state requires a real ISO-UTC timestamp")

    hypothesis = doc.get("hypothesis")
    if exact_keys(hypothesis, HYPOTHESIS_KEYS, "hypothesis"):
        if state == "frozen":
            for field in ("statement", "primary_endpoint"):
                if not isinstance(hypothesis.get(field), str) or not hypothesis[field].strip():
                    problems.append(f"hypothesis.{field}: frozen state requires non-empty")
        if not isinstance(hypothesis.get("secondary_endpoints"), list):
            problems.append("hypothesis.secondary_endpoints: must be a list")

    cohort = doc.get("cohort")
    if exact_keys(cohort, COHORT_KEYS, "cohort"):
        entries = cohort.get("corpus_entries")
        if not isinstance(entries, list) or not entries:
            problems.append("cohort.corpus_entries: must be a non-empty list")
        else:
            paths = []
            for index, entry in enumerate(entries):
                if exact_keys(entry, ENTRY_KEYS, f"cohort.corpus_entries[{index}]"):
                    rel = entry.get("path")
                    if not isinstance(rel, str) or _unsafe_relpath(rel):
                        problems.append(f"cohort.corpus_entries[{index}].path: unsafe relpath")
                    else:
                        paths.append(rel)
                    if not isinstance(entry.get("sha256"), str) or not HEX64_RE.fullmatch(entry.get("sha256") or ""):
                        problems.append(f"cohort.corpus_entries[{index}].sha256: must be lowercase hex64")
                    if not isinstance(entry.get("bytes"), int) or isinstance(entry.get("bytes"), bool) or entry.get("bytes", 0) < 0:
                        problems.append(f"cohort.corpus_entries[{index}].bytes: must be a non-negative int")
            if paths != sorted(paths) or len(paths) != len(set(paths)):
                problems.append("cohort.corpus_entries: paths must be strictly sorted and unique")
            digest = cohort.get("corpus_digest")
            if not isinstance(digest, str) or not HEX64_RE.fullmatch(digest or ""):
                problems.append("cohort.corpus_digest: must be lowercase hex64")
            elif not any("corpus_entries" in problem for problem in problems):
                if corpus_digest(entries) != digest:
                    problems.append("cohort.corpus_digest: does not match recomputed digest of entries")
        if cohort.get("population_rule") != POPULATION_RULE:
            problems.append("cohort.population_rule: exact text mismatch")

        if corpus_dir is not None and not any("corpus_entries" in p for p in problems):
            try:
                live = scan_corpus(corpus_dir)
            except (ValueError, OSError) as exc:
                problems.append(f"cohort corpus rescan failed: {exc}")
            else:
                if live != entries:
                    problems.append("cohort.corpus_entries: live corpus bytes do not match the pinned entries")

    arms = doc.get("arms")
    if not isinstance(arms, list) or len(arms) < 2:
        problems.append("arms: at least two arms are required")
    else:
        arm_ids = []
        roles = []
        for index, arm in enumerate(arms):
            if exact_keys(arm, ARM_KEYS, f"arms[{index}]"):
                arm_ids.append(arm.get("arm_id"))
                roles.append(arm.get("role"))
                if arm.get("role") not in ("control", "treatment"):
                    problems.append(f"arms[{index}].role: must be control or treatment")
                intervention = arm.get("intervention")
                if exact_keys(intervention, INTERVENTION_KEYS, f"arms[{index}].intervention"):
                    relpath = intervention.get("artifact_relpath")
                    digest = intervention.get("artifact_sha256")
                    if (relpath is None) != (digest is None):
                        problems.append(f"arms[{index}].intervention: artifact relpath/digest must be null together")
                    if relpath is not None:
                        if not isinstance(relpath, str) or _unsafe_relpath(relpath):
                            problems.append(f"arms[{index}].intervention.artifact_relpath: unsafe relpath")
                        elif not isinstance(digest, str) or not HEX64_RE.fullmatch(digest or ""):
                            problems.append(f"arms[{index}].intervention.artifact_sha256: must be lowercase hex64")
                        else:
                            artifact = repo_root / relpath
                            if artifact.is_symlink() or not artifact.is_file():
                                problems.append(f"arms[{index}].intervention: pinned artifact missing: {relpath}")
                            elif sha256_bytes(artifact.read_bytes()) != digest:
                                problems.append(f"arms[{index}].intervention: artifact digest mismatch: {relpath}")
                    if state == "frozen":
                        if not isinstance(intervention.get("description"), str) or not intervention["description"].strip():
                            problems.append(f"arms[{index}].intervention.description: frozen state requires non-empty")
                        if arm.get("role") == "treatment" and relpath is None:
                            problems.append(f"arms[{index}].intervention: frozen treatment arm requires a pinned artifact")
        if any(not isinstance(a, str) or not a for a in arm_ids):
            problems.append("arms: arm_id values must be non-empty strings")
        elif len(set(arm_ids)) != len(arm_ids):
            problems.append("arms: arm_id values must be unique")
        if roles.count("control") != 1:
            problems.append("arms: exactly one control arm is required")

    harness = doc.get("harness_pins")
    if exact_keys(harness, HARNESS_KEYS, "harness_pins"):
        if harness.get("api_key_presence_rule") != API_KEY_PRESENCE_RULE:
            problems.append("harness_pins.api_key_presence_rule: exact text mismatch")
        if state == "frozen":
            if not isinstance(harness.get("mumei_demo_commit"), str) or not HEX40_RE.fullmatch(harness.get("mumei_demo_commit") or ""):
                problems.append("harness_pins.mumei_demo_commit: frozen state requires lowercase hex40")
            for field in ("mumei_version", "z3_version", "model", "endpoint"):
                if not isinstance(harness.get(field), str) or not harness[field].strip():
                    problems.append(f"harness_pins.{field}: frozen state requires non-empty")
            if not isinstance(harness.get("verifier_binary_sha256"), str) or not HEX64_RE.fullmatch(harness.get("verifier_binary_sha256") or ""):
                problems.append("harness_pins.verifier_binary_sha256: frozen state requires lowercase hex64")
            temperature = harness.get("temperature")
            if not isinstance(temperature, (int, float)) or isinstance(temperature, bool) or not 0 <= temperature <= 2:
                problems.append("harness_pins.temperature: frozen state requires a number in [0, 2]")

    execution = doc.get("execution_rules")
    if exact_keys(execution, EXECUTION_KEYS, "execution_rules"):
        if execution.get("operational_failure_states") != list(OPERATIONAL_FAILURE_STATES):
            problems.append("execution_rules.operational_failure_states: exact vocabulary mismatch")
        if execution.get("measurement_outcome_states") != list(MEASUREMENT_OUTCOME_STATES):
            problems.append("execution_rules.measurement_outcome_states: exact vocabulary mismatch")
        if isinstance(execution.get("operational_failure_states"), list) and isinstance(execution.get("measurement_outcome_states"), list):
            overlap = set(execution["operational_failure_states"]) & set(execution["measurement_outcome_states"]) - {"not_measured"}
            if overlap:
                problems.append(f"execution_rules: operational/outcome vocabulary overlap: {sorted(overlap)}")
        retry = execution.get("whole_round_retry_max")
        if not isinstance(retry, int) or isinstance(retry, bool) or not 0 <= retry <= MAX_WHOLE_ROUND_RETRIES:
            problems.append(f"execution_rules.whole_round_retry_max: must be an int in [0, {MAX_WHOLE_ROUND_RETRIES}]")
        if execution.get("second_failure_terminal_state") != SECOND_FAILURE_TERMINAL_STATE:
            problems.append("execution_rules.second_failure_terminal_state: must be not_measured")
        rounds = execution.get("rounds")
        if not isinstance(rounds, int) or isinstance(rounds, bool) or rounds < 1 or rounds > 1000:
            problems.append("execution_rules.rounds: must be an int in [1, 1000]")
        if not isinstance(execution.get("interleaving"), str) or not execution["interleaving"].strip():
            problems.append("execution_rules.interleaving: must be non-empty")
        if execution.get("reclassification_prohibited") is not True:
            problems.append("execution_rules.reclassification_prohibited: must be true")
        if execution.get("outcome_extension_prohibited") is not True:
            problems.append("execution_rules.outcome_extension_prohibited: must be true")
        if state == "frozen":
            if not isinstance(execution.get("false_acceptance_definition"), str) or not execution["false_acceptance_definition"].strip():
                problems.append("execution_rules.false_acceptance_definition: frozen state requires non-empty")

    closure = doc.get("artifact_closure")
    if exact_keys(closure, CLOSURE_KEYS, "artifact_closure"):
        if closure.get("vendoring_rule") != VENDORING_RULE:
            problems.append("artifact_closure.vendoring_rule: exact text mismatch")
        if closure.get("preflight_required") is not True:
            problems.append("artifact_closure.preflight_required: must be true")
        if closure.get("digest_pin_table_required") is not True:
            problems.append("artifact_closure.digest_pin_table_required: must be true")
        if closure.get("pin_fields") != ["path", "bytes", "sha256"]:
            problems.append("artifact_closure.pin_fields: must be exactly [path, bytes, sha256]")
        if closure.get("capture_state_attribution_required") is not True:
            problems.append("artifact_closure.capture_state_attribution_required: must be true")

    boundary = doc.get("boundary")
    if exact_keys(boundary, BOUNDARY_KEYS, "boundary"):
        if boundary.get("non_promotion_statements") != list(NON_PROMOTION_STATEMENTS):
            problems.append("boundary.non_promotion_statements: exact statement list mismatch")
        if boundary.get("human_adjudication_rule") != HUMAN_ADJUDICATION_RULE:
            problems.append("boundary.human_adjudication_rule: exact text mismatch")
        if boundary.get("provider_determinism_assumed") is not False:
            problems.append("boundary.provider_determinism_assumed: must be false")

    amendment = doc.get("amendment_rules")
    if exact_keys(amendment, AMENDMENT_KEYS, "amendment_rules"):
        for field in ("pre_execution_only", "outcome_independence_required", "frozen_bytes_immutable"):
            if amendment.get(field) is not True:
                problems.append(f"amendment_rules.{field}: must be true")

    if doc.get("void_rules") != list(VOID_RULES):
        problems.append("void_rules: exact rule list mismatch")

    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    cohort = sub.add_parser("build-cohort", help="pin a corpus directory into a cohort object")
    cohort.add_argument("--corpus-dir", type=Path, required=True)

    template = sub.add_parser("build-template", help="emit a template-state pre-registration document")
    template.add_argument("--measurement-id", required=True)
    template.add_argument("--corpus-dir", type=Path, required=True)
    template.add_argument("--rounds", type=int, default=10)
    template.add_argument("--arm-ids", nargs="+", default=["baseline", "treatment"])
    template.add_argument("--interleaving", default="round-robin")

    validate = sub.add_parser("validate", help="strictly validate a pre-registration document")
    validate.add_argument("--input", type=Path, required=True)
    validate.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    validate.add_argument("--corpus-dir", type=Path, default=None)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "build-cohort":
        sys.stdout.buffer.write(canonical_json(build_cohort(args.corpus_dir)))
        return 0
    if args.command == "build-template":
        doc = build_template(args.measurement_id, args.corpus_dir, args.rounds, args.arm_ids, args.interleaving)
        sys.stdout.buffer.write(canonical_json(doc))
        return 0
    if args.command == "validate":
        try:
            doc = strict_load(args.input)
        except (ValueError, UnicodeDecodeError) as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"strict json: {exc}"]}, indent=2, sort_keys=True))
            return 1
        problems = validate_preregistration(doc, args.repo_root, args.corpus_dir)
        outcome = "valid" if not problems else "invalid"
        print(json.dumps({"schema": SCHEMA, "outcome": outcome, "problems": problems}, indent=2, sort_keys=True))
        return 0 if not problems else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
