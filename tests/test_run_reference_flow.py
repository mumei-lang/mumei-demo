import hashlib
import json
import shutil
from pathlib import Path

import pytest

from scripts import run_reference_flow as flow

ANALYSIS = flow.SCENARIO.parents[1] / "docs/analysis"
RECORDED = ANALYSIS / "evidence/reference-flow-997"
CORE = Path("/fake/core")
AGENT = Path("/fake/agent")


def saved(path):
    return json.loads(path.read_bytes())


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_recorded_run_and_analysis_pins():
    bundle = RECORDED / "producer"
    report = saved(bundle / "producer.json")
    consumer = saved(RECORDED / "consumer.json")
    analysis = (ANALYSIS / "2026-12-26-reference-flow.md").read_text()
    assert {key: row["state"] for key, row in report["attempts"].items()} == flow.EXPECTED
    assert report["attempts"]["weak_control"]["verifier"] == "proven"
    assert report["attempts"]["overstrict_control"]["verifier"] == "refuted"
    assert report["certificate"] == consumer["certificate"] == flow.certificate_id(
        (bundle / "certificate.json").read_bytes()
    )
    assert consumer["manifest_sha256"] == pin(bundle / "SHA256SUMS")
    assert consumer["strict_recheck"]["state"] == "matched"
    assert consumer["changed_projection"]["state"] == "stale"
    assert consumer["fresh_z3_replay"]["state"] == "proven"
    assert consumer["source_correspondence"] == "unchecked"
    for name in (*flow.FILES, "SHA256SUMS"):
        assert pin(bundle / name) in analysis
    assert pin(RECORDED / "consumer.json") in analysis
    assert (bundle / "SHA256SUMS").read_text().splitlines() == [
        f"{pin(bundle / name)}  {name}" for name in flow.FILES
    ]


@pytest.mark.parametrize("linked_parent", [False, True])
def test_producer_builds_reviewable_delta_and_preserves_controls(tmp_path, monkeypatch, linked_parent):
    bundle = RECORDED / "producer"
    recorded = saved(bundle / "producer.json")

    def run(binary, work, core, *args):
        assert core == CORE
        if binary == AGENT:
            assert (work / "debit.go").read_bytes() == (flow.SCENARIO / "debit.go").read_bytes()
            assert args == ("extract-spec", "--code-file", "debit.go", "--code-language", "go", "--output", "spec.json")
            shutil.copyfile(bundle / "spec.json", work / "spec.json")
            return recorded["extraction"]["process"]
        assert binary == CORE
        name = Path(args[1]).stem
        attempt = recorded["attempts"][name]
        assert (work / args[1]).read_text() == attempt["input"]
        assert list(args[3:]) == attempt["options"]
        if name == "reviewed":
            shutil.copyfile(bundle / "certificate.json", work / "certificate.json")
        return attempt["process"]

    monkeypatch.setattr(flow, "run", run)
    output = tmp_path / "producer"
    if linked_parent:
        alias = tmp_path / "alias"
        alias.symlink_to(tmp_path, target_is_directory=True)
        assert flow.main(["produce", "--mumei-bin", str(CORE), "--agent-bin", str(AGENT),
                          "--output", str(alias / "producer")]) == 0
        assert saved(output / "producer.json") == recorded
        assert (output / "SHA256SUMS").read_bytes() == (bundle / "SHA256SUMS").read_bytes()
        return
    actual = flow.produce(CORE, AGENT, output)
    assert actual == recorded
    assert (output / "review.diff").read_bytes() == (bundle / "review.diff").read_bytes()
    assert (output / "SHA256SUMS").read_bytes() == (bundle / "SHA256SUMS").read_bytes()


def test_producer_rejects_link_at_output_target_before_writing(tmp_path, monkeypatch, capsys):
    target = tmp_path / "target"
    target.mkdir()
    output = tmp_path / "producer"
    output.symlink_to(target, target_is_directory=True)
    monkeypatch.setattr(flow, "run", lambda *_: pytest.fail("existing output must not start a run"))
    assert flow.main(["produce", "--mumei-bin", str(CORE), "--agent-bin", str(AGENT),
                      "--output", str(output)]) == 1
    assert "FileExistsError" in capsys.readouterr().err
    assert not list(target.iterdir())


def test_producer_uses_selected_agent_python_without_resolving_venv_symlink(tmp_path, monkeypatch):
    python = tmp_path / "custom venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.symlink_to("/usr/bin/python3")
    output = tmp_path / "producer"

    def run(binary, work, core, *args):
        assert binary == python
        assert work == output
        assert args[:3] == ("-m", "agent", "extract-spec")
        return {"exit_code": 1}

    monkeypatch.setattr(flow, "run", run)
    assert flow.main(["produce", "--mumei-bin", str(CORE), "--agent-python", str(python),
                      "--output", str(output)]) == 1


