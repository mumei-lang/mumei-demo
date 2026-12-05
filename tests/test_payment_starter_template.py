from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
STARTER_DIR = REPO_ROOT / "templates" / "payment-ledger-starter"
WORKFLOW_PATH = STARTER_DIR / ".github" / "workflows" / "mumei-audit.yml"
POST_ADOPTION_WORKFLOW_PATH = STARTER_DIR / ".github" / "workflows" / "mumei-post-adoption.yml"
ADOPTION_MANIFEST_PATH = STARTER_DIR / ".mumei" / "migration-adoption.json"
ADOPTED_MM_PATH = STARTER_DIR / "mumei" / "payment" / "split_cents.mm"
GITIGNORE_PATH = STARTER_DIR / ".gitignore"
README_PATH = STARTER_DIR / "README.md"
MIGRATION_REVIEW_PATH = STARTER_DIR / "MIGRATION_REVIEW.md"
TRIAGE_PATH = STARTER_DIR / "TRIAGE.md"
PIN = "e9cae9ae4f00a9b6148bf13923f382add295361e"


def _audit_uses_match(line: str) -> re.Match[str] | None:
    return re.match(
        r"^(\s*)(?:-\s+)?uses:\s*mumei-lang/mumei-agent/\.github/actions/mumei-audit@([^\s#]+)(?:\s+#.*)?\s*$",
        line,
    )


def _audit_action_ref(text: str) -> re.Match[str] | None:
    for line in text.splitlines():
        match = _audit_uses_match(line)
        if match:
            return match
    return None


def _audit_action_inputs(text: str) -> dict[str, str]:
    """Return inputs scoped to the audit action step's `with` block."""
    lines = text.splitlines()
    for uses_index, line in enumerate(lines):
        uses_match = _audit_uses_match(line)
        if not uses_match:
            continue

        key_indent = len(uses_match.group(1))
        inline_step = line[key_indent:].startswith("- ")
        if inline_step:
            key_indent += 2
            step_start = uses_index
            step_indent = len(uses_match.group(1))
        else:
            step_start = uses_index
            step_indent = key_indent
            for position in range(uses_index - 1, -1, -1):
                stripped = lines[position].strip()
                if not stripped or stripped.startswith("#"):
                    continue
                indent = len(lines[position]) - len(lines[position].lstrip())
                if indent < key_indent and stripped.startswith("-"):
                    step_start = position
                    step_indent = indent
                    break
                if indent < key_indent:
                    break

        step_end = len(lines)
        for position in range(uses_index + 1, len(lines)):
            stripped = lines[position].strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(lines[position]) - len(lines[position].lstrip())
            if indent <= step_indent:
                step_end = position
                break

        inputs: dict[str, str] = {}
        for position in range(step_start, step_end):
            stripped = lines[position].strip()
            if stripped != "with:":
                continue
            indent = len(lines[position]) - len(lines[position].lstrip())
            if indent != key_indent:
                continue
            for input_line in lines[position + 1 : step_end]:
                stripped_input = input_line.strip()
                if not stripped_input or stripped_input.startswith("#"):
                    continue
                input_indent = len(input_line) - len(input_line.lstrip())
                if input_indent <= key_indent:
                    break
                match = re.match(r"([A-Za-z0-9_-]+):\s*(.*)$", stripped_input)
                if match:
                    inputs[match.group(1)] = match.group(2).strip()
            break
        return inputs
    return {}


def _workflow_input(text: str, key: str) -> str | None:
    return _audit_action_inputs(text).get(key)


def _copied_files(root: Path) -> list[str]:
    return sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file())


def _copy_starter(destination: Path) -> None:
    shutil.copytree(STARTER_DIR, destination, dirs_exist_ok=True)


