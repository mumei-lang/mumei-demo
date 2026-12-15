"""Tests for Track A blinded human adjudication workflow machinery."""

from __future__ import annotations

import json
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import track_a_adjudication as ta


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _commit_all(repo: Path) -> str:
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "fixture")
    return _git(repo, "rev-parse", "HEAD")


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ta.write_json(path, doc)


def _fixture_inputs(tmp_path: Path, positive_rows: int = 1) -> tuple[Path, Path]:
    proof = tmp_path / "proof"
    repo_root = tmp_path / "project"
    (repo_root / "src").mkdir(parents=True)
    (repo_root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo_root / "src" / "foo.py").write_text("def foo(x):\n    return x\n", encoding="utf-8")
    (repo_root / "src" / "bar.py").write_text("def bar(x):\n    return x + 1\n", encoding="utf-8")
    _git(repo_root, "init", "-q")
    _git(repo_root, "config", "user.email", "fixture@example.invalid")
    _git(repo_root, "config", "user.name", "Fixture")
    commit_sha = _commit_all(repo_root)

    findings = []
    for index in range(positive_rows):
        findings.append(
            {
                "schema": "mumei.audit-findings/v1",
                "category": "code",
                "severity": "error",
                "confidence": "medium",
                "verification_basis": "deterministic-static-analysis",
                "evidence_tier": "verified_defect_evidence",
                "message": f"Python function `foo{index}` discards an error return",
                "source_file": "/tmp/project/src/foo.py",
                "line": None,
                "triage_bucket": "code_review",
                "fingerprint": f"{index + 1:064x}",
            }
        )
    audit = {"success": True, "findings": findings}
    sarif = {"version": "2.1.0", "runs": [{"results": []}]}
    _write_json(proof / "fixture.audit.json", audit)
    _write_json(proof / "fixture.sarif.json", sarif)
    manifest = {
        "schema": "mumei-demo.track-a-oss-corpus-manifest/v0",
        "lane": "deterministic_static_lane_no_llm",
        "llm_calls_permitted": False,
        "preregistration": "docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md",
        "runs": [
            {
                "audit_json": "fixture.audit.json",
                "audit_json_sha256": ta.sha256_file(proof / "fixture.audit.json"),
                "sarif_json": "fixture.sarif.json",
                "sarif_json_sha256": ta.sha256_file(proof / "fixture.sarif.json"),
                "commit_sha": commit_sha,
                "file_count": 2,
                "files": ["src/foo.py", "src/bar.py"],
                "language": "python",
                "repo": "example/project",
                "run_id": "fixture",
                "target_glob": "src/*.py",
                "url": "https://example.invalid/project",
            }
        ],
        "target_code_executed": False,
        "toolchain": {"mumei_agent_commit_sha": "1" * 40, "mumei_commit_sha": "2" * 40},
        "total_files": 2,
        "total_repositories": 1,
    }
    _write_json(proof / "corpus_manifest.json", manifest)
    _write_json(proof / "triage_verdicts.json", {"schema": "mumei-demo.track-a-oss-triage/v0", "verdicts": []})
    return proof, repo_root


def _generate(tmp_path: Path, positive_rows: int = 1, *, salt: str = "ab" * 32) -> tuple[Path, dict, dict]:
    proof, repo_root = _fixture_inputs(tmp_path, positive_rows)
    output = tmp_path / "out"
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(output),
            "--salt",
            salt,
        ]
    )
    assert code == 0
    manifest = ta.load_json(output / "coordinator" / "manifest.json")
    answer = ta.load_json(output / "coordinator" / "answer-key.json")
    return output, manifest, answer


def _complete_blinded(output: Path, reviewer: str = "alice", defects: dict[str, list[dict]] | None = None) -> Path:
    template = ta.load_json(output / "reviewer" / "blinded-verdicts-template.json")
    template["reviewer_id"] = reviewer
    template["completion_declaration"] = True
    for row in template["packets"]:
        row["review_duration_seconds"] = 30
        if defects and row["packet_id"] in defects:
            row["defect_reports"] = defects[row["packet_id"]]
    path = output / f"{reviewer}-blinded.json"
    ta.write_json(path, template)
    return path


def _adjudication_template(output: Path, blinded: Path, reviewer: str = "alice") -> Path:
    path = output / f"{reviewer}-adjudication-template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(path),
        ]
    )
    assert code == 0
    return path


def _complete_adjudication(path: Path, label: str = "not_a_defect", visibility: str | None = None) -> Path:
    doc = ta.load_json(path)
    doc["completion_declaration"] = True
    first_fp = None
    for packet in doc["packets"]:
        for finding in packet["machine_findings"]:
            finding["adjudication"] = label
            finding["rationale"] = "independent review rationale"
            first_fp = first_fp or finding["fingerprint"]
        for defect in packet["blinded_defects"]:
            defect["machine_visibility"] = visibility or "machine_missed"
            defect["machine_fingerprint"] = first_fp if defect["machine_visibility"] == "machine_detected" else None
            defect["rationale"] = "human visibility rationale"
    ta.write_json(path, doc)
    return path


