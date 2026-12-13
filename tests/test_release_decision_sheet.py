"""Offline release decision packet and sheet regression coverage."""
import copy
import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import release_decision_sheet as release  # noqa: E402

REQUIRED = (
    "maintainer-public-key", "first-release-signature", "starlette-adjudication", "werkzeug-adjudication",
    "track-a-stage-1", "track-a-stage-2", "t7-c2", "migration-p6", "migration-l3", "migration-l5",
    "migration-r7", "migration-r10", "ymd2ord-human-review",
)


@pytest.fixture
def context():
    return {
        "target_repos": [
            {"repo": "mumei-lang/mumei-demo", "commit": "d" * 40},
            {"repo": "Mumei-Lang/Mumei", "commit": "a" * 40},
        ],
        "automated_evidence": [
            {"task_id": "test-gate", "repo": "mumei-lang/mumei-agent", "commit": "b" * 40,
             "path": "docs/gate.json", "sha256": "c" * 64},
        ],
        "additional_prerequisites": [{"id": "audit-review", "description": "External review"}],
    }


@pytest.fixture
def artifacts(context):
    packet = release.build_packet(context)
    raw = release.canonical_bytes(packet)
    sheet = release._draft(packet, raw)
    sheet["maintainer"] = "fixture maintainer"
    for row in sheet["prerequisites"]:
        row.update(decision="accept", reason="Fixture acknowledgement; remains unresolved.")
    sheet["overall"] = {"decision": "go", "reason": "Fixture decision only."}
    return packet, raw, sheet


def cli(capsys, expected, *args):
    assert release.main([str(arg) for arg in args]) == expected
    captured = capsys.readouterr()
    assert not captured.err
    return json.loads(captured.out)


def test_cli_packets_are_blank_deterministic_private_and_not_authority(tmp_path, capsys, context, artifacts):
    source, packet, draft = [tmp_path / name for name in ("context.json", "packet.json", "draft.json")]
    source.write_text(json.dumps(context))
    generated = cli(capsys, 0, "generate-packet", "--context", source, "--out", packet)
    expected_packet, raw, completed = artifacts
    assert generated["packet_sha256"] == hashlib.sha256(packet.read_bytes()).hexdigest()
    assert packet.read_bytes() == raw
    context["target_repos"].reverse()
    source.write_text(json.dumps(context, sort_keys=True))
    assert cli(capsys, 0, "generate-packet", "--context", source, "--out", packet) == generated
    assert cli(capsys, 0, "draft", "--packet", packet, "--out", draft)["status"] == "draft_generated"
    blank = json.loads(draft.read_bytes())
    assert all(row["decision"] is None and row["reason"] is None for row in blank["prerequisites"])
    assert blank["maintainer"] is None
    assert blank["overall"] == {"decision": None, "reason": None}
    assert stat.S_IMODE(packet.stat().st_mode) == stat.S_IMODE(draft.stat().st_mode) == 0o600
    ids = (*REQUIRED, "audit-review")
    assert [row["id"] for row in expected_packet["prerequisites"]] == list(ids)
    assert [row["id"] for row in expected_packet["questions"]] == ["maintainer", *ids, "overall"]
    assert expected_packet["prerequisites"][6]["status"] == "not-measurable"
    assert cli(capsys, 1, "validate", "--packet", packet, "--sheet", draft)["status"] == "error"
    response = tmp_path / "completed.json"
    response.write_bytes(release.canonical_bytes(completed))
    result = cli(capsys, 0, "validate", "--packet", packet, "--sheet", response)
    assert result == {
        "status": "valid", "sheet_sha256": hashlib.sha256(response.read_bytes()).hexdigest(),
        "boundary": release.BOUNDARY,
    }
    command = [
        sys.executable, str(Path(release.__file__)), "validate", "--packet", str(packet), "--sheet", str(response),
    ]
    assert json.loads(subprocess.run(command, check=True, capture_output=True).stdout) == result


@pytest.mark.parametrize(("overall", "first", "valid"), [
    ("go", "accept", True),
    ("go", "defer", False),
    ("defer", "accept", True),
    ("defer", "defer", True),
    ("approved", "accept", False),
    ("go", "complete", False),
    ("go", True, False),
])
def test_explicit_decision_matrix(artifacts, overall, first, valid):
    _, raw, sheet = artifacts
    sheet["overall"]["decision"] = overall
    sheet["prerequisites"][0]["decision"] = first
    data = release.canonical_bytes(sheet)
    if valid:
        assert release.validate_sheet(raw, data) is None
    else:
        with pytest.raises(release.Invalid):
            release.validate_sheet(raw, data)


@pytest.mark.parametrize("item", range(len(REQUIRED) + 1))
def test_any_omitted_prerequisite_fails_closed(artifacts, item):
    _, raw, sheet = artifacts
    del sheet["prerequisites"][item]
    with pytest.raises(release.Invalid, match="every packet prerequisite"):
        release.validate_sheet(raw, release.canonical_bytes(sheet))


