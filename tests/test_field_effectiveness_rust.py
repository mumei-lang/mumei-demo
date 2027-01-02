import json
import re
import shutil
import tempfile
from pathlib import Path

import pytest

from scripts import run_field_effectiveness_rust as rust
from scripts import run_reference_flow as go

RECORDED = rust.FIXTURES.parent / "measurement"
EVIDENCE = RECORDED.parents[1]
ANALYSIS = EVIDENCE.parents[1] / f"{EVIDENCE.name}.md"
CORE = Path("/fake/mumei")


def load(path):
    return json.loads(path.read_bytes())


def test_recorded_artifact_pins_and_go_consumer():
    section = ANALYSIS.read_text().split("## Raw artifact SHA-256 digest pins\n", 1)[1]
    rows = re.findall(r"^\| `([^`]+)` \| `([a-f0-9]{64})` \|$", section, re.MULTILINE)
    pins = dict(rows)
    assert len(pins) == len(rows)
    assert pins == {
        path.relative_to(EVIDENCE).as_posix(): rust.digest(path.read_bytes())
        for path in EVIDENCE.rglob("*") if path.is_file()
    }
    bundle = EVIDENCE / "go_reference_flow" / "producer"
    producer = load(bundle / "producer.json")
    consumer = load(bundle.parent / "consumer.json")
    assert {name: row["state"] for name, row in producer["attempts"].items()} == go.EXPECTED
    assert producer["certificate"] == consumer["certificate"] == go.certificate_id(
        (bundle / "certificate.json").read_bytes()
    )
    assert consumer["certificate"]["z3_version"] == "4.14.1"
    assert consumer["manifest_sha256"] == rust.digest((bundle / "SHA256SUMS").read_bytes())
    assert (bundle / "SHA256SUMS").read_text().splitlines() == [
        f"{pins[(bundle / name).relative_to(EVIDENCE).as_posix()]}  {name}" for name in go.FILES
    ]
    assert [consumer[key]["state"] for key in ("strict_recheck", "changed_projection", "fresh_z3_replay")] == [
        "matched", "stale", "proven",
    ]
    assert consumer["source_correspondence"] == "unchecked"


@pytest.mark.parametrize("linked_tmpdir", [False, True])
def test_measure_regenerates_inputs_and_reclassifies_verifier_evidence(tmp_path, monkeypatch, linked_tmpdir):
    expected = load(RECORDED / "rust_pairs_results.json")
    workspaces = set()
    temp_parent = tmp_path / "temp"
    temp_parent.mkdir()
    if linked_tmpdir:
        alias = tmp_path / "alias"
        alias.symlink_to(temp_parent, target_is_directory=True)
        temp_parent = alias
    monkeypatch.setattr(tempfile, "tempdir", str(temp_parent))

    def run(binary, work, core, *args):
        assert binary == core == CORE
        assert work.parent == temp_parent
        assert args[0] == "verify" and args[2] == "--json"
        assert work not in workspaces
        workspaces.add(work)
        source = (work / args[1]).read_text()
        pair = source.split()[1].split("(")[0]
        attempt = Path(args[1]).stem
        raw = load(RECORDED / expected["pairs"][pair]["attempts"][attempt]["raw"])
        assert source == raw["input"]
        assert list(args[3:]) == raw["options"]
        if attempt == "reviewed":
            shutil.copyfile(RECORDED / pair / "certificate.json", work / "certificate.json")
        return raw["process"]

    monkeypatch.setattr(rust, "run", run)
    output = tmp_path / "measurement"
    assert rust.measure(CORE, output) == expected
    assert len(workspaces) == 18
    for case in expected["pairs"].values():
        assert case["source_correspondence"] == "unchecked"
        assert case["certificate"]["z3_version"] == "4.14.1"
        assert {name: row["state"] for name, row in case["attempts"].items()} == go.EXPECTED
    assert (output / "SHA256SUMS").read_bytes() == (RECORDED / "SHA256SUMS").read_bytes()


def test_empty_fixture_directory_fails_before_creating_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rust, "FIXTURES", tmp_path)
    output = tmp_path / "measurement"
    assert rust.main(["--mumei-bin", str(CORE), "--output", str(output)]) == 1
    assert "FileNotFoundError" in capsys.readouterr().err
    assert not output.exists()


def test_existing_dangling_output_symlink_is_not_followed(tmp_path, monkeypatch, capsys):
    output = tmp_path / "measurement"
    outside = tmp_path / "outside"
    output.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(rust, "run", lambda *_: pytest.fail("existing output must not start a run"))
    assert rust.main(["--mumei-bin", str(CORE), "--output", str(output)]) == 1
    assert "FileExistsError" in capsys.readouterr().err
    assert not outside.exists()


def test_unexpected_verifier_output_fails_but_preserves_measurement(tmp_path, monkeypatch):
    monkeypatch.setattr(rust, "run", lambda *_: {
        "process_status": "exited", "exit_code": 0, "stdout": "", "stderr": "",
    })
    output = tmp_path / "measurement"
    with pytest.raises(go.FlowError, match="unexpected verifier states"):
        rust.measure(CORE, output)
    report = load(output / "rust_pairs_results.json")
    for case in report["pairs"].values():
        assert case["certificate"] is None
        assert {row["state"] for row in case["attempts"].values()} == {"unchecked"}