def test_generate_packets_blinds_machine_output_and_validates_coordinator(tmp_path):
    output, manifest, answer = _generate(tmp_path, positive_rows=2)

    assert manifest["review_unit_count"] == 2
    assert manifest["machine_positive_row_count"] == 2
    assert ta.validate_cross_manifest_answer(manifest, answer) == []
    assert stat.S_IMODE((output / "coordinator" / "manifest.json").stat().st_mode) == 0o600
    assert stat.S_IMODE((output / "coordinator" / "answer-key.json").stat().st_mode) == 0o600
    packet_ids = [row["packet_id"] for row in manifest["packets"]]
    assert len(set(packet_ids)) == 2
    for packet_id in packet_ids:
        packet_text = (output / "reviewer" / "packets" / f"{packet_id}.json").read_text(encoding="utf-8")
        assert "machine_positive_rows" not in packet_text
        assert "verified_defect_evidence" not in packet_text
        assert f"{1:064x}" not in packet_text
        assert "c13_category" not in packet_text
        assert "false_positive" not in packet_text
    template = ta.load_json(output / "reviewer" / "blinded-verdicts-template.json")
    assert template["completion_declaration"] is False
    assert [row["packet_id"] for row in template["packets"]] == packet_ids


def test_private_json_rewrite_restores_owner_only_permissions(tmp_path):
    path = tmp_path / "private.json"
    path.write_text("{}\n", encoding="utf-8")
    path.chmod(0o644)
    ta.write_private_json(path, {"private": True})
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert ta.load_json(path) == {"private": True}


def test_manifest_packet_order_must_be_salted_packet_id_order(tmp_path):
    _output, manifest, _answer = _generate(tmp_path)
    manifest["packets"] = list(reversed(manifest["packets"]))
    assert "manifest packets are not ordered by packet_id" in ta.validate_manifest(manifest)


def test_generate_fails_closed_without_license_notice(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    (repo_root / "LICENSE").unlink()
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(tmp_path / "out"),
            "--salt",
            "ab" * 32,
        ]
    )
    assert code == 2


@pytest.mark.parametrize(
    ("source_file", "rel_path", "expected"),
    [
        ("src/foo.py", "src/foo.py", True),
        ("/tmp/project/src/foo.py", "src/foo.py", True),
        ("/tmp/project/foo.py", "foo.py", True),
        ("/tmp/project/src/foo.py", "foo.py", False),
        ("/tmp/other/src/foo.py", "foo.py", False),
        ("C:\\checkouts\\project\\src\\foo.py", "src/foo.py", True),
    ],
)
def test_corpus_path_match_requires_repo_rooted_boundary(source_file, rel_path, expected):
    assert ta.corpus_path_matches(source_file, rel_path, "example/project") is expected


def test_generate_rejects_corpus_path_escaping_source_checkout(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    corpus = ta.load_json(proof / "corpus_manifest.json")
    corpus["runs"][0]["files"] = ["../outside.py"]
    ta.write_json(proof / "corpus_manifest.json", corpus)
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(tmp_path / "out"),
            "--salt",
            "ab" * 32,
        ]
    )
    assert code == 2


def test_generate_rejects_non_pristine_source_checkout(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    (repo_root / "untracked.txt").write_text("untracked\n", encoding="utf-8")
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(tmp_path / "out"),
            "--salt",
            "ab" * 32,
        ]
    )
    assert code == 2


def test_generate_rejects_checkout_at_wrong_commit(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    corpus = ta.load_json(proof / "corpus_manifest.json")
    corpus["runs"][0]["commit_sha"] = "0" * 40
    ta.write_json(proof / "corpus_manifest.json", corpus)
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(tmp_path / "out"),
            "--salt",
            "ab" * 32,
        ]
    )
    assert code == 2


def test_generate_accepts_rust_style_split_license_files(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    (repo_root / "LICENSE").unlink()
    (repo_root / "LICENSE-MIT").write_text("MIT License\n", encoding="utf-8")
    (repo_root / "LICENSE-APACHE").write_text("Apache License\n", encoding="utf-8")
    _commit_all(repo_root)
    corpus = ta.load_json(proof / "corpus_manifest.json")
    corpus["runs"][0]["commit_sha"] = _git(repo_root, "rev-parse", "HEAD")
    ta.write_json(proof / "corpus_manifest.json", corpus)
    output = tmp_path / "out"
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(output),
            "--salt",
            "ab" * 32,
        ]
    )
    assert code == 0
    packet_id = next((output / "reviewer" / "packets").glob("*.json")).stem
    packet = ta.load_json(output / "reviewer" / "packets" / f"{packet_id}.json")
    assert "LICENSE-APACHE" in packet["license_notice"]
    assert "LICENSE-MIT" in packet["license_notice"]


