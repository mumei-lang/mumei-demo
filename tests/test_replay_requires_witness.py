"""Negative-heavy tests for the pinned replay-witness evaluator.

The evaluator is requires-region non-emptiness scaffolding ONLY — it must never
claim correctness, adequacy, detection, separation, resolution, or semantic
equivalence, must be outcome-blind, and must fail closed on every ambiguity.
"""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import replay_requires_witness as rw  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "rehearsal" / "replay-witness"


def _mumei():
    if os.environ.get("MUMEI_BIN"):
        return os.environ["MUMEI_BIN"]
    for b in ("debug", "release"):
        c = ROOT.parent / "mumei" / "target" / b / "mumei"
        if c.is_file():
            return str(c)
    return None


MUMEI = _mumei()
needs_mumei = pytest.mark.skipif(MUMEI is None, reason="mumei binary unavailable")


def _candidate(name):
    return json.loads((FIXTURES / f"{name}.candidate.json").read_text())


def _fake_verifier(tmp_path, payload):
    script = tmp_path / "fake-mumei.sh"
    body = json.dumps(payload)
    script.write_text("#!/bin/sh\ncat <<'FAKEEOF'\n" + body + "\nFAKEEOF\n")
    script.chmod(0o755)
    return str(script)


@needs_mumei
class TestPositivePath:
    def test_nonempty_fixture_verdict(self):
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), MUMEI)
        assert art["verdict"] == "nonempty_witness_replayed"
        assert art["boundary"] == rw.BOUNDARY
        assert art["replay"]["consistent"] is True
        assert art["witness_sha256"]
        assert art["control_spec_sha256"]

    def test_bool_fixture_nonempty(self):
        art = rw.evaluate_replay_witness(_candidate("bool-fixture"), MUMEI)
        assert art["verdict"] == "nonempty_witness_replayed",             "bool parameters are core iteration-2 fragment — real-binary witness must replay"
        assert art["replay"]["consistent"] is True

    def test_division_modulo_fixture_nonempty(self):
        art = rw.evaluate_replay_witness(_candidate("division-fixture"), MUMEI)
        assert art["verdict"] == "nonempty_witness_replayed", "truncating division/modulo requires must replay consistently for a solver witness"

    def test_plan_digest_binding_recorded(self):
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), MUMEI, plan_digest="abc123")
        assert art["plan_digest"] == "abc123"


@needs_mumei
class TestFailClosedPaths:
    def test_unsat_requires_not_established(self):
        art = rw.evaluate_replay_witness(_candidate("unsat-requires"), MUMEI)
        assert art["verdict"] == "not_established"
        assert "never a success signal" in art["reason"]
        assert "witness" not in art.get("replay", {}), "no witness may exist for an unsat region"

    def test_witness_absence_never_promoted(self):
        art = rw.evaluate_replay_witness(_candidate("unsat-requires"), MUMEI)
        assert art["verdict"] != "nonempty_witness_replayed", "control failure/witness absence must never promote to any positive claim"