def test_consumer_rechecks_in_its_own_workspace(tmp_path, monkeypatch):
    expected = saved(RECORDED / "consumer.json")
    bundle = RECORDED / "producer"
    calls = []

    def run(binary, work, core, *args):
        calls.append(work)
        assert binary == core == CORE
        assert work != bundle
        assert (work / "certificate.json").read_bytes() == (bundle / "certificate.json").read_bytes()
        source = args[-1] if args[0] == "verify-cert" else args[1]
        if source == "changed.mm":
            assert args[1:3] == ("--strict", "--require-z3-match")
            assert (work / source).read_text() == expected["changed_projection"]["input"]
            return expected["changed_projection"]["process"]
        assert (work / source).read_bytes() == (bundle / "reviewed.mm").read_bytes()
        if args[0] == "verify":
            assert args[2:] == ("--json", "--enable-vacuity-check")
            return expected["fresh_z3_replay"]["process"]
        assert args[1:3] == ("--strict", "--require-z3-match")
        return expected["strict_recheck"]["process"]

    monkeypatch.setattr(flow, "run", run)
    actual = flow.consume(CORE, bundle, pin(bundle / "SHA256SUMS"), tmp_path / "consumer.json")
    assert actual == expected
    assert len(calls) == 3
    assert len(set(calls)) == 1 and not calls[0].exists()


def test_tampered_bundle_cannot_dispatch_consumer(tmp_path, monkeypatch):
    bundle = tmp_path / "producer"
    shutil.copytree(RECORDED / "producer", bundle)
    manifest = pin(bundle / "SHA256SUMS")

    def no_run(*args):
        pytest.fail("untrusted bytes must not be rechecked")

    monkeypatch.setattr(flow, "run", no_run)
    out = tmp_path / "report.json"
    with pytest.raises(flow.FlowError, match="manifest digest"):
        flow.consume(CORE, bundle, "0" * 64, out)
    (bundle / "reviewed.mm").write_text("changed bytes")
    with pytest.raises(flow.FlowError, match="artifact digest"):
        flow.consume(CORE, bundle, manifest, out)
    assert not out.exists()


@pytest.mark.parametrize("name", ["SHA256SUMS", "reviewed.mm"])
def test_consumer_rejects_symlink_even_when_bytes_match(tmp_path, monkeypatch, capsys, name):
    bundle = tmp_path / "producer"
    shutil.copytree(RECORDED / "producer", bundle)
    manifest = pin(bundle / "SHA256SUMS")
    outside = tmp_path / "outside"
    (bundle / name).rename(outside)
    (bundle / name).symlink_to(outside)
    monkeypatch.setattr(flow, "run", lambda *_: pytest.fail("linked evidence must not be rechecked"))
    output = tmp_path / "consumer.json"
    assert flow.main(["consume", "--mumei-bin", str(CORE), "--bundle", str(bundle),
                      "--manifest-sha256", manifest, "--output", str(output)]) == 1
    assert "regular files without symlinks" in capsys.readouterr().err
    assert not output.exists()


def test_weak_control_rejects_a_proved_nontrivial_clause():
    replay = saved(RECORDED / "consumer.json")["fresh_z3_replay"]["process"]
    assert flow.verdict(replay) == "proven"
    assert flow.verdict(replay, weak_control=True) == "unchecked"


def test_empty_extraction_and_unstructured_success_fail_closed(tmp_path, monkeypatch):
    with pytest.raises(flow.FlowError, match="one extracted Go atom"):
        flow.generation({"atoms": []})
    result = {"process_status": "exited", "exit_code": 0, "stdout": "{}"}
    assert flow.verdict(result) == "unchecked"
    result["stdout"] = '{"exit_code":0,"status":"success","outcome_class":"unknown"}'
    assert flow.verdict(result) == "unchecked"
    monkeypatch.setattr(flow, "run", lambda *args: result)
    with pytest.raises(flow.FlowError, match="extraction failed"):
        flow.produce(CORE, AGENT, tmp_path / "producer")


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"ensures_outcomes": []}, "unchecked"),
        ({"ensures_outcomes": [{"clause": "true", "outcome": "proved"}]}, "unchecked"),
        ({"diagnostics": [None]}, "unchecked"),
        ({"diagnostics": None}, "unchecked"),
        ({"atom": "other"}, "unchecked"),
        ({"outcome_class": "unknown"}, "unchecked"),
        ({"exit_code": 1, "status": "failed", "outcome_class": "unknown",
          "diagnostics": [{"message": "Verification Error: Potential failure"}]}, "unknown"),
        ({"exit_code": 1, "status": "failed", "outcome_class": "unsupported_fragment"}, "unsupported"),
    ],
)
def test_verdict_uses_structured_evidence(changes, expected):
    replay = saved(RECORDED / "consumer.json")["fresh_z3_replay"]["process"]
    raw = json.loads(replay["stdout"]) | changes
    replay.update(stdout=json.dumps(raw), exit_code=raw["exit_code"])
    assert flow.verdict(replay) == expected


def test_consumer_does_not_accept_a_misleading_success_substring(tmp_path, monkeypatch):
    recorded = saved(RECORDED / "consumer.json")
    bundle = RECORDED / "producer"

    def run(binary, work, core, *args):
        if args[0] == "verify":
            return recorded["fresh_z3_replay"]["process"]
        if args[-1] == "changed.mm":
            return recorded["changed_projection"]["process"]
        return recorded["strict_recheck"]["process"] | {"stdout": "not All verified: true"}

    monkeypatch.setattr(flow, "run", run)
    output = tmp_path / "consumer.json"
    with pytest.raises(flow.FlowError, match="consumer checks"):
        flow.consume(CORE, bundle, pin(bundle / "SHA256SUMS"), output)
    assert saved(output)["strict_recheck"]["state"] == "unchecked"