def test_generate_fails_closed_on_audit_digest_tampering(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    audit = ta.load_json(proof / "fixture.audit.json")
    audit["success"] = False
    ta.write_json(proof / "fixture.audit.json", audit)
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(tmp_path / "out"),
            "--salt",
            "ab" * 32,
        ]
    )
    assert code == 2


def test_full_workflow_scores_completed_real_human_sheets(tmp_path):
    output, _manifest, _answer = _generate(tmp_path, positive_rows=2)
    blinded = _complete_blinded(output)
    adjudication = _complete_adjudication(_adjudication_template(output, blinded), label="not_a_defect")
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(adjudication),
            "--output",
            str(score_path),
        ]
    )
    assert code == 0
    score = ta.load_json(score_path)
    assert score["status"] == "measured"
    assert score["machine_positive_rows"] == 2
    assert score["positive_adjudication_counts"]["not_a_defect"] == 2
    assert score["human_attested_false_positive_rate"] == 1.0
    assert score["review_duration_metrics"] == {
        "median_seconds": 30.0,
        "p90_seconds_nearest_rank": 30.0,
        "total_seconds": 60.0,
    }
    assert score["digest_pins"]["blinded_verdicts"]["alice"] == ta.sha256_file(blinded)
    assert score["digest_pins"]["finding_adjudications"]["alice"] == ta.sha256_file(adjudication)


def test_uncertain_positive_adjudications_are_excluded_from_decisive_rates(tmp_path):
    output, _manifest, _answer = _generate(tmp_path, positive_rows=3)
    blinded = _complete_blinded(output)
    adjudication = _complete_adjudication(_adjudication_template(output, blinded), label="confirmed_defect")
    doc = ta.load_json(adjudication)
    labels = ["confirmed_defect", "not_a_defect", "uncertain"]
    for packet in doc["packets"]:
        for index, finding in enumerate(packet["machine_findings"]):
            finding["adjudication"] = labels[index]
    ta.write_json(adjudication, doc)
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(adjudication),
            "--output",
            str(score_path),
        ]
    )
    assert code == 0
    score = ta.load_json(score_path)
    assert score["positive_adjudication_counts"] == {"confirmed_defect": 1, "not_a_defect": 1, "uncertain": 1}
    assert score["decisive_positive_adjudications"] == 2
    assert score["human_attested_false_positive_rate"] == 0.5
    assert score["human_attested_positive_precision"] == 0.5


def test_blinded_defect_visibility_scoring(tmp_path):
    output, manifest, _answer = _generate(tmp_path)
    packet_id = manifest["packets"][0]["packet_id"]
    defects = {
        packet_id: [
            {
                "defect_id": "d1",
                "description": "foo can propagate a concrete error",
                "function": "foo",
                "line_start": 1,
                "line_end": 2,
                "in_scope": True,
                "confidence": "certain",
            }
        ]
    }
    blinded = _complete_blinded(output, defects=defects)
    adjudication = _complete_adjudication(_adjudication_template(output, blinded), visibility="machine_missed")
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(adjudication),
            "--output",
            str(score_path),
        ]
    )
    assert code == 0
    score = ta.load_json(score_path)
    assert score["blinded_defect_visibility_counts"]["machine_missed"] == 1
    assert score["machine_detection_rate_of_primary_human_defect_reports"] == 0.0


def test_score_rejects_rewritten_blinded_defect_after_unblinding(tmp_path):
    output, manifest, _answer = _generate(tmp_path)
    packet_id = manifest["packets"][0]["packet_id"]
    defects = {
        packet_id: [
            {
                "defect_id": "d1",
                "description": "original blinded defect description",
                "in_scope": True,
                "confidence": "certain",
            }
        ]
    }
    blinded = _complete_blinded(output, defects=defects)
    adjudication = _complete_adjudication(_adjudication_template(output, blinded), visibility="machine_missed")
    doc = ta.load_json(adjudication)
    packet = next(row for row in doc["packets"] if row["packet_id"] == packet_id)
    packet["blinded_defects"][0]["description"] = "rewritten after seeing machine output"
    ta.write_json(adjudication, doc)
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(adjudication),
            "--output",
            str(output / "score.json"),
        ]
    )
    assert code == 2


def test_out_of_scope_blinded_reports_are_excluded_from_detection_metric(tmp_path):
    output, manifest, _answer = _generate(tmp_path)
    packet_id = manifest["packets"][0]["packet_id"]
    defects = {
        packet_id: [
            {
                "defect_id": "d1",
                "description": "style-only report outside declared scope",
                "in_scope": False,
                "confidence": "uncertain",
            }
        ]
    }
    blinded = _complete_blinded(output, defects=defects)
    adjudication_template = _adjudication_template(output, blinded)
    assert all(not row["blinded_defects"] for row in ta.load_json(adjudication_template)["packets"])
    adjudication = _complete_adjudication(adjudication_template, visibility="machine_missed")
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(adjudication),
            "--output",
            str(score_path),
        ]
    )
    assert code == 0
    score = ta.load_json(score_path)
    assert all(count == 0 for count in score["blinded_defect_visibility_counts"].values())
    assert score["machine_detection_rate_of_primary_human_defect_reports"] is None