class TestFakeVerifierNegative:
    def test_old_binary_surface_absent_not_established(self, tmp_path):
        """a verifier failing ensures_unsat without any witness keys = old binary —
        explicit not_established, never a silent skip."""
        fake = _fake_verifier(tmp_path, {"failure_type": "ensures_unsat", "exit_code": 1})
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), fake)
        assert art["verdict"] == "not_established"
        assert "witness surface absent" in art["reason"] or "never a success signal" in art["reason"]

    def test_inconsistent_witness_inconsistent(self, tmp_path):
        """a producer witness contradicting the requires expression must classify
        witness_inconsistent — replay, never producer trust."""
        payload = {
            "failure_type": "ensures_unsat",
            "requires_witness": {"amount_cents": "99999999999", "recipient_count": "0"},
            "requires_witness_provenance": {
                "complete": True,
                "values": {
                    "amount_cents": {"status": "raised", "lowering": "int", "source_type": "i64"},
                    "recipient_count": {"status": "raised", "lowering": "int", "source_type": "i64"},
                },
            },
            "requires_witness_boundary": "requires-region non-emptiness scaffolding only — not correctness, adequacy, detection, separation, or semantic equivalence evidence"
        }
        fake = _fake_verifier(tmp_path, payload)
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), fake)
        assert art["verdict"] == "witness_inconsistent", "witness violating requires (amount <= 1e9, count > 0) must be witness_inconsistent by replay"
        assert art["replay"]["consistent"] is False

    def test_incomplete_provenance_not_established(self, tmp_path):
        payload = {
            "failure_type": "ensures_unsat",
            "requires_witness": {"amount_cents": "5", "recipient_count": "1"},
            "requires_witness_provenance": {"complete": False, "values": {}},
            "requires_witness_boundary": "requires-region non-emptiness scaffolding only — not correctness, adequacy, detection, separation, or semantic equivalence evidence"
        }
        fake = _fake_verifier(tmp_path, payload)
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), fake)
        assert art["verdict"] == "not_established"
        assert "provenance incomplete" in art["reason"]

    def test_unparseable_verifier_output_not_established(self, tmp_path):
        script = tmp_path / "garbage.sh"
        script.write_text("#!/bin/sh\necho 'not json at all'\n")
        script.chmod(0o755)
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), str(script))
        assert art["verdict"] == "not_established"
        assert "unparseable" in art["reason"]

    def test_missing_binary_not_established(self):
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), "/nonexistent/mumei-binary")
        assert art["verdict"] == "not_established"
        assert "failed to run" in art["reason"]

    def test_witness_with_non_raised_status_unknown(self, tmp_path):
        payload = {
            "failure_type": "ensures_unsat",
            "requires_witness": {"amount_cents": "5", "recipient_count": "1"},
            "requires_witness_provenance": {
                "complete": True,
                "values": {
                    "amount_cents": {"status": "raised", "lowering": "int", "source_type": "i64"},
                    "recipient_count": {"status": "approximate", "lowering": "int", "source_type": "i64"},
                },
            },
            "requires_witness_boundary": "requires-region non-emptiness scaffolding only — not correctness, adequacy, detection, separation, or semantic equivalence evidence"
        }
        fake = _fake_verifier(tmp_path, payload)
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), fake)
        assert art["verdict"] == "unknown"
        assert "non-raised" in art["reason"]