@pytest.mark.parametrize("mutation", [
    lambda s: s["prerequisites"].__setitem__(1, s["prerequisites"][0]),
    lambda s: s["prerequisites"].reverse(),
    lambda s: s["prerequisites"][6].update(status="measured"),
    lambda s: s["prerequisites"][0].update(reason="  "),
    lambda s: s["prerequisites"][0].pop("reason"),
    lambda s: s["prerequisites"][0].update(human_approved=True),
    lambda s: s["prerequisites"][0].update(reason={"Approval": True}),
    lambda s: s["prerequisites"][0].update(description="Resolved"),
    lambda s: s.update(maintainer=None),
    lambda s: s["overall"].update(reason=""),
    lambda s: s["overall"].update(deploy=True),
    lambda s: s["overall"].update(decision="auto_provisional"),
    lambda s: s["target_repos"][0].update(commit="e" * 40),
    lambda s: s["automated_evidence"][0].update(sha256="e" * 64),
    lambda s: s.update(packet_sha256="e" * 64),
    lambda s: s.update(release="v0.7.6"),
    lambda s: s.update(boundary="Signing allowed"),
    lambda s: s.update(human_approved=True),
], ids=[
    "duplicate", "reordered", "status", "blank-reason", "missing-reason", "approval", "nested-approval",
    "description", "missing-maintainer", "overall-reason", "execute", "auto", "target", "evidence", "digest",
    "release", "boundary", "extra-field",
])
def test_sheet_tampering_rejected(artifacts, mutation):
    _, raw, sheet = artifacts
    mutation(sheet)
    with pytest.raises(release.Invalid):
        release.validate_sheet(raw, release.canonical_bytes(sheet))


@pytest.mark.parametrize("mutation", [
    lambda p: p["prerequisites"].pop(),
    lambda p: p["questions"].pop(),
    lambda p: p["questions"][-1].update(answer="go"),
    lambda p: p["prerequisites"][6].update(status="open"),
    lambda p: p.update(maintainer="automation"),
])
def test_packet_cannot_remove_or_answer_questions(artifacts, mutation):
    packet, _, sheet = artifacts
    mutation(packet)
    raw = release.canonical_bytes(packet)
    sheet["packet_sha256"] = hashlib.sha256(raw).hexdigest()
    with pytest.raises(release.Invalid, match="packet"):
        release.validate_sheet(raw, release.canonical_bytes(sheet))


def test_packet_digest_binds_exact_bytes(artifacts):
    packet, raw, sheet = artifacts
    reformatted = json.dumps(packet, separators=(",", ":")).encode()
    assert reformatted != raw
    data = release.canonical_bytes(sheet)
    with pytest.raises(release.Invalid, match="packet_sha256"):
        release.validate_sheet(reformatted, data)
    sheet["packet_sha256"] = hashlib.sha256(reformatted).hexdigest()
    release.validate_sheet(reformatted, json.dumps(sheet).encode())


@pytest.mark.parametrize("mutation", [
    lambda c: c["target_repos"].pop(),
    lambda c: c["target_repos"][0].update(commit="main"),
    lambda c: c["target_repos"][0].update(commit="f" * 39),
    lambda c: c["target_repos"][0].update(commit="F" * 40),
    lambda c: c["target_repos"][0].update(commit="0" * 40),
    lambda c: c["target_repos"].append({**c["target_repos"][0], "repo": "MUMEI-LANG/mumei-demo"}),
    lambda c: c["automated_evidence"].clear(),
    lambda c: c["automated_evidence"].append(copy.copy(c["automated_evidence"][0])),
    lambda c: c["automated_evidence"].append({**c["automated_evidence"][0], "task_id": "other", "sha256": "d" * 64}),
    lambda c: c["automated_evidence"][0].update(sha256="0" * 64),
    lambda c: c["automated_evidence"][0].update(path="../report.json"),
    lambda c: c["automated_evidence"][0].update(path="/report.json"),
    lambda c: c["automated_evidence"][0].update(path=r"a\b"),
    lambda c: c["automated_evidence"][0].update(path="a//b"),
    lambda c: c["additional_prerequisites"][0].update(id="migration-p6"),
    lambda c: c["additional_prerequisites"][0].update(id="overall"),
    lambda c: c["additional_prerequisites"][0].update(id="maintainer"),
    lambda c: c["additional_prerequisites"][0].update(status="closed"),
    lambda c: c.update(overall="go"),
])
def test_invalid_operator_context_rejected(context, mutation):
    mutation(context)
    with pytest.raises(release.Invalid):
        release.build_packet(context)


@pytest.mark.parametrize("bad", [
    b'{"schema":"x","schema":"y"}',
    b'{"schema":NaN}',
    b'{"schema":Infinity}',
    b'{"schema":1e999}',
    br'{"schema":"\ud800"}',
    b'{"schema":"\xff"}',
    b"[" * 2000 + b"]" * 2000,
    b"",
])
def test_invalid_json_never_writes(tmp_path, capsys, bad):
    source, out = tmp_path / "source", tmp_path / "packet"
    source.write_bytes(bad)
    assert cli(capsys, 1, "generate-packet", "--context", source, "--out", out)["status"] == "error"
    assert not out.exists()


def test_fail_closed_paths_and_write_once(tmp_path, capsys, context):
    source, out, victim = [tmp_path / name for name in ("source", "packet", "victim")]
    source.write_text(json.dumps(context))
    victim.write_bytes(b"untouched")
    out.symlink_to(victim)
    alias = tmp_path / "alias"
    alias.symlink_to(tmp_path, target_is_directory=True)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    for inp, dest in ((source, out), (alias / source.name, victim), (source, alias / "new"),
                      (fifo, victim), (alias / ".." / "source", victim), (source, victim)):
        assert cli(capsys, 1, "generate-packet", "--context", inp, "--out", dest)["status"] == "error"
    assert victim.read_bytes() == b"untouched"
    assert not (tmp_path / "new").exists()