def test_machine_detected_requires_same_packet_machine_fingerprint(tmp_path):
    output, _manifest, answer = _generate(tmp_path)
    packet_id = answer["units"][0]["packet_id"]
    defects = {
        packet_id: [
            {
                "defect_id": "d1",
                "description": "reported defect",
                "in_scope": True,
                "confidence": "certain",
            }
        ]
    }
    blinded = _complete_blinded(output, defects=defects)
    path = _adjudication_template(output, blinded)
    doc = ta.load_json(path)
    doc["completion_declaration"] = True
    for packet in doc["packets"]:
        for finding in packet["machine_findings"]:
            finding["adjudication"] = "confirmed_defect"
            finding["rationale"] = "confirmed"
        for defect in packet["blinded_defects"]:
            defect["machine_visibility"] = "machine_detected"
            defect["machine_fingerprint"] = "f" * 64
            defect["rationale"] = "wrong fingerprint"
    ta.write_json(path, doc)
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(path),
            "--output",
            str(score_path),
        ]
    )
    assert code == 2
    assert not score_path.exists()


@pytest.mark.parametrize("reviewer", ["devin", "synthetic-reviewer", "gpt"])
def test_synthetic_reviewer_identity_is_rejected(tmp_path, reviewer):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output, reviewer=reviewer)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2
    assert not template.exists()


def test_incomplete_blinded_sheet_cannot_unlock_machine_findings(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    path = output / "incomplete.json"
    ta.write_json(path, ta.load_json(output / "reviewer" / "blinded-verdicts-template.json"))
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(path),
            "--output",
            str(template),
        ]
    )
    assert code == 2
    assert not template.exists()


def test_score_rejects_tampered_machine_finding_coverage(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    adjudication = _complete_adjudication(_adjudication_template(output, blinded))
    doc = ta.load_json(adjudication)
    packet = next(row for row in doc["packets"] if row["machine_findings"])
    packet["machine_findings"][0]["message"] = "tampered producer row"
    ta.write_json(adjudication, doc)
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(blinded),
            "--adjudications",
            str(adjudication),
            "--output",
            str(output / "score.json"),
        ]
    )
    assert code == 2