class TestBoundedFragment:
    def test_unsupported_syntax_unknown(self):
        r = rw.replay_witness_values("a in [1, 2, 3]", {"a": "1"}, {"a": "i64"})
        assert r["consistent"] is None
        assert r["unsupported"]

    def test_unsupported_type_unknown(self):
        r = rw.replay_witness_values("a > 0", {"a": "5"}, {"a": "string"})
        assert r["consistent"] is None
        assert any("type" in p for p in r["unsupported"])

    def test_non_integer_witness_string_unsupported(self):
        r = rw.replay_witness_values("a > 0", {"a": "3.5"}, {"a": "i64"})
        assert r["consistent"] is None

    def test_result_identifier_unsupported(self):
        r = rw.replay_witness_values("result > 0 && a > 0", {"a": "1"}, {"a": "i64"})
        assert r["consistent"] is None

    def test_missing_witness_var_unsupported(self):
        r = rw.replay_witness_values("a > 0 && b > 0", {"a": "1"}, {"a": "i64", "b": "i64"})
        assert r["consistent"] is None

    def test_division_by_zero_replay_unknown(self):
        r = rw.replay_witness_values("x / y > 0", {"x": "1", "y": "0"}, {"x": "i64", "y": "i64"})
        assert r["consistent"] is None
        assert r.get("unknown")

    def test_truncating_division_semantics(self):
        # mumei integer division truncates toward zero: -7/3 == -2, not -3
        r = rw.replay_witness_values("x / y == 0 - 2", {"x": "-7", "y": "3"}, {"x": "i64", "y": "i64"})
        assert r["consistent"] is True
        r2 = rw.replay_witness_values("x / y == 0 - 3", {"x": "-7", "y": "3"}, {"x": "i64", "y": "i64"})
        assert r2["consistent"] is False, "floor division semantics would be a replay divergence"

    def test_modulo_sign_semantics(self):
        # rust-style remainder: -7 % 3 == -1
        r = rw.replay_witness_values("x % y == 0 - 1", {"x": "-7", "y": "3"}, {"x": "i64", "y": "i64"})
        assert r["consistent"] is True

    def test_boolean_combinators(self):
        r = rw.replay_witness_values("(a > 0 || b > 0) && !(a < 0)", {"a": "1", "b": "0"}, {"a": "i64", "b": "i64"})
        assert r["consistent"] is True

    def test_bool_witness_replay(self):
        r = rw.replay_witness_values("flag == true && x > 0", {"flag": "true", "x": "1"}, {"flag": "bool", "x": "i64"})
        assert r["consistent"] is True
        r = rw.replay_witness_values("flag == true", {"flag": "false"}, {"flag": "bool"})
        assert r["consistent"] is False

    def test_bool_connectives_replay(self):
        r = rw.replay_witness_values("(flag || other) && !other", {"flag": "true", "other": "false"}, {"flag": "bool", "other": "bool"})
        assert r["consistent"] is True

    def test_malformed_bool_witness_unknown(self):
        for bad in ("True", "1", "0", "yes", "", 1):
            r = rw.replay_witness_values("flag == true", {"flag": bad}, {"flag": "bool"})
            assert r["consistent"] is None, f"malformed bool witness {bad!r} must be unsupported"
            assert r["unsupported"]

    def test_bool_arithmetic_unsupported(self):
        r = rw.replay_witness_values("flag + 1 > 0", {"flag": "true"}, {"flag": "bool"})
        assert r["consistent"] is None, "arithmetic on booleans stays outside the fragment"

    def test_mixed_bool_int_equality_unsupported(self):
        r = rw.replay_witness_values("flag == x", {"flag": "true", "x": "1"}, {"flag": "bool", "x": "i64"})
        assert r["consistent"] is None, "python True==1 conflation must never leak into replay semantics"

    def test_comparison_operators(self):
        for expr, expect in [("a == 5", True), ("a != 5", False), ("a <= 5", True), ("a >= 6", False), ("a < 6", True), ("a > 4", True)]:
            r = rw.replay_witness_values(expr, {"a": "5"}, {"a": "i64"})
            assert r["consistent"] is expect, expr

    def test_parenthesized_precedence(self):
        r = rw.replay_witness_values("(a + b) * 2 == 10", {"a": "2", "b": "3"}, {"a": "i64", "b": "i64"})
        assert r["consistent"] is True


class TestOutcomeBlindAndVocabulary:
    def test_evaluator_signature_outcome_blind(self):
        """structural: the evaluator must take candidate bytes + binary + optional
        plan digest only — no measurement outcome/report inputs exist."""
        import inspect
        params = set(inspect.signature(rw.evaluate_replay_witness).parameters)
        assert params == {"candidate", "mumei_bin", "plan_digest"}
        src = inspect.getsource(rw.evaluate_replay_witness)
        # no measurement-outcome artifact may be opened or parsed: scan for access
        # patterns, not the honest disclosure string that mentions the non-claim
        assert "measurement_report" not in src
        assert "outcome_report" not in src
        assert "read_text" not in src and "open(" not in src, "the evaluator reads no files — inputs are candidate bytes in memory only"

    def test_boundary_exact_and_nonclaims(self):
        assert "never correctness, adequacy" in rw.BOUNDARY
        assert "resolution" in rw.BOUNDARY, "the resolution non-claim must be pinned verbatim"
        assert "never promoted to resolution" in rw.BOUNDARY

    def test_no_positive_claims_in_nonempty_reason(self):
        if MUMEI is None:
            pytest.skip("mumei binary unavailable")
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), MUMEI)
        assert art["verdict"] == "nonempty_witness_replayed"
        # even a nonempty_witness_replayed verdict must carry only the scaffolding claim
        assert "never resolution, adequacy" in art["reason"]
        assert "separation" not in art["reason"] or "never" in art["reason"]


