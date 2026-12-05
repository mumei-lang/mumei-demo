"""Round-7 lane identity threading tests — closed-set enforcement, backward compat."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_lane_closed_set_enforced_in_validator():
    sys.path.insert(0, str(ROOT / "scripts"))
    import validate_iteration2_v2_schemas as v2

    # minimal plan-shaped probe: lane value validation is what matters here
    plan = {"schema_version": v2.PLAN_V2_SCHEMA, "lane": "hybrid"}
    problems = v2.validate_plan_v2(plan)
    assert any("plan.lane" in p for p in problems)


def test_lane_valid_values_accepted_in_validator_keyset():
    sys.path.insert(0, str(ROOT / "scripts"))
    import validate_iteration2_v2_schemas as v2

    for lane in ("protection", "naturalistic"):
        plan = {"schema_version": v2.PLAN_V2_SCHEMA, "lane": lane}
        problems = v2.validate_plan_v2(plan)
        assert not any("plan.lane" in p for p in problems), f"{lane}: valid lane must not be rejected — unknown-key tolerance verified by shape-mismatch unknown=[]"


def test_freeze_plan_cli_rejects_unknown_lane():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_freeze_plan.py"),
         "--iteration1-report", "x", "--artifact-reference", "x", "--lane", "specimen-targeted",
         "--output", "/tmp/never.json"],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert result.returncode != 0
    assert "invalid choice" in result.stderr or "lane" in result.stderr
