"""Admission checks against real I1 CLI chains assembled from synthetic bytes."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_scored_sheet_evaluation_plan as evaluation  # noqa: E402
import verify_scored_sheet_provenance as verifier  # noqa: E402
import build_starlette_positive_control_closeout_report as starlette  # noqa: E402
import build_werkzeug_positive_control_closeout_report as werkzeug  # noqa: E402
import t7c2_blinded_packets as t7c2  # noqa: E402
import track_a_adjudication as track_a  # noqa: E402
from test_starlette_positive_control_adjudication import EVIDENCE as STARLETTE_EVIDENCE, decided_template  # noqa: E402
from test_t7c2_strict_provenance_binding import valid_score_inputs  # noqa: E402
from test_track_a_adjudication import (  # noqa: E402
    _adjudication_template,
    _complete_adjudication,
    _complete_blinded,
    _generate,
)
from test_werkzeug_positive_control_closeout import EVIDENCE as WERKZEUG_EVIDENCE  # noqa: E402
from test_i1_human_intake import full_attestation_flow, seal as finish_seal  # noqa: E402
from test_starlette_strict_provenance_binding import i1, seal  # noqa: E402
from test_t7c2_strict_provenance_binding import seal_session as seal_t7c2  # noqa: E402
from test_track_a_strict_provenance_binding import seal_session as seal_track_a  # noqa: E402

REQUIRED = "provenance_binding_required"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def plan(workflow="t7c2", sheets=(), **extra):
    return {"schema": evaluation.PLAN_SCHEMA, "workflow": workflow, "sheets": list(sheets), **extra}


def write_plan(root, value):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    path = root / "plan.json"
    path.write_bytes(raw)
    return path, digest(raw)


def cli(path, pin, *args):
    return subprocess.run(
        [sys.executable, evaluation.__file__, str(path), "--plan-sha256", pin, *args],
        capture_output=True, text=True, timeout=10,
    )


def fake_row(suffix="one"):
    return {
        "sheet": f"{suffix}.json", "session_dir": f"session-{suffix}",
        "sheet_sha256": digest(suffix.encode()), "sheet_byte_count": 1,
        "provenance_sha256": digest(f"prov-{suffix}".encode()),
    }


def seal_row(root, workflow, suffix="one"):
    sheet = root / f"{suffix}.json"
    raw = json.dumps({"synthetic-test-sheet": suffix}).encode()
    sheet.write_bytes(raw)
    tag = f"session-{suffix}"
    if workflow == "t7c2":
        session = seal_t7c2(root, raw, tag=tag)
    elif workflow == "track-a":
        session = seal_track_a(root, raw, tag=tag)
    else:
        session = seal(sheet, root / tag, workflow)
    return {
        "sheet": sheet.name,
        "session_dir": session.name,
        "sheet_sha256": digest(raw),
        "sheet_byte_count": len(raw),
        "provenance_sha256": digest((session / "provenance.json").read_bytes()),
    }


@pytest.fixture
def bound_row(tmp_path):
    return seal_row(tmp_path, "t7c2")


def check_failure(path, pin, reason):
    process = cli(path, pin)
    assert process.returncode == 1, process.stderr
    assert process.stderr == ""
    checked = json.loads(process.stdout)
    assert checked["outcome"] == "not_established"
    assert checked["sheets"] == []
    assert any(reason in item for item in checked["problems"]), checked
    return checked


@pytest.mark.parametrize("optional", [{}, {REQUIRED: False}])
def test_default_disabled_does_not_access_missing_evidence(tmp_path, optional, monkeypatch):
    path, pin = write_plan(tmp_path, plan(sheets=[fake_row()], **optional))
    original = path.read_bytes()

    def unexpected_verification(*args, **kwargs):
        pytest.fail("disabled plans must not touch sheet inputs")

    monkeypatch.setattr(evaluation, "verify_plan_sheet", unexpected_verification)
    checked = evaluation.check_plan(path, pin)
    assert checked == {
        "outcome": "not_established", "plan_sha256": pin, REQUIRED: False,
        "sheets": [], "problems": [], "boundary": verifier.VERDICT_BOUNDARY,
    }
    assert cli(path, pin).returncode == 0
    assert path.read_bytes() == original


@pytest.mark.parametrize("workflow", ["track-a", "t7c2", "starlette-positive-control", "werkzeug-positive-control"])
def test_every_scorer_recomputes_exact_verdict(tmp_path, workflow):
    row = seal_row(tmp_path, workflow)
    path, pin = write_plan(tmp_path, plan(workflow, [row], **{REQUIRED: True}))
    expected = verifier.verify_sheet_provenance(
        sheet_bytes=(tmp_path / row["sheet"]).read_bytes(),
        session_dir=tmp_path / row["session_dir"],
    )
    assert expected["verdict"] == "bound"
    process = cli(path, pin)
    assert process.returncode == 0, process.stdout + process.stderr
    assert json.loads(process.stdout) == {
        "outcome": "verified", "plan_sha256": pin, REQUIRED: True, "problems": [],
        "sheets": [{
            "sheet_sha256": row["sheet_sha256"], "provenance_sha256": row["provenance_sha256"],
            "verdict_sha256": digest(verifier.verdict_canonical_bytes(expected)),
        }],
        "boundary": verifier.VERDICT_BOUNDARY,
    }
    assert cli(path, pin).stdout == process.stdout


def test_multisheet_order_and_all_or_nothing(tmp_path, bound_row):
    second = seal_row(tmp_path, "t7c2", suffix="two")
    path, pin = write_plan(tmp_path, plan(sheets=[second, bound_row], **{REQUIRED: True}))
    checked = evaluation.check_plan(path, pin)
    assert checked["outcome"] == "verified"
    assert [proof["sheet_sha256"] for proof in checked["sheets"]] == [
        second["sheet_sha256"], bound_row["sheet_sha256"],
    ]
    (tmp_path / bound_row["session_dir"] / "capture-000002.json").unlink()
    assert check_failure(path, pin, "plan.sheets[1]: chain-digest-mismatch:attestation")[REQUIRED] is True


@pytest.fixture(params=list(evaluation.STAGES))
def score_execution(request, tmp_path):
    workflow = request.param
    sheet = tmp_path / "sheet.json"
    output = tmp_path / "report"
    if workflow == "t7c2":
        scorer = t7c2
        manifest, key, doc = valid_score_inputs()
        for name, value in [("manifest.json", manifest), ("key.json", key), (sheet.name, doc)]:
            (tmp_path / name).write_bytes(t7c2._canonical_json_bytes(value))
        intake = seal_t7c2(tmp_path, sheet.read_bytes())
        args = ["score", "--manifest", tmp_path / "manifest.json", "--answer-key", tmp_path / "key.json",
                "--verdicts", sheet]
    elif workflow == "track-a":
        scorer = track_a
        packet_output, _, _ = _generate(tmp_path, positive_rows=2)
        blinded = _complete_blinded(packet_output)
        finished = _complete_adjudication(_adjudication_template(packet_output, blinded), label="not_a_defect")
        sheet.write_bytes(finished.read_bytes())
        intake = seal_track_a(tmp_path, sheet.read_bytes())
        args = ["score", "--coordinator-dir", packet_output / "coordinator", "--primary-reviewer", "alice",
                "--blinded-verdicts", blinded, "--adjudications", sheet]
    else:
        if workflow == "starlette-positive-control":
            scorer = starlette
            doc = decided_template(STARLETTE_EVIDENCE)
        else:
            scorer = werkzeug
            doc = werkzeug.adj.build_empty_template(WERKZEUG_EVIDENCE)
        sheet.write_bytes(scorer.adj.canonical_bytes(doc))
        intake = seal(sheet, tmp_path / "session", workflow)
        args = ["--adjudication", sheet]
    raw = sheet.read_bytes()
    row = {
        "sheet": sheet.name, "session_dir": intake.name,
        "sheet_sha256": digest(raw), "sheet_byte_count": len(raw),
        "provenance_sha256": digest((intake / "provenance.json").read_bytes()),
    }
    path, pin = write_plan(tmp_path, plan(workflow, [row], **{REQUIRED: True}))
    return scorer, list(map(str, [*args, "--output", output, "--evaluation-plan", path, "--plan-sha256", pin])), path, sheet, output


def test_plan_bound_execution_and_independent_replay(score_execution, capsys):
    scorer, args, path, sheet, output = score_execution
    assert scorer.main(args) == 0
    written = json.loads(capsys.readouterr().out)
    original = output.read_bytes()
    assert written == {"outcome": "written", "report_sha256": digest(original)}
    if scorer in (starlette, werkzeug):
        binding = json.loads(original.split(b"```json\n")[-1].split(b"```")[0])
    else:
        binding = json.loads(original)["execution_binding"]
    assert binding["plan_sha256"] == digest(path.read_bytes())
    assert binding["sheet_order"] == [sheet.name]
    assert binding["sheets"][sheet.name]["sheet_sha256"] == digest(sheet.read_bytes())
    assert binding["sheets"][sheet.name]["intake_session_id"]
    assert scorer.main(args) == 0
    assert json.loads(capsys.readouterr().out)["outcome"] == "identical"
    assert scorer.main([*args, "--verify-report-sha256", digest(original)]) == 0
    assert json.loads(capsys.readouterr().out)["outcome"] == "verified"

    output.unlink()
    assert scorer.main(args[:-4]) == 0
    capsys.readouterr()
    unbound = output.read_bytes()
    if scorer in (starlette, werkzeug):
        patched = unbound + b"\n```json\n" + json.dumps(binding).encode() + b"\n```\n"
    else:
        default_report = json.loads(unbound)
        default_report["execution_binding"] = binding
        patched = scorer.canonical_bytes(default_report) if scorer is track_a else scorer._canonical_json_bytes(default_report)
    output.write_bytes(patched)
    assert scorer.main([*args, "--verify-report-sha256", digest(patched)]) != 0
    assert "independent replay" in capsys.readouterr().err
    assert output.read_bytes() == patched

    # Leave both binding sections intact, but forge material outside them.
    if scorer in (starlette, werkzeug):
        forged = b"forged\n" + original
    else:
        report = json.loads(original)
        report["digest_pins"] = {}
        forged = json.dumps(report).encode()
    output.write_bytes(forged)
    for pin, reason in [(digest(original), "report SHA-256"), (digest(forged), "independent replay")]:
        assert scorer.main([*args, "--verify-report-sha256", pin]) != 0
        failure = json.loads(capsys.readouterr().err)
        assert failure["outcome"] == "not_established"
        assert reason in failure["problem"]
        assert output.read_bytes() == forged
    assert scorer.main(args) != 0
    assert "immutable score report" in capsys.readouterr().err
    assert output.read_bytes() == forged


def test_plan_bound_scoring_never_rereads_plan_or_sheet(score_execution, monkeypatch, capsys):
    scorer, args, plan_path, sheet, output = score_execution
    read_bytes = Path.read_bytes
    reads = {plan_path: 0, sheet: 0}

    def read(path):
        raw = read_bytes(path)
        if path in reads:
            reads[path] += 1
            path.write_bytes(b"{}")
        return raw

    monkeypatch.setattr(Path, "read_bytes", read)
    assert scorer.main(args) == 0
    assert output.is_file()
    assert reads == {plan_path: 1, sheet: 1}
    assert json.loads(capsys.readouterr().out)["outcome"] == "written"


@pytest.mark.parametrize("scorer,workflow", [
    (starlette, "starlette-positive-control"),
    (werkzeug, "werkzeug-positive-control"),
])
def test_plan_bound_closeout_checks_expanded_output(scorer, workflow, tmp_path, monkeypatch, capsys):
    row = seal_row(tmp_path, workflow)
    path, pin = write_plan(tmp_path, plan(workflow, [row], **{REQUIRED: True}))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()

    def unexpected_closeout(*args, **kwargs):
        pytest.fail("output containment must reject a report inside the closed evidence root")

    monkeypatch.setattr(scorer, "build_closeout", unexpected_closeout)
    args = ["--evidence-root", evidence_root, "--adjudication", tmp_path / row["sheet"],
            "--output", "~/evidence/report.md", "--evaluation-plan", path, "--plan-sha256", pin]
    assert scorer.main(list(map(str, args))) == 1
    assert "output path is inside the closed evidence root" in capsys.readouterr().err
    assert not (evidence_root / "report.md").exists()


def test_plan_opt_in_rejects_bad_pin_and_disabled_policy(score_execution, capsys):
    scorer, args, path, _, output = score_execution
    assert scorer.main([*args[:-1], "a" * 64]) != 0
    assert "plan SHA-256 does not match" in capsys.readouterr().err
    assert not output.exists()
    doc = json.loads(path.read_bytes())
    doc[REQUIRED] = False
    path.write_text(json.dumps(doc))
    assert scorer.main([*args[:-1], digest(path.read_bytes())]) != 0
    assert "plan must require provenance" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("mutation", ["drop", "add", "reorder", "swap-bytes", "alias"])
def test_scorer_inventory_rejects_changed_order_membership_or_bytes(tmp_path, mutation, capsys):
    rows = [fake_row("one"), fake_row("two")]
    path, pin = write_plan(tmp_path, plan(sheets=rows, **{REQUIRED: True}))
    one, two = [tmp_path / row["sheet"] for row in rows]
    one.write_bytes(b"two")
    two.write_bytes(b"one")
    alias = tmp_path / "alias"
    alias.symlink_to(one)
    sheets = {
        "drop": [one], "add": [one, two, tmp_path / "extra"], "reorder": [two, one],
        "swap-bytes": [one, two], "alias": [alias, two],
    }[mutation]
    output = tmp_path / "untouched"
    output.write_bytes(b"prior bytes")
    args = ["score", "--manifest", "unread", "--answer-key", "unread", "--verdicts", *sheets,
            "--evaluation-plan", path, "--plan-sha256", pin, "--output", output]
    assert t7c2.main(list(map(str, args))) != 0
    failure = json.loads(capsys.readouterr().err)
    assert failure["outcome"] == "not_established"
    assert ("sheet SHA-256" if mutation == "swap-bytes" else "inventory in plan order") in failure["problem"]
    assert output.read_bytes() == b"prior bytes"


def test_t7c2_scores_two_sheets_and_pins_plan_order(tmp_path, capsys):
    manifest, key, doc = valid_score_inputs()
    manifest_path = tmp_path / "manifest.json"
    key_path = tmp_path / "key.json"
    manifest_path.write_bytes(t7c2._canonical_json_bytes(manifest))
    key_path.write_bytes(t7c2._canonical_json_bytes(key))
    rows = []
    for name in ("zoe", "alice"):
        sheet = tmp_path / f"{name}.json"
        raw = t7c2._canonical_json_bytes({**doc, "reviewer_id": name})
        sheet.write_bytes(raw)
        intake = seal_t7c2(tmp_path, raw, tag=f"intake-{name}")
        rows.append({
            "sheet": sheet.name, "session_dir": intake.name,
            "sheet_sha256": digest(raw), "sheet_byte_count": len(raw),
            "provenance_sha256": digest((intake / "provenance.json").read_bytes()),
        })
    path, pin = write_plan(tmp_path, plan(sheets=rows, **{REQUIRED: True}))
    output = tmp_path / "report.json"
    args = ["score", "--manifest", manifest_path, "--answer-key", key_path,
            "--verdicts", *(tmp_path / row["sheet"] for row in rows),
            "--evaluation-plan", path, "--plan-sha256", pin, "--output", output]
    assert t7c2.main(list(map(str, args))) == 0, capsys.readouterr().err
    report = json.loads(output.read_bytes())
    assert report["reviewer_count"] == 2
    assert report["execution_binding"]["sheet_order"] == ["zoe.json", "alice.json"]
    assert [pin["sha256"] for pin in report["digest_pins"]["verdict_sheets"]] == [
        row["sheet_sha256"] for row in rows
    ]


def test_track_a_blinded_session_is_not_adjudication_provenance(tmp_path):
    session = tmp_path / "blinded"
    session.mkdir()
    i1(session, "init", "--workflow", "track-a", "--sheet-kind", "blinded-verdicts",
       "--review-stage", "blinded", "--reviewer-pseudonym", "reviewer-one",
       "--cohort-binding-sha256", "a" * 64)
    sheet = tmp_path / "sheet.json"
    raw = b'{"test": "blinded sheet"}'
    sheet.write_bytes(raw)
    fixture = {"dir": session, "tmp": tmp_path}
    full_attestation_flow(fixture, {"path": sheet})
    assert finish_seal(fixture).returncode == 0
    assert verifier.verify_sheet_provenance(sheet_bytes=raw, session_dir=session)["verdict"] == "bound"
    row = {
        "sheet": sheet.name, "session_dir": session.name,
        "sheet_sha256": digest(raw), "sheet_byte_count": len(raw),
        "provenance_sha256": digest((session / "provenance.json").read_bytes()),
    }
    check_failure(*write_plan(tmp_path, plan("track-a", [row], **{REQUIRED: True})), "sheet kind and review stage")


def test_plan_pin_prevents_removing_required_flag_or_sheets(tmp_path, bound_row):
    value = plan(sheets=[bound_row], **{REQUIRED: True})
    path, pin = write_plan(tmp_path, value)
    assert evaluation.check_plan(path, pin)["outcome"] == "verified"
    for changed in (plan(sheets=[bound_row]), plan(**{REQUIRED: True}), plan()):
        write_plan(tmp_path, changed)
        assert check_failure(path, pin, "plan SHA-256 does not match")[REQUIRED] is None


def test_score_report_cannot_replace_evidence_or_sneak_in_as_plan(tmp_path):
    path, pin = write_plan(tmp_path, plan(sheets=[fake_row()], **{REQUIRED: True}))
    report = tmp_path / "score.json"
    fake_report = {"provenance_binding": {"mode": "strict", "sheets": ["invented"]}, "human_approved": True}
    report.write_text(json.dumps(fake_report))
    check_failure(path, pin, "sheet unreadable or unsafe")
    with_report = cli(path, pin, "--report", str(report))
    assert with_report.returncode == 2
    assert "unrecognized arguments: --report" in with_report.stderr
    fake, fake_pin = write_plan(tmp_path, plan(**fake_report, **{REQUIRED: True}))
    check_failure(fake, fake_pin, "expected exact keys")


@pytest.mark.parametrize(
    ("update", "reason"),
    [
        ({"sheets": None}, "expected array"),
        ({"workflow": []}, "unsupported scorer workflow"),
        ({"workflow": "unknown"}, "unsupported scorer workflow"),
        ({"schema": "not-a-plan"}, "unsupported schema"),
        ({"other": 1}, "expected exact keys"),
        ({REQUIRED: "true"}, "expected JSON boolean"),
        ({REQUIRED: 1}, "expected JSON boolean"),
        ({REQUIRED: 0}, "expected JSON boolean"),
        ({REQUIRED: None}, "expected JSON boolean"),
        ({REQUIRED: []}, "expected JSON boolean"),
        ({REQUIRED: True}, "nonempty scored-sheet inventory"),
    ],
)
def test_invalid_top_level(tmp_path, update, reason):
    value = plan()
    value.update(update)
    assert check_failure(*write_plan(tmp_path, value), reason)[REQUIRED] is None


@pytest.mark.parametrize(
    "raw",
    [
        b'{"provenance_binding_required":false,"provenance_binding_required":true}',
        b'{"nested":{"k":0,"k":1}}',
        b'{"number":NaN}', b'{"number":Infinity}', b'{"number":1e999}',
        b'{"bad-utf8":"\xff"}', b'{"truncated":',
    ],
)
def test_strict_plan_json(tmp_path, raw):
    check_failure(*write_plan(tmp_path, raw), "not strict UTF-8 JSON")


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("extra", "unrecognized", "exact sheet entry keys"),
        ("sheet", "../sheet.json", "confined POSIX relative path"),
        ("sheet", "/sheet.json", "confined POSIX relative path"),
        ("session_dir", "path//session", "confined POSIX relative path"),
        ("session_dir", "C:\\session", "confined POSIX relative path"),
        ("sheet_sha256", "A" * 64, "lowercase SHA-256"),
        ("provenance_sha256", "a" * 64 + "\n", "lowercase SHA-256"),
        ("sheet_byte_count", False, "positive JSON integer"),
        ("sheet_byte_count", 1.0, "positive JSON integer"),
        ("sheet_byte_count", 0, "positive JSON integer"),
    ],
)
def test_invalid_sheet_entry(tmp_path, key, value, reason):
    row = fake_row() | {key: value}
    check_failure(*write_plan(tmp_path, plan(sheets=[row], **{REQUIRED: True})), reason)


@pytest.mark.parametrize("key", ["sheet", "session_dir", "sheet_sha256", "provenance_sha256"])
def test_duplicate_inventory_entry(tmp_path, key):
    first, second = fake_row(), fake_row("two")
    second[key] = first[key]
    value = plan(sheets=[first, second], **{REQUIRED: True})
    check_failure(*write_plan(tmp_path, value), f"sheets[1].{key}: duplicate inventory entry")


@pytest.mark.parametrize("workflow", ["starlette-positive-control", "werkzeug-positive-control"])
def test_positive_control_refuses_multiple_sheets(tmp_path, workflow):
    value = plan(workflow, [fake_row(), fake_row("two")], **{REQUIRED: True})
    check_failure(*write_plan(tmp_path, value), "positive-control scorers accept at most one sheet")


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("remove-sheet", "sheet unreadable or unsafe"),
        ("sheet-hash", "sheet SHA-256 does not match plan"),
        ("sheet-count", "sheet byte count does not match plan"),
        ("remove-provenance", "session-artifact-invalid"),
        ("malformed-provenance", "session-artifact-invalid"),
        ("unsealed", "session-artifact-invalid"),
        ("foreign-workflow", "session does not match the scorer workflow"),
        ("session-replaced", "sealed provenance SHA-256 does not match plan"),
        ("unbound-even-with-new-sheet-pin", "sheet-bytes-mismatch"),
    ],
)
def test_strict_evidence_failure(tmp_path, bound_row, mutation, reason):
    workflow = "t7c2"
    row = bound_row
    sheet = tmp_path / row["sheet"]
    session = tmp_path / row["session_dir"]
    if mutation == "remove-sheet":
        sheet.unlink()
    elif mutation == "sheet-hash":
        sheet.write_bytes(sheet.read_bytes() + b" ")
    elif mutation == "sheet-count":
        row["sheet_byte_count"] += 1
    elif mutation == "remove-provenance":
        (session / "provenance.json").unlink()
    elif mutation == "malformed-provenance":
        (session / "provenance.json").write_text('{"schema": []}')
    elif mutation == "unsealed":
        unsealed = tmp_path / "unsealed"
        unsealed.mkdir()
        i1(unsealed, "init", "--workflow", workflow, "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", "a" * 64)
        row["session_dir"] = unsealed.name
    elif mutation == "foreign-workflow":
        workflow = "track-a"
    elif mutation == "session-replaced":
        other = seal_t7c2(tmp_path, sheet.read_bytes(), tag="other")
        assert verifier.verify_sheet_provenance(sheet_bytes=sheet.read_bytes(), session_dir=other)["verdict"] == "bound"
        row["session_dir"] = other.name
    else:
        changed = sheet.read_bytes() + b" "
        sheet.write_bytes(changed)
        row.update(sheet_sha256=digest(changed), sheet_byte_count=len(changed))
    path, pin = write_plan(tmp_path, plan(workflow, [row], **{REQUIRED: True}))
    assert check_failure(path, pin, reason)[REQUIRED] is True


@pytest.mark.parametrize("target", ["file-symlink", "parent-symlink", "directory", "fifo"])
def test_unsafe_sheet_rejected_before_open(tmp_path, target):
    victim = tmp_path / "victim.json"
    victim.write_text("protected")
    unsafe = tmp_path / "unsafe"
    if target == "file-symlink":
        unsafe.symlink_to(victim)
    elif target == "parent-symlink":
        unsafe.symlink_to(tmp_path, target_is_directory=True)
        unsafe /= victim.name
    elif target == "directory":
        unsafe.mkdir()
    else:
        os.mkfifo(unsafe)
    row = fake_row() | {"sheet": unsafe.relative_to(tmp_path).as_posix()}
    check_failure(*write_plan(tmp_path, plan(sheets=[row], **{REQUIRED: True})), "sheet unreadable or unsafe")
    assert victim.read_text() == "protected"


def test_session_parent_symlink_refused(tmp_path, bound_row):
    link = tmp_path / "alias"
    link.symlink_to(tmp_path, target_is_directory=True)
    row = bound_row | {"session_dir": f"alias/{bound_row['session_dir']}"}
    check_failure(*write_plan(tmp_path, plan(sheets=[row], **{REQUIRED: True})), "session path has a symlink component")


def test_plan_parent_symlink_and_malformed_expected_pin(tmp_path):
    path, pin = write_plan(tmp_path, plan())
    link = tmp_path / "alias"
    link.symlink_to(tmp_path, target_is_directory=True)
    assert check_failure(link / path.name, pin, "plan unreadable or unsafe")["plan_sha256"] is None
    assert check_failure(path, "A" * 64, "expected plan pin must be lowercase SHA-256")["plan_sha256"] is None
