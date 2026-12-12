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
import os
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
COHORT_KEYS = {"corpus_entries", "corpus_digest", "corpus_relpath", "population_rule"}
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

AMENDMENT_SCHEMA = "mumei-demo.contract-bench-prereg-amendment/v1"

AMENDMENT_TOP_KEYS = {
    "schema", "amendment_index", "parent_chain_sha256", "amended_at_utc",
    "amended_fields", "rationale", "outcome_independence_statement",
    "amended_document_sha256",
}

OUTCOME_INDEPENDENCE_STATEMENT = (
    "this transparent amendment does not depend on the content, count or bucket of any "
    "measurement outcome; it is a pre-execution structural correction and everything not "
    "listed in amended_fields is unchanged"
)

FREEZE_RECEIPT_SCHEMA = "mumei-demo.contract-bench-prereg-freeze-receipt/v1"

FREEZE_RECEIPT_KEYS = {
    "schema", "frozen_doc_sha256", "frozen_at_utc", "mumei_demo_base_commit",
    "validator_script_sha256", "corpus_digest",
}

EXECUTION_BINDING_SCHEMA = "mumei-demo.contract-bench-execution-binding/v1"

EXECUTION_BINDING_KEYS = {
    "schema", "frozen_doc_sha256", "amendment_chain_digests", "execution_start_utc",
    "evidence_commit", "freeze_receipt_sha256",
}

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


def scan_corpus(corpus_dir: Path, containment_root: Path | None = None) -> list[dict]:
    """Pin every regular file under corpus_dir by relpath/bytes/sha256.

    Symlinks are rejected fail-closed at every path component — the corpus root
    itself, any intermediate directory, any entry, and every ancestor of the
    corpus root up to the containment root — because a symlinked component
    silently escapes the pinned tree. When containment_root is given, the
    canonical corpus path must be strictly inside it; both checks happen before
    a single corpus byte is read. Ordering is deterministic (sorted relpath).
    Pure scan — no measurement content interpretation.
    """
    if corpus_dir.is_symlink():
        raise ValueError(f"corpus root must not be a symlink: {corpus_dir}")
    if containment_root is not None:
        root_real = Path(os.path.realpath(containment_root))
        corpus_real = Path(os.path.realpath(corpus_dir))
        if corpus_real == root_real or root_real not in corpus_real.parents:
            raise ValueError(f"corpus directory escapes the containment root: {corpus_dir}")
        probe = corpus_dir
        while probe != root_real and probe != probe.parent:
            if probe.is_symlink():
                raise ValueError(f"corpus ancestor path has a symlink component: {probe}")
            probe = probe.parent
    entries = []
    for dirpath, dirnames, filenames in os.walk(corpus_dir, followlinks=False):
        for dirname in dirnames:
            candidate = Path(dirpath) / dirname
            if candidate.is_symlink():
                raise ValueError(f"symlink in corpus is not allowed: {candidate}")
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.is_symlink():
                raise ValueError(f"symlink in corpus is not allowed: {path}")
            if not path.is_file():
                continue
            rel = path.relative_to(corpus_dir).as_posix()
            if _unsafe_relpath(rel):
                raise ValueError(f"unsafe corpus relpath: {rel}")
            raw = path.read_bytes()
            entries.append({"path": rel, "sha256": sha256_bytes(raw), "bytes": len(raw)})
    entries.sort(key=lambda entry: entry["path"])
    if not entries:
        raise ValueError("corpus is empty")
    return entries


def corpus_digest(entries: list[dict]) -> str:
    return sha256_bytes(canonical_json(entries))


def corpus_relpath(corpus_dir: Path, repo_root: Path) -> str:
    """Repo-relative POSIX path of the corpus, fail-closed when outside the repo.

    Input-bytes closure requires the corpus bytes to be committed inside the
    repository; a corpus outside the repo root can never satisfy closure, so
    template building rejects it rather than emitting an unbindable document.
    """
    root_real = Path(os.path.realpath(repo_root))
    corpus_real = Path(os.path.realpath(corpus_dir))
    if corpus_real == root_real or root_real not in corpus_real.parents:
        raise ValueError(f"corpus directory must be inside the repository root: {corpus_dir}")
    return corpus_real.relative_to(root_real).as_posix()


def build_cohort(corpus_dir: Path, repo_root: Path) -> dict:
    entries = scan_corpus(corpus_dir, containment_root=repo_root)
    return {
        "corpus_entries": entries,
        "corpus_digest": corpus_digest(entries),
        "corpus_relpath": corpus_relpath(corpus_dir, repo_root),
        "population_rule": POPULATION_RULE,
    }


def build_template(
    measurement_id: str,
    corpus_dir: Path,
    rounds: int,
    arm_ids: list[str],
    interleaving: str = "round-robin",
    repo_root: Path | None = None,
) -> dict:
    """Template-state document: cohort pinned from real corpus bytes, harness pins null."""
    root = repo_root or Path.cwd()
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
        "cohort": build_cohort(corpus_dir, root),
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


def frozen_document_digest(frozen_file_bytes: bytes) -> str:
    """The freeze pin: sha256 of the exact frozen document file bytes.

    Byte immutability is the point of freezing, so the pin is over the exact
    bytes, not a canonicalization — any post-freeze edit, even whitespace,
    changes the digest and breaks every amendment chain binding.
    """
    return sha256_bytes(frozen_file_bytes)


def git_commit_binding_problems(repo_root: Path, commit: str) -> list[str]:
    """Verify the pinned mumei-demo commit exists and is an ancestor of HEAD.

    The frozen document is committed into the repository after freezing, so the
    pinned commit cannot equal the committing commit; ancestry is the strongest
    machine-checkable binding. Failure of the git plumbing itself fails closed.
    """
    import subprocess

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True, text=True, check=False,
        )

    exists = git("cat-file", "-e", f"{commit}^{{commit}}")
    if exists.returncode != 0:
        return [f"harness_pins.mumei_demo_commit: not a commit in this repository: {commit}"]
    ancestor = git("merge-base", "--is-ancestor", commit, "HEAD")
    if ancestor.returncode != 0:
        return [f"harness_pins.mumei_demo_commit: not an ancestor of HEAD: {commit}"]
    return []


def flatten_json_paths(doc, prefix="") -> dict:
    """Flatten nested dict/list JSON into {dotted.path: value} for exact diff computation."""
    flat = {}
    if isinstance(doc, dict):
        if not doc:
            flat[prefix] = {}
        for key, value in doc.items():
            flat.update(flatten_json_paths(value, f"{prefix}.{key}" if prefix else key))
    elif isinstance(doc, list):
        if not doc:
            flat[prefix] = []
        for index, value in enumerate(doc):
            flat.update(flatten_json_paths(value, f"{prefix}[{index}]"))
    else:
        flat[prefix] = doc
    return flat


