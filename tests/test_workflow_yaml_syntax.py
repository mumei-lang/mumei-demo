"""Workflow YAML syntax regression guard.

A rebase conflict marker or malformed block scalar in a workflow file is
invisible to path-filtered CI lanes that never parse it — the breakage only
surfaces as silently absent or failed workflows on GitHub. Every workflow
must parse as YAML and must be free of merge-conflict markers.
"""
from pathlib import Path

import pytest

WORKFLOWS = sorted((Path(__file__).parent.parent / ".github" / "workflows").glob("*.yml"))


def test_workflow_files_exist():
    assert WORKFLOWS, "workflow directory drifted — this guard must not go vacuous"


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=[p.name for p in WORKFLOWS])
def test_workflow_parses_as_yaml(workflow):
    yaml_mod = pytest.importorskip("yaml", reason="PyYAML not installed in this lane — marker scan still runs unconditionally")
    yaml_mod.safe_load(workflow.read_text(encoding="utf-8"))


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=[p.name for p in WORKFLOWS])
def test_workflow_free_of_conflict_markers(workflow):
    text = workflow.read_text(encoding="utf-8")
    for marker in ("<<<<<<<", "|||||||", ">>>>>>>"):
        assert marker not in text, f"{workflow.name} carries a committed merge-conflict marker {marker!r}"
