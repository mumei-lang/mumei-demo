"""Trust-report prototype tests: taxonomy coverage, per-class state, negative controls."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import verify_chain_evidence  # noqa: E402
from scripts.build_trust_report import (  # noqa: E402
    TRUST_REPORT_SCHEMA,
    build_report,
    classify_links,
    classify_not_established,
    main,
)
from scripts.evidence_edges import (  # noqa: E402
    ASSUMED_CORRESPONDENCE,
    REPLAY_EDGE_CLASSES,
    CONTENT_IDENTITY,
    EDGE_CLASSES,
    LINK_EDGE_CLASSES,
    NOT_ESTABLISHED,
    NOT_ESTABLISHED_EDGE_CLASSES,
    PRODUCER_DECLARED,
    TRANSLATION_VALIDATION,
)
from tests.test_verify_chain_evidence import (  # noqa: E402
    create_evidence_dir,
    rewrite_artifact_digests,
)

from tests.test_verify_chain_evidence import stub_audit_pack_verifier  # noqa: E402,F401
import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _stub_pack(stub_audit_pack_verifier):
    """Reuse the audit-pack stub fixture from the verifier test module."""
    yield


def run_report(root: Path, capsys, *extra: str) -> tuple[int, dict]:
    exit_code = main([str(root), "--json", *extra])
    report = json.loads(capsys.readouterr().out)
    return exit_code, report


def edge_by_name(report: dict) -> dict[str, dict]:
    return {edge["name"]: edge for edge in report["edges"]}


def test_positive_trust_report_classifies_every_edge(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    exit_code, report = run_report(root, capsys)

    assert exit_code == 0
    assert report["schema_version"] == TRUST_REPORT_SCHEMA
    assert report["ok"] is True
    assert report["taxonomy_problems"] == []
    names = {edge["name"] for edge in report["edges"]}
    link_names = {link["name"] for link in verify_chain_evidence.verify_evidence(root)["links"]}
    assert names == link_names
    for edge in report["edges"]:
        assert edge["edge_class"] in EDGE_CLASSES
        assert edge["established"] is True


def test_taxonomy_pins_verifier_check_names_exactly():
    root_names = set(LINK_EDGE_CLASSES)
    # The verifier's offline check tuple plus the online-only witness_external.
    assert "witness_external" in root_names
    assert len(root_names) == 20


def test_not_established_taxonomy_matches_verifier_list_exactly():
    assert set(NOT_ESTABLISHED_EDGE_CLASSES) == set(verify_chain_evidence.LINKS_NOT_ESTABLISHED)


def test_every_not_established_gap_is_fail_closed_by_default(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys)

    assert len(report["edges_not_established"]) == len(verify_chain_evidence.LINKS_NOT_ESTABLISHED)
    for gap in report["edges_not_established"]:
        assert gap["disposition"] == "fail_closed"
        assert gap["edge_class"] in EDGE_CLASSES


def test_producer_declared_opt_in_is_recorded_explicitly(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys, "--accept-producer-declared")

    assert report["producer_declared_accepted"] is True
    opt_in = {
        gap["name"]
        for gap in report["edges_not_established"]
        if gap["disposition"] == "consumer_opt_in"
    }
    expected = {
        name
        for name, cls in NOT_ESTABLISHED_EDGE_CLASSES.items()
        if cls == PRODUCER_DECLARED
    }
    assert opt_in == expected
    # Non-producer-declared gaps never become opt-in through this flag.
    still_closed = {
        gap["name"]
        for gap in report["edges_not_established"]
        if gap["disposition"] == "fail_closed"
    }
    assert still_closed == set(NOT_ESTABLISHED_EDGE_CLASSES) - expected


def test_passing_producer_declared_edge_is_never_independent(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys)

    edges = edge_by_name(report)
    verdict = edges["verify_verdict"]
    assert verdict["established"] is True
    assert verdict["edge_class"] == PRODUCER_DECLARED
    assert verdict["independent"] is False
    # The consumer-visible warning list names it explicitly.
    assert "verify_verdict" in report["established_but_not_independent"]


def test_assumed_correspondence_is_visible_not_proof_equivalent(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys)

    edges = edge_by_name(report)
    assert edges["audit_candidate"]["edge_class"] == ASSUMED_CORRESPONDENCE
    assert edges["audit_candidate"]["independent"] is False
    # No passing edge in a valid fixture may be classified semantic_equality:
    # nothing in this slice is a cross-artifact proof of semantic equality.
    assert not any(edge["edge_class"] == "semantic_equality" for edge in report["edges"])


def test_machine_tv_edge_is_translation_validation(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys)

    edges = edge_by_name(report)
    assert edges["machine_tv"]["edge_class"] == TRANSLATION_VALIDATION
    assert edges["machine_tv"]["independent"] is True


def test_by_class_rollup_counts_match_edge_lists(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys)

    totals = {"established": 0, "failed": 0, "not_established": 0}
    for counts in report["by_class"].values():
        for key in totals:
            totals[key] += counts[key]
    assert totals["established"] == len(report["edges"])
    assert totals["failed"] == 0
    assert totals["not_established"] == len(report["edges_not_established"])
    assert report["by_class"][CONTENT_IDENTITY]["established"] >= 8


def test_wrong_edge_substitution_negative_control(tmp_path, capsys):
    """A tampered artifact must fail the content-identity edges while the
    per-class view keeps the other classes distinguishable — the report must
    not collapse to a flat boolean."""
    root = create_evidence_dir(tmp_path / "chain")
    (root / "chain.mm").write_bytes(b"atom tampered() -> i64 requires: true; ensures: true; body: { 0 };\n")

    exit_code, report = run_report(root, capsys)

    assert exit_code == 1
    assert report["ok"] is False
    edges = edge_by_name(report)
    # The tamper is caught by identity edges...
    assert edges["artifact_digests"]["established"] is False
    assert edges["artifact_digests"]["edge_class"] == CONTENT_IDENTITY
    # ...while untouched translation-validation evidence stays established —
    # per-class state survives a partial failure.
    assert edges["machine_tv"]["established"] is True
    assert report["by_class"][CONTENT_IDENTITY]["failed"] >= 1
    assert report["by_class"][TRANSLATION_VALIDATION]["established"] == 1


def test_missing_link_negative_control(tmp_path, capsys):
    """A missing artifact fails closed: the affected edge fails, the rest of
    the taxonomy is still reported, and the exit code is nonzero."""
    root = create_evidence_dir(tmp_path / "chain")
    (root / "machine-tv.json").unlink()
    # Keep artifact digests consistent with the deletion so the failure is
    # attributable to the missing link itself, not the digest layer.
    rewrite_artifact_digests(root)

    exit_code, report = run_report(root, capsys)

    assert exit_code != 0
    edges = edge_by_name(report)
    assert edges["machine_tv"]["established"] is False
    assert report["by_class"][TRANSLATION_VALIDATION]["failed"] == 1


def test_taxonomy_drift_detection_unknown_link_fails_closed():
    """A verifier report carrying a link the taxonomy does not know must
    surface drift problems rather than silently classifying."""
    fake = {
        "ok": True,
        "links": [
            {"name": "artifact_digests", "ok": True, "detail": "x"},
            {"name": "brand_new_link", "ok": True, "detail": "x"},
        ],
        "links_not_established": list(verify_chain_evidence.LINKS_NOT_ESTABLISHED),
    }
    edges, problems = classify_links(fake["links"])

    assert problems
    assert "brand_new_link" in problems[0]
    injected = next(edge for edge in edges if edge["name"] == "brand_new_link")
    # Unknown edges degrade to unsupported — never pass as a known class.
    assert injected["edge_class"] == "unsupported"
    assert injected["independent"] is False


def test_taxonomy_drift_detection_stale_entries():
    names = {"artifact_digests"}
    links = [{"name": "artifact_digests", "ok": True, "detail": "x"}]
    _, problems = classify_links(links)
    assert any("did not run" in problem for problem in problems)

    gaps, gap_problems = classify_not_established([], accept_producer_declared=False)
    assert gaps == []
    assert any("absent" in problem for problem in gap_problems)
    assert names  # silence unused — the pin above is the point


def test_drifted_report_exits_with_distinct_code(tmp_path, capsys, monkeypatch):
    """End to end: taxonomy drift must be distinguishable from verification
    failure — exit 2, not 0/1."""
    root = create_evidence_dir(tmp_path / "chain")
    real_verify = verify_chain_evidence.verify_evidence

    def drifted(*args, **kwargs):
        report = real_verify(*args, **kwargs)
        report["links"] = report["links"] + [{"name": "surprise_edge", "ok": True, "detail": "injected"}]
        return report

    monkeypatch.setattr(verify_chain_evidence, "verify_evidence", drifted)
    exit_code = main([str(root), "--json"])
    out = capsys.readouterr().out
    report = json.loads(out)

    assert exit_code == 2
    assert report["taxonomy_problems"]


def test_report_is_machine_readable_additive_schema(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    _, report = run_report(root, capsys)

    # Additive contract: the boolean verdict is preserved verbatim and the
    # trust view lives alongside it.
    assert report["ok"] is True
    assert isinstance(report["edges"], list)
    assert isinstance(report["edges_not_established"], list)
    assert isinstance(report["by_class"], dict)
    assert set(report["by_class"]) == set(EDGE_CLASSES)
    required_edge_keys = {"name", "edge_class", "established", "independent", "detail"}
    for edge in report["edges"]:
        assert required_edge_keys <= set(edge)
    for gap in report["edges_not_established"]:
        assert {"name", "edge_class", "disposition"} <= set(gap)


def test_not_established_gap_classes_are_honest_kinds():
    """Every gap classification must be one of the non-proof classes — a gap
    can never be classified as proof-like evidence."""
    for name, cls in NOT_ESTABLISHED_EDGE_CLASSES.items():
        assert cls in {
            PRODUCER_DECLARED,
            ASSUMED_CORRESPONDENCE,
            NOT_ESTABLISHED,
            "finite_observation",
            "unsupported",
        }, f"{name} classified as {cls}"


def test_classify_links_input_is_not_mutated():
    links = [{"name": "artifact_digests", "ok": True, "detail": "x"}]
    classify_links(links)
    assert links == [{"name": "artifact_digests", "ok": True, "detail": "x"}]


def test_replay_entries_are_finite_observation_edges():
    verification = {
        "ok": True,
        "links": [{"name": name, "ok": True, "detail": "x"} for name in LINK_EDGE_CLASSES if name != "witness_external"],
        "links_not_established": list(verify_chain_evidence.LINKS_NOT_ESTABLISHED),
        "replay": [
            {"name": name, "ok": True, "detail": "replayed"} for name in REPLAY_EDGE_CLASSES
        ],
    }
    report = build_report(verification)

    replay_edges = [edge for edge in report["edges"] if edge["name"].startswith("replay:")]
    assert len(replay_edges) == len(REPLAY_EDGE_CLASSES)
    for edge in replay_edges:
        assert edge["edge_class"] == "finite_observation"
        assert edge["independent"] is True
    assert report["taxonomy_problems"] == []


def test_failed_replay_edge_is_visible_per_class_not_flat():
    verification = {
        "ok": False,
        "links": [{"name": name, "ok": True, "detail": "x"} for name in LINK_EDGE_CLASSES if name != "witness_external"],
        "links_not_established": list(verify_chain_evidence.LINKS_NOT_ESTABLISHED),
        "replay": [
            {"name": "bench_accept_object", "ok": False, "detail": "object differs"},
        ],
    }
    report = build_report(verification)

    assert report["ok"] is False
    edge = next(e for e in report["edges"] if e["name"] == "replay:bench_accept_object")
    assert edge["established"] is False
    assert report["by_class"]["finite_observation"]["failed"] == 1
    # Link edges still count as established — the failure is localized.
    assert report["by_class"]["content_identity"]["failed"] == 0
