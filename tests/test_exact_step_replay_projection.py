"""Projection tests using the Machine-TV function report shape."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run_native_replay import format_exact_step_columns, project_exact_step_observation  # noqa: E402


@pytest.fixture
def row():
    return {
        "exact_step_observation": {
            "profile": {
                "target_profile": "x86_64_finite_simple_v1",
                "observation_granularity": "symbolic_registers_modeled_flags_and_step_location",
            },
            "replay": {"status": "not_performed", "steps": 0},
            "reachability": {"status": "not_performed", "steps": 0},
            "hardware_observation": "not_observed",
            "exact_steps": 1,
            "unsupported_steps": 0,
            "is_exact": True,
        },
    }


def test_exact_supported_step_does_not_imply_any_observation(row):
    assert project_exact_step_observation(row) == {
        "target_profile": "x86_64_finite_simple_v1",
        "observation_granularity": "symbolic_registers_modeled_flags_and_step_location",
        "replay": {"status": "not_performed", "steps": 0},
        "reachability": {"status": "not_performed", "steps": 0},
        "hardware_observation": "not_observed",
        "exactness": "exact",
        "is_exact": True,
    }


@pytest.mark.parametrize("changes", [
    {"exact_steps": 0, "unsupported_steps": 1, "is_exact": False},
    {"exact_steps": 2, "unsupported_steps": 1},
    {"exact_steps": 0},
    {"exact_steps": None},
    {"exact_steps": True},
    {"unsupported_steps": False},
    {"unsupported_steps": None},
    {"is_exact": False},
    {"is_exact": "true"},
    {"profile": {}},
])
def test_non_exact_empty_mixed_or_invalid_steps_are_unsupported(row, changes):
    row["exact_step_observation"].update(changes)
    projection = project_exact_step_observation(row)
    assert projection["exactness"] == "unsupported"
    assert projection["is_exact"] is False


@pytest.mark.parametrize("row", [{}, {"exact_step_observation": "exact"}])
def test_missing_or_malformed_observation_does_not_use_legacy_results(row):
    row = {**row, "agree": True, "replay": {"status": "replayed", "steps": 1}}
    projection = project_exact_step_observation(row)
    assert projection["is_exact"] is False
    assert projection["exactness"] == "unsupported"
    assert projection["target_profile"] is None
    assert projection["observation_granularity"] is None
    assert projection["replay"] == {"status": "not_reported", "steps": None}
    assert projection["reachability"] == {"status": "not_reported", "steps": None}
    assert projection["hardware_observation"] == "not_observed"


def test_hardware_observation_is_independent_of_replay_and_reachability(row):
    observation = row["exact_step_observation"]
    del observation["hardware_observation"]
    observation["replay"] = {"status": "replayed", "steps": 1}
    observation["reachability"] = {"status": "reachable", "steps": 2}
    without_hardware = project_exact_step_observation(row)
    assert without_hardware["hardware_observation"] == "not_observed"
    assert without_hardware["replay"] == {"status": "replayed", "steps": 1}
    assert without_hardware["reachability"] == {"status": "reachable", "steps": 2}

    observation["hardware_observation"] = "observed"
    assert project_exact_step_observation(row) == {**without_hardware, "hardware_observation": "observed"}
    assert format_exact_step_columns(row) == {
        "replay": "replayed (1)",
        "reachability": "reachable (2)",
        "hardware_observation": "observed",
        "exactness": "exact",
    }


def test_malformed_evidence_does_not_fill_evidence_columns(row):
    row["exact_step_observation"].update(
        replay={"status": "replayed", "steps": True},
        reachability={"status": "reachable", "steps": -1},
        hardware_observation=True,
        is_exact=False,
    )
    assert format_exact_step_columns(row) == {
        "replay": "not_reported",
        "reachability": "not_reported",
        "hardware_observation": "not_observed",
        "exactness": "unsupported",
    }
