from __future__ import annotations

import errno
import importlib
import json
import shutil
import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import positive_control_adjudication_common as common  # noqa: E402
import starlette_positive_control_adjudication as starlette  # noqa: E402
import werkzeug_positive_control_adjudication as werkzeug  # noqa: E402

PACKET = "adjudication-packet.v0.json"
TEMPLATE = "adjudication-template.v0.json"
PREREGISTRATION = Path("docs/analysis/2026-12-11-starlette-positive-control-preregistration.md")

DENY_READ_AND_RUN = """
import errno
import runpy
import sys
from pathlib import Path

victim, script, *args = sys.argv[1:]
read_bytes = Path.read_bytes

def deny_read(path):
    if path == Path(victim):
        raise PermissionError(errno.EACCES, "Permission denied", str(path))
    return read_bytes(path)

Path.read_bytes = deny_read
sys.path.insert(0, str(Path(script).parent))
sys.argv = [script, *args]
runpy.run_path(script, run_name="__main__")
"""


def cases():
    for name, adj in (("starlette", starlette), ("werkzeug", werkzeug)):
        evidence = ROOT / adj.EVIDENCE_ROOT
        paths = adj.evidence_paths(evidence)
        shared = [
            path.relative_to(evidence).as_posix()
            for key, path in paths.items()
            if key != "run_manifest"
        ]
        shared.extend(rel for _, rel in adj.CONFIG.input_rel_paths)
        for surface, artifacts in (
            ("packet", [*shared, "run_manifest.json"]),
            ("closeout", [*shared, "run_manifest.json", PACKET, TEMPLATE, "sheet"]),
            ("validator", [*shared, "sheet"]),
        ):
            for artifact in artifacts:
                yield name, surface, artifact
    evidence = ROOT / starlette.EVIDENCE_ROOT
    for path in sorted(evidence.rglob("*")):
        if path.is_file():
            yield "starlette", "execution", path.relative_to(evidence).as_posix()
    yield "starlette", "execution", PREREGISTRATION.as_posix()


@pytest.fixture
def copied_inputs(tmp_path):
    def copy(name):
        adj = starlette if name == "starlette" else werkzeug
        evidence = tmp_path / adj.EVIDENCE_ROOT
        packet_dir = tmp_path / "packet"
        shutil.copytree(ROOT / adj.EVIDENCE_ROOT, evidence)
        shutil.copytree(ROOT / "proofs" / f"{name}_positive_control_adjudication", packet_dir)
        sheet = tmp_path / "sheet.json"
        shutil.copyfile(packet_dir / TEMPLATE, sheet)
        return adj, evidence, packet_dir, sheet

    return copy


def raise_permission_error(path):
    raise PermissionError(errno.EACCES, "Permission denied", str(path))


