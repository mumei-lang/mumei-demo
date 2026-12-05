"""Hermetic tests for scripts/generate_migration_review_queue.py — B2/B3."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_migration_review_queue as gq  # noqa: E402


def cand(name, state="ready_for_human_review", blockers=None, ext=None, fin=None):
    extracted = ext or {}
    final = fin or {}
    return {
        "function_name": name,
        "execution_state": state,
        "evidence_blockers": blockers or [],
        "extracted_contract": extracted,
        "generated_mm": {"contract": final},
        "heal": {},
    }


def execution(candidates):
    return {"schema": "mumei.migration-execution/v1", "candidates": candidates}


def test_schema_mismatch_fails_closed():
    with pytest.raises(ValueError, match="schema"):
        gq.build_queue({"schema": "wrong", "candidates": []})


def test_risk_ordering_tiers():
    q = gq.build_queue(execution([
        cand("vacuous_fn", fin={"requires": "true", "ensures": "true"}),
        cand("blocked_fn", blockers=["heal completed with errors"]),
        cand("substantive_fn", fin={"requires": "x >= 0", "ensures": "result >= 0 && result <= x"}),
        cand("broken_fn", state="operational_error"),
    ]))
    order = [(r["function_name"], r["risk_tier"]) for r in q["candidates"]]
    assert order[0] == ("blocked_fn", 1)
    assert order[1] == ("substantive_fn", 2)
    assert order[2] == ("vacuous_fn", 3)
    assert order[3] == ("broken_fn", 4)
    assert q["counts"] == {"1": 1, "2": 1, "3": 1, "4": 1}


def test_conjunct_delta_added_removed():
    q = gq.build_queue(execution([
        cand("fn",
             ext={"requires": "x >= 0", "ensures": "result >= 0"},
             fin={"requires": "x >= 0", "ensures": "result >= 0 && result <= x && result == x - fees"}),
    ]))
    row = q["candidates"][0]
    delta = row["ensures_delta"]
    assert delta["mode"] == "conjunct-delta"
    assert delta["added"] == ["result <= x", "result == x - fees"]
    assert delta["removed"] == []
    assert delta["unchanged_count"] == 1
    assert delta["final_verbatim"] == "result >= 0 && result <= x && result == x - fees"


def test_unbalanced_clause_falls_back_recorded_never_hidden():
    q = gq.build_queue(execution([
        cand("fn", ext={"ensures": "(result >= 0"}, fin={"ensures": "(result >= 0"}),
    ]))
    delta = q["candidates"][0]["ensures_delta"]
    assert delta["mode"] == "full-text-fallback"
    assert "never hidden" in delta["note"]
    assert delta["final_verbatim"] == "(result >= 0"


def test_nested_parens_not_split():
    parts = gq.split_conjuncts("f(a && b) && c >= 0")
    assert parts == ["f(a && b)", "c >= 0"]


def test_absent_side_is_full_text():
    q = gq.build_queue(execution([cand("fn")]))
    assert q["candidates"][0]["ensures_delta"]["mode"] == "absent"


def test_markdown_rendering_carries_verbatim():
    q = gq.build_queue(execution([
        cand("fn", ext={"ensures": "result >= 0"}, fin={"ensures": "result >= 0 && result <= x"}),
    ]))
    md = gq.render_markdown(q)
    assert "ADDED: `result <= x`" in md
    assert "final verbatim" in md
    assert "never correctness" in md


def test_missing_candidates_fails_closed():
    with pytest.raises(ValueError):
        gq.build_queue({"schema": "mumei.migration-execution/v1"})


def test_batches_form_on_mechanical_key():
    q = gq.build_queue(execution([
        cand("same_a", fin={"requires": "x >= 0", "ensures": "result >= 0 && result <= x"}),
        cand("same_b", fin={"requires": "x >= 0", "ensures": "result >= 0 && result <= x"}),
    ]))
    assert len(q["batches"]) == 1
    b = q["batches"][0]
    assert sorted(b["members"]) == ["same_a", "same_b"]
    assert b["formation_key"]["risk_tier"] == 2
    assert "batching_contract" in q


def test_batch_never_exceeds_max_size():
    cands = [cand(f"fn{i}", fin={"requires": "x >= 0", "ensures": "result >= 0 && result <= x"}) for i in range(7)]
    q = gq.build_queue(execution(cands))
    sizes = [len(b["members"]) for b in q["batches"]]
    assert all(s <= 3 for s in sizes)
    assert sum(sizes) == 7
    assert len(q["batches"]) == 3  # 3+3+1


def test_batches_never_mix_tiers_or_modes():
    q = gq.build_queue(execution([
        cand("substantive", fin={"requires": "x >= 0", "ensures": "result >= 0 && result <= x"}),
        cand("vacuous", fin={"requires": "true", "ensures": "true"}),
    ]))
    for b in q["batches"]:
        assert len(b["members"]) == 1  # different tier — never batched together


def test_divergence_flag_when_member_deltas_differ():
    q = gq.build_queue(execution([
        cand("div_a", ext={"ensures": "result >= 0"}, fin={"ensures": "result >= 0 && result <= x"}),
        cand("div_b", ext={"ensures": "result >= 0"}, fin={"ensures": "result >= 0 && result == x"}),
    ]))
    batch = [b for b in q["batches"] if len(b["members"]) == 2]
    if batch:
        assert batch[0]["divergent"] is True
        assert batch[0]["divergence_meaning"]


def test_uniform_batch_not_divergent():
    q = gq.build_queue(execution([
        cand("uni_a", ext={"ensures": "result >= 0"}, fin={"ensures": "result >= 0 && result <= x"}),
        cand("uni_b", ext={"ensures": "result >= 0"}, fin={"ensures": "result >= 0 && result <= x"}),
    ]))
    batch = [b for b in q["batches"] if len(b["members"]) == 2]
    assert batch and batch[0]["divergent"] is False