def validate_starter_copy(root: Path) -> None:
    """Validate the copied starter shape and targeted consumer-input contract.

    This is intentionally targeted text/shape validation, not YAML semantic
    equivalence or GitHub Actions emulation.
    """
    assert _copied_files(root) == [
        ".github/workflows/mumei-audit.yml",
        ".github/workflows/mumei-post-adoption.yml",
        ".gitignore",
        ".mumei/migration-adoption.json",
        "MIGRATION_REVIEW.md",
        "README.md",
        "TRIAGE.md",
        "audit-baseline.json",
        "migration-recommendation-gate.json",
        "mumei/payment/split_cents.mm",
        "src/payment_ledger.py",
    ]

    baseline = json.loads((root / "audit-baseline.json").read_text(encoding="utf-8"))
    assert baseline == {"version": "mumei.audit-baseline/v1", "fingerprints": []}

    workflow_path = root / ".github" / "workflows" / "mumei-audit.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    action_ref = _audit_action_ref(workflow)
    verifier_pin = re.search(
        r"raw\.githubusercontent\.com/mumei-lang/mumei-agent/([0-9a-f]{40})/"
        r"\.github/actions/mumei-audit/scripts/verify_audit_evidence_artifact\.py",
        workflow,
    )
    assert action_ref is not None
    assert verifier_pin is None, "the verifier revision is derived from the action output, not manually pinned"
    assert re.fullmatch(r"[0-9a-f]{40}", action_ref.group(2)), "action pin must be immutable"
    assert action_ref.group(2) == PIN

    consumer = (REPO_ROOT / ".github" / "workflows" / "audit-action-consumer.yml").read_text(encoding="utf-8")
    for key in (
        "code-file",
        "language",
        "mumei-version",
        "audit-args",
        "migration-execution-output",
        "artifact-name",
        "upload-sarif",
    ):
        starter_value = _workflow_input(workflow, key)
        consumer_value = _workflow_input(consumer, key)
        assert starter_value is not None, f"starter audit input missing: {key}"
        assert consumer_value is not None, f"canonical consumer input missing: {key}"
        assert starter_value == consumer_value, f"consumer input drift: {key}"

    assert 'LLM_API_KEY: ""' in workflow
    assert 'OPENAI_API_KEY: ""' in workflow
    assert "contents: read" in workflow
    assert "actions: read" in workflow
    assert "security-events: write" in workflow
    for fragment in (
        "--require-hidden-companion",
        "--require-blocked-candidate",
        "--require-generated-mm",
        "Fixture smoke only",
        "zero candidates",
        "--allow-zero-candidates",
        "BEGIN payment fixture smoke positive control",
        "END payment fixture smoke positive control",
        "fails closed on zero candidates by default",
        "Zero candidates are not implicitly passed",
    ):
        assert fragment in workflow

    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in root.rglob("*")
        if path.is_file()
    )
    assert "fake-unused-llm-key" not in combined
    assert re.search(r"(?i)(?:password|secret|token|api[_-]?key)[\w-]*\s*[:=]\s*[\"'][^\"'\s]{8,}", combined) is None


