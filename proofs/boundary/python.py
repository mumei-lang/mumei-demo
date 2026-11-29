"""Native fixed-result boundary driver for Python specimens.

Usage: python.py <fixed specimen tree> with JSON lines {"case", "values"} on stdin.
Each output line contains the case id, the model result, and the native observation.
"""
from __future__ import annotations

import importlib
import json
import sys


def py01_d08(values: dict) -> tuple[str | None, str]:
    ledger = importlib.import_module("ledger")
    label = values["label"]
    result = ledger.subcategory(label)
    model_result = (result if isinstance(result, str) and result.isascii() and result.isprintable()
                    and '"' not in result and "\\" not in result else None)
    return model_result, f"subcategory({label!r}) -> {result!r}"


def py02_d05(values: dict) -> tuple[int, str]:
    timesheet = importlib.import_module("timesheet")
    daily = list(values["daily"])
    result = timesheet.overtime_minutes(daily, values["threshold"])
    return result, f"overtime_minutes({daily!r}, {values['threshold']}) -> {result!r}"


def model_result(case: str, values: dict) -> tuple[int | str | None, str]:
    if case == "PY01-D08":
        return py01_d08(values)
    if case == "PY02-D05":
        return py02_d05(values)
    raise KeyError(case)


def main() -> int:
    sys.path.insert(0, sys.argv[1])
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        result, observed = model_result(request["case"], request["values"])
        print(json.dumps({"case": request["case"], "model_result": result, "observed": observed}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
