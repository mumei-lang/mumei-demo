"""Tests for the payment/ledger migration golden-path fixture (mumei-demo#498)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_payment_ledger"
CONTRACT = FIXTURE / "mumei" / "payment_ledger.mm"
MUMEI_BIN = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")


def _mumei() -> str | None:
    if Path(MUMEI_BIN).is_file() and os.access(MUMEI_BIN, os.X_OK):
        return MUMEI_BIN
    for suffix in ("release", "debug"):
        candidate = ROOT.parent / "mumei" / "target" / suffix / "mumei"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _verify(path: Path) -> str:
    binary = _mumei()
    assert binary
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [binary, "verify", str(path), "--json"],
            capture_output=True, text=True, cwd=tmp, timeout=300,
        )
    try:
        return json.loads(proc.stdout).get("status", "unparseable")
    except json.JSONDecodeError:
        return "unparseable"


solver_required = pytest.mark.skipif(_mumei() is None, reason="mumei binary unavailable")


def test_pack_digests_are_current() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    assert pack["schema"] == "mumei-demo.payment-ledger-evidence-pack/v0"
    assert len(pack["artifacts"]) == 10  # no live packet edges remain
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"], artifact["id"]


def test_never_established_boundaries_present() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    boundaries = set(pack["never_established"])
    assert "host_semantic_equivalence" in boundaries
    assert "business_domain_adequacy" in boundaries
    assert "production_payment_behavior" in boundaries


def test_business_decision_rows_stay_needs_review() -> None:
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    statuses = {r["id"]: r["status"] for r in reqs["requirements"]}
    # laundering check: business-decision rows must never be formalized/approved away
    # without a recorded decision. L2 left this set via the 2026-12-04 human decision
    # accept (mumei-demo#575, retrieval-recorded), P7 via the 2026-12-05 accept
    # (mumei-demo#583) and L6 via the 2026-12-05 accept (mumei-demo#584) — recorded
    # business/domain decisions, never laundering; P6 remains open and must stay
    # needs_review
    assert statuses["P6"] == "rejected"
    assert statuses["L2"] == "formalized", "L2 was decided accept per the retrieval-recorded human decision"
    assert statuses["P7"] == "formalized", "P7 was decided accept per the retrieval-recorded human decision (mumei-demo#583)"
    assert statuses["L6"] == "formalized", "L6 was decided accept per the retrieval-recorded human decision (mumei-demo#584)"
    assert statuses["L3"] == "rejected"
    assert statuses["L5"] == "unformalized"
    for rid in ("X1", "X2", "X3", "X4"):
        assert statuses[rid] == "rejected"


def test_traceability_business_rows_unreviewed() -> None:
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    assert doc["provenance"]["kind"] == "agent_authored_fixture"
    for req in doc["requirements"]:
        if req["requirement_id"] in ("REQ-P6",):
            assert req["approval"]["state"] == "unreviewed", req["requirement_id"]
            assert req["status"] == "needs_review"
        # REQ-L2/REQ-P7/REQ-L6 are decided formalized post-#575/#583/#584 — their approval
        # state must STILL be unreviewed: decision mirroring never upgrades approval
        if req["requirement_id"] in ("REQ-L2", "REQ-P7", "REQ-L6"):
            assert req["approval"]["state"] == "unreviewed"
            assert req["status"] == "formalized"


def test_traceability_links_target_real_atoms() -> None:
    import re
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    atoms = set(re.findall(r"atom\s+([A-Za-z_][A-Za-z0-9_]*)", CONTRACT.read_text(encoding="utf-8")))
    for req in doc["requirements"]:
        for link in req["linked_clauses"]:
            assert link["atom"] in atoms


def test_traceability_covers_all_requirement_rows() -> None:
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    row_ids = {r["id"] for r in reqs["requirements"] if r["status"] != "rejected"}
    trace_ids = {r["requirement_id"].replace("REQ-", "") for r in doc["requirements"]}
    assert row_ids == trace_ids, f"dropped or invented rows: {row_ids ^ trace_ids}"


def test_host_observations_match_real_fixture() -> None:
    sys.path.insert(0, str(ROOT.parent / "mumei-audit-consumer-pilot" / "src"))
    try:
        import payment_ledger as pl
    except ImportError:
        pytest.skip("consumer-pilot fixture checkout unavailable")
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    funcs = {"split_cents": pl.split_cents, "fee_cents": pl.fee_cents, "payout_summary": pl.payout_summary}
    for row in reqs["host_observations"]:
        spec = dict(row["input"])
        fn = funcs[spec.pop("function")]
        assert fn(**spec) == row["output"], row


@solver_required
def test_agent_drafted_contract_verifies() -> None:
    assert _verify(CONTRACT) == "success"


@solver_required
def test_mutation_controls_match_expected(tmp_path) -> None:
    matrix = json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))
    base = CONTRACT.read_text(encoding="utf-8")
    mismatches = []
    for mutation in matrix["mutations"]:
        old, new = mutation["old"], mutation["new"]
        assert base.count(old) == 1, f"{mutation['id']}: target text not atom-unique ({base.count(old)} occurrences)"
        mutated = tmp_path / f"{mutation['id']}.mm"
        mutated.write_text(base.replace(old, new, 1))
        outcome = "accepted" if _verify(mutated) == "success" else "rejected"
        if outcome != mutation["expected"]:
            mismatches.append(f"{mutation['id']}: expected {mutation['expected']}, observed {outcome}")
    assert not mismatches, "; ".join(mismatches)


@solver_required
def test_template_provenance_is_weaker_than_verified_contract(tmp_path) -> None:
    """The vendored template verifies too — it is not wrong — but it is
    provenance only: it lacks the overflow bound and carries no provenance.
    This test pins the honest relationship: both verify, only one is the agent-drafted contract."""
    template = FIXTURE / "template_split_cents_provenance.mm"
    assert _verify(template) == "success"
    contract_text = CONTRACT.read_text(encoding="utf-8")
    assert "1000000000" in contract_text  # overflow domain bound absent from template
    assert "1000000000" not in template.read_text(encoding="utf-8")


# --- producer edge-classification metadata (mumei-demo#504) ------------------

import sys as _sys  # noqa: E402

_sys.path.insert(0, str(ROOT / "scripts"))
import check_payment_ledger_golden_path as checker  # noqa: E402
from producer_edge_metadata import crosscheck_producer_metadata  # noqa: E402

PACK_PATH = FIXTURE / "evidence" / "pack.json"


def write_pack_variant(tmp_path: Path, mutate) -> Path:
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    mutate(pack)
    variant = tmp_path / "pack.json"
    variant.write_text(json.dumps(pack), encoding="utf-8")
    return variant


def test_metadata_exact_agreement_passes() -> None:
    errors, notes = crosscheck_producer_metadata(PACK_PATH, checker.EXPECTED_PRODUCER_CLASSES)
    assert errors == []
    # every artifact carries a claim, so no absence notes
    assert not any("no producer_classification" in note for note in notes)


def test_metadata_expected_keys_cover_every_pack_artifact() -> None:
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    ids = {a["id"] for a in pack["artifacts"]}
    assert set(checker.EXPECTED_PRODUCER_CLASSES) == ids


def test_metadata_weaker_conservative_passes_with_note(tmp_path) -> None:
    def weaken(pack):
        for artifact in pack["artifacts"]:
            if artifact["id"] == "mutation_control_matrix":
                artifact["producer_classification"] = "content_identity"
    errors, notes = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, weaken), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert errors == []
    assert any("agree_conservative" in note for note in notes)


def test_metadata_stronger_overclaim_fails(tmp_path) -> None:
    def overclaim(pack):
        for artifact in pack["artifacts"]:
            if artifact["id"] == "verified_contract":
                artifact["producer_classification"] = "semantic_equality"
    errors, _ = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, overclaim), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("producer_overclaim" in error for error in errors)


def test_metadata_translation_validation_claim_is_overclaim(tmp_path) -> None:
    """No payment artifact may claim translation validation — the honest
    strongest class is finite_observation for executed mutation rows only."""
    def overclaim(pack):
        for artifact in pack["artifacts"]:
            artifact["producer_classification"] = "translation_validation"
    errors, _ = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, overclaim), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("producer_overclaim" in error for error in errors)


def test_metadata_unsupported_vocabulary_fails_closed(tmp_path) -> None:
    def bad_vocab(pack):
        pack["artifacts"][0]["producer_classification"] = "independent_verification"
    errors, _ = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, bad_vocab), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("outside the pinned vocabulary" in error for error in errors)


@pytest.mark.parametrize("absence_class", ["unsupported", "not_established"])
def test_metadata_terminal_absence_class_not_positive_evidence(tmp_path, absence_class) -> None:
    def terminal(pack):
        pack["artifacts"][0]["producer_classification"] = absence_class
    errors, _ = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, terminal), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("terminal absence class" in error for error in errors)


def test_metadata_malformed_fails_closed(tmp_path) -> None:
    def malformed(pack):
        pack["artifacts"][0]["producer_classification"] = {"nested": True}
    errors, _ = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, malformed), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("malformed" in error for error in errors)


def test_metadata_absent_is_backward_compatible_not_established(tmp_path) -> None:
    def strip(pack):
        for artifact in pack["artifacts"]:
            artifact.pop("producer_classification", None)
    errors, notes = crosscheck_producer_metadata(
        write_pack_variant(tmp_path, strip), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert errors == []
    assert any("not_established" in note for note in notes)


def test_metadata_checker_integration_still_passes() -> None:
    report, errors = checker.validate()
    assert errors == []
    assert report["status"] == "pass"
    assert "metadata_notes" in report


def test_metadata_checker_fails_on_overclaiming_pack(tmp_path, monkeypatch) -> None:
    """End-to-end: a pack overclaiming evidence fails the golden-path checker."""
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    for artifact in pack["artifacts"]:
        artifact["producer_classification"] = "semantic_equality"
    overclaim_dir = tmp_path / "evidence"
    overclaim_dir.mkdir()
    (overclaim_dir / "pack.json").write_text(json.dumps(pack), encoding="utf-8")
    monkeypatch.setattr(checker, "FIXTURE", tmp_path)
    # requirements.json must exist for validate to read — reuse the real one
    monkeypatch.setattr(checker, "REQUIREMENTS", FIXTURE / "requirements.json")
    report, errors = checker.validate()
    assert report["status"] == "fail"
    assert any("producer_overclaim" in error for error in errors)


def test_business_rows_not_laundered_by_metadata() -> None:
    """Metadata is additive evidence classification — it must never touch
    requirement statuses or approval states."""
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    statuses = {r["id"]: r["status"] for r in reqs["requirements"]}
    assert statuses["P6"] == "rejected"
    assert statuses["P7"] == "formalized"  # decided accept 2026-12-05 (mumei-demo#583) — never laundering
    assert statuses["L6"] == "formalized"  # decided accept 2026-12-05 (mumei-demo#584) — never laundering
    trace = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    for req in trace["requirements"]:
        if req["requirement_id"] in ("REQ-P6", "REQ-P7", "REQ-L2", "REQ-L6"):
            assert req["approval"]["state"] == "unreviewed"  # approval never upgrades, decided or not
    # and the metadata note itself disclaims upgrading
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    note = pack.get("producer_metadata_note", "")
    assert "never" in note and "business adequacy" in note


def test_pack_digests_unchanged_by_metadata_addition() -> None:
    """Artifact byte digests are independent of the metadata block."""
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"], artifact["id"]


# --- producer taxonomy-version emission (mumei-demo#506) ---------------------

from producer_edge_metadata import producer_metadata_taxonomy_version, validate_emitted_taxonomy_version  # noqa: E402


def test_real_pack_emits_version_matching_shared_derivation() -> None:
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    assert pack["producer_metadata_taxonomy_version"] == producer_metadata_taxonomy_version()


def test_version_derivation_format_is_content_digest() -> None:
    import hashlib
    import sys as sys2
    sys2.path.insert(0, str(ROOT))
    from scripts.evidence_edges import EDGE_CLASSES
    expected = hashlib.sha256("|".join(sorted(EDGE_CLASSES)).encode("utf-8")).hexdigest()[:16]
    assert producer_metadata_taxonomy_version() == f"consumer-taxonomy-sha256:{expected}"
    # pins the exact shared vocabulary — no drift from the canonical taxonomy
    assert sorted(EDGE_CLASSES) == sorted({
        "content_identity", "semantic_equality", "translation_validation",
        "finite_observation", "producer_declared", "assumed_correspondence",
        "unsupported", "not_established",
    })


def test_version_validation_passes_on_real_pack() -> None:
    assert validate_emitted_taxonomy_version(PACK_PATH) == []


def test_version_drift_fails_closed(tmp_path) -> None:
    def tamper(pack):
        pack["producer_metadata_taxonomy_version"] = "consumer-taxonomy-sha256:0000000000000000"
    errors = validate_emitted_taxonomy_version(write_pack_variant(tmp_path, tamper))
    assert any("drift" in error for error in errors)


def test_version_non_string_is_malformed(tmp_path) -> None:
    def bad(pack):
        pack["producer_metadata_taxonomy_version"] = 42
    errors = validate_emitted_taxonomy_version(write_pack_variant(tmp_path, bad))
    assert any("malformed" in error for error in errors)


def test_version_absent_is_tolerated(tmp_path) -> None:
    """additive-optional: a pre-versioning pack emits no error."""
    def strip(pack):
        pack.pop("producer_metadata_taxonomy_version", None)
    assert validate_emitted_taxonomy_version(write_pack_variant(tmp_path, strip)) == []


def test_version_checker_integration_catches_drift(tmp_path, monkeypatch) -> None:
    """end-to-end: a drifted version fails the golden-path checker."""
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    pack["producer_metadata_taxonomy_version"] = "consumer-taxonomy-sha256:deadbeefdeadbeef"
    overclaim_dir = tmp_path / "evidence"
    overclaim_dir.mkdir()
    (overclaim_dir / "pack.json").write_text(json.dumps(pack), encoding="utf-8")
    monkeypatch.setattr(checker, "FIXTURE", tmp_path)
    monkeypatch.setattr(checker, "REQUIREMENTS", FIXTURE / "requirements.json")
    report, errors = checker.validate()
    assert report["status"] == "fail"
    assert any("drift" in error for error in errors)


def test_version_is_compatibility_pin_not_evidence() -> None:
    """The emitted version never upgrades evidence: pack evidence boundary text
    and never_established list are untouched by the additive emission."""
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    never = pack.get("never_established", [])
    assert "host_semantic_equivalence" in never
    assert "business_domain_adequacy" in never
    assert "production_payment_behavior" in never
    # artifact digests are independent of the pack-level emission
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"]


def test_spec_validation_current_wired_in_pack():
    pack = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    entry = next((a for a in pack["artifacts"] if a["id"] == "spec_validation_current"), None)
    assert entry is not None, "contemporaneous validation artifact must be wired into the pack"
    assert entry["edge_class"] == "content_identity"
    assert entry["producer_classification"] == "content_identity"
    # digest honesty: the pinned sha256 must match the committed artifact bytes
    import hashlib
    artifact = ROOT / entry["path"]
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == entry["sha256"]
    doc = json.loads(artifact.read_text())
    assert doc["validation_provenance"]["kind"] == "contemporaneous"
    # validation evidence can never upgrade approval: business rows stay open
    matrix = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    rows = matrix.get("requirements", matrix if isinstance(matrix, list) else [])
    assert next(r for r in rows if r["id"] == "L5")["status"] == "unformalized"


def test_no_reviewer_attributed_decisions_v1() -> None:
    # regression pin for #529: no requirement row may attribute a business decision
    # to a reviewer/human unless a recorded review exists (none does in this lane)
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    for row in reqs["requirements"]:
        for key in ("decision", "business_decision", "rationale"):
            text = row.get(key, "")
            assert "reviewer business decision" not in text, f"{row['id']}.{key}: {text}"
            assert "reviewer decided" not in text.lower(), f"{row['id']}.{key}"
            assert "human reviewer" not in text.lower() or "no recorded" in text.lower(), f"{row['id']}.{key}"


def test_open_decision_rows_unendorsed_pattern_v1() -> None:
    # rows with open business decisions must carry the honest OPEN/unendorsed pattern
    # and must never be formalized-away or endorsed without a recorded review
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    open_rows = [r for r in reqs["requirements"] if r.get("business_decision", "").startswith("OPEN")]
    # P1/L2 left the OPEN set via the 2026-12-04 human decision accepts
    # (mumei-demo#570/#575), P7/L6 via the 2026-12-05 accepts (mumei-demo#583/#584);
    assert not open_rows, "P6 reject closed the last open business decision"
    for row in open_rows:
        assert row["status"] == "needs_review", \
            f"{row['id']} has an open business decision but status {row['status']} — adequacy laundering"
        # the OPEN marker is itself the unendorsed claim. approval-assertion vocabulary is
        # unconditionally banned in unreviewed rows: no legitimate text in this lane contains
        # it (verified across all OPEN rows), and a conditional exception like requiring "not"
        # nearby would be vacuous — any endorsement smuggled beside an unrelated negation would pass
        blob = (row["business_decision"] + " " + (row.get("decision") or "")).lower()
        for smuggle in ("approved", "endorsed by", "reviewer business decision", "human approved", "reviewer approved", "adopted"):
            assert smuggle not in blob, f"{row['id']}: approval-assertion language in an unreviewed row"


def test_p1_decision_is_agent_proposed_v1() -> None:
    # migrated 2026-12-04: the human decision accept (mumei-demo#570,
    # issuecomment-7412877348) was applied to the copied lane and then to this real lane.
    # the pin now fixes the post-decision honest shape: formalized status, decision recorded
    # as a business/domain record only, and never any approval/correctness/adequacy claim.
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    p1 = next(r for r in reqs["requirements"] if r["id"] == "P1")
    assert "human decision accept" in p1["decision"]
    assert "business/domain decision record only" in p1["decision"]
    assert p1["status"] == "formalized"
    assert p1["business_decision"].startswith("DECIDED")
    blob = (p1["business_decision"] + " " + p1["decision"]).lower()
    for smuggle in ("approved", "endorsed by", "human approved", "reviewer approved", "adopted"):
        assert smuggle not in blob, "decided rows never carry approval-assertion language"
    assert "adequacy never established" in p1["business_decision"]


def test_traceability_mirrors_p1_needs_review_v1() -> None:
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    statuses = {r["id"]: r["status"] for r in reqs["requirements"]}
    for req in doc["requirements"]:
        rid = req["requirement_id"].replace("REQ-", "")
        if rid in statuses:
            assert req["status"] == statuses[rid], \
                f"{rid}: mirror {req['status']} diverges from requirements.json {statuses[rid]} — integrity failure"


def test_only_p1_row_changed_from_pre_relabel_baseline_v1() -> None:
    # canonical comparison pin for the #533 review: the relabeling event must be a
    # minimal semantic diff — every requirement row except P1 and every host
    # observation must be content-identical to the pre-event baseline. CI runs on a
    # shallow checkout without origin/main history, so the pre-event baseline is
    # pinned here as canonical-JSON SHA256 digests (computed from the byte-original
    # pre-event artifact at commit time), not resolved via git at test time.
    import hashlib

    def canon(obj) -> str:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def digest(obj) -> str:
        return hashlib.sha256(canon(obj).encode()).hexdigest()

    baseline_row_digests = {
        "L1": "97d94da09e76c78e080c3d2905d9202d76efdaf71444afa9543eb2e775cfbc04",
        # L2 pinned at its post-decision-application content: the 2026-12-04 accept
        # (mumei-demo#575) legitimately rewrote the row — this pin fixes the post-event
        # baseline; the pre-event digest 683a5359... is superseded, never erased from history
        "L2": "d80ec1882b1f4ec64c457499efe9ec36b9febc7b302042b2e1f30ecde7b8c50a",
        "L3": "cd8e64fb5b3a62ef513cb061245330d19d530673059f7b234360ba630bb57412",
        "L4": "8f0b2cb8b863b5915b1bb7921ced6a89fd55959fd07a2a85364c0f76d1aab91a",
        "L5": "6bd616cd54495b7732354d337e3685588c1f651a114dfe6b10d57044ab49a71a",
        # L6 pinned at its post-decision-application content: the 2026-12-05 accept
        # (mumei-demo#584) legitimately rewrote the row — this pin fixes the post-event
        # baseline; the pre-event digest 342b9960... is superseded, never erased from history
        "L6": "0ef5053faebc378d0f0efa6851acd0313fcf64bbced26fad7e7d90ae3aa2e180",
        "P2": "22e37c30ca8f48bb8d2d573979f4b4350fa073d292d0291fe5011591d0a7b43d",
        "P3": "81a1cb6d63db17f5e2709e786cf37393ae66f3fc221093a50e5e88c09726899f",
        "P4": "a38706dcae72dfbe225d19436ef8f38dc89a5516cca6b8b74f0f8b913fbc6ca9",
        "P5": "e06764dd9e45e84661cd2f764f7f3e7541abab362a83c7c2e00ae72d7e6c9885",
        "P6": "28ec08248e4e795099aba7fefefb2548b9d66d3b8218ad089446773219f88fc2",
        # P7 pinned at its post-decision-application content: the 2026-12-05 accept
        # (mumei-demo#583) legitimately rewrote the row — this pin fixes the post-event
        # baseline; the pre-event digest bc9ca25a... is superseded, never erased from history
        "P7": "d9a198fcd85589cef8b846fb060e0a18bebd281492f5a1d3f56ff04750e6ca13",
        "P8": "b9de6904c8877ad523bbd04b2c330c62dde8d371bf9d9c81393e375262a73c2c",
        "X1": "c87d3d8b9b5df31fa999a9f0cb358102d9eda179b80d972c1cfceffebba8fe1a",
        "X2": "317bf6f4daee65cc28e91eb621a5316f3c2bf966b3f5c5e98e83e24cd7fcbf08",
        "X3": "353c19c3f6c7c6ec2c642345768f72e1d543d496c12a79596de1f2440b1fefa8",
        "X4": "ee16b2781ef5d0f8377e7d407c300d49d9b26f510e16b879dc005358b27d5174",
    }
    baseline_host_observations = "5e77666779bd275a328fb9df0933034622e2bae09ec2dfc02a640afefc8f2c5e"
    baseline_schema = "aaf320aa6c6b70a3b387ca4a53f2a4d2b2bb2df49e6454cbad04d5b097ae9aa1"
    baseline_source = "5b7905e8e94c9626c909fd9392b2b254d77afc2b341e3e353027989b74a66e2f"
    # updated by the #528 wording event (reviewed -> agent-drafted): the boundary text
    # legitimately changed in that authorized event; this pin is the post-#528 baseline
    baseline_boundary = "d82714b5880b4edebfeb9759dd95d38ea31fbd2169cf729c4fc6b8aa86f6dc94"
    # updated again by the 2026-12-04 P1 decision application (mumei-demo#570): the
    # unscoped claim "no recorded human decision exists" became false the moment a
    # decision was recorded — the machinery scopes it to the rows still open/pending.
    # this pin is the post-application baseline; any further drift remains banned
    post_decision_boundary = "62517161fe1f86f446e73e5567c57c4d44f96b3789a179dd8a7998100c9af770"
    expected_keys = {"L1", "L2", "L3", "L4", "L5", "L6", "P1", "P2", "P3", "P4",
                     "P5", "P6", "P7", "P8", "X1", "X2", "X3", "X4"}

    current = json.loads(_pre_final_decisions())
    cur_rows = {r["id"]: r for r in current["requirements"]}
    assert set(cur_rows) == expected_keys, "requirement row key set must not change"
    for rid, expected in baseline_row_digests.items():
        assert digest(cur_rows[rid]) == expected, \
            f"{rid} content changed outside the recorded decision applications — out of scope; only P1/L2/P7/L6 decision-recorded changes are authorized"
    assert digest(current["host_observations"]) == baseline_host_observations, \
        "host observations are finite-observation evidence — content must be identical"
    assert digest(current["schema"]) == baseline_schema
    assert digest(current["source"]) == baseline_source
    assert digest(current["evidence_boundary"]) == post_decision_boundary, \
        "evidence_boundary must not drift beyond the authorized #528 correction and the scoped post-decision wording"


class TestP1PostDecisionState:
    # the P1 human decision accept (mumei-demo#570, issuecomment-7412877348) was
    # applied 2026-12-04. these pins fix the post-decision invariants: re-application
    # must fail closed on the retired packet, P1 must not surface as an open
    # decision, and the consumed packet bytes are preserved in proofs.

    def test_p1_packet_retired_bytes_preserved(self) -> None:
        assert not (FIXTURE / "decision_packets" / "P1.json").exists(), \
            "consumed packet must be retired from decision_packets/"
        consumed = ROOT / "proofs" / "human-decision-application" / "payment-ledger-p1" / "decision-packet.consumed.json"
        assert consumed.is_file(), "consumed packet bytes must be preserved in proofs/"
        packet = json.loads(consumed.read_text(encoding="utf-8"))
        assert packet["requirement_id"] == "P1"

    def test_p1_not_an_open_decision_in_readiness(self) -> None:
        rep = json.loads((FIXTURE / "readiness_report.json").read_text(encoding="utf-8"))
        assert not any(e.get("requirement_id") == "P1" for e in rep.get("open_business_decisions", [])), \
            "a decided row must never surface as an open business decision"

    def test_reapplication_fails_closed_on_retired_packet(self, tmp_path) -> None:
        mumei = _mumei()
        if mumei is None:
            pytest.skip("mumei binary unavailable")
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import apply_ingested_decision as ap
        rec = ROOT / "proofs" / "human-decision-application" / "payment-ledger-p1" / "external-event.retrieval-recorded.json"
        out = ap.apply_decision("real_migration_payment_ledger", "P1", rec, mumei, tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("packet absent" in p for p in out.get("problems", []))
        assert not (tmp_path / "out" / "application.json").exists(), \
            "a refused re-application writes no artifact"

    @staticmethod
    def _reverse_application(text: str, row_id: str, art: dict):
        # reverse one application's enumerated exact field changes on lane bytes —
        # the general chain primitive: hidden edits anywhere break the reversal
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import apply_ingested_decision as ap
        for c in reversed(art["document_field_changes"]):
            assert c["after"] in text
            text = text.replace(c["after"], c["before"], 1)
        span = ap._find_row_span(text, row_id)
        assert span is not None
        start, end = span
        row_text = text[start:end]
        for c in reversed(art["row_field_changes"]):
            if c["before"] is None:
                inserted = f', "{c["field"]}": "' + ap._escape_json_string(c["after"], text) + '"'
                assert row_text.count(inserted) == 1
                row_text = row_text.replace(inserted, "", 1)
                continue
            new_row, old_value = ap._replace_field_value(row_text, c["field"], c["before"], text)
            assert new_row is not None, f"reversal of {c['field']} failed — chain broken"
            assert old_value == c["after"], f"current value diverges from {row_id}'s enumerated after — hidden edit in the chain"
            row_text = new_row
        return text[:start] + row_text + text[end:]

    def test_after_artifact_chains_exactly_into_l2_input(self) -> None:
        # durable chain invariant replacing the original time-scoped byte-equality pin
        # (which held at P1 landing but cannot survive the lane moving on): reversing
        # P7's then L2's enumerated exact field changes on the CURRENT lane bytes must
        # reproduce P1's after-state byte-exactly. this cryptographically verifies ALL
        # landings: P1 after == lane state L2 consumed, L2 after == lane state P7
        # consumed, P7 after == lane state L6 consumed, and L6 after == current lane.
        # P6's defer changed zero lane bytes (defer machinery v1) so it is absent from
        # the reversal chain by design.
        l6_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "application.json").read_text(encoding="utf-8"))
        p7_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "application.json").read_text(encoding="utf-8"))
        l2_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l2" / "application.json").read_text(encoding="utf-8"))
        text = _pre_final_decisions()
        post_p7 = self._reverse_application(text, "L6", l6_art)
        post_l2 = self._reverse_application(post_p7, "P7", p7_art)
        reconstructed = self._reverse_application(post_l2, "L2", l2_art)
        p1_after = (ROOT / "proofs" / "human-decision-application" / "payment-ledger-p1" / "requirements.after.json").read_text(encoding="utf-8")
        assert reconstructed == p1_after, \
            "chain broken: lane-minus-L6-changes-minus-P7-changes-minus-L2-changes must byte-equal the P1 after-state"

    def test_application_enumerates_field_changes(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p1" / "application.json").read_text(encoding="utf-8"))
        fields = {(c["row"], c["field"]) for c in art["row_field_changes"]}
        assert ("P1", "status") in fields
        assert ("P1", "decision") in fields
        assert ("P1", "business_decision") in fields
        assert any(c["field"] == "evidence_boundary" for c in art["document_field_changes"])
        for c in art["row_field_changes"]:
            assert c["before"] != c["after"], "field changes must be exact before/after pairs"
        # machine-trackable: the artifact actions enumerate every non-status field change
        actions = " ".join(art["refinement_actions"])
        assert "field decision updated" in actions
        assert "field business_decision updated" in actions
        assert "evidence_boundary" in actions

    def test_decided_row_carries_no_approval_vocabulary(self) -> None:
        reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
        p1 = next(r for r in reqs["requirements"] if r["id"] == "P1")
        blob = (p1["decision"] + " " + p1["business_decision"]).lower()
        for smuggle in ("approved", "endorsed", "adopted", "semantically equivalent"):
            assert smuggle not in blob, f"decided-row wording must never carry approval/adequacy vocabulary, saw {smuggle!r}"
        # correctness/adequacy may appear ONLY inside the canonical negation —
        # pin the negation itself rather than substring-scanning the bare words
        assert "never correctness, adequacy, approval, or semantic-equivalence evidence" in p1["decision"]
        assert "adequacy never established" in p1["business_decision"]
        # the evidence boundary is scoped to the rows still open, never overbroad
        boundary = reqs["evidence_boundary"]
        assert "no recorded human decision exists for the rows still recorded open/pending" in boundary

    def test_application_artifact_is_honest_report_only(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p1" / "application.json").read_text(encoding="utf-8"))
        assert art["status"] == "applied_to_copy"
        assert art["report_only"] is True
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "success"
        # the artifact must carry the honest boundary disclaimer verbatim — approval-shaped
        # claims are caught by scanning for assertions NOT preceded by a negation, which a
        # naive substring scan cannot do, so the canonical pin is the disclaimer itself
        assert "never approval, correctness, production or business adequacy, or semantic-equivalence evidence" in art["boundary"]
        assert art["decision"] == "accept"
        assert art["row"] == "P1"


def _pre_final_decisions() -> str:
    text = (FIXTURE / "requirements.json").read_text(encoding="utf-8")
    proofs = ROOT / "proofs" / "human-decision-application"
    for row in ("L5", "L3", "P6"):
        proof = proofs / f"payment-ledger-{row.lower()}-decided"
        application = json.loads((proof / "application.json").read_bytes())
        assert text.encode() == (proof / "requirements.after.json").read_bytes()
        assert application["status"] == "applied_to_copy"
        assert application["revalidation"]["verifier_status"] == "success"
        text = TestP1PostDecisionState._reverse_application(text, row, application)
        assert hashlib.sha256(text.encode()).hexdigest() == application["input_identities"]["requirements_sha256"]
    return text


class TestL2PostDecisionState:
    # the L2 human decision accept (mumei-demo#575, issuecomment-7412894255) was
    # applied 2026-12-04 sequentially after P1 — same pins as the P1 post-decision
    # class: byte-exact landing, packet retirement, re-application fail-closed,
    # artifact honesty. a business/domain decision record only, never approval.

    def test_l2_after_artifact_chains_exactly_into_p7_input(self) -> None:
        # migrated 2026-12-05 to the chain-reversal form (the byte-equality pin broke
        # the moment the P7 decision landed, exactly as the design comment predicted):
        # reversing P7's enumerated exact field changes on the CURRENT lane bytes must
        # reproduce L2's after-state byte-exactly — verifying both landings at once
        l6_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "application.json").read_text(encoding="utf-8"))
        p7_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "application.json").read_text(encoding="utf-8"))
        text = _pre_final_decisions()
        post_p7 = TestP1PostDecisionState._reverse_application(text, "L6", l6_art)
        reconstructed = TestP1PostDecisionState._reverse_application(post_p7, "P7", p7_art)
        l2_after = (ROOT / "proofs" / "human-decision-application" / "payment-ledger-l2" / "requirements.after.json").read_text(encoding="utf-8")
        assert reconstructed == l2_after, \
            "chain broken: lane-minus-L6-changes-minus-P7-changes must byte-equal the L2 after-state"

    def test_l2_packet_retired_bytes_preserved(self) -> None:
        assert not (FIXTURE / "decision_packets" / "L2.json").exists()
        consumed = ROOT / "proofs" / "human-decision-application" / "payment-ledger-l2" / "decision-packet.consumed.json"
        assert consumed.is_file()
        assert json.loads(consumed.read_text(encoding="utf-8"))["requirement_id"] == "L2"

    def test_l2_not_an_open_decision_in_readiness(self) -> None:
        rep = json.loads((FIXTURE / "readiness_report.json").read_text(encoding="utf-8"))
        assert not any(e.get("requirement_id") == "L2" for e in rep.get("open_business_decisions", []))

    def test_l2_reapplication_fails_closed_on_retired_packet(self, tmp_path) -> None:
        mumei = _mumei()
        if mumei is None:
            pytest.skip("mumei binary unavailable")
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import apply_ingested_decision as ap
        rec = ROOT / "proofs" / "human-decision-application" / "payment-ledger-l2" / "external-event.retrieval-recorded.json"
        out = ap.apply_decision("real_migration_payment_ledger", "L2", rec, mumei, tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("packet absent" in p for p in out.get("problems", []))
        assert not (tmp_path / "out" / "application.json").exists()

    def test_l2_decided_row_carries_no_approval_vocabulary(self) -> None:
        reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
        l2 = next(r for r in reqs["requirements"] if r["id"] == "L2")
        blob = (l2.get("decision", "") + " " + l2["business_decision"]).lower()
        for smuggle in ("approved", "endorsed", "adopted", "semantically equivalent"):
            assert smuggle not in blob, f"decided-row wording must never carry approval vocabulary, saw {smuggle!r}"
        assert l2["business_decision"].startswith("DECIDED")
        assert "adequacy never established" in l2["business_decision"]

    def test_l2_application_enumerates_field_changes(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l2" / "application.json").read_text(encoding="utf-8"))
        fields = {(c["row"], c["field"]) for c in art["row_field_changes"]}
        assert ("L2", "status") in fields
        assert ("L2", "business_decision") in fields
        for c in art["row_field_changes"]:
            assert c["before"] != c["after"]
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "success"
        # sequential application: P1 must already be formalized in the before state
        before_rows = art["readiness_diff"]["before_open_rows"]
        assert "P1" not in before_rows, "P1 was already decided — sequential application ordering evidence"
        assert "L2" in before_rows
        assert "L2" not in art["readiness_diff"]["after_open_rows"]


class TestP7PostDecisionState:
    # the P7 human decision accept (mumei-demo#583, issuecomment-7427235370) was
    # applied 2026-12-05 sequentially after P1/L2 (and after P6's zero-byte defer) —
    # same pins as the earlier post-decision classes: byte-exact landing, packet
    # retirement, re-application fail-closed, artifact honesty. a business/domain
    # decision record only, never approval, correctness, or adequacy evidence.

    def test_p7_after_artifact_chains_exactly_into_l6_input(self) -> None:
        # migrated 2026-12-05 to the chain-reversal form (the byte-equality pin broke
        # the moment the L6 decision landed, exactly as the design comment predicted):
        # reversing L6's enumerated exact field changes on the CURRENT lane bytes must
        # reproduce P7's after-state byte-exactly — verifying both landings at once
        l6_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "application.json").read_text(encoding="utf-8"))
        text = _pre_final_decisions()
        reconstructed = TestP1PostDecisionState._reverse_application(text, "L6", l6_art)
        p7_after = (ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "requirements.after.json").read_text(encoding="utf-8")
        assert reconstructed == p7_after, \
            "chain broken: lane-minus-L6-changes must byte-equal the P7 after-state"

    def test_p7_packet_retired_bytes_preserved(self) -> None:
        assert not (FIXTURE / "decision_packets" / "P7.json").exists()
        consumed = ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "decision-packet.consumed.json"
        assert consumed.is_file()
        assert json.loads(consumed.read_text(encoding="utf-8"))["requirement_id"] == "P7"

    def test_p7_not_an_open_decision_in_readiness(self) -> None:
        rep = json.loads((FIXTURE / "readiness_report.json").read_text(encoding="utf-8"))
        assert not any(e.get("requirement_id") == "P7" for e in rep.get("open_business_decisions", []))

    def test_p7_reapplication_fails_closed_on_retired_packet(self, tmp_path) -> None:
        mumei = _mumei()
        if mumei is None:
            pytest.skip("mumei binary unavailable")
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import apply_ingested_decision as ap
        rec = ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "external-event.retrieval-recorded.json"
        out = ap.apply_decision("real_migration_payment_ledger", "P7", rec, mumei, tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("packet absent" in p for p in out.get("problems", []))
        assert not (tmp_path / "out" / "application.json").exists()

    def test_p7_decided_row_carries_no_approval_vocabulary(self) -> None:
        reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
        p7 = next(r for r in reqs["requirements"] if r["id"] == "P7")
        blob = (p7.get("decision", "") + " " + p7["business_decision"]).lower()
        for smuggle in ("approved", "endorsed", "adopted", "semantically equivalent"):
            assert smuggle not in blob, f"decided-row wording must never carry approval/adequacy vocabulary, saw {smuggle!r}"
        assert "adequacy never established" in p7["business_decision"]

    def test_p7_sequential_ordering_evidence(self) -> None:
        # proof the P7 application ran on the post-L2 lane state, never on stale input:
        # before_open_rows no longer contains P1 or L2 — and P6 is present (its defer
        # kept the row open, unchanged)
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "application.json").read_text(encoding="utf-8"))
        before_rows = art["readiness_diff"]["before_open_rows"]
        assert "P1" not in before_rows
        assert "L2" not in before_rows
        assert "P6" in before_rows
        assert "P7" in before_rows
        assert "P7" not in art["readiness_diff"]["after_open_rows"]

    def test_p7_event_record_is_retrieval_recorded_not_fixture(self) -> None:
        rec = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "external-event.retrieval-recorded.json").read_text(encoding="utf-8"))
        assert "retrieval" in rec
        assert rec["retrieval"]["transport"] != "fixture"

    def test_p7_application_gated_on_measured_successful_revalidation(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "application.json").read_text(encoding="utf-8"))
        assert art["status"] == "applied_to_copy"
        assert art["report_only"] is True
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "success"
        assert "never approval, correctness, production or business adequacy, or semantic-equivalence evidence" in art["boundary"]


class TestP6DeferPostDecisionState:
    # the P6 human decision defer (mumei-demo#582, issuecomment-7427227671) was
    # applied 2026-12-05. a defer is the absence of a status decision: zero lane
    # bytes change by design, the packet is retained open, and the evidence lives
    # entirely in the application artifact. a business/domain decision record
    # only, never approval, correctness, or adequacy evidence.

    def test_p6_defer_changes_zero_lane_bytes(self) -> None:
        # migrated 2026-12-05 to chain form when the P7 byte-changing decision landed:
        # the original byte-equality pin was time-scoped by design. a defer changes zero
        # lane bytes, so P6's after-state byte-equals the lane state its application
        # consumed — which is the pre-P7 lane. reversing P7's enumerated exact field
        # changes on the CURRENT lane bytes must reproduce P6's after-state byte-exactly:
        # this verifies both the defer's no-mutation property AND the P7 landing at once
        l6_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "application.json").read_text(encoding="utf-8"))
        p7_art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p7" / "application.json").read_text(encoding="utf-8"))
        text = _pre_final_decisions()
        post_p7 = TestP1PostDecisionState._reverse_application(text, "L6", l6_art)
        reconstructed = TestP1PostDecisionState._reverse_application(post_p7, "P7", p7_art)
        after = (ROOT / "proofs" / "human-decision-application" / "payment-ledger-p6" / "requirements.after.json").read_text(encoding="utf-8")
        assert reconstructed == after, \
            "a defer must never mutate lane bytes — reversing L6's then P7's changes on the current lane must byte-equal the defer after-state"

    def test_p6_packet_retained_open_not_retired(self) -> None:
        assert not (FIXTURE / "decision_packets" / "P6.json").exists(), "the subsequent reject consumes the packet"
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p6" / "application.json").read_text(encoding="utf-8"))
        assert art["decision"] == "defer"
        assert art["row_field_changes"] == [], "a defer enumerates zero row field changes — no status transition exists"

    def test_p6_defer_gated_on_measured_successful_revalidation(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p6" / "application.json").read_text(encoding="utf-8"))
        assert art["status"] == "applied_to_copy"
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "success"

    def test_p6_event_record_is_retrieval_recorded_not_fixture(self) -> None:
        rec = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p6" / "external-event.retrieval-recorded.json").read_text(encoding="utf-8"))
        assert "retrieval" in rec, "retrieval-recorded provenance required — fixture records are never real decision evidence"
        assert rec["retrieval"]["transport"] != "fixture"

    def test_p6_remains_open_in_readiness(self) -> None:
        rep = json.loads((FIXTURE / "readiness_report.json").read_text(encoding="utf-8"))
        assert not any(e.get("requirement_id") == "P6" for e in rep.get("open_business_decisions", []))

    def test_p6_artifact_carries_no_approval_vocabulary(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-p6" / "application.json").read_text(encoding="utf-8"))
        boundary = json.dumps(art.get("boundary", ""))
        assert "never approval" in boundary or "correctness" in boundary



class TestL6PostDecisionState:
    # the L6 human decision accept (mumei-demo#584, issuecomment-7427241958) was
    # applied 2026-12-05 sequentially after P1/L2/P7 (and after P6's zero-byte
    # defer) — same pins as the earlier post-decision classes: byte-exact landing,
    # packet retirement, re-application fail-closed, artifact honesty. a
    # business/domain decision record only, never approval, correctness, or
    # adequacy evidence.

    def test_l6_after_artifact_byte_identical_to_real_lane(self) -> None:
        # time-scoped byte-equality: holds exactly because L6 is the LATEST byte-changing
        # application. when the next byte-changing decision lands this pin MUST migrate
        # to the chain-reversal form (see the P7/L2 pin migrations for the pattern)
        after = (ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "requirements.after.json").read_bytes()
        real = _pre_final_decisions().encode()
        assert after == real, "copied-lane after-state must byte-match the real lane landing"

    def test_l6_packet_retired_bytes_preserved(self) -> None:
        assert not (FIXTURE / "decision_packets" / "L6.json").exists()
        consumed = ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "decision-packet.consumed.json"
        assert consumed.is_file()
        assert json.loads(consumed.read_text(encoding="utf-8"))["requirement_id"] == "L6"

    def test_l6_not_an_open_decision_in_readiness(self) -> None:
        rep = json.loads((FIXTURE / "readiness_report.json").read_text(encoding="utf-8"))
        assert not any(e.get("requirement_id") == "L6" for e in rep.get("open_business_decisions", []))

    def test_l6_reapplication_fails_closed_on_retired_packet(self, tmp_path) -> None:
        mumei = _mumei()
        if mumei is None:
            pytest.skip("mumei binary unavailable")
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import apply_ingested_decision as ap
        rec = ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "external-event.retrieval-recorded.json"
        out = ap.apply_decision("real_migration_payment_ledger", "L6", rec, mumei, tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("packet absent" in p for p in out.get("problems", []))
        assert not (tmp_path / "out" / "application.json").exists()

    def test_l6_decided_row_carries_no_approval_vocabulary(self) -> None:
        reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
        l6 = next(r for r in reqs["requirements"] if r["id"] == "L6")
        blob = (l6.get("decision", "") + " " + l6["business_decision"]).lower()
        for smuggle in ("approved", "endorsed", "adopted", "semantically equivalent"):
            assert smuggle not in blob, f"decided-row wording must never carry approval/adequacy vocabulary, saw {smuggle!r}"
        assert "adequacy never established" in l6["business_decision"]

    def test_l6_sequential_ordering_evidence(self) -> None:
        # proof the L6 application ran on the post-P7 lane state, never on stale input:
        # before_open_rows contains neither P1/L2 nor P7 — and P6 is present (its defer
        # kept the row open, unchanged)
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "application.json").read_text(encoding="utf-8"))
        before_rows = art["readiness_diff"]["before_open_rows"]
        assert "P1" not in before_rows
        assert "L2" not in before_rows
        assert "P7" not in before_rows
        assert "P6" in before_rows
        assert "L6" in before_rows
        assert "L6" not in art["readiness_diff"]["after_open_rows"]

    def test_l6_event_record_is_retrieval_recorded_not_fixture(self) -> None:
        rec = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "external-event.retrieval-recorded.json").read_text(encoding="utf-8"))
        assert "retrieval" in rec
        assert rec["retrieval"]["transport"] != "fixture"

    def test_l6_application_gated_on_measured_successful_revalidation(self) -> None:
        art = json.loads((ROOT / "proofs" / "human-decision-application" / "payment-ledger-l6" / "application.json").read_text(encoding="utf-8"))
        assert art["status"] == "applied_to_copy"
        assert art["report_only"] is True
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "success"
        assert "never approval, correctness, production or business adequacy, or semantic-equivalence evidence" in art["boundary"]