def json_diff_paths(before, after) -> set:
    """Root-relative field paths that differ between two JSON documents."""
    flat_before = flatten_json_paths(before)
    flat_after = flatten_json_paths(after)
    changed = set()
    sentinel = object()
    for path in set(flat_before) | set(flat_after):
        if flat_before.get(path, sentinel) != flat_after.get(path, sentinel):
            changed.add(path)
    return changed


def validate_amendment(doc, index_expected: int) -> list[str]:
    """Strict fail-closed validation of one amendment artifact (structural only)."""
    problems = []
    if not isinstance(doc, dict) or set(doc) != AMENDMENT_TOP_KEYS:
        problems.append(f"amendment: key set mismatch, must be exactly {sorted(AMENDMENT_TOP_KEYS)}")
        return problems
    if doc.get("schema") != AMENDMENT_SCHEMA:
        problems.append("amendment.schema: mismatch")
    if not isinstance(doc.get("amendment_index"), int) or isinstance(doc.get("amendment_index"), bool) or doc.get("amendment_index") != index_expected:
        problems.append(f"amendment.amendment_index: must be {index_expected} in chain order")
    if not isinstance(doc.get("parent_chain_sha256"), str) or not HEX64_RE.fullmatch(doc.get("parent_chain_sha256") or ""):
        problems.append("amendment.parent_chain_sha256: must be lowercase hex64")
    if not valid_iso_utc(doc.get("amended_at_utc")):
        problems.append("amendment.amended_at_utc: must be a real ISO-UTC timestamp")
    amended_fields = doc.get("amended_fields")
    if not isinstance(amended_fields, list) or not amended_fields or any(
        not isinstance(field, str) or not field.strip() for field in amended_fields
    ):
        problems.append("amendment.amended_fields: must be a non-empty list of non-empty field paths")
    elif len(amended_fields) != len(set(amended_fields)):
        problems.append("amendment.amended_fields: must not contain duplicates")
    if not isinstance(doc.get("rationale"), str) or not doc.get("rationale", "").strip():
        problems.append("amendment.rationale: must be non-empty structural rationale prose")
    if doc.get("outcome_independence_statement") != OUTCOME_INDEPENDENCE_STATEMENT:
        problems.append("amendment.outcome_independence_statement: exact text mismatch")
    if not isinstance(doc.get("amended_document_sha256"), str) or not HEX64_RE.fullmatch(doc.get("amended_document_sha256") or ""):
        problems.append("amendment.amended_document_sha256: must be lowercase hex64")
    return problems


def amendment_outcome_vocabulary_problems(doc) -> list[str]:
    """Structural outcome-independence check: measurement outcome vocabulary must not
    appear anywhere in the amendment outside the exact-text declaration field.

    This can only ever be structural non-reference evidence; the semantic truth of
    outcome independence is a human-judgment honest limit.
    """
    problems = []
    scan_target = {key: value for key, value in doc.items() if key != "outcome_independence_statement"}
    haystack = json.dumps(scan_target, sort_keys=True)
    for token in MEASUREMENT_OUTCOME_STATES:
        if re.search(rf"(?<![a-z_]){re.escape(token)}(?![a-z_])", haystack):
            problems.append(f"amendment: measurement outcome vocabulary {token!r} appears outside the declaration field")
    for token in OPERATIONAL_FAILURE_STATES:
        if re.search(rf"(?<![a-z_]){re.escape(token)}(?![a-z_])", haystack):
            problems.append(f"amendment: operational failure vocabulary {token!r} appears outside the declaration field")
    return problems


def verify_amendment_chain(
    frozen_bytes: bytes,
    amendment_entries: list[tuple[dict, bytes, object]],
    repo_root: Path,
) -> list[str]:
    """Verify a frozen document plus its amendment chain, machine-checkably.

    `amendment_entries` are (amendment_doc, amendment_file_bytes, effective_doc_obj)
    triples in chain order. Verified invariants:

    - the freeze pin is recomputed from the exact frozen file bytes; amendment index 0
      must chain to it and every later amendment to the previous amendment file digest
    - indices are consecutive from 0; timestamps are monotonically non-decreasing
    - `amended_document_sha256` matches the exact canonical bytes of the effective
      document supplied alongside the amendment
    - the diff between consecutive effective documents (frozen original first) touches
      exactly the paths enumerated in `amended_fields` — no more, no less
    - measurement outcome / operational failure vocabulary does not appear outside the
      exact-text declaration field
    """
    problems = []
    try:
        frozen_doc = strict_loads(frozen_bytes)
    except (ValueError, UnicodeDecodeError) as exc:
        return [f"frozen document strict json: {exc}"]
    problems.extend(validate_preregistration(frozen_doc, repo_root))
    if frozen_doc.get("state") != "frozen":
        problems.append("frozen document: state must be frozen for chain verification")
        return problems

    chain_digest = frozen_document_digest(frozen_bytes)
    previous_effective = frozen_doc
    freeze_timestamp = frozen_doc.get("created_at_utc")
    previous_timestamp = None
    immutable_fields = {"schema", "measurement_id", "state", "created_at_utc"}
    for position, (amendment, amendment_bytes, effective_doc) in enumerate(amendment_entries):
        label = f"amendment {position}"
        amendment_problems = validate_amendment(amendment, position)
        problems.extend(f"{label}: {problem}" for problem in amendment_problems)
        problems.extend(f"{label}: {problem}" for problem in amendment_outcome_vocabulary_problems(amendment))
        if amendment_problems:
            continue
        if amendment["parent_chain_sha256"] != chain_digest:
            problems.append(f"{label}: parent_chain_sha256 does not match the chain tip (post-freeze edit, reordering or wrong target)")
        if isinstance(effective_doc, dict):
            effective_bytes = canonical_json(effective_doc)
            if sha256_bytes(effective_bytes) != amendment["amended_document_sha256"]:
                problems.append(f"{label}: amended_document_sha256 does not match the supplied effective document bytes")
            diff = json_diff_paths(previous_effective, effective_doc)
            declared = set(amendment["amended_fields"])
            if diff != declared:
                problems.append(f"{label}: amended_fields {sorted(declared)} do not match the actual document diff {sorted(diff)}")
            immutable_touched = {path for path in diff if path.split(".")[0].split("[")[0] in immutable_fields or path in immutable_fields}
            if immutable_touched:
                problems.append(f"{label}: amendment touches immutable fields {sorted(immutable_touched)} (state/schema/measurement identity never change)")
            if effective_doc.get("state") != "frozen":
                problems.append(f"{label}: effective document state must remain frozen — amendments never unfreeze")
            effective_problems = validate_preregistration(effective_doc, repo_root)
            problems.extend(f"{label} effective document: {problem}" for problem in effective_problems)
            previous_effective = effective_doc
        elif effective_doc is None:
            problems.append(
                f"{label}: effective document is required — without it the amended_fields/diff "
                "binding cannot be verified and the chain check would pass vacuously"
            )
        else:
            problems.append(f"{label}: effective document must be a JSON object")
        timestamp = amendment["amended_at_utc"]
        if previous_timestamp is not None and timestamp < previous_timestamp:
            problems.append(f"{label}: amended_at_utc is not monotonically non-decreasing")
        if isinstance(freeze_timestamp, str) and valid_iso_utc(freeze_timestamp) and timestamp < freeze_timestamp:
            problems.append(f"{label}: amended_at_utc predates the freeze timestamp — amendments are post-freeze by definition")
        previous_timestamp = timestamp
        chain_digest = sha256_bytes(amendment_bytes)
    return problems


