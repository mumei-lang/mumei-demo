from datetime import date
from hashlib import sha256

import pytest

from scripts import check_ymd2ord_differential as checker


def test_fixture_values_and_buggy_control():
    fixture = checker._load_fixture()
    epoch = date(1970, 1, 1)
    assert {row["status"] for row in fixture["cases"]} == {"unsupported", "difference", "match"}
    for row in fixture["cases"]:
        if row["status"] == "unsupported":
            continue
        year, month, day = map(int, row["input"])
        assert row["fixed"] == (date(year, month, day) - epoch).days
        assert row["buggy"] == row["fixed"] + (row["status"] == "difference")


def test_tampered_fixture_fails_closed(tmp_path, monkeypatch, capsys):
    fixture = tmp_path / "cases.json"
    fixture.write_bytes(checker.FIXTURE.read_bytes() + b"\n")
    monkeypatch.setattr(checker, "FIXTURE", fixture)
    assert checker.main([]) == 1
    assert "case fixture digest mismatch" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("source", "error"),
    [
        (b'{"cases":[{"status":"match","status":"difference"}]}', "duplicate JSON key"),
        (b'{"cases":[NaN]}', "non-finite JSON number"),
        (b'{"cases":[Infinity]}', "non-finite JSON number"),
        (b'{"cases":[-Infinity]}', "non-finite JSON number"),
        (b'{"cases":[1e999]}', "non-finite JSON number"),
    ],
)
def test_even_pinned_json_rejects_ambiguous_tokens(tmp_path, monkeypatch, source, error):
    fixture = tmp_path / "cases.json"
    fixture.write_bytes(source)
    monkeypatch.setattr(checker, "FIXTURE", fixture)
    monkeypatch.setattr(checker, "FIXTURE_SHA256", sha256(source).hexdigest())
    with pytest.raises(ValueError, match=error):
        checker._load_fixture()
