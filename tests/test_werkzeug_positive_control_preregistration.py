"""Closed-world checks for the Werkzeug positive-control pre-registration."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md"
MANIFEST = ROOT / "proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json"
REPORT = ROOT / "docs/analysis/2026-12-12-werkzeug-positive-control-execution.md"
LAYOUT = ROOT / "docs/schemas/oss-positive-control-target-manifest-v1.md"
REGISTRY = ROOT / "schemas/registry.json"
SCHEMA = "mumei-demo.oss-positive-control-target-manifest/v1"

TOP_KEYS = {
    "schema",
    "cohort_id",
    "registration_status",
    "preregistration",
    "selection",
    "lane",
    "toolchain",
    "positive_control",
    "targets",
    "license_file",
    "artifact_policy",
}
SELECTION_KEYS = {
    "selected_by",
    "selection_date",
    "selection_before_mumei_findings",
    "mumei_audit_run_before_selection",
    "candidate_screening_note",
}
LANE_KEYS = {
    "lane_id",
    "llm_calls_permitted",
    "target_code_executed",
    "network_exploit_or_server_execution_permitted",
    "forbidden_flags",
    "closed_environment",
}
CLOSED_ENV_KEYS = {
    "construction",
    "exact_keyset",
    "fixed_assignments",
    "dynamic_keys",
    "inherited_env_permitted",
    "llm_credential_keys_absent",
}
EXPECTED_KEYSET = [
    "HOME",
    "LC_ALL",
    "MUMEI_BIN",
    "MUMEI_SPEC_CACHE_DIR",
    "PATH",
    "PYTHONHASHSEED",
    "PYTHONPATH",
    "PYTHON_DOTENV_DISABLED",
    "TMPDIR",
]
EXPECTED_FIXED = {
    "LC_ALL": "C.UTF-8",
    "MUMEI_SPEC_CACHE_DIR": "",
    "PATH": "/usr/bin:/bin",
    "PYTHONHASHSEED": "0",
    "PYTHON_DOTENV_DISABLED": "1",
}
EXPECTED_DYNAMIC = ["HOME", "MUMEI_BIN", "PYTHONPATH", "TMPDIR"]
TOOLCHAIN_KEYS = {
    "mumei_commit_sha",
    "mumei_binary_sha256",
    "mumei_version",
    "mumei_agent_commit_sha",
    "mumei_agent_uv_lock_sha256",
    "mumei_agent_pyproject_sha256",
    "python_version",
    "uv_binary_sha256",
    "uv_version",
}
HARNESS_PROVENANCE_KEYS = [
    "base_interpreter",
    "checkout_pycache_free",
    "checkout_startup_customization_free",
    "checkout_venv_free",
    "dotenv_absent_in_checkout",
    "environment_built_from_pinned_lock",
    "environment_construction_command",
    "environment_construction_cwd",
    "environment_construction_env_keyset",
    "environment_construction_env_values",
    "environment_construction_exit_code",
    "mumei_agent_checkout_clean",
    "mumei_agent_commit_match",
    "mumei_agent_ignored_files",
    "mumei_agent_untracked_files",
    "pyproject_sha256_match",
    "python_executable",
    "python_executable_outside_checkout",
    "uv_binary_path",
    "uv_binary_sha256_match",
    "uv_lock_sha256_match",
    "uv_version",
    "venv_probe_argv",
    "venv_probe_base_executable_matches",
    "venv_probe_base_prefix_match",
    "venv_probe_cwd",
    "venv_probe_env_keyset",
    "venv_probe_executed_after_construction",
    "venv_probe_executed_before_each_audit",
    "venv_probe_runs",
    "venv_probe_sys_executable_matches",
    "venv_probe_sys_prefix_matches",
    "venv_probe_version_matches",
    "venv_python_distinct_from_base",
    "venv_python_inside_build_root",
    "venv_python_realpath_matches_base",
]

PROBE_CODE = (
    'import json,os,sys; print(json.dumps({"base_executable":sys._base_executable,'
    '"base_executable_realpath":os.path.realpath(sys._base_executable),'
    '"base_prefix":sys.base_prefix,"executable":sys.executable,"prefix":sys.prefix,'
    '"real_executable":os.path.realpath(sys.executable),"version":sys.version.split()[0]},'
    'sort_keys=True,separators=(",",":")))'
)

TARGET_KEYS = {"run_id", "role", "repo", "url", "tag", "commit_sha", "language", "target_glob", "files"}
FILE_PIN_KEYS = {"path", "bytes", "sha256", "git_blob_sha1"}
ARTIFACT_POLICY_KEYS = {
    "root",
    "input_snapshot_manifest",
    "run_manifest",
    "triage_verdicts",
    "runs",
    "exact_execution_files",
}
RUN_ARTIFACT_KEYS = {"run_id", "input_dir", "audit_json", "sarif_json", "stdout", "stderr"}

EXPECTED_FILES = {
    ("vulnerable", "werkzeug/sansio/multipart.py"): (
        11490,
        "bbf5cbb3af2dbcfd803bbd3862ae73660ed9374037dd241a65f404e3482c76ea",
        "fc873537877a2036449149cb43de4e679a925b6c",
    ),
    ("vulnerable", "werkzeug/formparser.py"): (
        15305,
        "f6d38540d88e220c2b62d43a17bc01a8c64778d8b6ece58247e3b5b45f61ea0a",
        "e4b1f27fdec294785acc099e967ad1ddfdb4b53c",
    ),
    ("patched", "werkzeug/sansio/multipart.py"): (
        11637,
        "7cc1a063d0af3034603602a8cf3d9c048a7488dd84304d8820e061df4ebf11cb",
        "731be0336537c8ce283b9d8dca17be821c8c6afa",
    ),
    ("patched", "werkzeug/formparser.py"): (
        15849,
        "9a4acff23e02631b61b98b4d44fb129ffc71ceca4b2c94657238293cd00605ba",
        "3c6875e265d3560a685d2f98d4f15bfbe0559112",
    ),
}

EXPECTED_ARTIFACT_FILES = {
    "target_manifest.json",
    "werkzeug-LICENSE.txt",
    "input_snapshot_manifest.json",
    "run_manifest.json",
    "inputs/vulnerable/werkzeug/sansio/multipart.py",
    "inputs/vulnerable/werkzeug/formparser.py",
    "inputs/patched/werkzeug/sansio/multipart.py",
    "inputs/patched/werkzeug/formparser.py",
    "werkzeug_multipart_vulnerable.audit.json",
    "werkzeug_multipart_vulnerable.sarif.json",
    "werkzeug_multipart_vulnerable.stdout.txt",
    "werkzeug_multipart_vulnerable.stderr.txt",
    "werkzeug_multipart_patched.audit.json",
    "werkzeug_multipart_patched.sarif.json",
    "werkzeug_multipart_patched.stdout.txt",
    "werkzeug_multipart_patched.stderr.txt",
    "triage_verdicts.json",
}

EXPECTED_CANDIDATE_TERMS = {
    "max_form_memory_size",
    "field size",
    "memory limit",
    "resource limit",
    "unbounded form",
    "form parser",
    "multipart",
    "accumulated events",
}

HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def strict_json(path: Path):
    def no_duplicates(pairs):
        keys = [key for key, _ in pairs]
        if len(keys) != len(set(keys)):
            raise AssertionError(f"duplicate keys in {path}: {keys}")
        return dict(pairs)

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)


def manifest():
    return strict_json(MANIFEST)


def doc_text() -> str:
    return DOC.read_text(encoding="utf-8")


def squashed(text: str) -> str:
    return " ".join(text.replace("> ", " ").split())


def test_manifest_is_strict_closed_world_json() -> None:
    data = manifest()
    assert set(data) == TOP_KEYS
    assert data["schema"] == SCHEMA
    assert data["cohort_id"] == "werkzeug-multipart-limit-positive-control-2026-12-12"
    assert data["registration_status"] == "pre_registered"
    assert data["preregistration"] == "docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md"


def test_selection_freezes_human_choice_before_mumei_findings() -> None:
    selection = manifest()["selection"]
    assert set(selection) == SELECTION_KEYS
    assert selection["selected_by"] == "human_user"
    assert selection["selection_date"] == "2026-12-12"
    assert selection["selection_before_mumei_findings"] is True
    assert selection["mumei_audit_run_before_selection"] is False
    note = selection["candidate_screening_note"]
    assert "no mumei audit output" in note
    assert "not" in note or "no target" in note
    assert "executed" in note


def test_lane_policy_forbids_llm_and_target_execution() -> None:
    lane = manifest()["lane"]
    assert set(lane) == LANE_KEYS
    assert lane["llm_calls_permitted"] is False
    assert lane["target_code_executed"] is False
    assert lane["network_exploit_or_server_execution_permitted"] is False
    assert set(lane["forbidden_flags"]) == {
        "--enable-native-replay",
        "--enable-body-port",
        "--auto-heal",
        "--auto-migrate",
    }


def test_closed_environment_is_machine_readable_and_exact() -> None:
    env = manifest()["lane"]["closed_environment"]
    assert set(env) == CLOSED_ENV_KEYS
    assert env["construction"] == "env -i"
    assert env["exact_keyset"] == EXPECTED_KEYSET
    assert env["exact_keyset"] == sorted(env["exact_keyset"])
    assert env["fixed_assignments"] == EXPECTED_FIXED
    assert env["dynamic_keys"] == EXPECTED_DYNAMIC
    assert env["inherited_env_permitted"] is False
    assert env["llm_credential_keys_absent"] == ["LLM_API_KEY", "OPENAI_API_KEY"]
    # schema invariant: fixed ∪ dynamic == keyset, credentials ∉ keyset
    union = sorted(set(env["fixed_assignments"]) | set(env["dynamic_keys"]))
    assert union == env["exact_keyset"]
    assert not set(env["llm_credential_keys_absent"]) & set(env["exact_keyset"])


def test_no_subtraction_contract_keys_remain() -> None:
    lane = manifest()["lane"]
    for legacy in ("required_unset_env", "required_empty_env", "required_env_assignments"):
        assert legacy not in lane


def test_run_rows_freeze_per_process_started_at_utc() -> None:
    # The exact run-row key enumeration is pinned verbatim: dropping
    # started_at_utc (the pre-amendment shape) or any sibling key fails.
    flat = squashed(doc_text())
    row_keys = (
        "has exactly `run_id`, `order`, `command`, `workdir`, `input_dir`, "
        "`audit_json`, `sarif_json`, `stdout`, `stderr`, `exit_code`, "
        "`started_at_utc`, `duration_seconds`, and `external_timeout_seconds`"
    )
    assert row_keys in flat
    # the pre-merge verification must bind per-row process starts
    assert "each row's `started_at_utc` is strictly after the" in flat
    assert "`preregistration_merge_commit` timestamp" in flat
    # malformed/tz-less timestamps are void, not silently parseable
    assert "malformed, missing, timezone-less, or" in flat
    assert "non-UTC value is fail-closed" in flat
    # execution order machine-checkable
    assert "vulnerable row's start precedes the patched row's start" in flat


def test_base_and_venv_interpreters_are_separated() -> None:
    flat = squashed(doc_text())
    # construction consumes the base interpreter; the audit runs the venv one
    assert '"--python", "<base-python-absolute-path>"' in flat
    assert '"<venv-python-absolute-path>","-B","-m","agent","audit"' in flat
    # the venv interpreter location is exactly frozen
    assert "`<ephemeral-build-root>/.venv/bin/python`" in flat
    # interpreter-relationship booleans are frozen harness keys
    for key in ("venv_python_inside_build_root", "venv_python_realpath_matches_base",
                "venv_python_distinct_from_base"):
        assert f"`{key}`" in flat
    # realpath equality to the BASE interpreter — inside-build-root realpath
    # is impossible for a standard venv symlink and must not be required
    assert "equals `os.path.realpath` of the base interpreter" in flat
    assert "impossible by" in flat
    # lexical invocation is deliberate; realpath'd invocation breaks discovery
    assert "locates `pyvenv.cfg` relative to the invocation path" in flat
    assert "sys cross-checks, not the argv string" in flat
    # the circularity/bypass failure modes are documented as the reason
    assert "silently bypass" in flat
    assert "circular" in flat


def test_construction_shape_freezes_cwd_and_env_keyset() -> None:
    flat = squashed(doc_text())
    # harness provenance carries cwd and env keyset as exact keys
    assert "`environment_construction_cwd`" in flat
    assert "`environment_construction_env_keyset`" in flat
    # exact frozen argv pattern
    assert '`[<uv-absolute-path>, "--no-config",' in flat
    assert '"sync", "--locked", "--no-install-project", "--no-managed-python",' in flat
    assert '"--no-python-downloads", "--no-cache", "--no-build", "--python",' in flat
    assert '"--python", "<base-python-absolute-path>", "--project",' in flat
    # frozen env keyset: exactly three names, no UV_CACHE_DIR under --no-cache
    assert "exactly `HOME`, `PATH`, and `TMPDIR`" in flat
    assert "`UV_CACHE_DIR` because `--no-cache`" in flat
    # exact values recorded, not merely the keyset
    assert "`environment_construction_env_values`" in flat
    assert "fixed `/usr/bin:/bin`" in flat
    assert "outside the pinned checkout, the evidence root, and the input roots" in flat
    assert "pre-existing empty directory" in flat
    # pinned input copies are digest-verified before construction
    assert "recomputed against the toolchain pins" in flat
    assert "before any build step" in flat
    # deviation is void surface
    assert "any deviation is void surface" in flat
    # honest limitation, no offline overclaim
    assert "not claimed fully offline" in flat


def test_frozen_command_shape_carries_bytecode_prevention() -> None:
    # -B regression: the interpreter invocation in the frozen command shape
    # must carry -B immediately after the interpreter path. Dropping it (the
    # c91a blocking finding) lets CPython auto-generate __pycache__/*.pyc in
    # the writable pinned checkout during the audit itself, contradicting
    # the pycache-zero void requirement.
    flat = squashed(doc_text())
    # array form: the interpreter token is immediately followed by -B
    assert '"<venv-python-absolute-path>","-B","-m","agent","audit"' in flat
    # and the non-`-B` shape must not appear as the audit invocation
    assert '"<venv-python-absolute-path>","-m"' not in flat
    # and the audit never runs the base interpreter directly
    assert '"<base-python-absolute-path>","-B","-m","agent","audit"' not in flat


def test_doc_and_manifest_environment_contracts_cross_validate() -> None:
    # Blocking-1 guard: the prose environment contract in the document must
    # exactly mirror the machine-readable closed_environment object. The
    # keyset and fixed-assignment enumerations are reconstructed verbatim
    # from the manifest and must appear in the document as exact sequences,
    # so drift in either direction (member dropped, reordered, or added on
    # one side only) fails this test — presence of individual names
    # elsewhere in the document cannot mask it.
    flat = squashed(doc_text())
    env = manifest()["lane"]["closed_environment"]
    keyset_phrase = "exact keyset " + ", ".join(f"`{key}`" for key in env["exact_keyset"])
    assert keyset_phrase in flat, "doc keyset enumeration does not exactly match manifest exact_keyset"
    # fixed assignments enumeration: members must appear with exact values
    for name, value in env["fixed_assignments"].items():
        needle = f"`{name}={value}`" if value else f"`{name}=`"
        assert needle in flat, f"fixed assignment {name} missing or wrong in doc"
    # dynamic keys enumeration must list exactly the manifest dynamic keys
    dynamic_phrase = "dynamic keys " + ", ".join(f"`{key}`" for key in env["dynamic_keys"])
    assert dynamic_phrase in flat, "doc dynamic-keys enumeration does not exactly match manifest"
    assert "inherited_env_permitted` false" in flat
    assert "absent by keyset exactness" in flat
    assert "env -i" in flat
    for key in env["llm_credential_keys_absent"]:
        assert f"`{key}`" in flat, f"credential {key} absence not documented"


def test_toolchain_pins_are_exact() -> None:
    toolchain = manifest()["toolchain"]
    assert set(toolchain) == TOOLCHAIN_KEYS
    assert toolchain == {
        "mumei_commit_sha": "becfff7bcabd343dc3539afed9efd8711ab5917d",
        "mumei_binary_sha256": "cea02126aaf1edb4c77cfe6bf259a3d2cf0be8ac5363bff2b61b655ec89e8947",
        "mumei_version": "mumei 0.7.4",
        "mumei_agent_commit_sha": "6fd0e97c457589b4e9f1e1fb1a1aa61f01401e09",
        "mumei_agent_uv_lock_sha256": "89ddf15f27dd59e8655ba043c3df292e4a05ac98fe2087ee7e08c3c4652b52c8",
        "mumei_agent_pyproject_sha256": "ecbd79675763d7688bbee32ff4fc150e978879ab275bb833a841e9fad722a193",
        "python_version": "3.12.16",
        "uv_binary_sha256": "fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313",
        "uv_version": "uv 0.13.13 (x86_64-unknown-linux-gnu)",
    }


def test_targets_are_exact_vulnerable_patched_pair() -> None:
    targets = manifest()["targets"]
    assert len(targets) == 2
    assert [t["run_id"] for t in targets] == ["werkzeug_multipart_vulnerable", "werkzeug_multipart_patched"]
    assert [t["role"] for t in targets] == ["vulnerable_positive_control", "patched_negative_control"]
    assert [t["tag"] for t in targets] == ["3.0.5", "3.0.6"]
    assert [t["commit_sha"] for t in targets] == [
        "9caf72ac060181a3171d91fd12279e071df430ca",
        "5eaefc3996aa5cc8c5237d8b82f1b89eed6ea624",
    ]
    for target in targets:
        assert set(target) == TARGET_KEYS
        assert target["repo"] == "pallets/werkzeug"
        assert target["url"] == "https://github.com/pallets/werkzeug"
        assert target["language"] == "python"
        assert target["target_glob"] == "werkzeug/{sansio/multipart.py,formparser.py}"
        assert [f["path"] for f in target["files"]] == ["werkzeug/sansio/multipart.py", "werkzeug/formparser.py"]


def test_input_file_pins_match_preapproved_exact_values() -> None:
    targets = manifest()["targets"]
    observed = {}
    for label, target in zip(("vulnerable", "patched"), targets, strict=True):
        for pin in target["files"]:
            assert set(pin) == FILE_PIN_KEYS
            observed[(label, pin["path"])] = (pin["bytes"], pin["sha256"], pin["git_blob_sha1"])
    assert observed == EXPECTED_FILES
    for byte_count, sha256, blob in observed.values():
        assert type(byte_count) is int and byte_count > 0
        assert HEX64.fullmatch(sha256)
        assert HEX40.fullmatch(blob)


def test_vulnerable_and_patched_pins_actually_differ() -> None:
    # A control pair whose pinned bytes are identical would be vacuous.
    # Compare the values OBSERVED IN THE MANIFEST, not the test-side
    # constants, so a manifest edit toward a vacuous pair fails here.
    targets = manifest()["targets"]
    vulnerable = {f["path"]: (f["bytes"], f["sha256"], f["git_blob_sha1"]) for f in targets[0]["files"]}
    patched = {f["path"]: (f["bytes"], f["sha256"], f["git_blob_sha1"]) for f in targets[1]["files"]}
    assert set(vulnerable) == set(patched), "pair must pin the same relative paths"
    for path in vulnerable:
        assert vulnerable[path][1] != patched[path][1], f"{path} sha256 identical across pair"
        assert vulnerable[path][2] != patched[path][2], f"{path} blob identical across pair"
        assert vulnerable[path][0] != patched[path][0], f"{path} byte count identical across pair"


def test_license_pin_is_exact() -> None:
    license_file = manifest()["license_file"]
    assert set(license_file) == FILE_PIN_KEYS | {"source_commit", "source_path"}
    assert license_file == {
        "path": "werkzeug-LICENSE.txt",
        "bytes": 1475,
        "sha256": "3b49dcee4105eb37bac10faf1be260408fe85d252b8e9df2e0979fc1e094437b",
        "git_blob_sha1": "c37cae49ec77ad6ebb25568c1605f1fee5313cfb",
        "source_commit": "9caf72ac060181a3171d91fd12279e071df430ca",
        "source_path": "LICENSE.txt",
    }


def test_positive_control_requires_human_confirmation() -> None:
    positive = manifest()["positive_control"]
    assert set(positive) == {
        "advisory",
        "counting_unit",
        "semantic_signature",
        "candidate_match_terms",
        "confirmation_requires_independent_human",
    }
    assert positive["advisory"] == {
        "cve": "CVE-2024-49767",
        "ghsa": "GHSA-q34m-jh98-gwm2",
        "pysec": "PYSEC-2026-3417",
        "cwe": "CWE-400",
    }
    assert positive["counting_unit"] == "one_cross_file_resource_limit_enforcement_omission"
    assert "max_form_memory_size" in positive["semantic_signature"]
    assert "MultiPartParser" in positive["semantic_signature"]
    assert positive["confirmation_requires_independent_human"] is True
    assert set(positive["candidate_match_terms"]) == EXPECTED_CANDIDATE_TERMS


def test_candidate_terms_are_nonempty_unique_strings() -> None:
    terms = manifest()["positive_control"]["candidate_match_terms"]
    assert len(terms) == len(set(terms))
    for term in terms:
        assert type(term) is str and term.strip() == term and len(term) > 3


def test_artifact_policy_is_exact_and_post_execution_state_closed() -> None:
    policy = manifest()["artifact_policy"]
    assert set(policy) == ARTIFACT_POLICY_KEYS
    assert policy["root"] == "proofs/oss_positive_control_werkzeug_multipart_limit"
    assert set(policy["exact_execution_files"]) == EXPECTED_ARTIFACT_FILES
    assert len(policy["exact_execution_files"]) == len(EXPECTED_ARTIFACT_FILES) == 17
    assert [r["run_id"] for r in policy["runs"]] == ["werkzeug_multipart_vulnerable", "werkzeug_multipart_patched"]
    assert [r["input_dir"] for r in policy["runs"]] == ["inputs/vulnerable/werkzeug", "inputs/patched/werkzeug"]
    for run in policy["runs"]:
        assert set(run) == RUN_ARTIFACT_KEYS

    root = ROOT / policy["root"]
    present = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    # Post-execution: the merged evidence bundle is exactly the frozen closed
    # artifact set. Missing evidence, extra files, or a rerun-shaped duplicate
    # artifact are contamination.
    assert present == EXPECTED_ARTIFACT_FILES


def test_every_run_artifact_filename_is_run_id_prefixed() -> None:
    for run in manifest()["artifact_policy"]["runs"]:
        for key in ("audit_json", "sarif_json", "stdout", "stderr"):
            assert run[key].startswith(run["run_id"] + "."), run[key]


def test_exact_execution_files_cover_all_declared_artifacts() -> None:
    policy = manifest()["artifact_policy"]
    declared = {
        "target_manifest.json",
        manifest()["license_file"]["path"],
        policy["input_snapshot_manifest"],
        policy["run_manifest"],
        policy["triage_verdicts"],
    }
    for target in manifest()["targets"]:
        label = "vulnerable" if "vulnerable" in target["run_id"] else "patched"
        for pin in target["files"]:
            declared.add(f"inputs/{label}/{pin['path']}")
    for run in policy["runs"]:
        for key in ("audit_json", "sarif_json", "stdout", "stderr"):
            declared.add(run[key])
    assert declared == set(policy["exact_execution_files"])


def test_doc_contains_required_frozen_pins_and_boundaries() -> None:
    text = doc_text()
    required = [
        "not_yet_executed",
        "does **not** modify, replace, re-score, or reinterpret",
        "Advisory metadata is a selection aid, not proof of defect truth",
        "target code is never built, installed, imported, or executed",
        "no `mumei-agent audit` invocation may target either pinned Werkzeug snapshot",
        "This deterministic string procedure is only a candidate-selection rule",
        "No automated reviewer, LLM-simulated identity, producer self-review",
        "Zero findings on the patched run is not proof of correctness or defect absence",
        "deterministic_static_lane_no_llm",
        "deterministic procedure returns true",
        'Python `" ".join(text.casefold().split())`',
        "zero recorded usage",
        "not, by itself, proof of zero LLM calls",
        "inputs/vulnerable/werkzeug` or",
        "--fail-on never",
        "Invocation order is fixed: vulnerable first, patched second",
        "wall-clock limit of 10",
        "fresh empty ephemeral working directory outside",
        "audit reads the artifact-resident pinned input",
        "written directly to their final",
        "avoids both the closed-artifact-set",
        "no additional keys are permitted",
        "exactly `git-show-read-only`",
        "positive_control_detection_state",
        "never an automated identity",
        "finding fingerprint copied verbatim",
        "candidate_match` is boolean",
        "inconclusive_environment_or_extraction",
        "missed_no_machine_candidate",
        "candidate_unadjudicated",
        "confirmed_detected",
        "candidates_refuted",
        "harness_provenance",
        "mumei_agent_commit_match",
        "mumei_agent_checkout_clean",
        "mumei_agent_untracked_files",
        "mumei_agent_ignored_files",
        "environment_built_from_pinned_lock",
        "never a mere echo of the toolchain object",
        "process_env_keys",
        "keyset exactness",
        "preregistration_merge_commit",
        "preregistration_doc_sha256",
        "ancestor of the",
        "byte-identical to the pinned inputs",
        "not self-declared mutable text",
        "`env -i`",
        "recall-oriented",
        "python_executable_outside_checkout",
        "checkout_venv_free",
        "checkout_pycache_free",
        "environment_construction_command",
        "environment_construction_cwd",
        "environment_construction_env_keyset",
        "environment_construction_exit_code",
        "never a substitute for execution-bytes",
        "ephemeral path outside",
        "closed_environment` object",
        "cross-validated",
        "JSON array of exact argv tokens",
        "never a shell string",
        "absolute path of the tool",
        "`git ls-files --others --ignored --exclude-standard`",
        "never collapses ignored directories",
        '"<venv-python-absolute-path>","-B","-m","agent","audit"',
        "Bytecode generation prevention",
        "voiding the measurement under the zero-count requirement",
        "PYTHONDONTWRITEBYTECODE",
        "never merely the top-level run start",
        "ISO 8601 UTC",
        "strictly after the",
        "ephemeral build root",
        "byte copies of the pinned `pyproject.toml` and `uv.lock`",
        '`[<uv-absolute-path',
        '`[<uv-absolute-path>, "--no-config",',
        '"sync", "--locked", "--no-install-project",',
        '"--project",',
        '"--python",',
        "`UV_CACHE_DIR`",
        "`uv_version`",
        "`uv_binary_path`",
        "`venv_python_inside_build_root`",
        "`venv_python_realpath_matches_base`",
        "`venv_probe_sys_executable_matches`",
        "`venv_probe_sys_prefix_matches`",
        "`environment_construction_env_values`",
        "`uv_binary_sha256_match`",
        "fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313",
        "lexical",
        "`venv_probe_version_matches`",
        "`venv_python_distinct_from_base`",
        "Base versus venv interpreter separation",
        "silently bypass the lock-built dependencies",
        "circular, because it does not exist yet",
        "`<ephemeral-build-root>/.venv/bin/python`",
        "an honest limitation",
        "closes uv configuration",
        "independent of the caller's cwd",
    ]
    flat = squashed(text)
    for phrase in required:
        assert phrase in flat
    for pin in EXPECTED_FILES.values():
        assert pin[1] in text
        assert pin[2] in text
    # license digest, toolchain digests
    assert "3b49dcee4105eb37bac10faf1be260408fe85d252b8e9df2e0979fc1e094437b" in text
    assert "89ddf15f27dd59e8655ba043c3df292e4a05ac98fe2087ee7e08c3c4652b52c8" in text
    assert "ecbd79675763d7688bbee32ff4fc150e978879ab275bb833a841e9fad722a193" in text
    # commits and tags
    assert "9caf72ac060181a3171d91fd12279e071df430ca" in text
    assert "5eaefc3996aa5cc8c5237d8b82f1b89eed6ea624" in text
    assert "CVE-2024-49767" in text
    assert "GHSA-q34m-jh98-gwm2" in text


def test_doc_explains_file_set_rationale() -> None:
    flat = squashed(doc_text())
    assert "File-set rationale" in flat
    assert "GHSA-f9vj-2wh5-fj8j" in flat  # unrelated same-release advisory excluded
    assert "src/werkzeug/sansio/multipart.py" in flat
    assert "src/werkzeug/formparser.py" in flat


def test_doc_does_not_claim_results_or_overgeneralize() -> None:
    text = doc_text()
    forbidden = [
        "Result: confirmed_detected",
        "measured false-negative rate",
        "The measurement confirmed detection",
    ]
    assert "Status:** Pre-registered" in text
    flat = squashed(text)
    assert "no audit findings, detection counts, false-positive rates, or human verdicts are claimed" in flat
    assert "A single pair cannot estimate a general false-negative rate" in flat
    for phrase in forbidden:
        assert phrase not in text


def test_doc_declares_only_manifest_exists_pre_execution() -> None:
    flat = squashed(doc_text())
    assert "only `target_manifest.json` exists in the root" in flat
    assert "contamination signal" in flat


def test_layout_spec_and_registry_registration_are_digest_bound() -> None:
    layout_text = LAYOUT.read_text(encoding="utf-8")
    assert f"`{SCHEMA}`" in layout_text
    assert "producer-generated protocol metadata only" in layout_text
    assert "not measurement evidence" in squashed(layout_text)
    assert "closed_environment" in layout_text
    assert "env -i" in layout_text
    assert "keyset exactness" in squashed(layout_text)
    assert "inherited_env_permitted" in layout_text
    registry = strict_json(REGISTRY)
    entries = [e for e in registry["entries"] if e["id"] == SCHEMA]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["layout_spec"] == "docs/schemas/oss-positive-control-target-manifest-v1.md"
    assert entry["layout_spec_sha256"] == hashlib.sha256(LAYOUT.read_bytes()).hexdigest()
    assert entry["owner"] == [
        "proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json",
        "scripts/build_schema_registry.py",
        "scripts/werkzeug_positive_control_common.py",
    ]
    assert entry["status"] == "active"
    # the shared v0 schema still exists and keeps the Starlette manifest only
    v0_entries = [e for e in registry["entries"] if e["id"] == "mumei-demo.oss-positive-control-target-manifest/v0"]
    assert len(v0_entries) == 1
    assert "proofs/oss_positive_control_starlette_form_limit/target_manifest.json" in v0_entries[0]["owner"]
    assert "proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json" not in v0_entries[0]["owner"]


FROZEN_AUDIT_ARGV = [
    "/usr/bin/env", "-i",
    "PATH=/usr/bin:/bin",
    "HOME=<fresh-empty-ephemeral-home>",
    "TMPDIR=<ephemeral-tempdir>",
    "LC_ALL=C.UTF-8",
    "MUMEI_SPEC_CACHE_DIR=",
    "PYTHON_DOTENV_DISABLED=1",
    "PYTHONHASHSEED=0",
    "MUMEI_BIN=<pinned-mumei-binary>",
    "PYTHONPATH=<pinned-mumei-agent-checkout>",
    "<venv-python-absolute-path>",
    "-B", "-m", "agent", "audit",
    "--code-file", "<absolute-artifact-input-dir>",
    "--language", "python",
    "--format", "json",
    "--output", "<artifact-root>/<run>.audit.json",
    "--sarif-output", "<artifact-root>/<run>.sarif.json",
    "--fail-on", "never",
]


def test_audit_command_shape_is_exact_frozen_argv_array() -> None:
    # the frozen audit command is a JSON argv array, never a shell string —
    # reconstructed verbatim token-by-token; any drift in token count,
    # order, or env-assignment order fails non-vacuously
    text = doc_text()
    canonical = "[" + ",".join(f'"{token}"' for token in FROZEN_AUDIT_ARGV) + "]"
    assert canonical in text, "exact frozen argv array missing or drifted"
    assert len(FROZEN_AUDIT_ARGV) == 28
    flat = squashed(text)
    # redirect tokens are forbidden inside the argv — capture is a runner
    # contract of exclusive-write handles on the final evidence files
    assert "Redirect tokens are forbidden inside the argv" in flat
    assert "exclusive-write handles" in flat
    assert "no shell redirection" in flat
    # no shell interpretation anywhere
    assert "No shell" in flat
    assert "control operator is permitted" in flat
    # exec form design decision is explicit and validator-friendly
    assert "/usr/bin/env" in canonical
    assert "exec form" in flat
    assert "byte-identical to what the" in flat
    # the recorded command is the argv array in runs[].command
    assert "`runs[].command`" in flat
    # subtraction-based env inheritance stays forbidden
    assert "env -u" not in text
    for forbidden in manifest()["lane"]["forbidden_flags"]:
        assert forbidden not in canonical


def test_no_starlette_terms_or_paths_leak_into_werkzeug_manifest() -> None:
    raw = MANIFEST.read_text(encoding="utf-8")
    assert "starlette" not in raw.casefold()


def test_manifest_candidate_rule_paths_match_input_layout() -> None:
    # The candidate rule in the doc keys on inputs/vulnerable/werkzeug/...;
    # those artifact paths must exist in the exact-files policy.
    policy_files = set(manifest()["artifact_policy"]["exact_execution_files"])
    assert "inputs/vulnerable/werkzeug/sansio/multipart.py" in policy_files
    assert "inputs/vulnerable/werkzeug/formparser.py" in policy_files
    flat = squashed(doc_text())
    assert "inputs/vulnerable/werkzeug/sansio/multipart.py" in flat
    assert "inputs/vulnerable/werkzeug/formparser.py" in flat


def test_audit_environment_pins_pythonhashseed() -> None:
    # PYTHONHASHSEED regression guard: hash randomization is a runtime
    # semantic input; an unpinned seed makes any hash-order-sensitive audit
    # behavior an unrecorded execution input. The pin must appear in the
    # machine-readable contract, the frozen command shape, and the prose.
    env = manifest()["lane"]["closed_environment"]
    assert "PYTHONHASHSEED" in env["exact_keyset"]
    assert env["fixed_assignments"]["PYTHONHASHSEED"] == "0"
    assert "PYTHONHASHSEED" not in env["dynamic_keys"]
    flat = squashed(doc_text())
    # frozen command shape carries the exact assignment as an argv token
    assert '"PYTHONHASHSEED=0"' in flat
    # the justification and the honest limitation are documented
    assert "Hash randomization is a runtime semantic input" in flat
    assert "pinned public input rather than per-process unrecorded entropy" in flat
    # the pin is necessary-not-sufficient: honest residual nondeterminism
    assert "necessary condition for deterministic execution, not a sufficient one" in flat
    assert "identity-hash/address-dependent behavior" in flat
    # the seed value is not dynamic and not absent from the command shape
    assert "PYTHONHASHSEED=<" not in flat


def test_venv_probe_replaces_unobservable_audit_internal_keys() -> None:
    flat = squashed(doc_text())
    # the unobservable "inside the audit process" sys keys must be gone;
    # audit-internal sys values cannot be recorded by the audit process
    # about itself in a way a validator can trust, so the probe is the
    # honestly-named machine-checkable substitute
    assert "venv_python_sys_executable_matches" not in flat
    assert "venv_python_sys_prefix_matches" not in flat
    assert "venv_python_version_match" not in flat
    # all probe keys present and honestly named
    for key in ("venv_probe_argv", "venv_probe_cwd", "venv_probe_env_keyset",
                "venv_probe_executed_after_construction",
                "venv_probe_executed_before_each_audit",
                "venv_probe_sys_executable_matches", "venv_probe_sys_prefix_matches",
                "venv_probe_base_executable_matches", "venv_probe_base_prefix_match",
                "venv_probe_version_matches"):
        assert f"`{key}`" in flat, f"probe key {key} missing"
    # never claimed as audit-internal values
    assert "never claimed to be audit-internal values" in flat
    # frozen probe invocation shape: lexical venv path, -B, -c, never realpath'd
    assert '`[<venv-python-absolute-path>, "-B", "-c",' in flat
    assert "never its" in flat
    assert "`os.path.realpath` resolution" in flat
    # probe environment is the same closed allowlist, cwd the build root
    assert "same closed `env -i` allowlist as the audit process" in flat
    # probe runs exactly three times in fixed phase order
    assert "executed exactly three times per measurement" in flat
    assert "`after_construction`" in flat
    assert "`before_werkzeug_multipart_vulnerable`" in flat
    assert "`before_werkzeug_multipart_patched`" in flat
    # probe reports sys.executable/sys.prefix/_base_executable/base_prefix/version
    # (carried inside the frozen probe code string itself)
    assert "sys._base_executable" in PROBE_CODE
    assert "sys.base_prefix" in PROBE_CODE
    assert "sys.executable" in PROBE_CODE
    assert "sys.prefix" in PROBE_CODE
    # the exact probe code is frozen byte-for-byte in the document
    assert PROBE_CODE in doc_text()


def test_harness_provenance_is_single_closed_enumeration() -> None:
    # internal-contradiction guard: the provenance contract must be ONE
    # closed enumeration, not an initial list silently extended by later
    # paragraphs. The enumeration phrase is reconstructed verbatim from the
    # canonical key list and must appear exactly once, so a missing key, an
    # extra key, or a reordered key fails this test non-vacuously.
    flat = squashed(doc_text())
    enum_phrase = ", ".join(f"`{key}`" for key in HARNESS_PROVENANCE_KEYS)
    assert flat.count(enum_phrase) == 1, "closed enumeration missing or duplicated"
    # the enumeration must be declared complete — no later additions
    assert "no key is added by any later paragraph" in flat
    assert "fail closed on any missing key and on any extra key" in flat
    # sorted order is part of the contract, catching drift in the canonical list
    assert HARNESS_PROVENANCE_KEYS == sorted(HARNESS_PROVENANCE_KEYS)
    # the old self-contradicting keys are present exactly in the enumeration
    # context (env values + uv hash match + probe keys were the gap)
    for required in ("environment_construction_env_values", "uv_binary_sha256_match",
                     "venv_probe_sys_executable_matches"):
        assert required in HARNESS_PROVENANCE_KEYS


def test_uv_digest_pin_mismatch_voids_measurement() -> None:
    flat = squashed(doc_text())
    assert "`uv_binary_sha256_match`" in flat
    assert "fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313" in flat
    assert "digest mismatch" in flat
    assert "voids the measurement" in flat
    toolchain = manifest()["toolchain"]
    assert toolchain["uv_binary_sha256"] == "fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313"
    assert toolchain["uv_version"] == "uv 0.13.13 (x86_64-unknown-linux-gnu)"


def test_venv_probe_runs_closed_shape_is_frozen() -> None:
    flat = squashed(doc_text())
    # argv alone is explicitly non-functional as verification evidence
    assert "argv alone" in flat
    assert "never from the argv alone" in flat
    # the record is exactly three rows in fixed phase order
    assert "array of exactly three rows in" in flat
    assert "fixed phase order" in flat
    # each row carries exactly these six keys
    for key in ("`phase`", "`exit_code`", "`stdout`", "`stderr`", "`stdout_json`", "`env`"):
        assert key in flat, f"row key {key} missing"
    assert "exactly these six keys" in flat
    # stdout_json exact keys are pinned
    for key in ("`base_executable`", "`base_executable_realpath`", "`base_prefix`",
                "`executable`", "`prefix`", "`real_executable`", "`version`"):
        assert key in flat, f"stdout_json key {key} missing"
    assert "seven keys" in flat
    assert "no missing or extra key" in flat
    # void conditions pinned
    assert "any nonzero" in flat
    assert "any non-empty value voids" in flat
    assert "missing row, an extra" in flat
    assert "wrong phase order is fail-closed void surface" in flat
    # aggregate booleans derive across all rows
    assert "derived across all three rows" in flat
    # venv_probe_runs is in the closed harness enumeration
    assert "venv_probe_runs" in HARNESS_PROVENANCE_KEYS
    # sitecustomize/usercustomize preflight closure
    assert "`sitecustomize.py` or `usercustomize.py`" in flat
    assert "their presence voids" in flat
    # exact probe argv token order pinned
    assert '`[<venv-python-absolute-path>, "-B",' in flat
    assert '"-c", "<exact-probe-code>"]' in flat
    # the placeholder-free freeze statement
    assert "byte for byte, with no whitespace or token drift" in flat
    assert "<frozen-probe-code>" not in flat


def test_probe_raw_stdout_closure_is_byte_exact() -> None:
    flat = squashed(doc_text())
    # raw stdout recorded per row, canonical equality check is the only
    # accepted comparison — strict total parse, exactly one newline
    assert "`stdout` (the raw probe stdout as a UTF-8" in flat
    assert "byte-for-byte" in flat
    assert 'json.dumps(stdout_json, sort_keys=True, separators=(",",":"))' in flat
    assert "exactly one trailing newline" in flat
    assert "strict and total" in flat
    # void cases explicit
    assert "an extra output line, a missing newline, two newlines, or" in flat
    assert "malformed JSON are all void surface" in flat
    # lenient parsing forbidden
    assert "Prefix extraction, lenient parsing," in flat
    assert "scanning for the JSON object inside noise output is forbidden" in flat


def test_base_interpreter_object_mechanizes_comparison() -> None:
    flat = squashed(doc_text())
    # object shape frozen
    assert "`base_interpreter` mechanizes the base-interpreter comparison" in flat
    for key in ("`path`", "`realpath`", "`installation_root`"):
        assert key in flat, f"base_interpreter key {key} missing"
    # path is the construction argv token — one recorded value, no parallel truth
    assert "byte-identical to the token following" in flat
    assert "`--python` in the recorded construction argv" in flat
    # installation_root derivation frozen
    assert "`os.path.dirname(os.path.dirname(realpath))`" in flat
    # comparison rules mechanical
    assert '`stdout_json["real_executable"]` must equal `base_interpreter["realpath"]`' in flat
    # recorded-values-only comparison — no live recomputation anywhere
    assert '`stdout_json["base_executable_realpath"]`' in flat
    assert "compares recorded values only and never recomputes" in flat
    assert '`os.path.realpath(stdout_json["base_executable"])`' not in flat
    assert '`stdout_json["base_prefix"]` must equal' in flat
    assert '`base_interpreter["installation_root"]`' in flat
    # recorded object is the comparison input — replayable without live env
    assert "recorded object is the comparison input, never a live recomputation" in flat
    # present in the closed enumeration constant
    assert "base_interpreter" in HARNESS_PROVENANCE_KEYS


def test_startup_customization_is_separate_closure_key() -> None:
    flat = squashed(doc_text())
    # not a rider on the pycache scan — its own provenance key
    assert "its own provenance key, not a rider on" in flat
    assert "`checkout_startup_customization_free`" in flat
    assert "checkout_startup_customization_free" in HARNESS_PROVENANCE_KEYS
    # absence verification requirement and void surface
    assert "no" in flat and "`sitecustomize.py` and no `usercustomize.py`" in flat
    assert "their" in flat and "presence voids" in flat


def test_home_tmpdir_freshness_semantics_are_machine_verifiable() -> None:
    flat = squashed(doc_text())
    # per-process distinctness is required, not optional
    assert "its own" in flat
    assert "distinct fresh empty absolute ephemeral `HOME`" in flat
    assert "distinct fresh" in flat
    assert "empty absolute ephemeral `TMPDIR`" in flat
    # the shared-HOME failure mode is the documented reason
    assert "unrecorded input to the second audit" in flat
    # at minimum the two audits never share either directory
    assert "vulnerable and patched audits never share a `HOME` or a `TMPDIR`" in flat
    # validator mechanically checks exactly three properties from recorded values
    assert "mechanically verifies exactly three properties" in flat
    assert "distinctness" in flat
    assert "absoluteness" in flat
    assert "outsideness" in flat
    assert "the `HOME` values differ and the" in flat
    assert "`TMPDIR` values differ" in flat
    assert "`runs[].command`" in flat
    # probe invocations get their own directories
    assert "probe invocations use their own directories" in flat
    # any violation is void, not advisory
    assert "Any sharing, reuse, relative path, or" in flat
    assert "inside-root value is fail-closed void surface" in flat


def test_freshness_verification_claim_is_narrowed_not_overclaimed() -> None:
    # c91a narrowing regression: fresh-empty creation and never-reuse cannot
    # be post-hoc verified from recorded path values — they are runner
    # procedural guarantees. The overclaim phrases must never reappear;
    # mutating the narrowing text back to the overclaim fails this test.
    flat = squashed(doc_text())
    # narrowing text present
    assert "NOT in that mechanically verifiable set" in flat
    assert "recorded path" in flat
    assert "values alone cannot prove post-hoc" in flat
    assert "a path value carries no history" in flat
    assert "runner construction procedure attestations" in flat
    assert "procedural guarantees of the" in flat
    assert "not independently re-derivable from the recorded evidence" in flat
    assert "overclaim" in flat
    # overclaim phrases absent — exact regressions of the pre-narrowing text
    assert "verifies all of this mechanically" not in flat
    assert "freshness semantics machine-checkable" not in flat
    assert "freshness semantics are exact and machine-verifiable" not in flat
    assert "exactly three properties are machine-verifiable" in flat
    assert "never-reuse are runner construction procedure attestations" in flat
    # the probe env section uses the narrowed phrasing too
    assert "three mechanically verifiable freshness" in flat
    assert "make the freshness semantics machine-checkable" not in flat


def test_probe_row_env_records_make_freshness_machine_checkable() -> None:
    flat = squashed(doc_text())
    # env object exact shape: the nine audit-allowlist keys, exact values
    assert "exactly the nine keys of the audit closed allowlist" in flat
    assert "carrying the exact values the probe process ran with" in flat
    # static assignments byte-exact verification is required
    assert "`PATH` exactly `/usr/bin:/bin`" in flat
    assert "`LC_ALL` exactly `C.UTF-8`" in flat
    assert "`PYTHON_DOTENV_DISABLED` exactly `1`" in flat
    assert "`PYTHONHASHSEED` exactly `0`" in flat
    assert "`MUMEI_SPEC_CACHE_DIR` exactly empty" in flat
    # pinned dynamic values byte-exact
    assert "`MUMEI_BIN` the pinned binary path" in flat
    assert "`PYTHONPATH` the pinned checkout path" in flat
    # cross-process distinctness verifiable because values are recorded
    assert "cross-process distinctness across the construction," in flat
    assert "all probe rows, and both audit processes" in flat
    # the internal-contradiction fix is documented: keyset alone insufficient
    assert "the keyset alone would" in flat
    assert "leave the values, and with them the freshness property, unverifiable" in flat


def report_text() -> str:
    return REPORT.read_text(encoding="utf-8")


def test_execution_report_digest_pins_exactly_cover_closed_artifact_set() -> None:
    text = report_text()
    rows = re.findall(r"^\| `([^`]+)` \| (\d+) \| `([0-9a-f]{64})` \|$", text, re.MULTILINE)
    pins = {path: (int(size), digest) for path, size, digest in rows}
    assert len(rows) == len(pins) == 17
    assert set(pins) == EXPECTED_ARTIFACT_FILES
    root = ROOT / "proofs/oss_positive_control_werkzeug_multipart_limit"
    for rel, (size, digest) in pins.items():
        data = (root / rel).read_bytes()
        assert len(data) == size, rel
        assert hashlib.sha256(data).hexdigest() == digest, rel


def test_execution_report_preserves_inconclusive_and_adjudication_boundary() -> None:
    flat = squashed(report_text())
    assert "positive-control detection state: `inconclusive_environment_or_extraction`" in report_text()
    assert "adjudication state: `pending_independent_human`" in report_text()
    assert "12 `unsupported_or_inconclusive` rows" in report_text()
    assert "per-function verification surface includes `unverifiable` statuses" in report_text()
    assert "not an infrastructure failure claim, not a detection, and not a machine-surface miss" in report_text()
    assert "not path-relocatable as-is" in report_text()
    assert "confirmed truth without independent human adjudication" in report_text()
    assert "positive control detected" not in flat
    assert "confirmed_detected" not in flat