def corpus_committedness_problems(repo_root: Path, relpath: str, entries: list[dict]) -> list[str]:
    """Closed-input check: every pinned corpus file must be committed in git and
    no untracked/uncommitted file may exist under the corpus tree.

    Byte equality alone does not prove the bytes are versioned evidence; a
    corpus that only exists in a dirty working tree can be mutated without a
    trace. Failure of the git plumbing fails closed with a problem, never open.
    """
    import subprocess

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True, text=True, check=False,
        )

    inside = git("rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return [f"cohort.corpus_relpath: repository root is not a git work tree: {repo_root}"]
    listed = git("ls-files", "-z", "--", relpath)
    if listed.returncode != 0:
        return [f"cohort.corpus_relpath: git ls-files failed for {relpath}"]
    committed = sorted(
        path[len(relpath) + 1:]
        for path in listed.stdout.split("\0")
        if path.startswith(relpath + "/")
    )
    pinned = sorted(entry["path"] for entry in entries)
    if committed != pinned:
        return [
            "cohort.corpus_entries: pinned files do not match the committed file set "
            f"(committed-only: {sorted(set(committed) - set(pinned))}, pinned-only: {sorted(set(pinned) - set(committed))})"
        ]
    dirty = git("status", "--porcelain", "--", relpath)
    if dirty.returncode != 0:
        return ["cohort.corpus_relpath: git status failed for the corpus tree"]
    if dirty.stdout.strip():
        return ["cohort.corpus_entries: corpus tree has uncommitted changes"]
    # direct byte binding, immune to update-index --assume-unchanged/--skip-worktree:
    # every pinned corpus file's HEAD tree bytes must equal the pinned digest bytes
    problems = []
    for entry in entries:
        full = f"{relpath}/{entry['path']}"
        show = subprocess.run(
            ["git", "-C", str(repo_root), "show", f"HEAD:{full}"],
            capture_output=True, check=False,
        )
        if show.returncode != 0:
            problems.append(f"cohort.corpus_entries: no committed bytes at HEAD for {full}")
            continue
        if sha256_bytes(show.stdout) != entry["sha256"]:
            problems.append(
                f"cohort.corpus_entries: committed bytes at HEAD differ from the pinned digest for {full}; "
                "the pinned input bytes must be exactly the committed bytes"
            )
    return problems


def intervention_committedness_problems(repo_root: Path, relpath: str, index: int) -> list[str]:
    """Intervention artifact bytes are measurement input bytes: like the corpus,
    they must be committed closed inputs, not merely matching working-tree bytes.
    """
    import subprocess

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True, text=True, check=False,
        )

    tracked = git("ls-files", "--error-unmatch", "--", relpath)
    if tracked.returncode != 0:
        return [f"arms[{index}].intervention: artifact is not committed in git: {relpath}"]
    dirty = git("status", "--porcelain", "--", relpath)
    if dirty.returncode != 0:
        return [f"arms[{index}].intervention: git status failed for {relpath}"]
    if dirty.stdout.strip():
        return [f"arms[{index}].intervention: artifact has uncommitted changes: {relpath}"]
    # direct byte binding immune to update-index --assume-unchanged/--skip-worktree:
    # HEAD tree bytes must equal the working bytes being pinned — git status is
    # only a supplement because the assume-unchanged bit hides working drift from it
    show = subprocess.run(
        ["git", "-C", str(repo_root), "show", f"HEAD:{relpath}"],
        capture_output=True, check=False,
    )
    if show.returncode != 0:
        return [f"arms[{index}].intervention: no committed bytes at HEAD for {relpath}"]
    artifact = repo_root / relpath
    try:
        working = artifact.read_bytes()
    except OSError:
        return [f"arms[{index}].intervention: artifact unreadable: {relpath}"]
    if show.stdout != working:
        return [
            f"arms[{index}].intervention: committed bytes at HEAD differ from the working bytes for {relpath}; "
            "the pinned input bytes must be exactly the committed bytes"
        ]
    return []


def git_document_absent_in_commit(repo_root: Path, commit: str, doc_relpath: str) -> list[str]:
    """Non-fixed-point evidence: the frozen document path must not exist in the
    pinned base commit tree — the document cannot contain the hash of a commit
    that already contains the document.
    """
    import subprocess

    probe = subprocess.run(
        ["git", "-C", str(repo_root), "cat-file", "-e", f"{commit}:{doc_relpath}"],
        capture_output=True, check=False,
    )
    if probe.returncode == 0:
        return [
            f"harness_pins.mumei_demo_commit: base commit already contains the pre-registration "
            f"document path {doc_relpath}; the pin must be a base commit without the document"
        ]
    return []