def deny_read_if_chmod_bypassed(victim, monkeypatch):
    victim.chmod(0)
    try:
        victim.read_bytes()
    except PermissionError:
        return False

    read_bytes = Path.read_bytes

    def read(path):
        if path == victim:
            raise_permission_error(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    return True


@pytest.mark.parametrize("interface", ["library", "cli"])
@pytest.mark.parametrize(("name", "surface", "artifact"), list(cases()))
def test_permission_denied_is_controlled(name, surface, artifact, interface, tmp_path, copied_inputs, monkeypatch):
    adj, evidence, packet_dir, sheet = copied_inputs(name)
    output = tmp_path / "output"
    victim = evidence / artifact
    if artifact == "sheet":
        victim = sheet
    elif artifact in {PACKET, TEMPLATE}:
        victim = packet_dir / artifact
    elif artifact == PREREGISTRATION.as_posix():
        victim = tmp_path / PREREGISTRATION
        victim.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / PREREGISTRATION, victim)
    injected = deny_read_if_chmod_bypassed(victim, monkeypatch)

    if surface == "packet":
        module = f"build_{name}_positive_control_adjudication_packet"
        args = ["--evidence-root", str(evidence), "--output-dir", str(output)]
        call = partial(adj.build_packet, evidence)
        error = ValueError
    elif surface == "closeout":
        module = f"build_{name}_positive_control_closeout_report"
        args = ["--evidence-root", str(evidence), "--packet-dir", str(packet_dir),
                "--adjudication", str(sheet), "--output", str(output)]
        call = partial(importlib.import_module(module).build_closeout, tmp_path, evidence, packet_dir, sheet)
        error = SystemExit
    elif surface == "validator":
        module = f"validate_{name}_positive_control_adjudication"
        args = [str(sheet), "--evidence-root", str(evidence)]
        if name == "werkzeug":
            args.extend(["--out", str(output)])
        call = partial(importlib.import_module(module).validate, sheet, evidence)
    else:
        module = "build_starlette_positive_control_report"
        args = ["--repo-root", str(tmp_path), "--output", str(output)]
        call = partial(importlib.import_module(module).build_report, tmp_path)
        error = ValueError

    if interface == "library" and surface == "validator":
        result = call()
        assert result["outcome"] == "invalid"
        assert result["completeness"] is None
        diagnostics = "\n".join(result["problems"])
    elif interface == "library":
        with pytest.raises(error, match="unreadable") as exc:
            call()
        diagnostics = str(exc.value)
    else:
        script = str(SCRIPTS / f"{module}.py")
        command = [sys.executable, script, *args]
        if surface == "execution" and artifact == "target_manifest.json":
            # Exercise the fallback even on workers where chmod denies the read.
            victim.chmod(0o600)
            injected = True
        if injected:
            command = [sys.executable, "-c", DENY_READ_AND_RUN, str(victim), script, *args]
        proc = subprocess.run(command, capture_output=True, text=True, timeout=30)
        assert proc.returncode == 1
        assert "Traceback" not in proc.stderr + proc.stdout
        if surface == "validator":
            result = json.loads(proc.stdout)
            assert result["outcome"] == "invalid"
            assert result["completeness"] is None
            diagnostics = "\n".join(result["problems"])
        else:
            diagnostics = proc.stderr

    assert "unreadable" in diagnostics
    assert str(victim) in diagnostics
    assert not output.exists()


@pytest.mark.parametrize("name", ["starlette", "werkzeug"])
def test_closeout_refuses_permission_denied_during_sheet_validation(name, copied_inputs, monkeypatch, tmp_path):
    _, evidence, packet_dir, sheet = copied_inputs(name)
    victim = evidence / "target_manifest.json"
    read_bytes = Path.read_bytes
    reads = 0

    def read(path):
        nonlocal reads
        if path == victim:
            reads += 1
            if reads == 2:
                raise_permission_error(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    closeout = importlib.import_module(f"build_{name}_positive_control_closeout_report")
    with pytest.raises(SystemExit, match="no report written"):
        closeout.build_closeout(tmp_path, evidence, packet_dir, sheet)
    assert reads == 2


def test_werkzeug_strict_closeout_refuses_permission_denied_after_sheet_read(copied_inputs, monkeypatch, tmp_path):
    _, evidence, packet_dir, sheet = copied_inputs("werkzeug")
    output = tmp_path / "output"
    sheet_read = False
    read_bytes = Path.read_bytes
    is_file = Path.is_file

    def read(path):
        nonlocal sheet_read
        data = read_bytes(path)
        if path == sheet:
            sheet_read = True
        return data

    def stat_file(path):
        if path == sheet and sheet_read:
            raise_permission_error(path)
        return is_file(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(Path, "is_file", stat_file)
    closeout = importlib.import_module("build_werkzeug_positive_control_closeout_report")
    with pytest.raises(SystemExit, match="adjudication sheet unreadable"):
        closeout.main([
            "--evidence-root", str(evidence), "--packet-dir", str(packet_dir),
            "--adjudication", str(sheet), "--sheet-provenance", str(tmp_path),
            "--output", str(output),
        ])
    assert sheet_read
    assert not output.exists()


@pytest.mark.parametrize("name", ["starlette", "werkzeug"])
def test_raw_permission_error_mutant_escapes_packet_builder(name, copied_inputs, monkeypatch):
    adj, evidence, _, _ = copied_inputs(name)
    victim = evidence / adj.CONFIG.input_rel_paths[0][1]
    deny_read_if_chmod_bypassed(victim, monkeypatch)

    with pytest.raises(ValueError, match="unreadable"):
        adj.build_packet(evidence)

    monkeypatch.setattr(common, "_read_input_bytes", Path.read_bytes)
    with pytest.raises(PermissionError, match="Permission denied"):
        adj.build_packet(evidence)
