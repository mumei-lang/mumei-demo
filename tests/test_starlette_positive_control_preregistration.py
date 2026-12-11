"""Closed-world checks for the Starlette positive-control pre-registration."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/analysis/2026-12-11-starlette-positive-control-preregistration.md"
MANIFEST = ROOT / "proofs/oss_positive_control_starlette_form_limit/target_manifest.json"
LAYOUT = ROOT / "docs/schemas/oss-positive-control-target-manifest-v0.md"
REGISTRY = ROOT / "schemas/registry.json"
SCHEMA = "mumei-demo.oss-positive-control-target-manifest/v0"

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
    "required_unset_env",
    "required_empty_env",
    "required_env_assignments",
    "forbidden_flags",
}
TOOLCHAIN_KEYS = {
    "mumei_commit_sha",
    "mumei_binary_sha256",
    "mumei_version",
    "mumei_agent_commit_sha",
    "mumei_agent_uv_lock_sha256",
    "mumei_agent_pyproject_sha256",
    "python_version",
}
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
    ("vulnerable", "starlette/formparsers.py"): (
        11143,
        "02ce7ad4d0c090cedc6fda32a8efe2b14bd40c24eba92f70aa9be7979a8606dc",
        "b339f39dfa9602648dc9e49d06053e40e005948b",
    ),
    ("vulnerable", "starlette/requests.py"): (
        12303,
        "8ff5749426520d23b0ed5960ff591bcca59c32c3b2a4cf3543578a968b0b35f6",
        "1b036567f6dbee53274407d595cc933bdadf263b",
    ),
    ("patched", "starlette/formparsers.py"): (
        12079,
        "748b5a89cb7ab2a54b994b3cd9d96db0b5250f33c0481a193c807cc722257ec6",
        "3f3c598f45428436e518ea70555525fe41a0942c",
    ),
    ("patched", "starlette/requests.py"): (
        12708,
        "8691b01ae49ecfa085fe6419343678f73b77c92fc63a411106a77d8e9bf0ac44",
        "d4f3f4be6d2159b0c2a5838f13ea2ce7e683398e",
    ),
}

EXPECTED_ARTIFACT_FILES = {
    "target_manifest.json",
    "starlette-LICENSE.md",
    "input_snapshot_manifest.json",
    "run_manifest.json",
    "inputs/vulnerable/starlette/formparsers.py",
    "inputs/vulnerable/starlette/requests.py",
    "inputs/patched/starlette/formparsers.py",
    "inputs/patched/starlette/requests.py",
    "starlette_form_vulnerable.audit.json",
    "starlette_form_vulnerable.sarif.json",
    "starlette_form_vulnerable.stdout.txt",
    "starlette_form_vulnerable.stderr.txt",
    "starlette_form_patched.audit.json",
    "starlette_form_patched.sarif.json",
    "starlette_form_patched.stdout.txt",
    "starlette_form_patched.stderr.txt",
    "triage_verdicts.json",
}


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
    assert data["cohort_id"] == "starlette-form-limit-positive-control-2026-12-11"
    assert data["registration_status"] == "pre_registered"
    assert data["preregistration"] == "docs/analysis/2026-12-11-starlette-positive-control-preregistration.md"


def test_selection_freezes_human_choice_before_mumei_findings() -> None:
    selection = manifest()["selection"]
    assert set(selection) == SELECTION_KEYS
    assert selection["selected_by"] == "human_user"
    assert selection["selection_date"] == "2026-12-11"
    assert selection["selection_before_mumei_findings"] is True
    assert selection["mumei_audit_run_before_selection"] is False
    assert "not evidence" in selection["candidate_screening_note"]
    assert "not repeated" in selection["candidate_screening_note"]


def test_lane_policy_forbids_llm_and_target_execution() -> None:
    lane = manifest()["lane"]
    assert set(lane) == LANE_KEYS
    assert lane["llm_calls_permitted"] is False
    assert lane["target_code_executed"] is False
    assert lane["network_exploit_or_server_execution_permitted"] is False
    assert lane["required_unset_env"] == ["LLM_API_KEY", "OPENAI_API_KEY"]
    assert lane["required_empty_env"] == ["MUMEI_SPEC_CACHE_DIR"]
    assert lane["required_env_assignments"] == {"PYTHON_DOTENV_DISABLED": "1"}
    assert set(lane["forbidden_flags"]) == {
        "--enable-native-replay",
        "--enable-body-port",
        "--auto-heal",
        "--auto-migrate",
    }


def test_toolchain_pins_are_exact() -> None:
    toolchain = manifest()["toolchain"]
    assert set(toolchain) == TOOLCHAIN_KEYS
    assert toolchain == {
        "mumei_commit_sha": "becfff7bcabd343dc3539afed9efd8711ab5917d",
        "mumei_binary_sha256": "cea02126aaf1edb4c77cfe6bf259a3d2cf0be8ac5363bff2b61b655ec89e8947",
        "mumei_version": "mumei 0.7.4",
        "mumei_agent_commit_sha": "4bd93e39687621f74a34ffe72ec00b2a803249f3",
        "mumei_agent_uv_lock_sha256": "89ddf15f27dd59e8655ba043c3df292e4a05ac98fe2087ee7e08c3c4652b52c8",
        "mumei_agent_pyproject_sha256": "ecbd79675763d7688bbee32ff4fc150e978879ab275bb833a841e9fad722a193",
        "python_version": "3.12.16",
    }


def test_targets_are_exact_vulnerable_patched_pair() -> None:
    targets = manifest()["targets"]
    assert len(targets) == 2
    assert [t["run_id"] for t in targets] == ["starlette_form_vulnerable", "starlette_form_patched"]
    assert [t["role"] for t in targets] == ["vulnerable_positive_control", "patched_negative_control"]
    assert [t["tag"] for t in targets] == ["1.3.0", "1.3.1"]
    assert [t["commit_sha"] for t in targets] == [
        "5f8610c386e13de1d80d36efa961e1486a1d2d01",
        "8ebffd0678570ddd5d5bb11c6f3c3c7fd4682ab9",
    ]
    for target in targets:
        assert set(target) == TARGET_KEYS
        assert target["repo"] == "Kludex/starlette"
        assert target["url"] == "https://github.com/Kludex/starlette"
        assert target["language"] == "python"
        assert target["target_glob"] == "starlette/{formparsers.py,requests.py}"
        assert [f["path"] for f in target["files"]] == ["starlette/formparsers.py", "starlette/requests.py"]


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
        assert re.fullmatch(r"[0-9a-f]{64}", sha256)
        assert re.fullmatch(r"[0-9a-f]{40}", blob)


def test_license_pin_is_exact() -> None:
    license_file = manifest()["license_file"]
    assert set(license_file) == FILE_PIN_KEYS | {"source_commit", "source_path"}
    assert license_file == {
        "path": "starlette-LICENSE.md",
        "bytes": 1518,
        "sha256": "dcb95677a02240243187e964f941847d19b17821cf99e5afae684fab328c19bf",
        "git_blob_sha1": "d16a60ec5b9963ef86b35a52ac92227014618e6c",
        "source_commit": "5f8610c386e13de1d80d36efa961e1486a1d2d01",
        "source_path": "LICENSE.md",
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
        "cve": "CVE-2026-54283",
        "ghsa": "GHSA-82w8-qh3p-5jfq",
        "pysec": "PYSEC-2026-249",
        "cwe": "CWE-770",
    }
    assert positive["counting_unit"] == "one_cross_file_resource_limit_enforcement_omission"
    assert "FormParser" in positive["semantic_signature"]
    assert "max_fields" in positive["semantic_signature"]
    assert positive["confirmation_requires_independent_human"] is True
    assert {"max_fields", "max_part_size", "resource limit", "parameter propagation"} <= set(
        positive["candidate_match_terms"]
    )


def test_artifact_policy_is_exact_and_execution_outputs_absent() -> None:
    policy = manifest()["artifact_policy"]
    assert set(policy) == ARTIFACT_POLICY_KEYS
    assert policy["root"] == "proofs/oss_positive_control_starlette_form_limit"
    assert set(policy["exact_execution_files"]) == EXPECTED_ARTIFACT_FILES
    assert len(policy["exact_execution_files"]) == len(EXPECTED_ARTIFACT_FILES) == 17
    assert [r["run_id"] for r in policy["runs"]] == ["starlette_form_vulnerable", "starlette_form_patched"]
    assert [r["input_dir"] for r in policy["runs"]] == ["inputs/vulnerable/starlette", "inputs/patched/starlette"]
    for run in policy["runs"]:
        assert set(run) == RUN_ARTIFACT_KEYS

    root = ROOT / policy["root"]
    present = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert present == {"target_manifest.json"}
    assert not (root / "run_manifest.json").exists()
    assert not (root / "triage_verdicts.json").exists()
    assert not list(root.glob("*.audit.json"))


def test_doc_contains_required_frozen_pins_and_boundaries() -> None:
    text = doc_text()
    required = [
        "not_yet_executed",
        "does **not** modify, replace, re-score, or reinterpret",
        "Advisory metadata is a selection aid, not proof of defect truth",
        "target code is never built, installed, imported, or executed",
        "no `mumei-agent audit` invocation may target either pinned Starlette snapshot",
        "This deterministic string procedure is only a candidate-selection rule",
        "No automated reviewer, LLM-simulated identity, producer self-review",
        "Zero findings on the patched run is not proof of correctness or defect absence",
        "deterministic_static_lane_no_llm",
        "deterministic procedure returns true",
        'Python `" ".join(text.casefold().split())`',
        "zero recorded usage",
        "not, by itself, proof of zero LLM calls",
        "inputs/vulnerable/starlette` or",
        "--fail-on never",
        "Invocation order is fixed: vulnerable first, patched second",
        "wall-clock limit of 10 minutes",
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
    ]
    flat = squashed(text)
    for phrase in required:
        assert phrase in flat
    for pin in EXPECTED_FILES.values():
        assert pin[1] in text
        assert pin[2] in text
    assert "dcb95677a02240243187e964f941847d19b17821cf99e5afae684fab328c19bf" in text
    assert "89ddf15f27dd59e8655ba043c3df292e4a05ac98fe2087ee7e08c3c4652b52c8" in text
    assert "ecbd79675763d7688bbee32ff4fc150e978879ab275bb833a841e9fad722a193" in text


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


def test_layout_spec_and_registry_registration_are_digest_bound() -> None:
    layout_text = LAYOUT.read_text(encoding="utf-8")
    assert f"`{SCHEMA}`" in layout_text
    assert "producer-generated protocol metadata only" in layout_text
    assert "not measurement evidence" in squashed(layout_text)
    registry = strict_json(REGISTRY)
    entries = [e for e in registry["entries"] if e["id"] == SCHEMA]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["layout_spec"] == "docs/schemas/oss-positive-control-target-manifest-v0.md"
    assert entry["layout_spec_sha256"] == hashlib.sha256(LAYOUT.read_bytes()).hexdigest()
    assert entry["owner"] == [
        "proofs/oss_positive_control_starlette_form_limit/target_manifest.json",
        "scripts/build_schema_registry.py",
        "scripts/run_starlette_positive_control.py",
        "scripts/validate_starlette_positive_control_evidence.py",
    ]
    assert entry["status"] == "active"


def test_audit_command_block_has_no_forbidden_execution_flags() -> None:
    text = doc_text()
    blocks = re.findall(r"```bash\n(.*?)```", text, flags=re.S)
    assert len(blocks) == 1
    command = blocks[0]
    for required in [
        "env -u LLM_API_KEY -u OPENAI_API_KEY",
        "MUMEI_SPEC_CACHE_DIR=",
        "PYTHON_DOTENV_DISABLED=1",
        "MUMEI_BIN=<pinned-mumei-binary>",
        "--code-file <absolute-artifact-input-dir>",
        "--output <artifact-root>/<run>.audit.json",
        "> <artifact-root>/<run>.stdout.txt 2> <artifact-root>/<run>.stderr.txt",
        "--language python",
        "--format json",
        "--sarif-output <artifact-root>/<run>.sarif.json",
        "--fail-on never",
    ]:
        assert required in command
    for forbidden in manifest()["lane"]["forbidden_flags"]:
        assert forbidden not in command
