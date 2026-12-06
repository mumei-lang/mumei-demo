"""Tests for scripts/update_mumei_agent_pin.py."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import update_mumei_agent_pin as pinupd  # noqa: E402

OLD_SHA = "c05c7c4b12e405d9cfb3e958ca194ff6da2b1117"
NEW_SHA = "2384e18d257ef089673dcefd26a3ddfa5e490645"

ACTION_LINE = f"        uses: mumei-lang/mumei-agent/.github/actions/mumei-audit@{OLD_SHA}\n"
VERIFIER_LINE = (
    "          curl -fsSL https://raw.githubusercontent.com/mumei-lang/mumei-agent/"
    f"{OLD_SHA}/.github/actions/mumei-audit/scripts/verify_audit_evidence_artifact.py \\\n"
)

WORKFLOW_TEXT = "steps:\n" + ACTION_LINE


def write_fixture_tree(root: Path, *, drifted: bool = False, missing_surface: bool = False) -> None:
    surfaces = {
        ".github/workflows/audit-action-consumer.yml": WORKFLOW_TEXT,
        "templates/audit-only-starter/.github/workflows/mumei-audit.yml": WORKFLOW_TEXT,
        "templates/payment-ledger-starter/.github/workflows/mumei-audit.yml": WORKFLOW_TEXT,
        "templates/payment-ledger-starter/README.md": f"pinned to commit {OLD_SHA} exactly.\n",
        "docs/CI_REFERENCE.md": f"see pin {OLD_SHA} for the verifier.\n",
        "tests/test_build_ci_evidence_pack.py": f'pin = "{OLD_SHA}"\n',
        "tests/test_payment_starter_template.py": f'PIN = "{OLD_SHA}"\nDUMMY = "0123456789abcdef0123456789abcdef01234567"\n',
    }
    if missing_surface:
        del surfaces["docs/CI_REFERENCE.md"]
    for relative, text in surfaces.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if drifted:
        other = "f" * 40
        path = root / "templates/payment-ledger-starter/README.md"
        path.write_text(f"pinned to commit {other} exactly.\n", encoding="utf-8")


def fake_upstream_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pinupd, "verify_upstream_commit", lambda sha: None)


def run_main(argv: list[str], root: Path) -> int:
    return pinupd.main(argv + ["--repo-root", str(root)])


def test_update_rewrites_all_surfaces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_fixture_tree(tmp_path)
    fake_upstream_ok(monkeypatch)

    assert run_main([NEW_SHA], tmp_path) == 0
    for relative in pinupd.PIN_SURFACES:
        text = (tmp_path / relative).read_text(encoding="utf-8")
        assert OLD_SHA not in text
        assert NEW_SHA in text
    workflow = (tmp_path / ".github/workflows/audit-action-consumer.yml").read_text(encoding="utf-8")
    assert f"mumei-audit@{NEW_SHA}" in workflow


def test_update_preserves_unrelated_fixture_sha(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_fixture_tree(tmp_path)
    fake_upstream_ok(monkeypatch)

    assert run_main([NEW_SHA], tmp_path) == 0
    text = (tmp_path / "tests/test_payment_starter_template.py").read_text(encoding="utf-8")
    assert "0123456789abcdef0123456789abcdef01234567" in text


def test_dry_run_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    write_fixture_tree(tmp_path)
    fake_upstream_ok(monkeypatch)
    before = {r: (tmp_path / r).read_text(encoding="utf-8") for r in pinupd.PIN_SURFACES}

    assert run_main([NEW_SHA, "--dry-run"], tmp_path) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out
    assert OLD_SHA in out and NEW_SHA in out
    for relative, text in before.items():
        assert (tmp_path / relative).read_text(encoding="utf-8") == text


def test_drifted_surface_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_fixture_tree(tmp_path, drifted=True)
    fake_upstream_ok(monkeypatch)

    assert run_main([NEW_SHA], tmp_path) == 1
    # fail-closed means no surface was rewritten at all
    for relative in pinupd.PIN_SURFACES:
        assert NEW_SHA not in (tmp_path / relative).read_text(encoding="utf-8")


def test_manual_verifier_pin_in_workflow_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A reintroduced manual verifier raw-URL pin is a regression: the verifier
    # revision is derived from the action evidence_verifier_ref output at runtime.
    write_fixture_tree(tmp_path)
    fake_upstream_ok(monkeypatch)
    path = tmp_path / ".github/workflows/audit-action-consumer.yml"
    path.write_text(WORKFLOW_TEXT + VERIFIER_LINE, encoding="utf-8")

    assert run_main([NEW_SHA], tmp_path) == 1
    assert run_main(["--check"], tmp_path) == 1


def test_diverged_action_pins_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_fixture_tree(tmp_path)
    fake_upstream_ok(monkeypatch)
    other = "e" * 40
    path = tmp_path / ".github/workflows/audit-action-consumer.yml"
    path.write_text(WORKFLOW_TEXT.replace(OLD_SHA, other, 1), encoding="utf-8")

    assert run_main([NEW_SHA], tmp_path) == 1


def test_nonhex_sha_rejected(tmp_path: Path) -> None:
    write_fixture_tree(tmp_path)
    assert run_main(["notasha"], tmp_path) == 2
    uppercase = NEW_SHA.upper()
    assert run_main([uppercase], tmp_path) == 2  # only full lowercase hex is accepted
    assert run_main([NEW_SHA[:39]], tmp_path) == 2  # truncated SHA is rejected


def test_missing_upstream_file_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_fixture_tree(tmp_path)

    def boom(sha: str) -> None:
        raise pinupd.PinUpdateError("commit does not carry required file")

    monkeypatch.setattr(pinupd, "verify_upstream_commit", boom)
    assert run_main([NEW_SHA], tmp_path) == 1


def test_check_mode_needs_no_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_fixture_tree(tmp_path)

    def network_forbidden(url: str) -> int:
        raise AssertionError("check mode must not touch the network")

    monkeypatch.setattr(pinupd, "fetch_status", network_forbidden)
    assert run_main(["--check"], tmp_path) == 0


def test_check_mode_fails_on_drift(tmp_path: Path) -> None:
    write_fixture_tree(tmp_path, drifted=True)
    assert run_main(["--check"], tmp_path) == 1


def test_check_mode_fails_on_missing_surface(tmp_path: Path) -> None:
    write_fixture_tree(tmp_path, missing_surface=True)
    assert run_main(["--check"], tmp_path) == 1


def test_real_repo_check_passes() -> None:
    assert pinupd.main(["--check", "--repo-root", str(REPO_ROOT)]) == 0


def test_real_repo_surfaces_cover_every_pin_reference() -> None:
    """Every file referencing the current pin must be a registered surface."""
    pin = pinupd.detect_current_pin(REPO_ROOT)
    offenders = []
    for base in (".github", "templates", "docs", "tests"):
        for path in (REPO_ROOT / base).rglob("*"):
            if not path.is_file() or path.suffix in {".pyc"}:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if pin in text:
                relative = str(path.relative_to(REPO_ROOT))
                if relative not in pinupd.PIN_SURFACES:
                    offenders.append(relative)
    # This test module itself carries historical pins as fixtures and is exempt.
    # docs/ADOPTION_EVIDENCE.md also intentionally records the exact historical
    # measurement pin; it must not move automatically with the action pin.
    # templates/payment-ledger-starter/MIGRATION_REVIEW.md quotes the pin as
    # measurement provenance for its type-fidelity worked example; like the
    # adoption-evidence measurements, that provenance records when the quoted
    # output was generated and must not move automatically.
    exempt = {
        "tests/test_update_mumei_agent_pin.py",
        "docs/ADOPTION_EVIDENCE.md",
        "templates/payment-ledger-starter/MIGRATION_REVIEW.md",
        # The report and captured action outputs pin the measurement, not the current workflow.
        "docs/analysis/2026-12-06-fresh-consumer-ci-adoption-timing.md",
        "docs/analysis/2026-12-06-fresh-consumer-ci-adoption-timing/action-outputs.txt",
        "docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-sandbox-3/jobs.log",
    }
    offenders = [o for o in offenders if o not in exempt]
    assert not offenders, f"pin referenced outside registered surfaces: {offenders}"


def test_check_mode_rejects_positional_sha(tmp_path: Path) -> None:
    write_fixture_tree(tmp_path)
    assert run_main([NEW_SHA, "--check"], tmp_path) == 2