def test_tampered_reviewer_packet_fails_digest_validation(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    packet_path = next((output / "reviewer" / "packets").glob("*.json"))
    packet = ta.load_json(packet_path)
    packet["source"]["text"] += "\n# tampered after generation\n"
    ta.write_json(packet_path, packet)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2
    assert not template.exists()


def test_reformatted_answer_key_fails_byte_digest_validation(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    answer_path = output / "coordinator" / "answer-key.json"
    compact = json.dumps(ta.load_json(answer_path), separators=(",", ":"), sort_keys=True)
    answer_path.write_text(compact, encoding="utf-8")
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2
    assert not template.exists()


def test_boolean_review_duration_is_rejected(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    doc = ta.load_json(blinded)
    doc["packets"][0]["review_duration_seconds"] = True
    ta.write_json(blinded, doc)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2


@pytest.mark.parametrize("bad_duration", [float("nan"), float("inf"), 0, -1, "30"])
def test_non_finite_or_non_positive_review_duration_is_rejected(tmp_path, bad_duration):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    doc = ta.load_json(blinded)
    doc["packets"][0]["review_duration_seconds"] = bad_duration
    ta.write_json(blinded, doc)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2


def test_malformed_line_range_is_rejected_without_type_error(tmp_path):
    output, manifest, _answer = _generate(tmp_path)
    packet_id = manifest["packets"][0]["packet_id"]
    defects = {
        packet_id: [
            {
                "defect_id": "d1",
                "description": "bad line metadata",
                "line_start": "1",
                "line_end": 0,
                "in_scope": True,
                "confidence": "certain",
            }
        ]
    }
    blinded = _complete_blinded(output, defects=defects)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2


def test_score_rejects_missing_review_duration(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    doc = ta.load_json(blinded)
    doc["packets"][0]["review_duration_seconds"] = None
    ta.write_json(blinded, doc)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2


def test_answer_key_private_material_not_in_reviewer_template(tmp_path):
    output, _manifest, answer = _generate(tmp_path)
    packet_text = "\n".join(path.read_text(encoding="utf-8") for path in (output / "reviewer").rglob("*.json"))
    assert answer["salt"] not in packet_text
    assert "answer-key.json" not in packet_text
    assert "machine_positive_rows" not in packet_text


def test_preregistration_digest_pins_match_committed_track_a_inputs():
    root = Path(__file__).resolve().parents[1]
    doc = (root / "docs/analysis/2026-12-10-track-a-human-adjudication-preregistration.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| `(proofs/oss_audit_track_a_v075_post1728/[^`]+)` \| (\d+) \| `([0-9a-f]{64})` \|", doc)
    assert len(rows) == 12
    for rel_path, expected_size, expected_sha in rows:
        path = root / rel_path
        assert path.is_file(), rel_path
        assert path.stat().st_size == int(expected_size), rel_path
        assert ta.sha256_file(path) == expected_sha, rel_path

    corpus = ta.load_json(root / "proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json")
    positive_total = 0
    for run in corpus["runs"]:
        audit = ta.load_json(root / "proofs/oss_audit_track_a_v075_post1728" / run["audit_json"])
        positive_total += sum(1 for row in audit["findings"] if row.get("evidence_tier") in ta.POSITIVE_EVIDENCE_TIERS)
    assert positive_total == 19


def test_second_independent_reviewer_is_counted_without_replacing_primary(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    alice_blinded = _complete_blinded(output, reviewer="alice")
    bob_blinded = _complete_blinded(output, reviewer="bob")
    alice_adj = _complete_adjudication(_adjudication_template(output, alice_blinded, reviewer="alice"))
    bob_adj = _complete_adjudication(_adjudication_template(output, bob_blinded, reviewer="bob"))
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(alice_blinded),
            "--blinded-verdicts",
            str(bob_blinded),
            "--adjudications",
            str(alice_adj),
            "--adjudications",
            str(bob_adj),
            "--output",
            str(score_path),
        ]
    )
    assert code == 0
    score = ta.load_json(score_path)
    assert score["inter_rater"]["independent_reviewer_count"] == 2
    assert score["inter_rater"]["machine_finding_label_comparisons"] == 1
    assert score["inter_rater"]["machine_finding_label_raw_agreement"] == 1.0


def test_blinded_only_additional_reviewer_does_not_count_as_complete_adjudicator(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    alice_blinded = _complete_blinded(output, reviewer="alice")
    bob_blinded = _complete_blinded(output, reviewer="bob")
    alice_adj = _complete_adjudication(_adjudication_template(output, alice_blinded, reviewer="alice"))
    score_path = output / "score.json"
    code = ta.main(
        [
            "score",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--primary-reviewer",
            "alice",
            "--blinded-verdicts",
            str(alice_blinded),
            "--blinded-verdicts",
            str(bob_blinded),
            "--adjudications",
            str(alice_adj),
            "--output",
            str(score_path),
        ]
    )
    assert code == 0
    score = ta.load_json(score_path)
    assert score["inter_rater"]["independent_reviewer_count"] == 1
    assert score["inter_rater"]["machine_finding_label_comparisons"] == 0


def test_non_string_notes_are_rejected(tmp_path):
    output, _manifest, _answer = _generate(tmp_path)
    blinded = _complete_blinded(output)
    doc = ta.load_json(blinded)
    doc["packets"][0]["notes"] = ["not", "a", "string"]
    ta.write_json(blinded, doc)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2


def test_non_string_optional_defect_metadata_is_rejected(tmp_path):
    output, manifest, _answer = _generate(tmp_path)
    packet_id = manifest["packets"][0]["packet_id"]
    defects = {
        packet_id: [
            {
                "defect_id": "d1",
                "description": "bad optional metadata",
                "function": 12,
                "severity": {},
                "in_scope": True,
                "confidence": "certain",
            }
        ]
    }
    blinded = _complete_blinded(output, defects=defects)
    template = output / "template.json"
    code = ta.main(
        [
            "generate-adjudication-template",
            "--coordinator-dir",
            str(output / "coordinator"),
            "--blinded-verdicts",
            str(blinded),
            "--output",
            str(template),
        ]
    )
    assert code == 2


# ---------- strict JSON / structural fail-closed hardening ----------


def _generate_raw(tmp_path: Path, mutate_corpus=None, mutate_raw=None):
    """Run generate-packets with a mutated object or raw-bytes corpus manifest; returns (code, output_dir)."""
    proof, repo_root = _fixture_inputs(tmp_path)
    corpus_path = proof / "corpus_manifest.json"
    if mutate_raw is not None:
        corpus_path.write_bytes(mutate_raw(corpus_path.read_bytes()))
    elif mutate_corpus is not None:
        corpus = json.loads(corpus_path.read_text())
        mutate_corpus(corpus)
        corpus_path.write_text(json.dumps(corpus))
    output = tmp_path / "out"
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(output),
            "--salt",
            "ab" * 32,
        ]
    )
    return code, output


def test_strict_json_duplicate_keys_corpus_rejected_no_artifacts(tmp_path):
    code, output = _generate_raw(
        tmp_path,
        mutate_raw=lambda raw: raw.replace(b'"lane"', b'"lane": "shadow", "lane"', 1),
    )
    assert code == 2
    assert not list(output.rglob("*.json"))


@pytest.mark.parametrize("literal", [b"NaN", b"Infinity", b"1e999", b"-1e999"])
def test_strict_json_nan_and_float_overflow_rejected(tmp_path, literal):
    code, output = _generate_raw(
        tmp_path,
        mutate_raw=lambda raw: raw.replace(b'"total_files": 2', b'"total_files": ' + literal, 1),
    )
    assert code == 2, literal
    assert not list(output.rglob("*.json"))


def test_strict_json_finite_float_baseline_accepted(tmp_path):
    """Finite large floats parse; a corpus carrying 1e308 in an unconsumed field stays valid."""
    code, output = _generate_raw(
        tmp_path,
        mutate_raw=lambda raw: raw.replace(b'"total_files": 2', b'"total_files": 1e308', 1),
    )
    assert ta.strict_json_loads_bytes(b'{"x": 1e308}', "t")["x"] == 1e308
    assert code == 0


def test_strict_parser_unit_matrix():
    for bad in (b'{"a": 1, "a": 2}', b'{"x": NaN}', b'{"x": Infinity}', b'{"x": -Infinity}', b'{"x": 1e999}', b'{"x": -1e999}', b'\xff'):
        with pytest.raises(ValueError):
            ta.strict_json_loads_bytes(bad, "unit")
    assert ta.strict_json_loads_bytes(b'{"x": 1e308, "y": [true, null]}', "unit")["x"] == 1e308


def test_corpus_runs_missing_controlled_no_traceback(tmp_path, capsys):
    code, output = _generate_raw(tmp_path, mutate_corpus=lambda c: c.pop("runs"))
    assert code == 2
    assert "runs key is missing" in capsys.readouterr().err
    assert not list(output.rglob("*.json"))


@pytest.mark.parametrize("bad_runs", [{"x": 1}, "string", 7])
def test_corpus_runs_type_confusion_controlled_no_traceback(tmp_path, capsys, bad_runs):
    code, output = _generate_raw(tmp_path, mutate_corpus=lambda c: c.__setitem__("runs", bad_runs))
    assert code == 2, bad_runs
    err = capsys.readouterr().err
    assert "runs is not a list" in err
    assert "Traceback" not in err
    assert not list(output.rglob("*.json"))


def test_corpus_run_entry_non_object_controlled(tmp_path):
    code, output = _generate_raw(tmp_path, mutate_corpus=lambda c: c.__setitem__("runs", ["string-entry"]))
    assert code == 2
    assert not list(output.rglob("*.json"))


@pytest.mark.parametrize("key", ["run_id", "repo", "commit_sha", "language", "audit_json", "sarif_json"])
def test_corpus_run_missing_consumed_key_controlled_no_traceback(tmp_path, capsys, key):
    def mutate(corpus):
        del corpus["runs"][0][key]
    code, output = _generate_raw(tmp_path, mutate_corpus=mutate)
    assert code == 2, key
    err = capsys.readouterr().err
    assert key in err
    assert "Traceback" not in err
    assert not list(output.rglob("*.json"))


@pytest.mark.parametrize("key", ["audit_json_sha256", "sarif_json_sha256"])
def test_corpus_run_malformed_digest_controlled(tmp_path, key):
    def mutate(corpus):
        corpus["runs"][0][key] = "not-hex"
    code, output = _generate_raw(tmp_path, mutate_corpus=mutate)
    assert code == 2
    assert not list(output.rglob("*.json"))


def test_corpus_run_files_type_confusion_controlled(tmp_path):
    def mutate(corpus):
        corpus["runs"][0]["files"] = "src/foo.py"
    code, output = _generate_raw(tmp_path, mutate_corpus=mutate)
    assert code == 2
    assert not list(output.rglob("*.json"))


def test_empty_runs_validate_before_write_no_partial_artifacts(tmp_path):
    code, output = _generate_raw(tmp_path, mutate_corpus=lambda c: c.__setitem__("runs", []))
    assert code == 2
    # validate-before-write: internal validation failure never leaves partial cohort artifacts
    assert not list(output.rglob("*.json"))


def test_audit_artifact_duplicate_keys_rejected(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    raw = (proof / "fixture.audit.json").read_bytes()
    raw = raw.replace(b'"findings"', b'"findings": [], "findings"', 1)
    (proof / "fixture.audit.json").write_bytes(raw)
    # re-pin digest so the strict-parse failure is what triggers, not the digest check
    corpus = json.loads((proof / "corpus_manifest.json").read_text())
    corpus["runs"][0]["audit_json_sha256"] = ta.sha256_file(proof / "fixture.audit.json")
    (proof / "corpus_manifest.json").write_text(json.dumps(corpus))
    output = tmp_path / "out"
    code = ta.main(
        [
            "generate-packets",
            "--proof-dir", str(proof),
            "--repo-source", f"example/project={repo_root}",
            "--output-dir", str(output),
            "--salt", "ab" * 32,
        ]
    )
    assert code == 2
    assert not list(output.rglob("*.json"))


def test_generated_artifacts_strict_roundtrip(tmp_path):
    output, manifest, answer = _generate(tmp_path)
    for artifact in output.rglob("*.json"):
        parsed = ta.strict_json_loads_bytes(artifact.read_bytes(), str(artifact))
        assert isinstance(parsed, dict)


def test_valid_generation_byte_identical_regeneration(tmp_path):
    """write-once-or-identical: a second generation over the same output dir
    tolerates identical bytes and produces byte-identical artifacts."""
    proof, repo_root = _fixture_inputs(tmp_path)
    output = tmp_path / "out"
    args = [
        "generate-packets",
        "--proof-dir", str(proof),
        "--repo-source", f"example/project={repo_root}",
        "--output-dir", str(output),
        "--salt", "ab" * 32,
    ]
    assert ta.main(args) == 0
    first = {str(p.relative_to(output)): p.read_bytes() for p in sorted(output.rglob("*.json"))}
    assert first
    assert ta.main(args) == 0
    second = {str(p.relative_to(output)): p.read_bytes() for p in sorted(output.rglob("*.json"))}
    assert first == second


def test_mutation_control_strictness_is_load_bearing(tmp_path):
    """Nonvacuity proof: if strict parsing were neutralized back to plain
    json.loads, the duplicate-key corpus would pass the input gate."""
    proof, repo_root = _fixture_inputs(tmp_path)
    raw = (proof / "corpus_manifest.json").read_bytes()
    raw = raw.replace(b'"lane"', b'"lane": "shadow", "lane"', 1)
    plain = json.loads(raw.decode())  # plain parser accepts, last-wins
    assert plain["lane"] == "deterministic_static_lane_no_llm"
    with pytest.raises(ValueError):
        ta.strict_json_loads_bytes(raw, "corpus")


def test_audit_artifact_shape_confusion_controlled_no_traceback(tmp_path, capsys):
    # inline loop keeps fixture tmp_paths distinct per case
    for index, bad_audit in enumerate((["not-an-object"], {"findings": "not-a-list"}, {"findings": ["non-dict-row"]})):
        sub = tmp_path / f"case{index}"
        sub.mkdir()
        proof, repo_root = _fixture_inputs(sub)
        (proof / "fixture.audit.json").write_text(json.dumps(bad_audit))
        corpus = json.loads((proof / "corpus_manifest.json").read_text())
        corpus["runs"][0]["audit_json_sha256"] = ta.sha256_file(proof / "fixture.audit.json")
        (proof / "corpus_manifest.json").write_text(json.dumps(corpus))
        output = sub / "out"
        code = ta.main(
            [
                "generate-packets",
                "--proof-dir", str(proof),
                "--repo-source", f"example/project={repo_root}",
                "--output-dir", str(output),
                "--salt", "ab" * 32,
            ]
        )
        assert code == 2, bad_audit
        err = capsys.readouterr().err
        assert "Traceback" not in err
        assert not list(output.rglob("*.json"))


# ---------- review-blocking fixes: digest-only strict closure / evidence_tier / findings key ----------


def _repin_digests(proof: Path, audit=True, sarif=True):
    corpus = json.loads((proof / "corpus_manifest.json").read_text())
    if audit:
        corpus["runs"][0]["audit_json_sha256"] = ta.sha256_file(proof / "fixture.audit.json")
    if sarif:
        corpus["runs"][0]["sarif_json_sha256"] = ta.sha256_file(proof / "fixture.sarif.json")
    (proof / "corpus_manifest.json").write_text(json.dumps(corpus))


def _run_generate(proof: Path, repo_root: Path, output: Path) -> int:
    return ta.main(
        [
            "generate-packets",
            "--proof-dir", str(proof),
            "--repo-source", f"example/project={repo_root}",
            "--output-dir", str(output),
            "--salt", "ab" * 32,
        ]
    )


@pytest.mark.parametrize("raw,label", [
    (b'{"verdicts": [], "verdicts": []}', "duplicate keys"),
    (b'{"verdicts": [', "malformed"),
    (b'{"verdicts": [NaN]}', "NaN"),
    (b'{"verdicts": [Infinity]}', "Infinity"),
    (b'{"verdicts": [1e999]}', "1e999 overflow"),
    (b'{"verdicts": [-1e999]}', "-1e999 overflow"),
])
def test_triage_strict_json_closed_even_digest_only(tmp_path, capsys, raw, label):
    proof, repo_root = _fixture_inputs(tmp_path)
    (proof / "triage_verdicts.json").write_bytes(raw)
    output = tmp_path / "out"
    code = _run_generate(proof, repo_root, output)
    assert code == 2, label
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert not list(output.rglob("*.json")), label


@pytest.mark.parametrize("raw,label", [
    (b'{"runs": [], "runs": []}', "duplicate keys"),
    (b'{"runs": [', "malformed"),
    (b'{"runs": [NaN]}', "NaN"),
    (b'{"runs": [1e999]}', "1e999 overflow"),
    (b'{"runs": [-1e999]}', "-1e999 overflow"),
])
def test_sarif_strict_json_closed_despite_digest_match(tmp_path, capsys, raw, label):
    """Digest pins recomputed to match the bad bytes: strict closure must still reject."""
    proof, repo_root = _fixture_inputs(tmp_path)
    (proof / "fixture.sarif.json").write_bytes(raw)
    _repin_digests(proof, audit=False)
    output = tmp_path / "out"
    code = _run_generate(proof, repo_root, output)
    assert code == 2, label
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "sarif artifact is not valid json" in err
    assert not list(output.rglob("*.json")), label


def test_sarif_valid_baseline_accepted(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    output = tmp_path / "out"
    assert _run_generate(proof, repo_root, output) == 0


@pytest.mark.parametrize("tier,label", [
    ([], "list"),
    ({}, "dict"),
    (True, "bool"),
    (7, "int"),
    (1.5, "float"),
])
def test_audit_evidence_tier_nonstring_controlled_no_traceback(tmp_path, capsys, tier, label):
    proof, repo_root = _fixture_inputs(tmp_path)
    audit = json.loads((proof / "fixture.audit.json").read_text())
    audit["findings"][0]["evidence_tier"] = tier
    (proof / "fixture.audit.json").write_text(json.dumps(audit))
    _repin_digests(proof, sarif=False)
    output = tmp_path / "out"
    code = _run_generate(proof, repo_root, output)
    assert code == 2, label
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "unhashable" not in err
    assert "evidence_tier is not a string or null" in err
    assert not list(output.rglob("*.json")), label


@pytest.mark.parametrize("tier", [None, "unrelated_string"])
def test_audit_evidence_tier_null_or_nonpositive_string_skipped_nonpositive(tmp_path, tier):
    proof, repo_root = _fixture_inputs(tmp_path)
    audit = json.loads((proof / "fixture.audit.json").read_text())
    audit["findings"][0]["evidence_tier"] = tier
    (proof / "fixture.audit.json").write_text(json.dumps(audit))
    _repin_digests(proof, sarif=False)
    output = tmp_path / "out"
    code = _run_generate(proof, repo_root, output)
    assert code == 0
    answer = json.loads((output / "coordinator" / "answer-key.json").read_text())
    assert answer["units"][0]["machine_positive_rows"] == []


def test_audit_evidence_tier_missing_key_skipped_nonpositive(tmp_path):
    proof, repo_root = _fixture_inputs(tmp_path)
    audit = json.loads((proof / "fixture.audit.json").read_text())
    del audit["findings"][0]["evidence_tier"]
    (proof / "fixture.audit.json").write_text(json.dumps(audit))
    _repin_digests(proof, sarif=False)
    output = tmp_path / "out"
    assert _run_generate(proof, repo_root, output) == 0
    answer = json.loads((output / "coordinator" / "answer-key.json").read_text())
    assert answer["units"][0]["machine_positive_rows"] == []


@pytest.mark.parametrize("audit_obj,label", [
    ({"success": True}, "findings key missing"),
    ({}, "empty object"),
    ({"findings": None}, "findings null"),
    ({"findings": {}}, "findings dict"),
    ({"findings": "x"}, "findings string"),
])
def test_audit_findings_missing_or_nonlist_fail_closed(tmp_path, capsys, audit_obj, label):
    proof, repo_root = _fixture_inputs(tmp_path)
    (proof / "fixture.audit.json").write_text(json.dumps(audit_obj))
    _repin_digests(proof, sarif=False)
    output = tmp_path / "out"
    code = _run_generate(proof, repo_root, output)
    assert code == 2, label
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert not list(output.rglob("*.json")), label


def test_audit_findings_empty_list_valid_zero_positive(tmp_path):
    """Present empty findings list is a legitimate zero-finding audit, not vacuous malformed input."""
    proof, repo_root = _fixture_inputs(tmp_path)
    (proof / "fixture.audit.json").write_text(json.dumps({"success": True, "findings": []}))
    _repin_digests(proof, sarif=False)
    output = tmp_path / "out"
    code = _run_generate(proof, repo_root, output)
    assert code == 0
    answer = json.loads((output / "coordinator" / "answer-key.json").read_text())
    assert answer["units"][0]["machine_positive_rows"] == []
    assert (output / "coordinator" / "manifest.json").exists()


def test_mutation_control_evidence_tier_guard_load_bearing(tmp_path):
    """Without the type guard, list/dict tiers raise uncaught TypeError against the frozenset."""
    with pytest.raises(TypeError):
        [] in ta.POSITIVE_EVIDENCE_TIERS  # noqa: B015
    with pytest.raises(TypeError):
        {} in ta.POSITIVE_EVIDENCE_TIERS  # noqa: B015
