"""Unit tests for the arithmetic-encoding risk check (exploratory)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_ensures_arithmetic_encoding as ae  # noqa: E402


def test_nonlinear_variable_multiplication_flagged():
    rep = ae.encoding_report("0 <= row * cols && row * cols + col < rows * cols", "result == 0")
    assert rep["verdict"] == "arithmetic-encoding-risk"
    assert any(h["kind"] == "nonlinear-multiplication" for h in rep["hits"])


def test_constant_scaling_not_flagged():
    rep = ae.encoding_report("true", "result.value == bal * 1000 / 1000000000000000000")
    assert not any(h["kind"] == "nonlinear-multiplication" for h in rep["hits"])


def test_division_in_equality_flagged():
    rep = ae.encoding_report("true", "(now / 86400 == created_at / 86400) => result.ok")
    kinds = {h["kind"] for h in rep["hits"]}
    assert "division-in-equality" in kinds


def test_plain_division_not_flagged():
    rep = ae.encoding_report("true", "result.value == total / count")
    assert rep["verdict"] == "clean"


def test_clean_contract():
    rep = ae.encoding_report("0 <= x && x < 10", "result >= x")
    assert rep["verdict"] == "clean"


def test_variable_times_compound_is_nonlinear():
    rep = ae.encoding_report("true", "result.value == bal * (rpt - paid)")
    assert any(h["kind"] == "nonlinear-multiplication" for h in rep["hits"])