def execution_binding_problems(
    binding,
    frozen_bytes: bytes,
    amendment_entries: list[tuple[dict, bytes]],
    repo_root: Path,
    receipt_bytes: bytes | None = None,
) -> list[str]:
    """Validate an execution-binding manifest against the frozen document bytes
    and amendment chain it claims to execute.

    The binding is the machine-checkable link between the pre-registered
    protocol and a future measurement execution: it re-pins the frozen digest
    (rehashed from the actual bytes, never trusted declaratively), the exact
    ordered amendment chain digests, and the execution start timestamp ordering.
    """
    problems = []
    if not isinstance(binding, dict) or set(binding) != EXECUTION_BINDING_KEYS:
        return [f"execution binding: key set mismatch, must be exactly {sorted(EXECUTION_BINDING_KEYS)}"]
    if binding.get("schema") != EXECUTION_BINDING_SCHEMA:
        problems.append("execution binding.schema: mismatch")
    actual_frozen = frozen_document_digest(frozen_bytes)
    if binding.get("frozen_doc_sha256") != actual_frozen:
        problems.append("execution binding.frozen_doc_sha256: does not match the rehashed frozen document bytes")
    if not isinstance(binding.get("freeze_receipt_sha256"), str) or not HEX64_RE.fullmatch(binding.get("freeze_receipt_sha256") or ""):
        problems.append("execution binding.freeze_receipt_sha256: must be lowercase hex64")
    elif receipt_bytes is None:
        problems.append("execution binding: freeze receipt bytes are required to verify freeze_receipt_sha256")
    elif sha256_bytes(receipt_bytes) != binding["freeze_receipt_sha256"]:
        problems.append("execution binding.freeze_receipt_sha256: does not match the receipt bytes")

    # the binding is only as strong as the frozen document it pins: validate the
    # frozen bytes themselves instead of trusting the digest match declaratively
    try:
        frozen_doc = strict_loads(frozen_bytes)
    except (ValueError, UnicodeDecodeError) as exc:
        frozen_doc = None
        problems.append(f"execution binding: frozen document strict json: {exc}")
    if frozen_doc is not None:
        problems.extend(
            f"execution binding frozen document: {problem}"
            for problem in validate_preregistration(frozen_doc, repo_root)
        )
        if frozen_doc.get("state") != "frozen":
            problems.append("execution binding: pinned document state must be frozen")

    # chain linkage: the amendments must form the exact chain rooted at the frozen
    # digest — first amendment chains to the frozen digest, every later one to the
    # previous amendment file digest — so unrelated amendment files or reordering
    # cannot pass vacuously. amendment shapes are validated strictly too.
    chain_tip = actual_frozen
    for index, (amendment_doc, amendment_bytes) in enumerate(amendment_entries):
        shape_problems = validate_amendment(amendment_doc, index) if isinstance(amendment_doc, dict) else ["not an object"]
        problems.extend(f"execution binding amendment {index}: {problem}" for problem in shape_problems)
        if isinstance(amendment_doc, dict) and not shape_problems:
            if amendment_doc["parent_chain_sha256"] != chain_tip:
                problems.append(
                    f"execution binding amendment {index}: parent_chain_sha256 does not continue the chain "
                    "from the frozen digest — unrelated or reordered amendment files are not this document's chain"
                )
        chain_tip = sha256_bytes(amendment_bytes)
    chain = binding.get("amendment_chain_digests")
    if not isinstance(chain, list) or any(not isinstance(item, str) or not HEX64_RE.fullmatch(item or "") for item in chain or []):
        problems.append("execution binding.amendment_chain_digests: must be a list of lowercase hex64 digests")
    elif len(chain) != len(amendment_entries):
        problems.append(
            f"execution binding.amendment_chain_digests: length {len(chain)} does not match the amendment chain length {len(amendment_entries)}"
        )
    else:
        for index, ((amendment_doc, amendment_bytes), recorded) in enumerate(zip(amendment_entries, chain, strict=True)):
            if sha256_bytes(amendment_bytes) != recorded:
                problems.append(f"execution binding.amendment_chain_digests[{index}]: does not match the amendment file bytes")
    if not valid_iso_utc(binding.get("execution_start_utc")):
        problems.append("execution binding.execution_start_utc: must be a real ISO-UTC timestamp")
    else:
        start = binding["execution_start_utc"]
        # freeze → execution ordering is necessary regardless of whether the
        # chain has amendments — a pre-freeze execution start is never valid.
        if frozen_doc is not None:
            frozen_created = frozen_doc.get("created_at_utc")
            if isinstance(frozen_created, str) and valid_iso_utc(frozen_created) and not frozen_created < start:
                problems.append(
                    f"execution binding: frozen document created_at_utc {frozen_created} is not before execution_start_utc "
                    "(timestamps are self-declared; this ordering is necessary but not sufficient pre-execution evidence)"
                )
        for index, (amendment_doc, _) in enumerate(amendment_entries):
            amended = amendment_doc.get("amended_at_utc") if isinstance(amendment_doc, dict) else None
            if isinstance(amended, str) and valid_iso_utc(amended) and not amended < start:
                problems.append(
                    f"execution binding: amendment {index} timestamp {amended} is not before execution_start_utc "
                    "(timestamps are self-declared; this ordering is necessary but not sufficient pre-execution evidence)"
                )
    evidence_commit = binding.get("evidence_commit")
    if not isinstance(evidence_commit, str) or not HEX40_RE.fullmatch(evidence_commit or ""):
        problems.append("execution binding.evidence_commit: must be lowercase hex40")
    else:
        problems.extend(
            problem.replace("harness_pins.mumei_demo_commit", "execution binding.evidence_commit")
            for problem in git_commit_binding_problems(repo_root, evidence_commit)
        )
    return problems


def validate_preregistration(doc, repo_root: Path) -> list[str]:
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

        relpath = cohort.get("corpus_relpath")
        if not isinstance(relpath, str) or _unsafe_relpath(relpath or ""):
            problems.append("cohort.corpus_relpath: must be a safe repo-relative POSIX path")
        elif relpath == "tests/fixtures" or relpath.startswith("tests/fixtures/"):
            problems.append("cohort.corpus_relpath: test fixture trees are never a measurement corpus")
        elif not any("corpus_entries" in p for p in problems):
            # input-bytes closure: the corpus bytes must live inside the repository at the
            # pinned relpath; the validator always rescans them (drift is never optional).
            live_dir = repo_root / relpath
            try:
                live = scan_corpus(live_dir, containment_root=repo_root)
            except (ValueError, OSError) as exc:
                problems.append(f"cohort corpus rescan failed: {exc}")
            else:
                if live != entries:
                    problems.append("cohort.corpus_entries: live corpus bytes do not match the pinned entries")
                else:
                    closure_problems = corpus_committedness_problems(repo_root, relpath, entries)
                    problems.extend(closure_problems)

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
                            probe = repo_root
                            symlinked = None
                            for component in relpath.split("/"):
                                probe = probe / component
                                if probe.is_symlink():
                                    symlinked = probe
                                    break
                            if symlinked is not None:
                                problems.append(f"arms[{index}].intervention: artifact path has a symlink component: {symlinked}")
                            elif not artifact.is_file():
                                problems.append(f"arms[{index}].intervention: pinned artifact missing: {relpath}")
                            else:
                                root_real = Path(os.path.realpath(repo_root))
                                artifact_real = Path(os.path.realpath(artifact))
                                if artifact_real != root_real and root_real not in artifact_real.parents:
                                    problems.append(f"arms[{index}].intervention: artifact escapes the repository root: {relpath}")
                                elif sha256_bytes(artifact.read_bytes()) != digest:
                                    problems.append(f"arms[{index}].intervention: artifact digest mismatch: {relpath}")
                                else:
                                    problems.extend(intervention_committedness_problems(repo_root, relpath, index))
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
            else:
                problems.extend(git_commit_binding_problems(repo_root, harness["mumei_demo_commit"]))
            for field in ("mumei_version", "z3_version", "model", "endpoint"):
                if not isinstance(harness.get(field), str) or not harness[field].strip():
                    problems.append(f"harness_pins.{field}: frozen state requires non-empty")
            endpoint = harness.get("endpoint")
            if isinstance(endpoint, str) and endpoint.strip():
                import urllib.parse

                try:
                    parts = urllib.parse.urlsplit(endpoint)
                except ValueError:
                    problems.append("harness_pins.endpoint: malformed URL (unparseable)")
                    parts = None
            else:
                parts = None
            if isinstance(endpoint, str) and any(ord(c) < 0x21 or ord(c) == 0x7f for c in endpoint):
                problems.append("harness_pins.endpoint: whitespace/control characters are never allowed")
                parts = None
            if parts is not None:
                if parts.username is not None or parts.password is not None:
                    problems.append("harness_pins.endpoint: userinfo is never allowed (credential-bearing URLs are forbidden)")
                if parts.query:
                    problems.append("harness_pins.endpoint: query components are never allowed (they can carry credentials)")
                if parts.fragment:
                    problems.append("harness_pins.endpoint: fragment components are never allowed")
                if not parts.scheme or not parts.hostname:
                    problems.append("harness_pins.endpoint: must be an absolute URL with scheme and host")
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


