"""Check the audit-only artifact envelope without running Mumei."""

import json
import sys
from pathlib import Path


def read_object(root: Path, name: str) -> dict:
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing regular file: {name}")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"{name} must contain a JSON object")
    return value


def verify(root: Path) -> dict:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("missing regular artifact directory")
    audit = read_object(root, "audit.json")
    if not isinstance(audit.get("verification_status"), str) or not audit["verification_status"]:
        raise ValueError("audit.json is missing verification_status")
    counts = audit.get("finding_counts")
    if not isinstance(counts, dict) or not counts or any(
        type(count) is not int or count < 0 for count in counts.values()
    ):
        raise ValueError("audit.json has invalid finding_counts")
    sarif = read_object(root, "audit.sarif")
    runs = sarif.get("runs")
    if sarif.get("version") != "2.1.0" or not isinstance(runs, list) or not runs:
        raise ValueError("audit.sarif is not a SARIF 2.1.0 report with runs")
    result_count = 0
    for run in runs:
        tool = run.get("tool") if isinstance(run, dict) else None
        driver = tool.get("driver") if isinstance(tool, dict) else None
        if not isinstance(driver, dict) or driver.get("name") != "mumei-agent audit":
            raise ValueError("audit.sarif run is missing the Mumei audit driver")
        results = run.get("results")
        if not isinstance(results, list) or not all(
            isinstance(row, dict) and isinstance(row.get("ruleId"), str) for row in results
        ):
            raise ValueError("audit.sarif run has invalid results")
        result_count += len(results)
    return {"status": "validated", "sarif_runs": len(runs), "sarif_results": result_count}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 verify_audit_artifact.py <artifact-dir>")
    try:
        print(json.dumps(verify(Path(sys.argv[1])), sort_keys=True))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"audit artifact check failed: {exc}") from exc