class TestVocabularyDisjointness:
    def test_verdict_vocabulary_never_collides_with_admission(self):
        """structural pin: `retained`/`excluded` are the iteration-2 admission
        validator's pinned BASELINE defect witness retention vocabulary — this
        evaluator must never emit them, or vacuity scaffolding would launder
        into baseline-witness retention claims."""
        assert rw.VERDICT_VOCABULARY == {"nonempty_witness_replayed", "witness_inconsistent", "unknown", "not_established"}
        assert rw.VERDICT_VOCABULARY.isdisjoint(rw.ADMISSION_ONLY_VOCABULARY)
        assert rw.ADMISSION_ONLY_VOCABULARY == {"retained", "excluded"}

    def test_machinery_source_never_emits_admission_verdicts(self):
        import inspect
        src = inspect.getsource(rw.evaluate_replay_witness)
        assert '"retained"' not in src and '"excluded"' not in src,             "the evaluator body must never construct admission-vocabulary verdicts"

    def test_no_admission_connection_exists(self):
        """the admission_diagnostic mapping was removed: requires-region
        non-emptiness scaffolding must NEVER map to baseline-witness retention.
        baseline defect witness retention evaluation is a separate unimplemented lane."""
        assert not hasattr(rw, "admission_witness_diagnostic"),             "semantic laundering vector — the connection must stay deleted"

    def test_validator_vocabulary_is_baseline_witness_only(self):
        """pin the semantics the orchestrator requires: the admission validator's
        retained/excluded mean pinned baseline replay witness retention, nothing else."""
        import validate_iteration2_evaluation_plan as vp
        doc = (ROOT / "docs" / "analysis" / "2026-12-04-iteration2-evaluation-plan-freeze.md").read_text()
        assert "pinned baseline replay witness" in doc
        assert vp.WITNESS_STATUSES == {"retained", "excluded", "unknown"}

    def test_missing_boundary_text_not_established(self, tmp_path):
        """producer wording is never trusted implicitly: witness without the
        scaffolding non-claim boundary fails closed."""
        payload = {
            "failure_type": "ensures_unsat",
            "requires_witness": {"amount_cents": "5", "recipient_count": "1"},
            "requires_witness_provenance": {
                "complete": True,
                "values": {
                    "amount_cents": {"status": "raised", "lowering": "int", "source_type": "i64"},
                    "recipient_count": {"status": "raised", "lowering": "int", "source_type": "i64"},
                },
            },
        }
        fake = _fake_verifier(tmp_path, payload)
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), fake)
        assert art["verdict"] == "not_established"
        assert "boundary" in art["reason"]

    def test_non_scaffolding_boundary_text_not_established(self, tmp_path):
        payload = {
            "failure_type": "ensures_unsat",
            "requires_witness": {"amount_cents": "5", "recipient_count": "1"},
            "requires_witness_provenance": {
                "complete": True,
                "values": {
                    "amount_cents": {"status": "raised", "lowering": "int", "source_type": "i64"},
                    "recipient_count": {"status": "raised", "lowering": "int", "source_type": "i64"},
                },
            },
            "requires_witness_boundary": "this witness proves correctness",
        }
        fake = _fake_verifier(tmp_path, payload)
        art = rw.evaluate_replay_witness(_candidate("nonempty-fixture"), fake)
        assert art["verdict"] == "not_established", "a boundary lacking the scaffolding non-claim shape must fail closed"


class TestFixtureHonesty:
    def test_fixtures_explicitly_synthetic(self):
        for f in FIXTURES.glob("*.candidate.json"):
            c = json.loads(f.read_text())
            assert c["provenance"]["explicitly_synthetic"] is True
            assert "never a real candidate" in c["provenance"]["note"] or "synthetic" in c["provenance"]["note"]

    def test_control_spec_shape(self):
        c = _candidate("nonempty-fixture")
        spec = rw.build_control_spec(c)
        assert "ensures: false;" in spec
        assert c["requires"] in spec, "control requires must be the candidate requires verbatim"
        assert f"atom control_{c['atom']}" in spec