def read_intervention_artifact_safe(repo_root: Path, relpath) -> tuple[bytes | None, list[str]]:
    """Read an intervention artifact only after every containment check passes.

    Digest computation must never read bytes through a symlink escape, so the
    relpath shape, every path component's symlink status, canonical containment
    inside the repo root, and committedness are all verified before a single
    byte is read.
    """
    problems = []
    if not isinstance(relpath, str) or _unsafe_relpath(relpath):
        return None, [f"intervention artifact: unsafe relpath: {relpath!r}"]
    artifact = repo_root / relpath
    probe = repo_root
    for component in relpath.split("/"):
        probe = probe / component
        if probe.is_symlink():
            return None, [f"intervention artifact: path has a symlink component: {probe}"]
    if not artifact.is_file():
        return None, [f"intervention artifact missing: {relpath}"]
    root_real = Path(os.path.realpath(repo_root))
    artifact_real = Path(os.path.realpath(artifact))
    if artifact_real == root_real or root_real not in artifact_real.parents:
        return None, [f"intervention artifact escapes the repository root: {relpath}"]
    committed = intervention_committedness_problems(repo_root, relpath, -1)
    if committed:
        return None, committed
    return artifact.read_bytes(), []


def freeze_transition(
    template_doc: dict,
    repo_root: Path,
    doc_relpath: str | None,
    mumei_version: str,
    z3_version: str,
    model: str,
    endpoint: str,
    temperature: float,
    verifier_binary: Path,
) -> tuple[dict, list[str]]:
    """Perform the template → frozen transition mechanically.

    Everything the freeze fills in is machine-derived — never operator-typed:
    the base commit is HEAD, the timestamp is the current UTC second, the
    verifier binary digest is rehashed from the binary bytes, and treatment-arm
    intervention artifact digests are rehashed from the pinned files. Fields
    that carry meaning (hypothesis, endpoint definitions, descriptions) must
    already be filled in the template; the freeze never invents them.
    """
    problems = []
    if template_doc.get("state") != "template":
        return template_doc, ["freeze: input document state must be template"]
    import subprocess

    head = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    if head.returncode != 0:
        return template_doc, ["freeze: git rev-parse HEAD failed; freeze requires a git work tree"]
    base_commit = head.stdout.strip()

    status = subprocess.run(
        ["git", "-C", str(repo_root), "status", "--porcelain"],
        capture_output=True, text=True, check=False,
    )
    if status.returncode != 0:
        return template_doc, ["freeze: git status failed"]
    dirty_entries = [line for line in status.stdout.splitlines() if line.strip()]
    allowed = {doc_relpath} if doc_relpath else set()
    unexpected = []
    for line in dirty_entries:
        path = line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path not in allowed:
            unexpected.append(path)
    if unexpected:
        return template_doc, [
            "freeze: refusing to freeze with a dirty working tree outside the pre-registration "
            f"document itself (uncommitted: {sorted(unexpected)}); commit or stash first so the "
            "base commit pin captures the real harness state"
        ]

    if not verifier_binary.is_file():
        return template_doc, [f"freeze: verifier binary missing: {verifier_binary}"]
    binary_digest = sha256_bytes(verifier_binary.read_bytes())

    frozen = json.loads(json.dumps(template_doc))  # deep copy, JSON-pure
    frozen["state"] = "frozen"
    frozen["created_at_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    frozen["harness_pins"].update({
        "mumei_demo_commit": base_commit,
        "mumei_version": mumei_version,
        "verifier_binary_sha256": binary_digest,
        "z3_version": z3_version,
        "model": model,
        "endpoint": endpoint,
        "temperature": temperature,
    })
    for index, arm in enumerate(frozen["arms"]):
        intervention = arm["intervention"]
        relpath = intervention.get("artifact_relpath")
        if relpath is not None:
            raw, read_problems = read_intervention_artifact_safe(repo_root, relpath)
            if read_problems:
                problems.extend(f"freeze: arms[{index}] {problem}" for problem in read_problems)
            else:
                intervention["artifact_sha256"] = sha256_bytes(raw)
    if problems:
        return template_doc, problems

    # self-sealing: the frozen document must pass full strict validation at freeze
    # time, or the freeze itself is void — a freeze that emits an invalid document
    # is machinery failure, not a measurement defect.
    validation = validate_preregistration(frozen, repo_root)
    if validation:
        return template_doc, [f"freeze: self-sealing validation failed: {problem}" for problem in validation]
    return frozen, []


def build_freeze_receipt(frozen_bytes: bytes, corpus_digest_value: str, validator_script: Path) -> dict:
    return {
        "schema": FREEZE_RECEIPT_SCHEMA,
        "frozen_doc_sha256": sha256_bytes(frozen_bytes),
        "frozen_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mumei_demo_base_commit": None,  # filled by caller from the frozen document
        "validator_script_sha256": sha256_bytes(validator_script.read_bytes()),
        "corpus_digest": corpus_digest_value,
    }


def validate_freeze_receipt(receipt, expected_frozen_bytes: bytes, validator_script: Path, frozen_doc=None) -> list[str]:
    problems = []
    if not isinstance(receipt, dict) or set(receipt) != FREEZE_RECEIPT_KEYS:
        return [f"freeze receipt: key set mismatch, must be exactly {sorted(FREEZE_RECEIPT_KEYS)}"]
    if receipt.get("schema") != FREEZE_RECEIPT_SCHEMA:
        problems.append("freeze receipt.schema: mismatch")
    if receipt.get("frozen_doc_sha256") != sha256_bytes(expected_frozen_bytes):
        problems.append("freeze receipt.frozen_doc_sha256: does not match the frozen document bytes")
    if not valid_iso_utc(receipt.get("frozen_at_utc")):
        problems.append("freeze receipt.frozen_at_utc: must be a real ISO-UTC timestamp")
    if not isinstance(receipt.get("mumei_demo_base_commit"), str) or not HEX40_RE.fullmatch(receipt.get("mumei_demo_base_commit") or ""):
        problems.append("freeze receipt.mumei_demo_base_commit: must be lowercase hex40")
    if receipt.get("validator_script_sha256") != sha256_bytes(validator_script.read_bytes()):
        problems.append("freeze receipt.validator_script_sha256: does not match this validator script bytes")
    if not isinstance(receipt.get("corpus_digest"), str) or not HEX64_RE.fullmatch(receipt.get("corpus_digest") or ""):
        problems.append("freeze receipt.corpus_digest: must be lowercase hex64")
    if isinstance(frozen_doc, dict) and not problems:
        if receipt.get("mumei_demo_base_commit") != (frozen_doc.get("harness_pins") or {}).get("mumei_demo_commit"):
            problems.append("freeze receipt.mumei_demo_base_commit: does not match the frozen document harness pin")
        if receipt.get("corpus_digest") != (frozen_doc.get("cohort") or {}).get("corpus_digest"):
            problems.append("freeze receipt.corpus_digest: does not match the frozen document cohort digest")
    return problems


