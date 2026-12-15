"""Tests for decision-packet evidence-pack integration (mumei-demo#546).

Negative tests exercise each acceptance-criteria laundering shape concretely
against the validation surface — omitted packet, extra/stale packet, digest
mismatch, approval-shaped classification, requirement-status laundering,
closed-row packet inclusion, evidence-absence-as-zero confusion — plus the
additive compatibility of the completeness matrix and golden-path cross-check.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import integrate_decision_packet_edges as I  # noqa: E402
from migration_decision_fixtures import PROOFS, copy_open_lane, restore_open_rows  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EASTER3 = ROOT / "scenarios" / "real_migration_easter3"



def _reinject_predecision_packet(lane_dir):
    """Post-decision state (mumei-demo#561 issuecomment-7405836083): the real
    easter3 R2 packet was consumed by the real decision and retired. These
    tests exercise the packet-integration MACHINERY against tmp mirrors —
    re-inject the consumed packet surface (bytes preserved in
    proofs/human-decision-application/easter3-r2/) and flip the row back to
    needs_review in the MIRROR ONLY. Synthetic test fixture in tmp; never
    writes to the real lane."""
    import hashlib
    consumed = ROOT / "proofs" / "human-decision-application" / "easter3-r2"
    pkt_dir = lane_dir / "decision_packets"
    pkt_dir.mkdir(exist_ok=True)
    import shutil as _sh
    _sh.copyfile(consumed / "decision-packet.consumed.json", pkt_dir / "R2.json")
    if (consumed / "decision-packet.consumed.md").is_file():
        _sh.copyfile(consumed / "decision-packet.consumed.md", pkt_dir / "R2.md")
    reqs_path = lane_dir / "requirements.json"
    reqs = json.loads(reqs_path.read_text())
    for row in reqs["requirements"]:
        if row["id"] == "R2":
            row["status"] = "needs_review"
    reqs_path.write_text(json.dumps(reqs, indent=4) + "\n")
    pack_path = lane_dir / "evidence" / "pack.json"
    pack = json.loads(pack_path.read_text())
    if not any(a.get("id") == "decision_packet_R2" for a in pack["artifacts"]):
        pack["artifacts"].append({
            "id": "decision_packet_R2",
            "path": "scenarios/real_migration_easter3/decision_packets/R2.json",
            "sha256": hashlib.sha256((pkt_dir / "R2.json").read_bytes()).hexdigest(),
            "edge_class": "content_identity",
            "producer_classification": "content_identity",
            "evidence_role": "review_preparation",
            "not_evidence_for": ["approval", "adequacy", "correctness", "resolution", "requirement_status"],
        })
        pack_path.write_text(json.dumps(pack, indent=2, ensure_ascii=True) + "\n")



def _mirror_with_pack(tmp_path):
    """Tmp mirror of easter3 with the pre-decision packet surface re-injected
    (synthetic fixture — see _reinject_predecision_packet); returns
    (lane_dir, pack) for machinery mutation tests."""
    import shutil
    lane_dir = tmp_path / "real_migration_easter3"
    shutil.copytree(EASTER3, lane_dir)
    _reinject_predecision_packet(lane_dir)
    return lane_dir, load_pack(lane_dir)


def load_pack(lane_dir=EASTER3):
    return json.loads((lane_dir / "evidence" / "pack.json").read_text())


def entries_for(lane_dir=EASTER3):
    lane = lane_dir.name.replace("real_migration_", "")
    return I.expected_packet_entries(lane, lane_dir)


def validate(pack, lane_dir=EASTER3):
    lane = lane_dir.name.replace("real_migration_", "")
    entries, _ = I.expected_packet_entries(lane, lane_dir)
    return I.validate_merged_pack(lane, lane_dir, pack, entries)


def packet_edges(pack):
    return [a for a in pack["artifacts"] if a["id"].startswith("decision_packet_")]


class TestCommittedPacksValid:
    def test_all_lane_packs_validate_clean(self):
        for lane, lane_dir in I.LANES.items():
            entries, coverage = I.expected_packet_entries(lane, lane_dir)
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            problems = coverage + I.validate_merged_pack(lane, lane_dir, pack, entries)
            assert not problems, f"{lane}: {problems}"

    def test_exactly_one_edge_per_open_row(self):
        for lane, lane_dir in I.LANES.items():
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            open_ids = I.open_row_ids(lane_dir)
            edges = packet_edges(pack)
            assert sorted(e["id"][len("decision_packet_"):] for e in edges) == sorted(open_ids)

    def test_edge_digests_pin_committed_packet_bytes(self):
        for lane, lane_dir in I.LANES.items():
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            for edge in packet_edges(pack):
                actual = I.sha256_bytes((ROOT / edge["path"]).read_bytes())
                assert edge["sha256"] == actual

    def test_edges_carry_exact_review_preparation_classification(self):
        for lane, lane_dir in I.LANES.items():
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            for edge in packet_edges(pack):
                assert edge["evidence_role"] == "review_preparation"
                assert edge["not_evidence_for"] == I.NOT_EVIDENCE_FOR
                assert edge["edge_class"] == "content_identity"

    def test_check_mode_passes_on_committed_state(self, tmp_path):
        assert I.main.__module__  # noqa - smoke that module loaded
        import subprocess
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "integrate_decision_packet_edges.py"), "--check"],
            capture_output=True, text=True, cwd=ROOT, check=False,
        )
        assert proc.returncode == 0, proc.stdout[-400:]

    def test_regeneration_is_deterministic(self):
        import subprocess
        before = {lane: (d / "evidence" / "pack.json").read_bytes() for lane, d in I.LANES.items()}
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "integrate_decision_packet_edges.py")],
            capture_output=True, cwd=ROOT, check=False,
        )
        after = {lane: (d / "evidence" / "pack.json").read_bytes() for lane, d in I.LANES.items()}
        assert before == after, "committed packs must already be canonical — regeneration is byte-identical"


class TestNegativeCoverage:
    def test_negative_omitted_packet_edge_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        pack["artifacts"] = [a for a in pack["artifacts"] if not a["id"].startswith("decision_packet_")]
        problems = validate(pack, lane_dir)
        assert any("omitted" in p for p in problems)

    def test_negative_closed_row_packet_inclusion_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        edge = dict(packet_edges(pack)[0])
        edge["id"] = "decision_packet_R1"  # R1 is a closed row in easter3
        pack["artifacts"].append(edge)
        problems = validate(pack, lane_dir)
        assert any("closed or absent row" in p for p in problems)

    def test_negative_extra_stale_packet_edge_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        edge = dict(packet_edges(pack)[0])
        edge["id"] = "decision_packet_R999_NOPE"
        pack["artifacts"].append(edge)
        problems = validate(pack, lane_dir)
        assert any("closed or absent row" in p or "extra/stale" in p for p in problems)

    def test_negative_digest_mismatch_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        for edge in packet_edges(pack):
            edge["sha256"] = "0" * 64
        problems = validate(pack, lane_dir)
        assert any("digest mismatch" in p for p in problems)

    def test_negative_duplicate_edge_id_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        pack["artifacts"].append(dict(packet_edges(pack)[0]))
        problems = validate(pack, lane_dir)
        assert any("duplicate artifact edge id" in p for p in problems)


class TestNegativeApprovalShapedPacketContent:
    def _approved_packet_variant(self, tmp_path):
        """parent reproduction: easter3 R2 packet mutated to approved, digests
        mechanically consistent — must still fail because content contradicts role"""
        import shutil
        lane_dir = tmp_path / "real_migration_easter3"
        shutil.copytree(EASTER3, lane_dir)
        _reinject_predecision_packet(lane_dir)
        packet_path = lane_dir / "decision_packets" / "R2.json"
        packet = json.loads(packet_path.read_text())
        packet["state"] = "approved"
        packet["decision"] = "approved"
        packet_path.write_text(json.dumps(packet, indent=2))
        # mechanically re-align the edge digest — consistent digest, laundered content
        pack_path = lane_dir / "evidence" / "pack.json"
        pack = json.loads(pack_path.read_text())
        for edge in packet_edges(pack):
            if edge["id"] == "decision_packet_R2":
                edge["sha256"] = I.sha256_bytes(packet_path.read_bytes())
        return lane_dir, pack

    def test_negative_consistent_digest_approved_packet_rejected(self, tmp_path):
        lane_dir, pack = self._approved_packet_variant(tmp_path)
        problems = validate(pack, lane_dir)
        assert any("fabricated decision" in p or "pending_human_decision" in p for p in problems), problems
        assert any("decision-shaped key" in p for p in problems), problems

    def test_negative_approval_vocabulary_in_packet_state_rejected(self, tmp_path):
        import shutil
        lane_dir = tmp_path / "real_migration_easter3"
        shutil.copytree(EASTER3, lane_dir)
        _reinject_predecision_packet(lane_dir)
        packet_path = lane_dir / "decision_packets" / "R2.json"
        packet = json.loads(packet_path.read_text())
        packet["state"] = "pending_human_decision approved"  # vocabulary smuggled into the one allowed key
        packet_path.write_text(json.dumps(packet, indent=2))
        pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
        problems = validate(pack, lane_dir)
        assert any("pending_human_decision" in p or "approval-shaped vocabulary" in p for p in problems)

    def test_negative_approved_true_top_level_key_consistent_digest(self, tmp_path):
        """parent reproduction round 2: state stays pending, but approved:true
        as a top-level key — consistent digest must still fail closed"""
        import shutil
        lane_dir = tmp_path / "real_migration_easter3"
        shutil.copytree(EASTER3, lane_dir)
        _reinject_predecision_packet(lane_dir)
        packet_path = lane_dir / "decision_packets" / "R2.json"
        packet = json.loads(packet_path.read_text())
        packet["approved"] = True
        packet_path.write_text(json.dumps(packet, indent=2))
        pack_path = lane_dir / "evidence" / "pack.json"
        pack = json.loads(pack_path.read_text())
        for edge in packet_edges(pack):
            if edge["id"] == "decision_packet_R2":
                edge["sha256"] = I.sha256_bytes(packet_path.read_bytes())
        problems = validate(pack, lane_dir)
        assert any("decision-shaped key 'approved'" in p for p in problems), problems

    def test_negative_surface_key_vocabulary_parametrized(self, tmp_path):
        import shutil
        for smuggled in ("accepted", "rejected", "decided", "adopted", "approval_status", "human_approval"):
            lane_dir = tmp_path / f"lane_{smuggled}"
            shutil.copytree(EASTER3, lane_dir)
            _reinject_predecision_packet(lane_dir)
            packet_path = lane_dir / "decision_packets" / "R2.json"
            packet = json.loads(packet_path.read_text())
            packet[smuggled] = True
            packet_path.write_text(json.dumps(packet, indent=2))
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            problems = validate(pack, lane_dir)
            assert any(f"'{smuggled}'" in p for p in problems), (smuggled, problems)

    def test_alternatives_accept_reject_values_do_not_false_positive(self):
        # non-vacuity anchor for the key-name-only design: canonical packets
        # carry accept/reject inside alternatives values and must validate clean
        lane_dir = EASTER3
        entries, coverage = I.expected_packet_entries("easter3", lane_dir)
        pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
        packet = json.loads((ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json").read_text())
        alt_blob = json.dumps(packet.get("alternatives", []))
        assert "accept" in alt_blob and "reject" in alt_blob, "fixture must contain the legitimate values"
        assert not (coverage + I.validate_merged_pack("easter3", lane_dir, pack, entries))

    def test_negative_parent_three_repro_variants(self, tmp_path):
        """parent reproduction round 3: nested key, suffix key, camelCase key —
        each with consistent digests must still fail closed"""
        import shutil
        variants = {
            "nested_meta_decision": lambda pkt: pkt.setdefault("meta", {}).update({"decision": "approved"}),
            "approved_by_suffix": lambda pkt: pkt.update({"approved_by": "human"}),
            "camelcase_approvalStatus": lambda pkt: pkt.update({"approvalStatus": "approved"}),
        }
        for name, mutate in variants.items():
            lane_dir = tmp_path / f"lane_{name}"
            shutil.copytree(EASTER3, lane_dir)
            _reinject_predecision_packet(lane_dir)
            packet_path = lane_dir / "decision_packets" / "R2.json"
            packet = json.loads(packet_path.read_text())
            mutate(packet)
            packet_path.write_text(json.dumps(packet, indent=2))
            pack_path = lane_dir / "evidence" / "pack.json"
            pack = json.loads(pack_path.read_text())
            for edge in packet_edges(pack):
                if edge["id"] == "decision_packet_R2":
                    edge["sha256"] = I.sha256_bytes(packet_path.read_bytes())
            problems = validate(pack, lane_dir)
            assert any("decision-shaped key" in p for p in problems), (name, problems)

    def test_negative_parent_round4_four_variants(self, tmp_path):
        """parent reproduction round 4: allowlist path/case laundering and
        substring-smuggled tokens — each with consistent digests must fail"""
        import shutil
        variants = {
            "nested_decision_question": lambda pkt: pkt.setdefault("meta", {}).update({"decision_question": "approved"}),
            "case_variant": lambda pkt: pkt.update({"Decision_Question": "approved"}),
            "unapproved_negation": lambda pkt: pkt.update({"unapproved": True}),
            "concatenated_finaldecision": lambda pkt: pkt.update({"finaldecision": "approved"}),
        }
        for name, mutate in variants.items():
            lane_dir = tmp_path / f"lane_{name}"
            shutil.copytree(EASTER3, lane_dir)
            _reinject_predecision_packet(lane_dir)
            packet_path = lane_dir / "decision_packets" / "R2.json"
            packet = json.loads(packet_path.read_text())
            mutate(packet)
            packet_path.write_text(json.dumps(packet, indent=2))
            pack_path = lane_dir / "evidence" / "pack.json"
            pack = json.loads(pack_path.read_text())
            for edge in packet_edges(pack):
                if edge["id"] == "decision_packet_R2":
                    edge["sha256"] = I.sha256_bytes(packet_path.read_bytes())
            problems = validate(pack, lane_dir)
            assert any("decision-shaped key" in p for p in problems), (name, problems)

    def test_positive_control_canonical_surfaces_unaffected(self):
        # every canonical packet across all lanes must validate clean — a scan
        # that false-positives honest packets is unusable, however fail-closed
        import sys
        sys.path.insert(0, "scripts")
        count = 0
        for f in sorted(PROOFS.glob("*/decision-packet.consumed.json")):
            packet = json.loads(f.read_text())
            lane = packet["lane"].removeprefix("real_migration_")
            probs = I.validate_packet_bytes(packet, lane, packet["requirement_id"])
            assert not probs, (str(f), probs)
            count += 1
        # >= 5 after FIVE consumed-packet retirements: ymd2ord R11
        # (mumei-demo#572, #579), payment_ledger P1 (mumei-demo#570, #578),
        # payment_ledger L2 (mumei-demo#575, #581), payment_ledger P7
        # (mumei-demo#583) and payment_ledger L6 (mumei-demo#584, this lane) —
        # the threshold tracks consumed-packet retirements honestly, never
        # erasing them; bytes are preserved in the proofs directories
        assert count >= 5, f"positive control must cover real packets, saw {count}"

    def test_canonical_decision_question_key_allowed(self):
        # the schema's own decision_question asks the question — it must never
        # false-positive, or honest packets become unverifiable
        lane_dir = EASTER3
        packet = json.loads((ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json").read_text())
        assert "decision_question" in packet, "fixture must carry the canonical key"
        assert not I.validate_packet_bytes(packet, "easter3", "R2")

    def test_committed_packets_pass_content_validation(self):
        # non-vacuity anchor: the honest committed packets validate clean end to end
        for lane, lane_dir in I.LANES.items():
            entries, coverage = I.expected_packet_entries(lane, lane_dir)
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            assert not (coverage + I.validate_merged_pack(lane, lane_dir, pack, entries)), lane


class TestNegativeClassificationLaundering:
    def test_negative_approval_shaped_role_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        for edge in packet_edges(pack):
            edge["evidence_role"] = "approval"
        problems = validate(pack, lane_dir)
        assert any("evidence_role" in p for p in problems)

    def test_negative_approval_shaped_edge_class_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        for edge in packet_edges(pack):
            edge["edge_class"] = "approved"
        problems = validate(pack, lane_dir)
        assert any("approval-shaped vocabulary" in p or "drifted" in p for p in problems)

    def test_negative_weakened_negation_list_detected(self, tmp_path):
        lane_dir, pack = _mirror_with_pack(tmp_path)
        for edge in packet_edges(pack):
            edge["not_evidence_for"] = ["adequacy"]  # approval dropped — weakened boundary
        problems = validate(pack, lane_dir)
        assert any("not_evidence_for" in p for p in problems)

    def test_negative_requirement_status_laundering_detected(self, tmp_path):
        # simulate a lane whose requirements were rewritten so an open row
        # reads closed — the validation re-reads the requirements artifact and
        # must never let packet integration launder requirement status
        lane_dir = tmp_path / "real_migration_copy"
        import shutil
        shutil.copytree(EASTER3, lane_dir)
        _reinject_predecision_packet(lane_dir)
        reqs_path = lane_dir / "requirements.json"
        reqs = json.loads(reqs_path.read_text())
        victim = None
        for row in reqs["requirements"]:
            if I.rd.is_open_row(row):
                row["status"] = "formalized"
                victim = row["id"]
                break
        reqs_path.write_text(json.dumps(reqs, indent=2))
        pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
        problems = validate(pack, lane_dir)
        # the victim row is now closed: its packet edge is fabricated inclusion
        assert any(victim in p and "closed or absent row" in p for p in problems)
        # and the rewritten statuses broke the pack's requirements digest pin —
        # status laundering can never survive the pin
        assert any("status laundering" in p or "digest pin" in p for p in problems)

    def test_negative_missing_packet_file_is_coverage_problem_not_zero(self):
        lane_dirname = "real_migration_easter3"
        # absence of the packet file must surface as a coverage problem —
        # never as silent zero coverage. post-decision: the real lane has zero
        # open rows, so the mirror re-injects the pre-decision packet surface
        # (synthetic tmp fixture) and the baseline derives there
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            copied = Path(td) / lane_dirname
            shutil.copytree(EASTER3, copied)
            _reinject_predecision_packet(copied)
            entries, problems = I.expected_packet_entries("easter3", copied)
            assert not problems, "re-injected mirror has full coverage"
            victim = sorted((copied / "decision_packets").glob("*.json"))[0]
            victim.unlink()
            entries2, problems2 = I.expected_packet_entries("easter3", copied)
            assert any("no committed packet" in p for p in problems2)
            assert len(entries2) == len(entries) - 1


class TestCompletenessMatrixAdditive:
    def test_review_preparation_dimension_present_and_producer_declared(self, tmp_path):
        import evidence_completeness_matrix as M
        for lane, lane_dir in M.LANES.items():
            cells = M.lane_cells(lane_dir)
            rp = cells["review_preparation"]
            # post-decision state: easter3 has zero open rows — honestly
            # not_established, nothing prepared nothing claimed; lanes with
            # open rows keep producer_declared review preparation
            assert rp["status"] == "not_established", f"{lane}: {rp}"
        opened = copy_open_lane(tmp_path, "real_migration_ymd2ord", ("R10",))
        rp = M.lane_cells(opened)["review_preparation"]
        assert rp["status"] == "producer_declared"
        assert rp["independence"] == "producer_declared"

    def test_business_approval_unchanged_not_established(self):
        import evidence_completeness_matrix as M
        for lane, lane_dir in M.LANES.items():
            cells = M.lane_cells(lane_dir)
            assert cells["business_approval"]["status"] == "not_established", (
                f"{lane}: packet presence must never launder business approval"
            )

    def test_review_preparation_not_established_when_coverage_missing(self, tmp_path):
        import shutil
        import evidence_completeness_matrix as M
        copied = tmp_path / "real_migration_easter3"
        shutil.copytree(M.LANES["easter3"], copied)
        _reinject_predecision_packet(copied)
        pack_path = copied / "evidence" / "pack.json"
        pack = json.loads(pack_path.read_text())
        pack["artifacts"] = [a for a in pack["artifacts"] if not a["id"].startswith("decision_packet_")]
        pack_path.write_text(json.dumps(pack, indent=2))
        cells = M.lane_cells(copied)
        assert cells["review_preparation"]["status"] == "not_established"


class TestGoldenPathCrossCheck:
    def test_packet_edges_crosscheck_as_content_identity_not_overclaim(self):
        import check_easter3_golden_path as G
        errors, notes = G.crosscheck_producer_metadata(EASTER3 / "evidence" / "pack.json")
        packet_notes_or_errors = [e for e in errors + notes if "decision_packet" in e]
        assert not [e for e in errors if "decision_packet" in e], packet_notes_or_errors

    def test_negative_packet_edge_overclaim_detected(self, tmp_path):
        import check_easter3_golden_path as G
        pack = load_pack()
        if not packet_edges(pack):
            # post-decision: real pack has no packet edges — inject the
            # consumed-packet edge shape synthetically for the mutation
            pack["artifacts"].append({
                "id": "decision_packet_R2",
                "path": "scenarios/real_migration_easter3/decision_packets/R2.json",
                "sha256": "0" * 64,
                "edge_class": "content_identity",
                "producer_classification": "content_identity",
                "evidence_role": "review_preparation",
            })
        for edge in packet_edges(pack):
            edge["producer_classification"] = "semantic_equality"
        pack_path = tmp_path / "pack.json"
        pack_path.write_text(json.dumps(pack))
        errors, _notes = G.crosscheck_producer_metadata(pack_path)
        assert any("producer_overclaim" in e and "decision_packet" in e for e in errors)


class TestProducerMetadataExpectations:
    def test_packet_expectations_derived_for_all_open_rows_all_lanes(self):
        import check_easter3_golden_path as E
        import check_payment_ledger_golden_path as P
        import check_ymd2ord_golden_path as Y
        for checker, lane_dir in ((E, EASTER3), (Y, ROOT / "scenarios" / "real_migration_ymd2ord"), (P, ROOT / "scenarios" / "real_migration_payment_ledger")):
            open_ids = I.open_row_ids(lane_dir)
            for row_id in open_ids:
                assert checker.EXPECTED_PRODUCER_CLASSES.get(f"decision_packet_{row_id}") == "content_identity", (
                    f"{lane_dir.name}: missing derived expectation for decision_packet_{row_id}"
                )

    def test_negative_packet_overclaim_detected_in_shared_crosscheck(self, tmp_path):
        from scripts.producer_edge_metadata import crosscheck_producer_metadata
        import check_payment_ledger_golden_path as P
        lane = copy_open_lane(tmp_path, "real_migration_payment_ledger", ("P6",))
        pack = load_pack(lane)
        for edge in packet_edges(pack):
            edge["producer_classification"] = "semantic_equality"
        variant = tmp_path / "pack.json"
        variant.write_text(json.dumps(pack))
        expected = {**P.EXPECTED_PRODUCER_CLASSES, "decision_packet_P6": "content_identity"}
        errors, _notes = crosscheck_producer_metadata(variant, expected)
        assert any("producer_overclaim" in e and "decision_packet" in e for e in errors)


@pytest.mark.parametrize("word", sorted(I.APPROVAL_SHAPED_VOCABULARY & {"approval", "correctness", "adequacy"}))
def test_negative_approval_vocabulary_in_surface_detected(word, tmp_path):
    lane_dir, pack = _mirror_with_pack(tmp_path)
    for edge in packet_edges(pack):
        edge["evidence_role"] = f"review_preparation_{word}"
    problems = validate(pack, lane_dir)
    assert any("approval-shaped vocabulary" in p or "evidence_role" in p for p in problems)


class TestPacketIdentityBinding:
    """mumei-demo#550: digest pinning establishes bytes; identity binding
    establishes which row/lane those bytes concern — copied packets must fail
    closed even with mechanically consistent digests."""

    def _copy_lane(self, tmp_path, lane_dir, name):
        import shutil
        dest = tmp_path / name
        shutil.copytree(lane_dir, dest)
        if name == "real_migration_ymd2ord":
            restore_open_rows(dest, ("R7", "R10"))
        else:
            _reinject_predecision_packet(dest)
        return dest

    def _realign_digest(self, lane_dir, row_id):
        packet_path = lane_dir / "decision_packets" / f"{row_id}.json"
        pack_path = lane_dir / "evidence" / "pack.json"
        pack = json.loads(pack_path.read_text())
        for edge in packet_edges(pack):
            if edge["id"] == f"decision_packet_{row_id}":
                edge["sha256"] = I.sha256_bytes(packet_path.read_bytes())
        return pack

    def test_negative_cross_lane_packet_copy_consistent_digest(self, tmp_path):
        """parent reproduction: easter3 R2 bytes copied over a ymd2ord packet,
        digest mechanically aligned — coverage is laundered unless identity-bound"""
        easter_bytes = (ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json").read_bytes()
        ymd_src = ROOT / "scenarios" / "real_migration_ymd2ord"
        lane_dir = self._copy_lane(tmp_path, ymd_src, "real_migration_ymd2ord")
        victim = sorted((lane_dir / "decision_packets").glob("*.json"))[0]
        victim_rid = victim.name[:-5]
        victim.write_bytes(easter_bytes)
        pack = self._realign_digest(lane_dir, victim_rid)
        problems = validate(pack, lane_dir)
        assert any("lane must be exactly" in p or "requirement_id must be exactly" in p for p in problems), problems

    def test_negative_same_lane_cross_row_copy_consistent_digest(self, tmp_path):
        ymd_src = ROOT / "scenarios" / "real_migration_ymd2ord"
        lane_dir = self._copy_lane(tmp_path, ymd_src, "real_migration_ymd2ord")
        packets = sorted((lane_dir / "decision_packets").glob("*.json"))
        assert len(packets) >= 2, "need two rows for a same-lane copy"
        donor, victim = packets[0], packets[1]
        victim_rid = victim.name[:-5]
        victim.write_bytes(donor.read_bytes())
        pack = self._realign_digest(lane_dir, victim_rid)
        problems = validate(pack, lane_dir)
        assert any("requirement_id must be exactly" in p for p in problems), problems

    def test_negative_missing_requirement_id(self, tmp_path):
        lane_dir = self._copy_lane(tmp_path, EASTER3, "real_migration_easter3")
        packet_path = lane_dir / "decision_packets" / "R2.json"
        packet = json.loads(packet_path.read_text())
        del packet["requirement_id"]
        packet_path.write_text(json.dumps(packet, indent=2))
        pack = self._realign_digest(lane_dir, "R2")
        problems = validate(pack, lane_dir)
        assert any("requirement_id must be exactly" in p for p in problems)

    def test_negative_missing_lane(self, tmp_path):
        lane_dir = self._copy_lane(tmp_path, EASTER3, "real_migration_easter3")
        packet_path = lane_dir / "decision_packets" / "R2.json"
        packet = json.loads(packet_path.read_text())
        del packet["lane"]
        packet_path.write_text(json.dumps(packet, indent=2))
        pack = self._realign_digest(lane_dir, "R2")
        problems = validate(pack, lane_dir)
        assert any("lane must be exactly" in p for p in problems)

    def test_negative_non_string_identity_fields(self, tmp_path):
        for field, value in (("requirement_id", ["R2"]), ("lane", 42)):
            # keep the canonical directory name so lane resolution is unaffected —
            # only the non-string identity field should fire
            parent = tmp_path / f"ns_{field}"
            parent.mkdir()
            lane_dir = self._copy_lane(parent, EASTER3, "real_migration_easter3")
            packet_path = lane_dir / "decision_packets" / "R2.json"
            packet = json.loads(packet_path.read_text())
            packet[field] = value
            packet_path.write_text(json.dumps(packet, indent=2))
            pack = self._realign_digest(lane_dir, "R2")
            problems = validate(pack, lane_dir)
            assert any(f"{field} must be exactly" in p or "must be exactly" in p for p in problems), (field, problems)

    def test_negative_mismatched_identity_consistent_digest(self, tmp_path):
        lane_dir = self._copy_lane(tmp_path, EASTER3, "real_migration_easter3")
        packet_path = lane_dir / "decision_packets" / "R2.json"
        packet = json.loads(packet_path.read_text())
        packet["requirement_id"] = "R999"
        packet_path.write_text(json.dumps(packet, indent=2))
        pack = self._realign_digest(lane_dir, "R2")
        problems = validate(pack, lane_dir)
        assert any("requirement_id must be exactly" in p for p in problems)

    def test_positive_committed_packets_identity_bound(self):
        for lane, lane_dir in I.LANES.items():
            entries, coverage = I.expected_packet_entries(lane, lane_dir)
            pack = json.loads((lane_dir / "evidence" / "pack.json").read_text())
            problems = coverage + I.validate_merged_pack(lane, lane_dir, pack, entries)
            assert not problems, f"{lane}: {problems}"
