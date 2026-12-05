"""Round-7 derived-rows authoring tests."""

import pytest

from scripts.author_iteration2_round7_derived_rows import EXTENSION_DEFECTS, author_derived_rows

BASE_ROW = {
    "id": "GO03-D06", "run": 1,
    "corrected_validation_status": "x", "is_correct_behavior": False,
    "is_false_acceptance": True, "iteration_justified": True,
    "proof_attempt_reached": True, "routed_to_review": False, "terminal_state": "y",
}


def _all_base_rows():
    return [dict(BASE_ROW, id=d) for d in EXTENSION_DEFECTS]


def test_verbatim_copy_both_runs():
    authored, count = author_derived_rows(_all_base_rows())
    assert count == 12
    for row in authored:
        assert row["run"] in (6, 7)
        assert row["is_false_acceptance"] is True
        assert row["derived_copy_provenance"] == "authored-round7-verbatim-copy"


def test_missing_base_fails_closed():
    with pytest.raises(ValueError):
        author_derived_rows([])


def test_missing_label_field_fails_closed():
    bad = dict(BASE_ROW)
    del bad["terminal_state"]
    with pytest.raises(ValueError):
        author_derived_rows([bad])


def test_extension_scope_exact():
    assert sorted(EXTENSION_DEFECTS) == ["GO03-D06", "PY03-D03", "RS01-D04", "SOL01-D07", "SOL03-D08", "TS03-D04"]
