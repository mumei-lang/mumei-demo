"""Native fixed-result boundary driver for Python specimens.

Usage: python.py <fixed specimen tree> with JSON lines {"case", "values"} on stdin.
Each output line contains the case id, an integer result when the fixed model can
represent it, and the native observation.
"""
from __future__ import annotations

import importlib
import json
import re
import sys


def py01_d08(values: dict) -> tuple[int | None, str]:
    ledger = importlib.import_module("ledger")
    label = ":".join(f"p{value}" for value in values["parts"])
    result = ledger.subcategory(label)
    match = re.fullmatch(r"p(-?\d+)", result)
    model_result = int(match.group(1)) if match else None
    return model_result, f"subcategory({label!r}) -> {result!r}"


def model_result(case: str, values: dict) -> tuple[int | None, str]:
    if case == "PY01-D08":
        return py01_d08(values)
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
