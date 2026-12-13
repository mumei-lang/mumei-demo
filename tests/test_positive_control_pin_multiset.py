from __future__ import annotations

import copy
import importlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import positive_control_adjudication_common as common  # noqa: E402
import starlette_positive_control_adjudication as starlette  # noqa: E402
import werkzeug_positive_control_adjudication as werkzeug  # noqa: E402

COHORTS = {"starlette": starlette, "werkzeug": werkzeug}
KINDS = ["file", "file-divergent", "file-replaces", "run", "run-divergent", "run-replaces"]


@pytest.fixture(params=COHORTS)
def bundle(request, tmp_path):
    name = request.param
    adj = COHORTS[name]
    evidence = tmp_path / adj.EVIDENCE_ROOT
    shutil.copytree(ROOT / adj.EVIDENCE_ROOT, evidence)
    return name, adj, evidence


def duplicate(evidence, kind, side):
    manifest = evidence / "target_manifest.json"
    doc = json.loads(manifest.read_bytes())
    targets = doc["targets"]
    target = targets[side]
    is_file = kind.startswith("file")
    entries = target["files"] if is_file else targets
    repeated = copy.deepcopy(entries[0 if is_file else side])
    if kind.endswith("-divergent"):
        pin = repeated if is_file else repeated["files"][0]
        pin["sha256"] = "0" * 64
    if kind.endswith("-replaces"):
        entries[1 if is_file else 1 - side] = repeated
    else:
        entries.append(repeated)
    manifest.write_bytes(common.canonical_bytes(doc))
    if is_file:
        return f"target {target['run_id']} carries duplicate pin entries: {[repeated['path']]}"
    return f"carries duplicate run targets: {[repeated['run_id']]}"


@pytest.mark.parametrize("side", [0, 1], ids=["vulnerable", "patched"])
@pytest.mark.parametrize("kind", KINDS)
def test_duplicate_identifiers_fail_shared_pin_check(bundle, kind, side):
    _, adj, evidence = bundle
    diagnostic = duplicate(evidence, kind, side)
    problems = adj.verify_input_pins(evidence)
    assert any(diagnostic in problem for problem in problems), problems
    if kind.endswith("-replaces"):
        missing = "omits pre-registered pin entries" if kind.startswith("file") else "run set differs"
        assert any(missing in problem for problem in problems), problems


def test_pin_check_does_not_depend_on_entry_order(bundle):
    _, adj, evidence = bundle
    manifest = evidence / "target_manifest.json"
    doc = json.loads(manifest.read_bytes())
    doc["targets"].reverse()
    for target in doc["targets"]:
        target["files"].reverse()
    manifest.write_bytes(common.canonical_bytes(doc))
    assert adj.verify_input_pins(evidence) == []


@pytest.mark.parametrize("alias", ["case", "dot", "dot-dot", "double-slash", "backslash", "run-case"])
def test_pin_check_rejects_aliases_as_unexpected(bundle, alias):
    _, adj, evidence = bundle
    manifest = evidence / "target_manifest.json"
    doc = json.loads(manifest.read_bytes())
    target = doc["targets"][0]
    if alias == "run-case":
        original = target["run_id"]
        replacement = original.upper()
        target["run_id"] = replacement
    else:
        pin = target["files"][0]
        original = pin["path"]
        replacement = {
            "case": original.upper(),
            "dot": "./" + original,
            "dot-dot": original.split("/", 1)[0] + "/../" + original,
            "double-slash": original.replace("/", "//", 1),
            "backslash": original.replace("/", "\\"),
        }[alias]
        pin["path"] = replacement
    assert replacement != original
    manifest.write_bytes(common.canonical_bytes(doc))

    problems = adj.verify_input_pins(evidence)
    if alias == "run-case":
        assert any(f"missing {[original]} unexpected {[replacement]}" in problem for problem in problems), problems
    else:
        assert any(f"omits pre-registered pin entries: {[original]}" in problem for problem in problems), problems
        assert any(f"carries unexpected pin entries: {[replacement]}" in problem for problem in problems), problems


@pytest.mark.parametrize("kind", ["file", "run"])
@pytest.mark.parametrize("surface", ["packet", "validator", "closeout"])
def test_duplicate_reaches_controlled_cli_failure(bundle, kind, surface, tmp_path):
    name, adj, evidence = bundle
    template = adj.build_empty_template(evidence)
    diagnostic = duplicate(evidence, kind, 0)
    sheet = tmp_path / "sheet.json"
    template["target_manifest_sha256"] = common.sha256_pinned_file(evidence / "target_manifest.json")
    sheet.write_bytes(common.canonical_bytes(template))
    out = tmp_path / "out"
    if surface == "packet":
        script = f"build_{name}_positive_control_adjudication_packet"
        args = ["--output-dir", str(out)]
    elif surface == "closeout":
        script = f"build_{name}_positive_control_closeout_report"
        packet_dir = ROOT / "proofs" / f"{name}_positive_control_adjudication"
        args = ["--packet-dir", str(packet_dir), "--output", str(out)]
    else:
        script = f"validate_{name}_positive_control_adjudication"
        args = [str(sheet)]
        result = importlib.import_module(script).validate(sheet, evidence)
        assert result["outcome"] == "invalid"
        assert result["completeness"] is None
        assert any(diagnostic in problem for problem in result["problems"])

    command = [sys.executable, str(SCRIPTS / f"{script}.py"), "--evidence-root", str(evidence), *args]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=30)
    output = proc.stderr + proc.stdout
    assert proc.returncode == 1, output
    assert "Traceback" not in output
    assert diagnostic in output
    if surface == "validator":
        assert json.loads(proc.stdout)["outcome"] == "invalid"
    else:
        assert not out.exists()


@pytest.mark.parametrize("kind", ["file", "run"])
def test_set_only_mutant_accepts_identical_duplicates(bundle, kind, monkeypatch):
    _, adj, evidence = bundle
    diagnostic = duplicate(evidence, kind, 0)
    assert any(diagnostic in problem for problem in adj.verify_input_pins(evidence))
    with pytest.raises(ValueError, match="duplicate"):
        adj.build_packet(evidence)

    monkeypatch.setattr(common, "Counter", lambda keys: Counter(set(keys)))
    assert adj.verify_input_pins(evidence) == []
    assert adj.build_packet(evidence)["schema"] == adj.SCHEMA_PACKET
