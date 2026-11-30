"""Native fixed-result boundary driver for Python specimens.

Usage: python.py <fixed specimen tree> with JSON lines {"case", "values", optional "setup"} on stdin.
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


def py02_d08(values: dict) -> tuple[dict, str]:
    timesheet = importlib.import_module("timesheet")
    text = f"{values['hours']}h{values['minutes']}m"
    try:
        result = timesheet.parse_duration(text)
    except ValueError as error:
        return {"ok": False, "value": 0}, f"parse_duration({text!r}) rejected: {error}"
    return {"ok": True, "value": result}, f"parse_duration({text!r}) -> {result}"


def py03_d05(values: dict) -> tuple[dict, str]:
    ledger_module = importlib.import_module("ledger")
    entries = list(range(values["n"]))
    try:
        result = ledger_module.page(entries, values["offset"], values["limit"])
    except ValueError as error:
        return {"ok": False, "start": 0}, (
            f"page(n={values['n']}, offset={values['offset']}, limit={values['limit']}) "
            f"rejected: {error}"
        )
    if values["offset"] < 0:
        start = max(0, values["n"] + values["offset"])
    else:
        start = min(values["offset"], values["n"])
    model_result = {"ok": True, "start": start}
    observed = (
        f"page(n={values['n']}, offset={values['offset']}, limit={values['limit']})"
        f" -> {result!r}"
    )
    return model_result, observed


def py04_d10(values: dict) -> tuple[dict, str]:
    vault = importlib.import_module("vault")
    try:
        result = vault.share_expiry(values["now"], values["ttl_seconds"])
    except ValueError as error:
        return {"ok": False, "value": 0}, (
            f"share_expiry({values['now']}, {values['ttl_seconds']}) rejected: {error}"
        )
    model_result = {"ok": True, "value": result}
    observed = f"share_expiry({values['now']}, {values['ttl_seconds']}) -> {result}"
    return model_result, observed


def py03_transfer(values: dict, setup: dict) -> tuple[dict, str]:
    """Map native outcomes to (ok, src, dst, house); raised transfers are failures with unchanged balances."""
    ledger_module = importlib.import_module("ledger")
    ledger = ledger_module.Ledger()
    src = ledger.create_account({"initial_cents": values["src"]})
    dst = None
    if values["dst_exists"] and not setup.get("same_account", False):
        dst = ledger.create_account({"initial_cents": values["dst"]})
    elif setup.get("same_account", False):
        dst = src

    house = ledger.accounts[ledger_module.HOUSE_ID]
    house.balance_cents = values["house"]
    src.closed = setup.get("src_closed", False)
    if dst is not None and dst is not src:
        dst.closed = setup.get("dst_closed", False)
    dst_id = dst.id if dst is not None else max(ledger.accounts) + 1

    try:
        ledger.transfer(src.id, dst_id, values["amount"])
        ok = True
        failure = ""
    except Exception as error:
        ok = False
        failure = f": {type(error).__name__}"

    dst_balance = dst.balance_cents if dst is not None else values["dst"]
    result = {
        "ok": ok,
        "src": src.balance_cents,
        "dst": dst_balance,
        "house": house.balance_cents,
    }
    observed = (
        f"transfer(src={values['src']}, dst={values['dst']}, amount={values['amount']})"
        f" -> {result}{failure}"
    )
    return result, observed


def model_result(case: str, values: dict, setup: dict | None = None) -> tuple[object, str]:
    if case == "PY01-D08":
        return py01_d08(values)
    if case == "PY02-D05":
        return py02_d05(values)
    if case == "PY02-D08":
        return py02_d08(values)
    if case == "PY03-D05":
        return py03_d05(values)
    if case == "PY04-D10":
        return py04_d10(values)
    if case in {"PY03-D01", "PY03-D02", "PY03-D06"}:
        return py03_transfer(values, setup or {})
    raise KeyError(case)


def main() -> int:
    sys.path.insert(0, sys.argv[1])
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        result, observed = model_result(request["case"], request["values"], request.get("setup"))
        print(json.dumps({"case": request["case"], "model_result": result, "observed": observed}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
