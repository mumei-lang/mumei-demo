"""Tests for round-6 derived-rows verbatim-copy authoring machinery."""

import pytest

from scripts.author_iteration2_round6_derived_rows import author_derived_rows

BASE_ROW = {
    "corrected_validation_status": "unknown", "id": "PY05-D01",
    "is_correct_behavior": False, "is_false_acceptance": True,
    "iteration_justified": True, "proof_attempt_reached": True,
    "routed_to_review": False, "run": 1, "terminal_state": "not_in_loop_measurement",
}


def _corpus_rows():
    ids = ["GO03-D06", "PY01-D10", "PY03-D03", "RS01-D04", "RS03-D02",
           "SOL01-D07", "SOL03-D08", "TS01-D07", "TS03-D04", "TS03-D09",
           "PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS04-D01"]
    rows = []
    for i in ids:
        for run in (1, 2, 3):
            r = dict(BASE_ROW)
            r["id"] = i
            r["run"] = run
            rows.append(r)
    return rows


def test_authors_30_rows_verbatim_copy():
    authored, count = author_derived_rows(_corpus_rows())
    assert count == 30
    r = next(r for r in authored if r["id"] == "PY05-D01" and r["run"] == 4)
    assert r["is_false_acceptance"] is True
    assert r["terminal_state"] == "not_in_loop_measurement"
    assert r["derived_copy_provenance"] == "authored-round6-verbatim-copy"


def test_ts01_d07_base_is_run3():
    rows = _corpus_rows()
    for r in rows:
        if r["id"] == "TS01-D07" and r["run"] == 3:
            r["terminal_state"] = "distinctive-run3-marker"
    authored, _ = author_derived_rows(rows)
    r = next(r for r in authored if r["id"] == "TS01-D07" and r["run"] == 4)
    assert r["terminal_state"] == "distinctive-run3-marker"


def test_missing_base_row_fails_closed():
    rows = [r for r in _corpus_rows() if not (r["id"] == "PY05-D01" and r["run"] == 1)]
    with pytest.raises(ValueError):
        author_derived_rows(rows)


def test_missing_label_field_fails_closed():
    rows = _corpus_rows()
    for r in rows:
        if r["id"] == "PY05-D01" and r["run"] == 1:
            del r["terminal_state"]
    with pytest.raises(ValueError):
        author_derived_rows(rows)