def test_payment_starter_copy_shape_and_targeted_inputs_survive_repo_root_copy(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    validate_starter_copy(consumer)


def test_payment_starter_copy_harness_tolerates_step_key_order_and_pin_comment(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    workflow_path = consumer / ".github" / "workflows" / "mumei-audit.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    lines = workflow.splitlines()
    uses_index = next(index for index, line in enumerate(lines) if f"uses: mumei-lang/mumei-agent/.github/actions/mumei-audit@{PIN}" in line)
    key_indent = len(lines[uses_index]) - len(lines[uses_index].lstrip())
    id_index = next(index for index in range(uses_index - 1, -1, -1) if lines[index].strip() == "id: audit")
    with_index = next(index for index in range(uses_index + 1, len(lines)) if lines[index].strip() == "with:")
    with_end = len(lines)
    for position in range(with_index + 1, len(lines)):
        stripped = lines[position].strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(lines[position]) - len(lines[position].lstrip())
        if indent <= key_indent:
            with_end = position
            break

    uses_line = lines[uses_index] + "  # immutable reference"
    mutated_lines = (
        lines[:id_index]
        + lines[with_index:with_end]
        + [uses_line]
        + lines[id_index:uses_index]
        + lines[uses_index + 1 : with_index]
        + lines[with_end:]
    )
    workflow_path.write_text("\n".join(mutated_lines) + "\n", encoding="utf-8")

    validate_starter_copy(consumer)


def test_payment_starter_copy_harness_rejects_pin_mismatch(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    workflow_path = consumer / ".github" / "workflows" / "mumei-audit.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    workflow_path.write_text(workflow.replace(f"mumei-audit@{PIN}", "mumei-audit@0123456789abcdef0123456789abcdef01234567"), encoding="utf-8")

    with pytest.raises(AssertionError):
        validate_starter_copy(consumer)


def test_payment_starter_copy_harness_rejects_hidden_github_loss(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    shutil.rmtree(consumer / ".github")

    with pytest.raises(AssertionError):
        validate_starter_copy(consumer)


def test_payment_starter_copy_harness_rejects_audit_args_drift(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    workflow_path = consumer / ".github" / "workflows" / "mumei-audit.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    workflow_path.write_text(workflow.replace("--fail-on high-confidence", "--fail-on medium"), encoding="utf-8")

    with pytest.raises(AssertionError, match="consumer input drift: audit-args"):
        validate_starter_copy(consumer)


def test_payment_starter_has_repo_root_layout() -> None:
    assert WORKFLOW_PATH.is_file()
    assert POST_ADOPTION_WORKFLOW_PATH.is_file()
    assert ADOPTION_MANIFEST_PATH.is_file()
    assert ADOPTED_MM_PATH.is_file()
    assert GITIGNORE_PATH.is_file()
    assert (STARTER_DIR / "audit-baseline.json").is_file()
    assert (STARTER_DIR / "src" / "payment_ledger.py").is_file()
    assert README_PATH.is_file()
    assert MIGRATION_REVIEW_PATH.is_file()
    assert TRIAGE_PATH.is_file()

    baseline = json.loads((STARTER_DIR / "audit-baseline.json").read_text(encoding="utf-8"))
    assert baseline == {"version": "mumei.audit-baseline/v1", "fingerprints": []}

    # The template is meaningful when its contents are copied to a consumer
    # repository root: workflow path, source path, and baseline path are all
    # already in their final locations.
    actual_files = sorted(str(path.relative_to(STARTER_DIR)) for path in STARTER_DIR.rglob("*") if path.is_file())
    assert actual_files == [
        ".github/workflows/mumei-audit.yml",
        ".github/workflows/mumei-post-adoption.yml",
        ".gitignore",
        ".mumei/migration-adoption.json",
        "MIGRATION_REVIEW.md",
        "README.md",
        "TRIAGE.md",
        "audit-baseline.json",
        "migration-recommendation-gate.json",
        "mumei/payment/split_cents.mm",
        "src/payment_ledger.py",
    ]

    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "code-file: src/" in workflow
    assert "--baseline audit-baseline.json" in workflow
    assert "cp templates/payment-ledger-starter" not in workflow


def test_payment_starter_workflow_pins_and_fixture_smoke_are_explicit() -> None:
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")

    action_pin = re.search(r"mumei-audit@(?<![0-9a-f])([0-9a-f]{40})(?![0-9a-f])", workflow)
    verifier_pin = re.search(
        r"raw\.githubusercontent\.com/mumei-lang/mumei-agent/([0-9a-f]{40})/"
        r"\.github/actions/mumei-audit/scripts/verify_audit_evidence_artifact\.py",
        workflow,
    )
    assert action_pin is not None
    assert verifier_pin is None, "the verifier revision is derived from the action output, not manually pinned"
    assert action_pin.group(1) == PIN
    assert "evidence_verifier_ref: ${{ steps.audit.outputs.evidence_verifier_ref }}" in workflow
    assert "EVIDENCE_VERIFIER_REF: ${{ needs.audit.outputs.evidence_verifier_ref }}" in workflow
    assert "grep -qE '^[0-9a-f]{40}$'" in workflow, "fail-closed 40-hex validation must guard the derived ref"
    job_names = re.findall(r"^  ([A-Za-z0-9_-]+):$", workflow.split("jobs:\n", 1)[1], re.M)
    assert job_names == ["audit", "verify-downloaded-evidence"]

    assert 'LLM_API_KEY: ""' in workflow
    assert 'OPENAI_API_KEY: ""' in workflow
    assert "migration-execution-output: .mumei-audit/migration_execution.json" in workflow
    assert "artifact-name: mumei-audit-evidence" in workflow
    assert "upload-sarif: true" in workflow
    assert "security-events: write" in workflow
    assert "actions: read" in workflow
    assert "contents: read" in workflow

    for flag in ("--require-hidden-companion", "--require-blocked-candidate", "--require-generated-mm"):
        assert flag in workflow
    assert "Fixture smoke only" in workflow
    assert "zero candidates" in workflow
    assert "--allow-zero-candidates" in workflow
    assert workflow.count("BEGIN payment fixture smoke positive control") == 1
    assert workflow.count("END payment fixture smoke positive control") == 1
    begin = workflow.index("# BEGIN payment fixture smoke positive control")
    end = workflow.index("# END payment fixture smoke positive control", begin) + len("# END payment fixture smoke positive control")
    fixture_block = workflow[begin:end]
    outside_fixture_block = workflow[:begin] + workflow[end:]
    assert "--require-blocked-candidate" in fixture_block
    assert "--require-generated-mm" in fixture_block
    assert 'candidates[0].get("function_name") == "split_cents"' in fixture_block
    assert "--require-blocked-candidate" not in outside_fixture_block
    assert "--require-generated-mm" not in outside_fixture_block
    assert 'candidates[0].get("function_name") == "split_cents"' not in outside_fixture_block
    assert "- name: Verify downloaded artifact integrity" in outside_fixture_block
    assert "--require-hidden-companion" in outside_fixture_block
    assert "fails closed on zero candidates by default" in workflow
    assert "Zero candidates are not implicitly passed" in workflow
    assert "rather than hidden behind conditional shell variables" in workflow
    assert "FIXTURE_SMOKE" not in workflow
    generic_verify_command = "python3 verify_audit_evidence_artifact.py evidence " + chr(92) + "\n            --require-hidden-companion"
    assert generic_verify_command in outside_fixture_block
    assert not re.search(r"^\s*[^#\s].*--allow-zero-candidates", outside_fixture_block, re.M), "zero-candidate permission must not be active by default"
    assert 'candidates[0].get("function_name") == "split_cents"' in workflow
    assert 'candidates[0].get("execution_state") == "blocked"' in workflow
    assert 'execution.get("summary", {}).get("review_required") is True' in workflow
    assert "fake-unused-llm-key" not in workflow


def test_payment_starter_verify_job_is_fail_closed_on_audit_failure() -> None:
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    verify_job = workflow.split("  verify-downloaded-evidence:", 1)[1]
    assert "if: always() && needs.audit.result != 'cancelled'" in verify_job
    assert "fails closed when the artifact is missing" in verify_job
    assert "never that the audit itself passed" in verify_job

    readme = (WORKFLOW_PATH.parents[2] / "README.md").read_text(encoding="utf-8")
    assert "artifact integrity only" in readme
    assert "can skip it when the audit job fails" not in readme


def test_payment_starter_readme_preserves_review_and_evidence_boundaries() -> None:
    readme = README_PATH.read_text(encoding="utf-8")

    assert "evidence generation and review-handoff confirmation" in readme
    assert "does not mean the human migration review is complete" in readme
    assert "cp -a templates/payment-ledger-starter/. /path/to/consumer-repo/" in readme
    assert ".github/workflows/mumei-audit.yml" in readme
    assert "hidden by default" in readme
    assert "canonical detailed reference" in readme
    assert "[`MIGRATION_REVIEW.md`](MIGRATION_REVIEW.md)" in readme
    assert "[`TRIAGE.md`](TRIAGE.md)" in readme
    assert "consumer workstation does not need Rust, Z3, LLVM, or sibling `mumei` repositories" in readme
    assert "`make setup` in `mumei-demo` is maintainer setup" in readme
    assert "no non-suppressed high-confidence code evidence failed the gate" in readme
    assert "Audit exit `1` is finding-policy failure" in readme
    assert "positive-path fixture smoke" in readme
    assert "root `generated-baseline.json` entry" in readme
    assert "does not update the committed input baseline automatically" in readme
    assert "runner/workspace provenance, not portable links" in readme
    assert "generated `.mm` acceptance evidence only" in readme
    assert "not proof that the host-language Python implements the same behavior" in readme
    assert "not a malicious-tamper trust anchor" in readme
    assert "does not establish artifact producer authenticity" in readme
    assert "does not prove host-language semantic equivalence" in readme
    assert "does not independently re-run proof certificates" in readme
    assert "otherwise guarantee proof correctness" in readme
    assert "produced with migration execution output and baseline generation enabled" in readme
    assert "offline corruption/consistency check" in readme
    assert "permissions:\n  contents: read\n  security-events: write" in readme
    assert "keeps checkout access while adding code-scanning access" in readme
    assert "CI policy, not evidence" in readme
    assert "add `--allow-zero-candidates`" in readme
    assert "BEGIN payment fixture smoke positive control" in readme
    assert "END payment fixture smoke positive control" in readme
    assert "single removable step contains both the positive candidate-control invocation and the exact `split_cents` handoff assertion" in readme
    assert "fails closed on zero candidates by default even after the fixture-smoke block is deleted" in readme
    assert "preserves artifact envelope, zero-count, schema, boundary, provenance, companion, hidden-file, and configured forbidden-literal validation" in readme
    assert "An empty candidate list has no generated `.mm` candidate claims" in readme
    assert "nonzero candidate claims remain path/hash validated" in readme
    assert "Do not interpret zero candidates as proof failure or proof success" in readme
    assert "recipient_count > 0" in readme
    assert "integer-split remainder policy" in readme
    assert "account-existence, negative-amount, and non-negative-balance requirements" in readme
    assert "Exact bundle layout and trusted build-ID validation intentionally are not part of this starter" in readme
    assert "fresh consumer pilot runbook" in readme
    assert "dedicated private throwaway repository" in readme
    assert "does not run on the initial `main` push alone" in readme
    assert "require at least the audit-lane jobs `audit` and `verify-downloaded-evidence`" in readme
    assert "Require `verify-adopted-mm` only when retaining the optional post-adoption lane" in readme
    assert "successful, skipped, and neutral required status checks as satisfied" in readme
    assert "skipped verification job could make missing verification look green" in readme
    assert "renames workflows or jobs, update the required-check names" in readme
    assert "artifact integrity/consistency only" in readme
    assert "fresh `.mm` verification plus host-source drift checking only" in readme
    assert "Neither proves host semantic equivalence" in readme
    assert "audit-baseline.json @payment-spec-owners" in readme
    assert ".mumei/migration-adoption.json @payment-spec-owners" in readme
    assert "mumei/**/*.mm @payment-spec-owners" in readme
    assert "**/*.proof-cert.json @payment-spec-owners" in readme
    assert "intentionally not included as an active template file" in readme


def test_payment_starter_migration_review_runbook_is_actionable_and_bounded() -> None:
    runbook = MIGRATION_REVIEW_PATH.read_text(encoding="utf-8")
    for fragment in (
        "generated migration artifact is review evidence, not adoption permission",
        "`blocked` and `ready_for_human_review` candidates both require human judgment",
        "must not be merged or treated as approved generated code automatically",
        "Neither state proves that the host-language implementation is semantically equivalent",
        "Contract vacuity is a separate question",
        "migration-execution/migration_execution.json",
        "migration-execution/status.json",
        "migration-execution/generated-artifacts/",
        "reject, defer, adopt with edits, or adopt unchanged",
        "intended input domain",
        "exceptions, division by zero, overflow, integer truncation, rounding",
        "mutation, I/O, clock/random dependence, global state",
        "whether the host implementation should change",
        "Do not copy a weak blocked artifact unchanged",
        "sha256_at_adoption",
        "generated `.mm` hash as provenance",
        "initial snapshot of the repository-owned input",
        "new trusted-input revisions",
        "sha256sum \\",
        "example.consumer-migration-adoption/v0",
        "not a stable product schema",
        "Zero candidates is neither proof success nor proof failure",
        "multiple candidates",
        "migration-provenance drift, not proof failure",
        "generated skeleton types do not faithfully represent host types:",
        "design the contract/type mapping manually before adoption",
        "Re-audit the host source",
        "CODEOWNERS",
        "not a fresh Z3 re-proof",
    ):
        assert fragment in runbook


def test_payment_starter_triage_runbook_distinguishes_failure_lanes() -> None:
    triage = TRIAGE_PATH.read_text(encoding="utf-8")
    for fragment in (
        "exit `1`",
        "active findings failed the configured `--fail-on high-confidence` policy",
        "exit `2`",
        "Operational or extraction failure",
        "artifact integrity/consistency only",
        "audit job's red/green state is the audit verdict lane",
        "separate finding policy from verification coverage before baseline review",
        "verification-coverage-is-not-the-audit-verdict",
        "baseline adoption does not increase verified coverage",
        "active findings",
        "suppressed findings",
        "baseline state/counts",
        "top-level `next_steps` is only a triage summary",
        "full subject detail remains in `file_results[].next_steps`",
        "Do not write automation that depends on the number of top-level `next_steps` rows",
        "`generated-baseline.json` is refreshed output for review",
        "repository CI policy, not evidence",
        "upload-sarif: true",
        "SARIF file inside the evidence artifact",
        "fresh `.mm` verification plus host-source hash drift checking",
        "generated skeleton types do not faithfully represent host types:",
        "not audit triage, host semantic-equivalence proof",
        "Never print or commit secret values",
        "does not require an LLM secret",
        "Strict Actions allowlist behavior is environment-dependent",
        "MIGRATION_REVIEW.md",
    ):
        assert fragment in triage


def test_payment_fixture_is_canonical_in_starter_and_docs_reference_it() -> None:
    old_fixture = REPO_ROOT / "scenarios" / "ci_evidence_pack" / "reference" / "payment_ledger.py"
    assert not old_fixture.exists()

    doc = (REPO_ROOT / "docs" / "CI_REFERENCE.md").read_text(encoding="utf-8")
    assert "templates/payment-ledger-starter/src/payment_ledger.py" in doc
    assert "templates/payment-ledger-starter/.github/workflows/mumei-audit.yml" in doc
    assert "evidence generation and review-handoff confirmation" in doc
    assert "Human migration review is not included" in doc
    assert "verification job also needs `actions: read`" in doc
    assert "cp -a templates/payment-ledger-starter/. /path/to/consumer-repo/" in doc
    assert "consumer workstation does not need Rust, Z3, LLVM, or sibling `mumei` repositories" in doc
    assert "not a consumer prerequisite" in doc
    assert "positive-path fixture smoke" in doc
    assert "does not establish artifact producer authenticity" in doc
    assert "otherwise guarantee proof correctness" in doc
    assert "does not update the committed input baseline automatically" in doc
    assert f"mumei-audit@{PIN}" in doc
    for fragment in (
        "## Fresh consumer pilot runbook",
        "pushing the starter to `main` alone does not trigger",
        "listens only to `pull_request`",
        "empty private throwaway repository",
        "sandbox owner controlled by the pilot operator",
        "actions/setup-python@v7",
        "astral-sh/setup-uv@v5",
        "actions/upload-artifact@v4",
        "github/codeql-action/upload-sarif",
        "v4 at pins including the v4 migration",
        "strict allowlist policies may therefore need those entries too",
        "does not run when `upload-sarif` is false",
        "no secrets",
        "Branch protection is not required",
        "exactly the starter shape",
        "setup/audit/total seconds",
        "artifact entries and size",
        "generated-baseline entry count",
        "cold or a rerun",
        "one logical division defect surfaced as one high-confidence finding row",
        "not skipped and succeeds",
        "candidate `operational_error` count is zero",
        "does not mean there were no findings",
        "BEGIN payment fixture smoke positive control",
        "END payment fixture smoke positive control",
        "Deleting the marked block alone does not implicitly allow zero candidates",
        "passing `--allow-zero-candidates` together with `--require-hidden-companion`",
        "zero count consistency, companion copy count, hidden companion round trip",
        "omit `--allow-zero-candidates`",
        "delete or archive the throwaway repository",
        "templates/payment-ledger-starter/MIGRATION_REVIEW.md",
        "templates/payment-ledger-starter/TRIAGE.md",
        "classify audit exit 1/2",
        "ordered consumer runbook",
        "### Exact baseline adoption after a first-run exit 1",
        "the review step must precede the copy step",
        "never baseline operational failure away",
        "no active high-confidence finding rows remain",
        "the suppressed total reflects the adopted rows plus any rows already suppressed before",
        "adoption never deletes evidence",
        "required checks are repository policy enforcing exactly this review step",
        "fingerprints depend on the auditing repository and layout",
        "the starter template baseline ships empty and must stay empty",
        "require `audit` and `verify-downloaded-evidence` for the audit lane",
        "successful, skipped, and neutral results as satisfied",
        "pre-#304 skipped-verification shape",
        "rename required-check entries whenever workflow or job names change",
        "artifact integrity only",
        "fresh `.mm` verification plus host drift only",
        "contract-vacuity judgment",
        "`MIGRATION_REVIEW.md`, `README.md`, `TRIAGE.md`, `audit-baseline.json`",
        "host-language semantic equivalence",
        "artifact producer authenticity",
        "proof correctness",
        "SARIF/code scanning upload",
        "ten-minute completion guarantee",
        "`workflow_dispatch`",
        "## Verification coverage is not the audit verdict",
        "`verification_status` is a per-file verification outcome, and its file-count distribution is the audit coverage signal",
        "jq '.triage.counts' audit.json",
        "jq '[.file_results[].verification_status]",
        'jq \'[.findings[] | select((.baseline // "new") != "suppressed")] | length\' audit.json',
        "does not increase verified coverage",
        "`Audit passed` can coexist with `verification_status: unverifiable`",
        "not that every file was verified",
        "neither evidence nor coverage",
        "neither proves host semantic equivalence and neither assesses contract vacuity",
        "record active findings and coverage as separate facts",
        "intentional detection positive control",
        "not a substitute for real-source coverage evaluation",
        "## Audit next steps and type-fidelity blockers",
        "top-level `next_steps` is a triage summary",
        "full per-file subject lists remain in `file_results[].next_steps`",
        "do not build automation that depends on the number of top-level `next_steps` rows",
        "generated skeleton types do not faithfully represent host types:",
        "best-effort review evidence, not host semantic-equivalence proof",
        "unrepresentable or unannotated parameter/return types",
        "design the contract/type mapping manually before adoption",
        "split_cents(amount_cents: int, recipient_count: int) -> int",
        "normally does not appear in the starter fixture",
    ):
        assert fragment in doc

    consumer = (REPO_ROOT / ".github" / "workflows" / "audit-action-consumer.yml").read_text(encoding="utf-8")
    assert "templates/payment-ledger-starter/src/payment_ledger.py" in consumer
    assert "- templates/payment-ledger-starter/**" in consumer


def test_payment_starter_copy_harness_rejects_mutable_action_ref(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    workflow_path = consumer / ".github" / "workflows" / "mumei-audit.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    workflow_path.write_text(
        workflow.replace(
            f"uses: mumei-lang/mumei-agent/.github/actions/mumei-audit@{PIN}",
            f"# stale comment mumei-audit@{PIN}\n"
            "        uses: mumei-lang/mumei-agent/.github/actions/mumei-audit@develop",
        ),
        encoding="utf-8",
    )

    with pytest.raises(AssertionError, match="immutable"):
        validate_starter_copy(consumer)


def test_payment_starter_copy_harness_rejects_input_moved_outside_audit_step(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    workflow_path = consumer / ".github" / "workflows" / "mumei-audit.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    mutated = workflow.replace("          language: python\n", "")
    mutated = mutated.replace("  verify-downloaded-evidence:", "    language: python\n\n  verify-downloaded-evidence:")
    workflow_path.write_text(mutated, encoding="utf-8")

    with pytest.raises(AssertionError, match="starter audit input missing: language"):
        validate_starter_copy(consumer)


def test_payment_starter_copy_harness_rejects_secret_looking_literal(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    _copy_starter(consumer)
    readme = consumer / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + '\nexample_token = "not-a-real-token"\n', encoding="utf-8")

    with pytest.raises(AssertionError):
        validate_starter_copy(consumer)


def _mumei_bin() -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend([
        REPO_ROOT.parent / "mumei" / "target" / "debug" / "mumei",
        REPO_ROOT.parent / "mumei" / "target" / "release" / "mumei",
    ])
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate.resolve())
    return None


MUMEI_BIN = _mumei_bin()
requires_mumei = pytest.mark.skipif(MUMEI_BIN is None, reason="mumei binary is not available")


def test_payment_starter_post_adoption_files_and_manifest_are_repo_local_examples() -> None:
    manifest = json.loads(ADOPTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["schema"] == "example.consumer-migration-adoption/v0"
    entries = manifest["entries"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["function_name"] == "split_cents"
    assert entry["host"]["path"] == "src/payment_ledger.py"
    assert entry["host"]["sha256_at_adoption"] == hashlib.sha256((STARTER_DIR / "src" / "payment_ledger.py").read_bytes()).hexdigest()
    assert entry["migration_evidence"]["generated_mm_sha256"] == "f629193518a82edd013327de81e5b36bdacbe889aac1f06764c8527a77778f33"
    assert entry["migration_evidence"]["generated_mm_sha256"] != hashlib.sha256(ADOPTED_MM_PATH.read_bytes()).hexdigest()
    assert entry["adopted"]["adopted_mm_sha256_at_adoption"] == hashlib.sha256(ADOPTED_MM_PATH.read_bytes()).hexdigest()
    assert entry["migration_evidence"]["execution_state_at_review"] == "blocked"
    assert entry["migration_evidence"]["resolution"]
    assert entry["review_decision"]["host_semantic_equivalence_claimed"] is False
    assert entry["review_decision"]["manual_review_required"] is True
    assert entry["adopted"]["mm"] == "mumei/payment/split_cents.mm"
    assert entry["adopted"]["certificate"] is None
    assert entry["adopted"]["certificate_policy"] == "not_committed_by_default"
    assert entry["adopted"]["policy"] == "verified-required"
    root_gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "!templates/payment-ledger-starter/.mumei/migration-adoption.json" in root_gitignore

    mm_text = ADOPTED_MM_PATH.read_text(encoding="utf-8")
    assert "recipient_count > 0" in mm_text
    assert "result * recipient_count <= amount_cents" in mm_text
    assert "trusted" not in mm_text


def test_payment_starter_post_adoption_workflow_fresh_verify_and_drift_check() -> None:
    workflow = POST_ADOPTION_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "Mumei post-adoption verify example" in workflow
    assert "separate from the audit evidence" in workflow
    assert "verify-adopted-mm" in workflow
    assert "--version v0.7.1" in workflow
    assert '"$HOME/.mumei/bin/mumei" --version' in workflow
    assert "verify mumei/payment/split_cents.mm --json --report-dir" in workflow
    assert "malformed JSON" in workflow
    assert 'report.get("status") != "success"' in workflow
    assert "Check host source drift manifest" in workflow
    assert "example.consumer-migration-adoption/v0" in workflow
    assert "sha256_at_adoption" in workflow
    assert "host source drift detected" in workflow
    assert "zero candidates is neither proof success nor proof failure" in workflow
    assert "mumei verify-cert" not in workflow
    assert "uses: mumei-lang/mumei-agent/.github/actions/mumei-audit" not in workflow


def test_payment_starter_post_adoption_readme_boundaries_and_gitignore() -> None:
    readme = README_PATH.read_text(encoding="utf-8")
    for fragment in (
        "separate optional post-adoption example",
        "not proof that the host Python implementation is semantically equivalent",
        "does not turn a blocked generated artifact into an approved migration",
        "not the blocked generated artifact copied through as a pass",
        "fresh `mumei verify`",
        "host-source drift check",
        "example.consumer-migration-adoption/v0",
        "not a product schema or stable API",
        "generated hash intentionally differs from the adopted hash",
        "Certificates are not committed by default",
        "not a fresh Z3 re-proof",
        "new trusted-input/specification revision",
        "Host semantic equivalence is not proved",
        "Contract vacuity is also a separate question",
        "migration-provenance drift rather than proof failure",
        "zero candidates is neither proof success nor proof failure",
        "one manifest entry per function/candidate",
        "protect it with CODEOWNERS",
    ):
        assert fragment in readme

    gitignore = GITIGNORE_PATH.read_text(encoding="utf-8")
    for fragment in (".mumei_cache/", "report.json", "cross_spec.json", "proof_graph.json", "*.proof.json", "*.proof-cert.json"):
        assert fragment in gitignore


@requires_mumei
def test_payment_starter_post_adoption_example_mm_verifies_with_real_mumei(tmp_path: Path) -> None:
    copied = tmp_path / "mumei" / "payment" / "split_cents.mm"
    copied.parent.mkdir(parents=True)
    shutil.copy2(ADOPTED_MM_PATH, copied)
    report_dir = tmp_path / "report"
    report_dir.mkdir()
    result = subprocess.run(
        [MUMEI_BIN, "verify", str(copied), "--json", "--report-dir", str(report_dir)],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "success"

    mutated = tmp_path / "mumei" / "payment" / "split_cents_mutated.mm"
    mutated.write_text(copied.read_text(encoding="utf-8").replace("body: amount_cents / recipient_count", "body: 0"), encoding="utf-8")
    mutation_report_dir = tmp_path / "mutation-report"
    mutation_report_dir.mkdir()
    mutation = subprocess.run(
        [MUMEI_BIN, "verify", str(mutated), "--json", "--report-dir", str(mutation_report_dir)],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert mutation.returncode != 0
    mutation_report = json.loads(mutation.stdout)
    assert mutation_report["status"] == "failed"
    assert any(clause["outcome"] == "fails_on_some_inputs" for clause in mutation_report["ensures_outcomes"])
