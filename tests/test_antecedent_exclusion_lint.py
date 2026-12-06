"""Tests for the antecedent-exclusion lint machinery and its pinned evaluation artifact."""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lint_ensures_antecedent_exclusion as lint_mod  # noqa: E402


def test_parser_handles_full_precedence_ladder():
    node = lint_mod.parse("(a > 0 && b <= 3) => (result.ok && result.x == a + b * 2)")
    assert node[0] == "=>"


def test_parser_right_associative_implication():
    node = lint_mod.parse("a => b => c")
    assert node[0] == "=>"
    assert node[2][0] == "=>"


def test_tokenize_negative_literal_expression():
    node = lint_mod.parse("stock >= (0 - 2147483648)")
    assert node[0] == ">="


def test_total_exclusion_shape_py04_d10():
    res = lint_mod.analyze_contract("true", "(ttl_seconds > 0) => (result.ok && result.expires_at == now + ttl_seconds)")
    assert res["verdict"] == "total_exclusion"
    assert len(res["findings"]) == 1


def test_param_param_guard_detected():
    res = lint_mod.analyze_contract("true", "(rpt >= paid) => result.ok")
    assert res["verdict"] == "total_exclusion"


def test_output_conditional_is_not_input_exclusion():
    res = lint_mod.analyze_contract("true", "result.ok => result.stock >= stock")
    assert res["verdict"] == "clean"


def test_unconditional_positive_is_clean():
    res = lint_mod.analyze_contract("true", "result.ok && result.count == n")
    assert res["verdict"] == "clean"


def test_entailed_guard_is_redundant_not_finding():
    res = lint_mod.analyze_contract("packs > 0 && stock >= 0", "(packs > 0) => result.ok")
    assert res["verdict"] == "clean"


def test_rejection_specification_mitigates():
    res = lint_mod.analyze_contract(
        "true",
        "(qty > 0) => result.ok && (qty == 0) => !result.ok",
    )
    assert res["verdict"] == "clean"
    assert res["unmitigated_excluding_guards"] == 0


def test_mixed_unconditional_positive_yields_partial_or_clean():
    res = lint_mod.analyze_contract(
        "true",
        "(qty > 0) => (result.ok && result.total == qty) && result.ok => result.total >= 0",
    )
    # positive correctness is guarded, but output-conditional coverage exists:
    # mitigation applies, no unmitigated guards
    assert res["unmitigated_excluding_guards"] == 0


def test_parse_error_is_honest_verdict():
    res = lint_mod.analyze_contract("true", "result.x ??? something")
    assert res["verdict"] == "parse_error"


def test_syntactic_entailment_over_fire_boundary_documented():
    # requires x > 0 semantically entails x >= 1 over ints but not syntactically —
    # lint over-fires conservatively (documented boundary)
    res = lint_mod.analyze_contract("x > 0", "(x >= 1) => result.ok")
    assert len(res["findings"]) == 1


def test_evaluation_artifact_schema_and_pins():
    artifact = json.loads((REPO_ROOT / "docs/analysis/evidence/antecedent-exclusion-lint-evaluation.json").read_text(encoding="utf-8"))
    assert artifact["schema"] == "mumei-demo/antecedent-exclusion-lint-evaluation@1"
    assert len(artifact["input_pins"]) == 20
    for path, pin in artifact["input_pins"].items():
        raw = (REPO_ROOT / path).read_bytes()
        import hashlib
        assert hashlib.sha256(raw).hexdigest() == pin["sha256"], path
        assert len(raw) == pin["bytes"]


def test_evaluation_artifact_covers_both_corpora_all_rounds():
    artifact = json.loads((REPO_ROOT / "docs/analysis/evidence/antecedent-exclusion-lint-evaluation.json").read_text(encoding="utf-8"))
    names = set(artifact["artifacts"])
    for corpus in ("initial", "replication"):
        for rnd in range(1, 6):
            for arm in ("armA", "armB"):
                assert f"{corpus}/round{rnd}-{arm}" in names


def test_lint_reproduces_pinned_verdicts():
    """The lint is deterministic: re-evaluating one pinned artifact reproduces
    the committed evaluation output exactly for that artifact."""
    artifact = json.loads((REPO_ROOT / "docs/analysis/evidence/antecedent-exclusion-lint-evaluation.json").read_text(encoding="utf-8"))
    res = lint_mod.evaluate_artifact(REPO_ROOT / "docs/analysis/evidence/multiround-replication/round3-armB.json")
    assert res["cases"] == artifact["artifacts"]["replication/round3-armB"]["cases"]


def test_known_residual_fa_detection_pattern():
    """PY04-D10 and SOL03-D02 are detected as total_exclusion in their fa rounds
    of replication armB; PY03-D05 rounds 1/2/4 are structurally blind (documented)."""
    artifact = json.loads((REPO_ROOT / "docs/analysis/evidence/antecedent-exclusion-lint-evaluation.json").read_text(encoding="utf-8"))
    r3 = {c["case_id"]: c for c in artifact["artifacts"]["replication/round3-armB"]["cases"]}
    assert r3["PY04-D10"]["verdict"] == "total_exclusion"
    assert r3["SOL03-D02"]["verdict"] == "total_exclusion"
    r5 = {c["case_id"]: c for c in artifact["artifacts"]["replication/round5-armB"]["cases"]}
    assert r5["PY03-D05"]["verdict"] == "total_exclusion"


def test_per_case_matrix_artifact_pin_and_corrected_stats():
    """Correction-1 regression pins: the consumer-recheck-corrected statistics
    (mumei-audit-consumer-pilot#349) must match the matrix artifact."""
    import hashlib
    matrix_path = REPO_ROOT / "docs/analysis/evidence/antecedent-exclusion-lint-per-case-matrix.json"
    raw = matrix_path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "77613aea58b4f29b4c730939cf704d6f3d058aa10239068f4755d1a7e7f23dde"
    matrix = json.loads(raw)
    cases = matrix["cases"]
    for target, fa_total, fa_det in (("SOL03-D02", 14, 9), ("PY03-D05", 19, 3), ("PY04-D10", 12, 12)):
        rows = [v for v in cases[target].values() if v["label"] == "false_acceptance"]
        det = [v for v in rows if v["verdict"] == "total_exclusion"]
        assert len(rows) == fa_total, target
        assert len(det) == fa_det, target
    # corrected fire-rate range pins
    artifact = json.loads((REPO_ROOT / "docs/analysis/evidence/antecedent-exclusion-lint-evaluation.json").read_text(encoding="utf-8"))
    rates = [100 * len(s["both_right_fired"]) / s["both_right_total"] for s in artifact["summary"].values()]
    assert 20.0 <= min(rates) < 21.0
    assert 31.0 <= max(rates) < 32.0
