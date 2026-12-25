"""Composite consumer gate controls for the external verifier pilot."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from scripts import run_external_verifier_controls as controls

ROOT = Path(__file__).resolve().parents[1]
ETHOS_RESULT = controls.DEMO / "recorded-ethos-controls.json"
REQUIRED = os.environ.get("MUMEI_DEMO_REQUIRE_EXTERNAL_VERIFIER") == "1"
ADOPTION_REVIEW = (
    ROOT / "docs" / "analysis" / "2026-12-24-external-verifier-adoption-review.md"
)
COMPOSITE_GATE_FAILURE_REASONS = frozenset(
    {
        "invalid_package_member",
        "correspondence_not_validated",
        "validator_identity_mismatch",
        "validation_report_mismatch",
        "artifact_not_rechecked",
        "byte_chain_mismatch",
        "evidence_binding_mismatch",
        "evidence_correspondence_mismatch",
        "witness_mismatch",
        "provenance_mismatch",
        "acceptance_record_mismatch",
        "requirement_not_opted_in",
        "core_not_accepted",
    }
)


def test_matrix_has_one_positive_case_and_a_mutation_for_every_entry():
    cases = controls.load_json(controls.MATRIX)["cases"]

    assert [case["id"] for case in cases] == list(controls.MUTATIONS)
    assert [c["id"] for c in cases if c["outcome"] == "established"] == ["valid-chain"]
    assert all(
        bool(case["failure_reasons"]) == (case["outcome"] == "not_established")
        for case in cases
    )


def test_adoption_review_pins_the_recorded_bytes():
    text = ADOPTION_REVIEW.read_text(encoding="utf-8")

    for path in (
        controls.MATRIX,
        ETHOS_RESULT,
        *sorted(controls.RECORDED.iterdir()),
    ):
        row = f"| `{path.relative_to(ROOT)}` | `{controls.sha(path.read_bytes())}` |"
        assert row in text, path.name


def test_matrix_covers_every_composite_gate_failure_reason():
    cases = controls.load_json(controls.MATRIX)["cases"]
    covered = {reason for case in cases for reason in case["failure_reasons"]}

    assert covered == COMPOSITE_GATE_FAILURE_REASONS


def test_recorded_ethos_run_agrees_with_the_matrix():
    record = controls.load_json(ETHOS_RESULT)
    cases = controls.load_json(controls.MATRIX)["cases"]

    assert record["checker"] == "caller-supplied"
    assert record["solver"] == "recorded-replay"
    assert record["checker_sha256"] in ADOPTION_REVIEW.read_text(encoding="utf-8")
    assert record["matched"] is True
    assert len(record["cases"]) == len(cases) == 32
    for item, case in zip(record["cases"], cases, strict=True):
        assert item["id"] == case["id"]
        assert item["matched"] is True, case["id"]
        report = item["report"]
        assert report["outcome"] == case["outcome"], case["id"]
        assert sorted(report["failure_reasons"]) == controls.expected_reasons(
            case, False
        ), case["id"]


@pytest.mark.parametrize(
    ("case_id", "expected_subreasons"),
    [
        ("incomplete-artifact-capture", ["incomplete_artifact"]),
        ("truncated-proof-artifact", ["proof_envelope_invalid"]),
        ("empty-proof-artifact", ["empty_artifact", "proof_envelope_invalid"]),
        ("conflicting-evidence-result", []),
        ("conflicting-acceptance-record", []),
        ("conflicting-acceptance-evidence", []),
        ("requirement-obligation-mismatch", []),
        ("evidence-obligation-mismatch", []),
        ("unsupported-correspondence-status", []),
        ("unsupported-source-construct", []),
        ("requirement-allows-unsupported", []),
        ("stale-tool-version", []),
        ("stale-adapter-version", []),
        ("stale-checker-pin", ["checker_pin_mismatch"]),
        ("stale-signature-pin", ["signature_pin_mismatch"]),
        ("missing-producer-authenticity-exclusion", []),
    ],
)
def test_recorded_ethos_extension_distinguishes_pre_checker_rejections(
    case_id, expected_subreasons
):
    record = controls.load_json(ETHOS_RESULT)
    report = next(item["report"] for item in record["cases"] if item["id"] == case_id)

    assert report["checks"]["artifact_rechecked"] is (not expected_subreasons)
    assert report["artifact_recheck_failure_reasons"] == expected_subreasons


def test_runner_exits_2_when_it_cannot_run(capsys, tmp_path):
    missing = str(tmp_path / "missing")

    assert controls.main(["--mumei-agent-python", missing]) == 2
    assert "external-verifier-controls:" in capsys.readouterr().err


def test_runner_rejects_a_checker_without_signatures():
    with pytest.raises(SystemExit):
        controls.parse_args(["--ethos-bin", "ethos"])


def test_runner_reads_repos_env_before_the_environment(monkeypatch, tmp_path):
    names = ("MUMEI_AGENT_REPO", "MUMEI_AGENT_PYTHON", "MUMEI_BIN")
    for name in names:
        monkeypatch.setenv(name, str(tmp_path / "environment" / name))
    monkeypatch.setattr(controls, "ROOT", tmp_path)
    configured = {name: tmp_path / "base" / name for name in names}
    (tmp_path / "repos.env").write_text(
        "".join(f"{name}={path}\n" for name, path in configured.items()),
        encoding="utf-8",
    )

    args = controls.parse_args([])

    assert args.mumei_agent_repo == configured["MUMEI_AGENT_REPO"]
    assert args.mumei_agent_python == configured["MUMEI_AGENT_PYTHON"]
    assert args.mumei_bin == configured["MUMEI_BIN"]
    override = tmp_path / "flag"
    assert controls.parse_args(["--mumei-bin", str(override)]).mumei_bin == override


@pytest.fixture(scope="module")
def summary():
    args = controls.parse_args([])
    missing = [
        str(path)
        for path in (
            args.mumei_bin,
            args.mumei_agent_repo / "agent" / "external_evidence_composite_gate.py",
        )
        if not path.is_file()
    ]
    if missing:
        message = f"external verifier controls need: {', '.join(missing)}"
        if REQUIRED:
            pytest.fail(message)
        pytest.skip(message)
    return controls.run_matrix(args)


@pytest.mark.parametrize("case_id", list(controls.MUTATIONS))
def test_control_matches_the_matrix(summary, case_id):
    result = next(item for item in summary["cases"] if item["id"] == case_id)

    assert result["matched"], json.dumps(result["report"], indent=2)


def test_established_chain_stays_non_promotable(summary):
    report = summary["cases"][0]["report"]

    assert report["outcome"] == "established", report["failure_reasons"]
    assert report["core_role"] == "evidence_representation_acceptance_only"
    assert {
        "proof_grade",
        "core_foreign_proof_check",
        "core_acceptance_authority",
        "cpc_calculus_soundness",
    } <= set(report["checks_not_performed"])


def test_weakened_input_case_is_caught_by_correspondence_alone(summary):
    report = next(
        item["report"]
        for item in summary["cases"]
        if item["id"] == "weakened-input-used-consistently"
    )

    assert not report["checks"]["correspondence_revalidated"]
    assert report["checks"]["core_accepted"]
    if summary["checker"] == "stand-in-replay":
        assert report["checks"]["artifact_rechecked"]


def test_unsupported_source_construct_is_caught_by_correspondence_alone(summary):
    report = next(
        item["report"]
        for item in summary["cases"]
        if item["id"] == "unsupported-source-construct"
    )

    assert not report["checks"]["correspondence_revalidated"]
    assert report["checks"]["core_accepted"]
    assert report["checks"]["artifact_rechecked"]


@pytest.mark.parametrize(
    ("case_id", "expected_subreasons"),
    [
        ("incomplete-artifact-capture", ["incomplete_artifact"]),
        ("truncated-proof-artifact", ["proof_envelope_invalid"]),
        ("empty-proof-artifact", ["empty_artifact", "proof_envelope_invalid"]),
        ("stale-checker-pin", ["checker_pin_mismatch"]),
        ("stale-signature-pin", ["signature_pin_mismatch"]),
    ],
)
def test_artifact_recheck_negative_controls_report_exact_subreasons(
    summary, case_id, expected_subreasons
):
    report = next(item["report"] for item in summary["cases"] if item["id"] == case_id)

    assert report["artifact_recheck_failure_reasons"] == expected_subreasons


def _ed25519_keypair() -> tuple[Ed25519PrivateKey, str]:
    private = Ed25519PrivateKey.generate()
    public_hex = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return private, public_hex


def _sign_envelope(
    private: Ed25519PrivateKey,
    subject_bytes: bytes,
    producer_key_id: str,
    produced_at: str | None = None,
) -> dict:
    digest = controls.sha(subject_bytes)
    envelope = {
        "schema_version": "mumei.producer-signature/v1",
        "subject_digest": digest,
        "algorithm": "ed25519",
        "signature": private.sign(digest.encode("ascii")).hex(),
        "producer_key_id": producer_key_id,
    }
    if produced_at is not None:
        envelope["produced_at"] = produced_at
    return envelope


def _run_core_accept(
    mumei_bin: Path, evidence_path: Path, requirement_path: Path, extra_args: list[str]
) -> tuple[int, dict]:
    process = subprocess.run(
        [
            str(mumei_bin),
            "evidence",
            "accept",
            str(evidence_path),
            "--requirement",
            str(requirement_path),
            "--json",
            *extra_args,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    payload = json.loads(process.stdout) if process.stdout.strip() else {}
    return process.returncode, payload


def test_core_evidence_accept_rejects_invalid_signature_and_revoked_key(tmp_path):
    args = controls.parse_args([])
    missing = [
        str(path)
        for path in (
            args.mumei_bin,
            args.mumei_agent_repo / "agent" / "external_evidence_composite_gate.py",
        )
        if not path.is_file()
    ]
    if missing:
        message = f"external verifier controls need: {', '.join(missing)}"
        if REQUIRED:
            pytest.fail(message)
        pytest.skip(message)

    lab_root = tmp_path / "lab"
    lab_root.mkdir()
    lab = controls.Lab(lab_root, args)
    evidence_path = lab.package / "capture" / "evidence.json"
    evidence_bytes = evidence_path.read_bytes()

    producer_sk, producer_pk = _ed25519_keypair()
    _other_sk, other_pk = _ed25519_keypair()
    revocation_sk, revocation_pk = _ed25519_keypair()
    key_id = "pilot-producer-key-1"

    sig_path = tmp_path / "evidence.sig.json"
    valid_sig = _sign_envelope(producer_sk, evidence_bytes, key_id)
    controls.write_json(sig_path, valid_sig)

    valid_rev_list = tmp_path / "revocations-v2-valid.json"
    valid_rev_bytes = controls.write_json(
        valid_rev_list,
        {
            "schema_version": "mumei.key-revocation-list/v2",
            "list_version": 2,
            "issued_at": "2026-12-25T00:00:00Z",
            "not_after": "2026-12-26T00:00:00Z",
            "revoked_keys": [],
        },
    )
    valid_rev_sig = tmp_path / "revocations-v2-valid.sig.json"
    controls.write_json(
        valid_rev_sig, _sign_envelope(revocation_sk, valid_rev_bytes, "rev-root-1")
    )

    code, report = _run_core_accept(
        args.mumei_bin,
        evidence_path,
        lab.requirement,
        [
            "--signature",
            str(sig_path),
            "--producer-key",
            producer_pk,
            "--expected-producer-key",
            key_id,
            "--revocation-list",
            str(valid_rev_list),
            "--revocation-signature",
            str(valid_rev_sig),
            "--revocation-key",
            revocation_pk,
            "--min-revocation-version",
            "2",
            "--reference-time",
            "2026-12-25T12:00:00Z",
        ],
    )
    assert code == 0, report
    assert report["verdict"] == "accepted"
    assert report["producer_signature"]["signature_valid"] is True
    assert report["producer_signature"]["key_not_revoked"] is True
    assert report["producer_signature"]["revocation_list_current"] is True

    # Tampered signature fails closed.
    tampered_sig_path = tmp_path / "evidence-tampered.sig.json"
    tampered_sig = dict(valid_sig)
    first = "0" if valid_sig["signature"][0] != "0" else "1"
    tampered_sig["signature"] = first + valid_sig["signature"][1:]
    controls.write_json(tampered_sig_path, tampered_sig)
    code, report = _run_core_accept(
        args.mumei_bin,
        evidence_path,
        lab.requirement,
        [
            "--signature",
            str(tampered_sig_path),
            "--producer-key",
            producer_pk,
            "--expected-producer-key",
            key_id,
        ],
    )
    assert code != 0
    assert report["verdict"] == "rejected"
    assert report["producer_signature"]["signature_valid"] is False

    # Wrong producer public key fails closed.
    code, report = _run_core_accept(
        args.mumei_bin,
        evidence_path,
        lab.requirement,
        [
            "--signature",
            str(sig_path),
            "--producer-key",
            other_pk,
            "--expected-producer-key",
            key_id,
        ],
    )
    assert code != 0
    assert report["verdict"] == "rejected"
    assert report["producer_signature"]["signature_valid"] is False

    # Revoked producer key fails closed.
    revoked_list = tmp_path / "revocations-v1-revoked.json"
    revoked_bytes = controls.write_json(
        revoked_list,
        {
            "schema_version": "mumei.key-revocation-list/v1",
            "revoked_keys": [key_id],
        },
    )
    revoked_sig = tmp_path / "revocations-v1-revoked.sig.json"
    controls.write_json(
        revoked_sig, _sign_envelope(revocation_sk, revoked_bytes, "rev-root-1")
    )
    code, report = _run_core_accept(
        args.mumei_bin,
        evidence_path,
        lab.requirement,
        [
            "--signature",
            str(sig_path),
            "--producer-key",
            producer_pk,
            "--expected-producer-key",
            key_id,
            "--revocation-list",
            str(revoked_list),
            "--revocation-signature",
            str(revoked_sig),
            "--revocation-key",
            revocation_pk,
        ],
    )
    assert code != 0
    assert report["verdict"] == "rejected"
    assert report["producer_signature"]["key_not_revoked"] is False

    # Expired revocation list fails closed.
    code, report = _run_core_accept(
        args.mumei_bin,
        evidence_path,
        lab.requirement,
        [
            "--signature",
            str(sig_path),
            "--producer-key",
            producer_pk,
            "--expected-producer-key",
            key_id,
            "--revocation-list",
            str(valid_rev_list),
            "--revocation-signature",
            str(valid_rev_sig),
            "--revocation-key",
            revocation_pk,
            "--min-revocation-version",
            "2",
            "--reference-time",
            "2026-12-27T00:00:00Z",
        ],
    )
    assert code != 0
    assert report["verdict"] == "rejected"
    assert report["producer_signature"]["revocation_list_current"] is False

    # Stale revocation list version fails closed.
    code, report = _run_core_accept(
        args.mumei_bin,
        evidence_path,
        lab.requirement,
        [
            "--signature",
            str(sig_path),
            "--producer-key",
            producer_pk,
            "--expected-producer-key",
            key_id,
            "--revocation-list",
            str(valid_rev_list),
            "--revocation-signature",
            str(valid_rev_sig),
            "--revocation-key",
            revocation_pk,
            "--min-revocation-version",
            "3",
            "--reference-time",
            "2026-12-25T12:00:00Z",
        ],
    )
    assert code != 0
    assert report["verdict"] == "rejected"
    assert report["producer_signature"]["revocation_list_current"] is False
