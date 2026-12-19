"""Tests for the intent-traceability/v0 artifact builder and validator.

Negative-heavy: digest tampering, source contradictions, hidden remainder,
coverage inflation, stale artifacts, malformed shapes — all fail closed.
The artifact is never approval/correctness/adequacy evidence.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_intent_traceability as bit  # noqa: E402
from migration_decision_fixtures import copy_open_lane  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LANES = ("real_migration_payment_ledger", "real_migration_ymd2ord", "real_migration_easter3")


class TestBuildPositive:
    def test_all_lanes_build_established(self):
        for lane in LANES:
            art = bit.build(lane)
            assert art["status"] == "established", (lane, art.get("problems"))
            assert art["schema"] == bit.SCHEMA

    def test_rows_cover_every_requirement_exactly(self):
        for lane in LANES:
            art = bit.build(lane)
            reqs = json.loads((ROOT / "scenarios" / lane / "requirements.json").read_text())
            expected = sorted(r["id"] for r in reqs["requirements"])
            actual = sorted(r["requirement_id"] for r in art["rows"])
            assert actual == expected, lane

    def test_machine_status_mirrors_exactly(self):
        for lane in LANES:
            art = bit.build(lane)
            reqs = json.loads((ROOT / "scenarios" / lane / "requirements.json").read_text())
            expected = {r["id"]: r["status"] for r in reqs["requirements"]}
            for row in art["rows"]:
                assert row["machine_status"] == expected[row["requirement_id"]]

    def test_input_digests_match_current_bytes(self):
        import hashlib
        for lane in LANES:
            art = bit.build(lane)
            for name, entry in art["inputs"].items():
                actual = hashlib.sha256((ROOT / "scenarios" / lane / name).read_bytes()).hexdigest()
                assert entry["sha256"] == actual, (lane, name)


    def test_scoped_validation_shards_merge_complementary_coverage(self):
        art = bit.build("real_migration_ymd2ord")
        assert "spec_validation_after_epoch_refinement_reqlinked.json" in art["inputs"]
        assert "spec_validation_r7_adjacent_reqlinked.json" in art["inputs"]
        row = next(r for r in art["rows"] if r["requirement_id"] == "R7")
        assert row["validation"]["status"] == "established"
        assert row["validation"]["validation_rollup"] == "valid"

    def test_remainder_enumerated_never_hidden(self):
        art = bit.build("real_migration_payment_ledger")
        remainder = art["unformalized_remainder"]
        assert "P6" not in remainder["open_rows"]
        assert "L5" in remainder["open_rows"], "accept does not remove the unformalized modeling remainder"
        # P7/L6 left the open remainder via the 2026-12-05 decision accepts
        # (mumei-demo#583/#584)
        assert "P7" not in remainder["open_rows"]
        assert "L6" not in remainder["open_rows"]
        # rejected rows are scope exclusions, not open remainder
        assert "X1" not in remainder["open_rows"]
        # coverage honesty never claims 100%
        cov = art["coverage_honesty"]
        assert cov["formalized_rows"] < cov["total_rows"]

    def test_decision_packet_digest_bound(self, tmp_path, monkeypatch):
        import hashlib
        lane = "real_migration_ymd2ord"
        fixture = copy_open_lane(tmp_path, lane, ("R10",))
        monkeypatch.setattr(bit, "ROOT", tmp_path)
        art = bit.build(lane)
        row = next(r for r in art["rows"] if r["requirement_id"] == "R10")
        assert row["decision"]["packet_present"] is True
        actual = hashlib.sha256((fixture / "decision_packets" / "R10.json").read_bytes()).hexdigest()
        assert row["decision"]["packet_sha256"] == actual

    def test_consumed_packet_absent_post_decision(self):
        # R11 narrow_domain decision applied 2026-12-04 — the consumed packet
        # is retired; a decided row must never re-present a live packet
        art = bit.build("real_migration_ymd2ord")
        row = next(r for r in art["rows"] if r["requirement_id"] == "R11")
        assert row["decision"]["packet_present"] is False
        assert row["decision"]["packet_sha256"] is None

    def test_no_lane_without_packets_honest(self):
        art = bit.build("real_migration_easter3")
        for row in art["rows"]:
            assert row["decision"]["packet_present"] is False
            assert row["decision"]["packet_sha256"] is None

    def test_assumed_status_not_established_bucket(self):
        # easter3 carries 'assumed' rows — outside the canonical remainder
        # vocabulary, they classify as not_established with exact status kept
        art = bit.build("real_migration_easter3")
        assumed = [r for r in art["rows"] if r["machine_status"] == "assumed"]
        if assumed:
            for row in assumed:
                assert row["remainder_classification"] == "not_established"

    def test_no_promotion_vocabulary(self):
        art = bit.build("real_migration_payment_ledger")
        blob = json.dumps(art).lower()
        assert "never approval" in blob or "never a decision" in blob
        # machine_status is never a human/business status
        assert "machine classification state" in blob


class TestValidatePositive:
    def test_self_validate_all_lanes(self):
        for lane in LANES:
            assert bit.validate_artifact(bit.build(lane), lane) == [], lane


class TestValidateNegative:
    def _valid(self, lane="real_migration_payment_ledger"):
        return bit.build(lane)

    def test_tampered_input_digest_fails(self):
        art = self._valid()
        first = sorted(art["inputs"])[0]
        art["inputs"][first]["sha256"] = "0" * 64
        problems = bit.validate_artifact(art, "real_migration_payment_ledger")
        assert any("digest mismatch" in p for p in problems)

    def test_wrong_schema_fails(self):
        art = self._valid()
        art["schema"] = "mumei-demo.intent-traceability/v9"
        assert bit.validate_artifact(art, "real_migration_payment_ledger")

    def test_missing_rows_fails(self):
        art = self._valid()
        art["rows"] = []
        assert bit.validate_artifact(art, "real_migration_payment_ledger")

    def test_hidden_remainder_fails(self):
        art = self._valid()
        # attacker drops an open row from the remainder enumeration
        rem = art["unformalized_remainder"]["by_classification"]
        for key in list(rem):
            if rem[key]:
                rem[key] = rem[key][1:]
                break
        problems = bit.validate_artifact(art, "real_migration_payment_ledger")
        assert any("partition" in p or "rebuild" in p for p in problems)

    def test_coverage_inflation_fails(self):
        art = self._valid()
        # attacker flips an accepted but unformalized row to formalized
        row = next(r for r in art["rows"] if r["requirement_id"] == "L5")
        assert row["machine_status"] == "unformalized"
        row["machine_status"] = "formalized"
        row["remainder_classification"] = "formalized"
        problems = bit.validate_artifact(art, "real_migration_payment_ledger")
        assert problems

    def test_stale_row_content_fails(self):
        art = self._valid()
        art["rows"][0]["linked_clauses"] = []
        problems = bit.validate_artifact(art, "real_migration_payment_ledger")
        if art["rows"][0]["traceability_link"] == "established":
            assert any("rebuild" in p or "stale" in p for p in problems)

    def test_lane_mismatch_fails(self):
        art = self._valid()
        problems = bit.validate_artifact(art, "real_migration_ymd2ord")
        assert any("lane" in p for p in problems)

    def test_not_established_artifact_invalid(self):
        art = {"schema": bit.SCHEMA, "status": "not_established", "problems": ["x"]}
        assert bit.validate_artifact(art, "real_migration_payment_ledger")

    def test_non_object_fails(self):
        assert bit.validate_artifact([1, 2], "real_migration_payment_ledger")

    def test_missing_required_keys_fail(self):
        art = self._valid()
        del art["unformalized_remainder"]
        assert bit.validate_artifact(art, "real_migration_payment_ledger")


class TestBuilderNegative:
    def test_unknown_lane_not_established(self):
        art = bit.build("no_such_lane")
        assert art["status"] == "not_established"

    def test_output_inside_lane_refused(self, tmp_path):
        lane_dir = ROOT / "scenarios" / "real_migration_payment_ledger"
        rc = bit.main(["--lane", "real_migration_payment_ledger", "--output", str(lane_dir / "intent_traceability.json")])
        assert rc == 1
        assert not (lane_dir / "intent_traceability.json").exists()

    def _copy_lane(self, tmp_path, monkeypatch, lane="real_migration_payment_ledger"):
        import shutil
        fake_root = tmp_path / "root"
        dest = fake_root / "scenarios" / lane
        dest.parent.mkdir(parents=True)
        shutil.copytree(ROOT / "scenarios" / lane, dest)
        monkeypatch.setattr(bit, "ROOT", fake_root)
        return dest

    def test_contradiction_trace_status_fails_closed(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        trace = json.loads((dest / "agent_traceability.json").read_text())
        # pick a status guaranteed to contradict requirements.json — decision-state-independent:
        # a decided row may legitimately be formalized, so never hard-code the contradiction value
        reqs = json.loads((dest / "requirements.json").read_text())
        true_status = {r["id"]: r["status"] for r in reqs["requirements"]}[trace["requirements"][0]["requirement_id"].replace("REQ-", "")]
        contradictions = [s for s in ("rejected", "unformalized", "needs_review") if s != true_status]
        trace["requirements"][0]["status"] = contradictions[0]  # contradict requirements.json
        (dest / "agent_traceability.json").write_text(json.dumps(trace, indent=2))
        art = bit.build("real_migration_payment_ledger")
        assert art["status"] == "not_established"
        assert any("contradicts" in p for p in art["problems"])

    def test_contradiction_atom_linkage_fails_closed(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        val_name = "spec_validation_current_reqlinked.json"
        val = json.loads((dest / val_name).read_text())
        # force validation atoms to contradict traceability clause atoms
        entry = next(e for e in val["requirements"] if e.get("linked_atoms"))
        entry["linked_atoms"] = ["ghost_atom"]
        (dest / val_name).write_text(json.dumps(val, indent=2))
        art = bit.build("real_migration_payment_ledger")
        assert art["status"] == "not_established"
        assert any("contradict" in p for p in art["problems"])

    def test_missing_readiness_fails_closed(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        (dest / "readiness_report.json").unlink()
        art = bit.build("real_migration_payment_ledger")
        assert art["status"] == "not_established"
        assert any("readiness" in p for p in art["problems"])

    def test_missing_validation_doc_degrades_honestly(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        (dest / "spec_validation_current_reqlinked.json").unlink()
        art = bit.build("real_migration_payment_ledger")
        # validation linkage degrades to not_established per row — never fabricated,
        # but the artifact itself still establishes when nothing contradicts
        assert art["status"] == "established"
        for row in art["rows"]:
            assert row["validation"]["status"] == "not_established"

    def test_multiple_validation_docs_fail_closed(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        src = dest / "spec_validation_current_reqlinked.json"
        (dest / "spec_validation_copy_reqlinked.json").write_text(src.read_text())
        art = bit.build("real_migration_payment_ledger")
        assert art["status"] == "not_established"
        assert any("ambiguous" in p or "multiple" in p for p in art["problems"])


    def test_undisclosed_disjoint_validation_doc_fail_closed(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        src = dest / "spec_validation_current_reqlinked.json"
        doc = json.loads(src.read_text())
        for index, entry in enumerate(doc.get("requirements", [])):
            entry["requirement_id"] = f"REQ-UNDISCLOSED-{index}"
        (dest / "spec_validation_unknown_reqlinked.json").write_text(json.dumps(doc, indent=2))
        art = bit.build("real_migration_payment_ledger")
        assert art["status"] == "not_established"
        assert any("primary/undisclosed" in p for p in art["problems"])


    def test_disclosed_shard_name_is_lane_scoped(self, tmp_path, monkeypatch):
        dest = self._copy_lane(tmp_path, monkeypatch)
        source = ROOT / "scenarios" / "real_migration_ymd2ord" / "spec_validation_r7_adjacent_reqlinked.json"
        (dest / "spec_validation_r7_adjacent_reqlinked.json").write_text(source.read_text())
        art = bit.build("real_migration_payment_ledger")
        assert art["status"] == "not_established"
        assert any("primary/undisclosed" in p for p in art["problems"])


class TestCliSurface:
    def test_cli_build_stdout(self, capsys):
        rc = bit.main(["--lane", "real_migration_payment_ledger"])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["schema"] == bit.SCHEMA

    def test_cli_validate_roundtrip(self, tmp_path, capsys):
        art = bit.build("real_migration_payment_ledger")
        p = tmp_path / "art.json"
        p.write_text(json.dumps(art))
        rc = bit.main(["--lane", "real_migration_payment_ledger", "--validate", str(p)])
        assert rc == 0
        assert json.loads(capsys.readouterr().out)["status"] == "valid"

    def test_cli_validate_tampered_roundtrip(self, tmp_path, capsys):
        art = bit.build("real_migration_payment_ledger")
        # tamper to any canonical status different from the honest one — never hard-code,
        # since a decided row may legitimately be formalized already
        honest = art["rows"][0]["machine_status"]
        art["rows"][0]["machine_status"] = next(s for s in ("rejected", "unformalized", "needs_review") if s != honest)
        p = tmp_path / "art.json"
        p.write_text(json.dumps(art))
        rc = bit.main(["--lane", "real_migration_payment_ledger", "--validate", str(p)])
        assert rc == 1
