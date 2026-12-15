"""Fail-closed digest verification for the #565 human-decision backlog & T7 C2 reviewer kit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KIT_DOC = REPO_ROOT / "docs" / "analysis" / "2026-12-09-human-decision-backlog-and-t7c2-reviewer-kit.md"

OPEN_PACKET_PATHS = (
    "scenarios/real_migration_payment_ledger/decision_packets/P6.json",
    "scenarios/real_migration_payment_ledger/decision_packets/L3.json",
    "scenarios/real_migration_payment_ledger/decision_packets/L5.json",
    "scenarios/real_migration_ymd2ord/decision_packets/R7.json",
    "scenarios/real_migration_ymd2ord/decision_packets/R10.json",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_human_decision_reviewer_kit_packet_digests_are_preserved() -> None:
    kit_text = KIT_DOC.read_text(encoding="utf-8")

    # Every open packet on disk must be listed in the kit with its exact current SHA-256.
    discovered = sorted(
        str(p.relative_to(REPO_ROOT))
        for p in REPO_ROOT.glob("scenarios/*/decision_packets/*.json")
    )
    assert not discovered, "all five issued review packets were consumed"

    for rel_path in OPEN_PACKET_PATHS:
        path = Path(rel_path)
        slug = path.parts[1].removeprefix("real_migration_").replace("_", "-")
        full_path = REPO_ROOT / "proofs" / "human-decision-application" / f"{slug}-{path.stem.lower()}-decided" / "decision-packet.consumed.json"
        data = json.loads(full_path.read_text(encoding="utf-8"))
        assert data["schema"] == "mumei-demo.human-decision-packet/v0"
        digest = _sha256(full_path)
        assert rel_path in kit_text
        assert digest in kit_text


def test_real_defer_applications_l3_l5_r7_digest_pins() -> None:
    report_path = REPO_ROOT / "docs" / "analysis" / "2026-12-09-real-decision-application-l3-l5-r7.md"
    report_text = report_path.read_text(encoding="utf-8")

    cases = (
        ("payment-ledger-l3", "real_migration_payment_ledger", "L3"),
        ("payment-ledger-l5", "real_migration_payment_ledger", "L5"),
        ("ymd2ord-r7", "real_migration_ymd2ord", "R7"),
        ("ymd2ord-r10", "real_migration_ymd2ord", "R10"),
    )
    for slug, expected_lane, expected_row in cases:
        app_dir = REPO_ROOT / "proofs" / "human-decision-application" / slug
        app = json.loads((app_dir / "application.json").read_text(encoding="utf-8"))
        assert app["lane"] == expected_lane
        assert app["row"] == expected_row
        assert app["decision"] == "defer"
        assert app["status"] == "applied_to_copy"
        assert app["real_lane_untouched"] is True
        assert app["defer"]["established"] is True
        assert app["defer"]["packet_disposition"] == "retained_open"
        assert app["revalidation"]["status"] == "measured"
        assert app["event_record_provenance"]["kind"] == "retrieval-recorded"

        for fname in ("application.json", "external-event.retrieval-recorded.json", "requirements.after.json"):
            fpath = app_dir / fname
            rel = str(fpath.relative_to(REPO_ROOT))
            assert rel in report_text
            assert _sha256(fpath) in report_text


def test_t7c2_reviewer_kit_cli_flags_match_parser() -> None:
    import sys

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import t7c2_blinded_packets

    kit_text = KIT_DOC.read_text(encoding="utf-8")
    parser = t7c2_blinded_packets.build_parser()

    # Validate the documented generate & score flag shapes directly against argparse.
    gen_args = parser.parse_args(
        [
            "generate",
            "--cohort-file",
            "/private/path/t7c2_cohort.json",
            "--out-dir",
            "/private/path/t7c2_bundle",
            "--answer-key-out",
            "/private/path/t7c2_answer_key.json",
            "--salt",
            "v075-external-cohort-1",
        ]
    )
    assert gen_args.command == "generate"
    assert gen_args.out_dir == "/private/path/t7c2_bundle"

    seed_args = parser.parse_args(
        [
            "generate-from-seed",
            "--seed-file",
            "/private/path/t7c2_seed.json",
            "--out-dir",
            "/private/path/t7c2_bundle",
            "--answer-key-out",
            "/private/path/t7c2_answer_key.json",
            "--cohort-out",
            "/private/path/t7c2_built_cohort.json",
            "--salt",
            "v075-external-cohort-1",
        ]
    )
    assert seed_args.command == "generate-from-seed"
    assert seed_args.cohort_out == "/private/path/t7c2_built_cohort.json"

    build_args = parser.parse_args(
        [
            "build-cohort",
            "--seed-file",
            "/private/path/t7c2_seed.json",
            "--output",
            "/private/path/t7c2_built_cohort.json",
        ]
    )
    assert build_args.command == "build-cohort"
    assert build_args.output == "/private/path/t7c2_built_cohort.json"

    score_args = parser.parse_args(
        [
            "score",
            "--manifest",
            "/private/path/t7c2_bundle/packets_manifest.json",
            "--answer-key",
            "/private/path/t7c2_answer_key.json",
            "--verdicts",
            "/private/path/verdicts_reviewer_a.json",
            "/private/path/verdicts_reviewer_b.json",
            "--output",
            "/private/path/t7c2_score_report.json",
        ]
    )
    assert score_args.command == "score"
    assert len(score_args.verdicts) == 2

    assert "--out-dir" in kit_text
    assert "--answer-key-out" in kit_text
    assert "--seed-file" in kit_text
    assert "--cohort-out" in kit_text
    assert "--salt" in kit_text
    assert "generate-from-seed" in kit_text
    assert "build-cohort" in kit_text
    assert "packets_manifest.json" in kit_text
    assert "--output-dir" not in kit_text
    assert "--cohort-id" not in kit_text