def _document_base_commit_problems(doc, input_path: Path, repo_root: Path) -> list[str]:
    """Non-fixed-point check wired at the CLI layer, where the document path is known:
    the pinned base commit tree must not contain the document itself.
    """
    if not isinstance(doc, dict) or doc.get("state") != "frozen":
        return []
    commit = (doc.get("harness_pins") or {}).get("mumei_demo_commit")
    if not isinstance(commit, str) or not HEX40_RE.fullmatch(commit or ""):
        return []
    root_real = Path(os.path.realpath(repo_root))
    try:
        input_real = Path(os.path.realpath(input_path))
    except OSError:
        return []
    if input_real == root_real or root_real not in input_real.parents:
        return []
    relpath = input_real.relative_to(root_real).as_posix()
    return git_document_absent_in_commit(repo_root, commit, relpath)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    cohort = sub.add_parser("build-cohort", help="pin a corpus directory into a cohort object")
    cohort.add_argument("--corpus-dir", type=Path, required=True)
    cohort.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])

    template = sub.add_parser("build-template", help="emit a template-state pre-registration document")
    template.add_argument("--measurement-id", required=True)
    template.add_argument("--corpus-dir", type=Path, required=True)
    template.add_argument("--rounds", type=int, default=10)
    template.add_argument("--arm-ids", nargs="+", default=["baseline", "treatment"])
    template.add_argument("--interleaving", default="round-robin")
    template.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])

    validate = sub.add_parser("validate", help="strictly validate a pre-registration document")
    validate.add_argument("--input", type=Path, required=True)
    validate.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])

    frozen = sub.add_parser(
        "verify-frozen",
        help="validate a frozen document and print its freeze pin (sha256 of exact bytes)",
    )
    frozen.add_argument("--input", type=Path, required=True)
    frozen.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])

    chain = sub.add_parser(
        "verify-chain",
        help="verify a frozen document plus its amendment chain against the freeze pin",
    )
    chain.add_argument("--input", type=Path, required=True)
    chain.add_argument("--amendments", type=Path, nargs="+", action="append", default=[])
    chain.add_argument("--effective-docs", type=Path, nargs="+", action="append", default=[],
                       help="effective post-amendment documents, parallel to --amendments")
    chain.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])

    freeze = sub.add_parser(
        "freeze",
        help="mechanically transition a template document to frozen state (dirty-tree refusal, self-sealing, receipt)",
    )
    freeze.add_argument("--input", type=Path, required=True, help="template-state document")
    freeze.add_argument("--output", type=Path, required=True, help="frozen document output path")
    freeze.add_argument("--receipt-output", type=Path, required=True)
    freeze.add_argument("--mumei-version", required=True)
    freeze.add_argument("--z3-version", required=True)
    freeze.add_argument("--model", required=True)
    freeze.add_argument("--endpoint", required=True)
    freeze.add_argument("--temperature", type=float, required=True)
    freeze.add_argument("--verifier-binary", type=Path, required=True)
    freeze.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])

    binding = sub.add_parser(
        "verify-binding",
        help="validate an execution-binding manifest against frozen bytes and its amendment chain",
    )
    binding.add_argument("--binding", type=Path, required=True)
    binding.add_argument("--input", type=Path, required=True, help="frozen document")
    binding.add_argument("--amendments", type=Path, nargs="+", action="append", default=[])
    binding.add_argument("--receipt", type=Path, required=True, help="freeze receipt bytes pinned by the binding")
    binding.add_argument("--effective-docs", type=Path, nargs="+", action="append", default=[],
                         help="effective post-amendment documents, parallel to --amendments")
    binding.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    # repeated --amendments/--effective-docs flags accumulate via action="append"
    # (nested lists); flatten so no occurrence is silently dropped
    for attr in ("amendments", "effective_docs"):
        value = getattr(args, attr, None)
        if value and isinstance(value[0], list):
            setattr(args, attr, [item for group in value for item in group])
    if args.command == "build-cohort":
        sys.stdout.buffer.write(canonical_json(build_cohort(args.corpus_dir, args.repo_root)))
        return 0
    if args.command == "build-template":
        doc = build_template(args.measurement_id, args.corpus_dir, args.rounds, args.arm_ids, args.interleaving, args.repo_root)
        sys.stdout.buffer.write(canonical_json(doc))
        return 0
    if args.command == "validate":
        try:
            doc = strict_load(args.input)
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"strict json: {exc}"]}, indent=2, sort_keys=True))
            return 1
        problems = validate_preregistration(doc, args.repo_root)
        problems.extend(_document_base_commit_problems(doc, args.input, args.repo_root))
        outcome = "valid" if not problems else "invalid"
        print(json.dumps({"schema": SCHEMA, "outcome": outcome, "problems": problems}, indent=2, sort_keys=True))
        return 0 if not problems else 1
    if args.command == "verify-frozen":
        try:
            raw = args.input.read_bytes()
        except OSError as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"input unreadable: {exc}"]}, indent=2, sort_keys=True))
            return 1
        try:
            doc = strict_loads(raw)
        except (ValueError, UnicodeDecodeError) as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"strict json: {exc}"]}, indent=2, sort_keys=True))
            return 1
        problems = validate_preregistration(doc, args.repo_root)
        problems.extend(_document_base_commit_problems(doc, args.input, args.repo_root))
        if doc.get("state") != "frozen":
            problems.append("state must be frozen for verify-frozen")
        digest = frozen_document_digest(raw)
        outcome = "valid" if not problems else "invalid"
        print(json.dumps({
            "schema": SCHEMA,
            "outcome": outcome,
            "frozen_document_digest": digest,
            "problems": problems,
        }, indent=2, sort_keys=True))
        return 0 if not problems else 1
    if args.command == "verify-chain":
        try:
            raw = args.input.read_bytes()
        except OSError as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"input unreadable: {exc}"]}, indent=2, sort_keys=True))
            return 1
        if len(args.effective_docs) not in (0, len(args.amendments)):
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [
                "--effective-docs must be empty or exactly parallel to --amendments"
            ]}, indent=2, sort_keys=True))
            return 1
        if args.amendments and not args.effective_docs:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [
                "--effective-docs are mandatory whenever amendments are supplied: without the "
                "effective documents the amended_fields/diff binding cannot be verified and the "
                "chain check would pass vacuously"
            ]}, indent=2, sort_keys=True))
            return 1
        amendment_entries = []
        load_problems = []
        for position, path in enumerate(args.amendments):
            try:
                amendment_bytes = path.read_bytes()
                amendment_doc = strict_loads(amendment_bytes)
            except (ValueError, UnicodeDecodeError, OSError) as exc:
                load_problems.append(f"{path}: strict json: {exc}")
                continue
            effective_doc = None
            if args.effective_docs:
                try:
                    effective_doc = strict_loads(args.effective_docs[position].read_bytes())
                except (ValueError, UnicodeDecodeError, OSError) as exc:
                    load_problems.append(f"{args.effective_docs[position]}: strict json: {exc}")
                    continue
            amendment_entries.append((amendment_doc, amendment_bytes, effective_doc))
        if load_problems:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": load_problems}, indent=2, sort_keys=True))
            return 1
        try:
            chain_frozen_doc = strict_loads(raw)
        except (ValueError, UnicodeDecodeError):
            chain_frozen_doc = None
        problems = verify_amendment_chain(raw, amendment_entries, args.repo_root)
        if isinstance(chain_frozen_doc, dict):
            problems.extend(_document_base_commit_problems(chain_frozen_doc, args.input, args.repo_root))
        outcome = "valid" if not problems else "invalid"
        print(json.dumps({
            "schema": SCHEMA,
            "outcome": outcome,
            "frozen_document_digest": frozen_document_digest(raw),
            "amendment_count": len(amendment_entries),
            "problems": problems,
        }, indent=2, sort_keys=True))
        return 0 if not problems else 1
    if args.command == "freeze":
        try:
            template_doc = strict_load(args.input)
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"strict json: {exc}"]}, indent=2, sort_keys=True))
            return 1
        root_real = Path(os.path.realpath(args.repo_root))
        out_real = Path(os.path.realpath(args.output.parent)) / args.output.name
        doc_relpath = None
        if out_real != root_real and root_real in out_real.parents:
            doc_relpath = out_real.relative_to(root_real).as_posix()
        frozen, problems = freeze_transition(
            template_doc, args.repo_root, doc_relpath,
            args.mumei_version, args.z3_version, args.model, args.endpoint,
            args.temperature, args.verifier_binary,
        )
        if problems:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": problems}, indent=2, sort_keys=True))
            return 1
        frozen_bytes = canonical_json(frozen)
        path_problems = []
        for label, candidate in (("output", args.output), ("receipt-output", args.receipt_output)):
            if candidate.is_symlink():
                path_problems.append(f"freeze: {label} path must not be a symlink: {candidate}")
            if candidate.exists():
                path_problems.append(f"freeze: refusing to overwrite existing {label}: {candidate}")
            parent = candidate.parent
            probe = parent
            while probe != probe.parent:
                if probe.exists() and probe.is_symlink():
                    path_problems.append(f"freeze: {label} parent path has a symlink component: {probe}")
                    break
                probe = probe.parent
            root_real2 = Path(os.path.realpath(args.repo_root))
            parent_real = Path(os.path.realpath(parent)) if parent.exists() else None
            if parent_real is not None and parent_real != root_real2 and root_real2 not in parent_real.parents:
                path_problems.append(f"freeze: {label} path escapes the repository root: {candidate}")
        if args.output.resolve() == args.receipt_output.resolve() or os.path.realpath(args.output) == os.path.realpath(args.receipt_output):
            path_problems.append("freeze: output and receipt-output must be different paths")
        if path_problems:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": path_problems}, indent=2, sort_keys=True))
            return 1
        receipt = build_freeze_receipt(frozen_bytes, frozen["cohort"]["corpus_digest"], Path(__file__).resolve())
        receipt["mumei_demo_base_commit"] = frozen["harness_pins"]["mumei_demo_commit"]
        receipt_problems = validate_freeze_receipt(receipt, frozen_bytes, Path(__file__).resolve(), frozen_doc=frozen)
        if receipt_problems:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": receipt_problems}, indent=2, sort_keys=True))
            return 1
        # preflight both destinations before writing anything: parents must be
        # existing directories inside the repo — a failure here must never leave
        # a partial frozen/receipt pair behind
        preflight_problems = []
        for label, candidate in (("output", args.output), ("receipt-output", args.receipt_output)):
            parent = candidate.parent
            if not parent.is_dir():
                preflight_problems.append(f"freeze: {label} parent is not an existing directory: {parent}")
            elif parent.is_symlink():
                preflight_problems.append(f"freeze: {label} parent must not be a symlink: {parent}")
            elif not os.access(parent, os.W_OK):
                preflight_problems.append(f"freeze: {label} parent is not writable: {parent}")
        if preflight_problems:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": preflight_problems}, indent=2, sort_keys=True))
            return 1
        # atomic pair: both payloads are fully computed and validated before any
        # byte hits the filesystem; write to temp siblings then rename so an IO
        # failure leaves at most an unreferenced temp file, never a partial pair
        import tempfile

        out_tmp_path = rcp_tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as out_tmp:
                out_tmp.write(frozen_bytes)
                out_tmp_path = Path(out_tmp.name)
            with tempfile.NamedTemporaryFile(dir=args.receipt_output.parent, delete=False) as rcp_tmp:
                rcp_tmp.write(canonical_json(receipt))
                rcp_tmp_path = Path(rcp_tmp.name)
        except OSError as exc:
            for tmp_file in (out_tmp_path, rcp_tmp_path):
                if tmp_file is not None:
                    tmp_file.unlink(missing_ok=True)
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"freeze: write failed: {exc}"]}, indent=2, sort_keys=True))
            return 1
        # rename phase: if the second rename fails, remove the first renamed half
        # so the filesystem never carries a partial frozen/receipt pair
        renamed = []
        try:
            os.rename(out_tmp_path, args.output)
            renamed.append(args.output)
            os.rename(rcp_tmp_path, args.receipt_output)
            renamed.append(args.receipt_output)
        except OSError as exc:
            for done in renamed:
                done.unlink(missing_ok=True)
            for tmp_file in (out_tmp_path, rcp_tmp_path):
                if tmp_file is not None and tmp_file.exists():
                    tmp_file.unlink(missing_ok=True)
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"freeze: write failed: {exc}"]}, indent=2, sort_keys=True))
            return 1
        print(json.dumps({
            "schema": SCHEMA,
            "outcome": "frozen",
            "frozen_document_digest": sha256_bytes(frozen_bytes),
            "receipt_digest": sha256_bytes(canonical_json(receipt)),
            "problems": [],
        }, indent=2, sort_keys=True))
        return 0
    if args.command == "verify-binding":
        try:
            binding = strict_load(args.binding)
            frozen_raw = args.input.read_bytes()
            frozen_doc_for_receipt = strict_loads(frozen_raw)
            receipt_raw = args.receipt.read_bytes()
            receipt_doc = strict_loads(receipt_raw)
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [f"strict json: {exc}"]}, indent=2, sort_keys=True))
            return 1
        if len(args.effective_docs) not in (0, len(args.amendments)):
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [
                "--effective-docs must be empty or exactly parallel to --amendments"
            ]}, indent=2, sort_keys=True))
            return 1
        if args.amendments and not args.effective_docs:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": [
                "--effective-docs are mandatory whenever amendments are supplied: without the "
                "effective documents the amended_fields/diff binding cannot be verified and the "
                "executor's final protocol binding is unknown"
            ]}, indent=2, sort_keys=True))
            return 1
        amendment_entries = []
        chain_entries = []
        load_problems = []
        for position, path in enumerate(args.amendments):
            try:
                amendment_bytes = path.read_bytes()
                amendment_doc = strict_loads(amendment_bytes)
            except (ValueError, UnicodeDecodeError, OSError) as exc:
                load_problems.append(f"{path}: strict json: {exc}")
                continue
            effective_doc = None
            if args.effective_docs:
                try:
                    effective_doc = strict_loads(args.effective_docs[position].read_bytes())
                except (ValueError, UnicodeDecodeError, OSError) as exc:
                    load_problems.append(f"{args.effective_docs[position]}: strict json: {exc}")
                    continue
            amendment_entries.append((amendment_doc, amendment_bytes))
            chain_entries.append((amendment_doc, amendment_bytes, effective_doc))
        if load_problems:
            print(json.dumps({"schema": SCHEMA, "outcome": "invalid", "problems": load_problems}, indent=2, sort_keys=True))
            return 1
        problems = execution_binding_problems(binding, frozen_raw, amendment_entries, args.repo_root, receipt_bytes=receipt_raw)
        if isinstance(frozen_doc_for_receipt, dict):
            problems.extend(_document_base_commit_problems(frozen_doc_for_receipt, args.input, args.repo_root))
        # the executor must bind to a known final protocol: run the same effective-document
        # digest/exact-diff/state/immutable validation as verify-chain over the chain
        problems.extend(
            f"execution binding chain: {problem}"
            for problem in verify_amendment_chain(frozen_raw, chain_entries, args.repo_root)
        )
        problems.extend(
            f"execution binding freeze receipt: {problem}"
            for problem in validate_freeze_receipt(
                receipt_doc, frozen_raw, Path(__file__).resolve(), frozen_doc=frozen_doc_for_receipt
            )
        )
        # binding committedness: the binding document cannot contain the hash of the
        # commit that contains itself, so instead of tree byte-binding it is verified
        # as committed-and-clean at HEAD — tracked in git with no working-tree drift.
        import subprocess as sp_mod

        try:
            binding_real = Path(os.path.realpath(args.binding))
            root_real_b = Path(os.path.realpath(args.repo_root))
        except OSError as exc:
            problems.append(f"execution binding: cannot resolve binding/repository paths: {exc}")
            binding_real = None
            root_real_b = None
        if binding_real is not None and root_real_b is not None:
            written_binding = Path(os.path.abspath(args.binding))
            if written_binding != binding_real:
                problems.append(
                    f"execution binding: binding document path has a symlink component: {args.binding} "
                    f"resolves to {binding_real}"
                )
            if root_real_b not in binding_real.parents:
                problems.append(
                    f"execution binding: binding document is outside the repository root: {args.binding}; "
                    "committedness cannot be verified and verification fails closed"
                )
            else:
                brel = binding_real.relative_to(root_real_b).as_posix()
                show = sp_mod.run(
                    ["git", "-C", str(args.repo_root), "show", f"HEAD:{brel}"],
                    capture_output=True, check=False,
                )
                if show.returncode != 0:
                    problems.append(f"execution binding: binding document is not committed at HEAD: {brel}")
                else:
                    try:
                        local_binding_bytes = binding_real.read_bytes()
                    except OSError as exc:
                        local_binding_bytes = None
                        problems.append(f"execution binding: cannot read binding bytes: {exc}")
                    if local_binding_bytes is not None and show.stdout != local_binding_bytes:
                        problems.append(
                            f"execution binding: binding document bytes at HEAD differ from the verified bytes: {brel}; "
                            "the binding must be committed and clean — raw byte equality, no canonicalization exceptions"
                        )
        # evidence-commit binding: the pinned evidence commit must actually contain
        # the protocol artifacts it claims to evidence — ancestry alone does not bind
        # the bytes into the commit tree.
        evidence_commit = binding.get("evidence_commit") if isinstance(binding, dict) else None
        if isinstance(evidence_commit, str) and HEX40_RE.fullmatch(evidence_commit or ""):
            import subprocess as sp

            root_real = Path(os.path.realpath(args.repo_root))
            candidate_inputs = [args.input, args.receipt, *args.amendments, *args.effective_docs]
            for candidate in candidate_inputs:
                try:
                    candidate_real = Path(os.path.realpath(candidate))
                except OSError as exc:
                    problems.append(f"execution binding: cannot resolve protocol artifact path {candidate}: {exc}")
                    continue
                if candidate_real == root_real or root_real not in candidate_real.parents:
                    problems.append(
                        f"execution binding: protocol artifact is outside the repository root: {candidate}; "
                        "the evidence commit tree binding cannot cover it and verification fails closed"
                    )
                    continue
                # closed artifact identity: no component of the as-written path
                # may be a symlink — realpath resolution alone would accept a
                # symlink that happens to resolve back inside the repository,
                # decoupling the verified bytes from the committed path identity
                written = Path(os.path.abspath(candidate))
                if written != candidate_real:
                    problems.append(
                        f"execution binding: protocol artifact path has a symlink component: {candidate} "
                        f"resolves to {candidate_real}"
                    )
                    continue
                relpath = candidate_real.relative_to(root_real).as_posix()
                # raw bytes equality, not mere path existence: the evidence commit
                # must bind the exact pre-execution artifact bytes being verified
                # (frozen document, freeze receipt, amendments, effective docs).
                # The binding document itself is never a tree candidate — it is
                # verified separately via committed-and-clean HEAD raw bytes.
                probe = sp.run(
                    ["git", "-C", str(args.repo_root), "show", f"{evidence_commit}:{relpath}"],
                    capture_output=True, check=False,
                )
                if probe.returncode != 0:
                    problems.append(
                        f"execution binding: evidence commit {evidence_commit[:12]} does not contain {relpath}; "
                        "the evidence commit must bind the protocol artifact bytes into its tree"
                    )
                    continue
                try:
                    local_bytes = candidate_real.read_bytes()
                except OSError as exc:
                    problems.append(f"execution binding: cannot read protocol artifact bytes {candidate}: {exc}")
                    continue
                tree_bytes = probe.stdout
                if tree_bytes != local_bytes:
                    problems.append(
                        f"execution binding: evidence commit tree bytes for {relpath} differ from the "
                        "verified artifact bytes; the evidence commit must bind the exact bytes under verification"
                    )
        outcome = "valid" if not problems else "invalid"
        print(json.dumps({"schema": EXECUTION_BINDING_SCHEMA, "outcome": outcome, "problems": problems}, indent=2, sort_keys=True))
        return 0 if not problems else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
