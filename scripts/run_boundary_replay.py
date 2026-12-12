#!/usr/bin/env python3
"""Check whether strengthened contracts admit native fixed results at boundary inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_contract_bench as rb  # noqa: E402
import run_native_replay as nr  # noqa: E402
from scripts import evidence_containment as ec  # noqa: E402
from port_fidelity import (atom_params, atom_return_type, mm_literal, pin_requires,
                           split_port, struct_field_types)  # noqa: E402

PROOFS_ROOT = rb.PROOFS_ROOT
DRIVER_DIR = PROOFS_ROOT / "boundary"
RESULT_PATH = PROOFS_ROOT / "boundary_replay.json"
MARKDOWN_PATH = PROOFS_ROOT / "BOUNDARY_REPLAY.md"
I64 = (-(2**63), 2**63 - 1)
PASS_KINDS = {"unconstrained", "admits"}
TRANSFER_BOUNDARY_CASES = {"PY03-D01", "PY03-D02", "PY03-D06"}
TRANSFER_SETUP_FIELDS = {"src_closed", "dst_closed", "same_account"}


def relative(path: Path) -> str:
    try:
        return path.relative_to(rb.REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def boundary_path(case: dict) -> Path:
    return rb.REPO_ROOT / case["dir"] / "boundary.json"


def validate_values(case: dict, values: dict) -> None:
    header = case["header"]
    pin_requires(header, values)
    for name, typ in atom_params(header):
        value = values[name]
        items = value if typ == "[i64]" else [value]
        if typ in {"bool", "Str"}:
            continue
        for item in items:
            if isinstance(item, bool) or not isinstance(item, int):
                raise ValueError(f"{name} must contain integers")
            if not I64[0] <= item <= I64[1]:
                raise ValueError(f"{name} value {item} is outside i64")


def read_boundary_inputs(path: Path, case: dict) -> list[dict]:
    doc = json.loads(path.read_text())
    if not isinstance(doc, dict) or set(doc) != {"inputs"} or not isinstance(doc["inputs"], list):
        raise ValueError("boundary.json must contain only an inputs array")
    if not doc["inputs"]:
        raise ValueError("boundary.json inputs must not be empty")
    names = set()
    inputs = []
    for item in doc["inputs"]:
        if not isinstance(item, dict) or set(item) not in ({"name", "values"}, {"name", "values", "setup"}):
            raise ValueError("each boundary input must contain name and values, with optional setup")
        name, values = item["name"], item["values"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError("boundary input name must be a non-empty string")
        if name in names:
            raise ValueError(f"duplicate boundary input name {name!r}")
        if not isinstance(values, dict):
            raise ValueError(f"{name}: values must be an object")
        validate_values(case, values)
        setup = item.get("setup", {})
        if not isinstance(setup, dict):
            raise ValueError(f"{name}: setup must be an object")
        if setup:
            setup_fields = TRANSFER_SETUP_FIELDS if case["id"] in TRANSFER_BOUNDARY_CASES else (
                {"active_period"} if case["id"] == "SOL03-D03" else set()
            )
            if not setup_fields:
                raise ValueError(f"{name}: setup is supported only for PY03 transfer and SOL03-D03 boundary cases")
            unknown = set(setup) - setup_fields
            if unknown:
                raise ValueError(f"{name}: unknown setup fields: {sorted(unknown)}")
            if any(not isinstance(value, bool) for value in setup.values()):
                raise ValueError(f"{name}: setup values must be booleans")
        names.add(name)
        parsed = {"name": name, "values": values}
        if setup:
            parsed["setup"] = setup
        inputs.append(parsed)
    return inputs


def load_boundaries(cases: list[dict], only: str | None = None) -> list[dict]:
    by_id = {case["id"]: case for case in cases}
    if only is not None:
        if only not in by_id:
            raise ValueError(f"unknown case {only!r}")
        selected = [by_id[only]]
    else:
        selected = [case for case in cases if boundary_path(case).is_file()]
    boundaries = []
    for case in selected:
        path = boundary_path(case)
        if not path.is_file():
            raise ValueError(f"{relative(path)} is missing")
        return_type = atom_return_type(case["header"])
        if return_type not in {"i64", "bool", "Str"}:
            fields = struct_field_types(case["prelude"], return_type)
            if not fields or any(typ not in {"i64", "bool", "Str", "[i64]"} for _, typ in fields):
                raise ValueError(f"{case['id']}: unsupported boundary return type {return_type}")
        if case["language"] not in {"python", "rust", "typescript", "go", "solidity"}:
            raise ValueError(f"no boundary driver for {case['language']}")
        boundaries.append({"case": case, "path": path, "inputs": read_boundary_inputs(path, case)})
    if not boundaries:
        raise ValueError("no boundary.json inputs found")
    return boundaries


def driver_files() -> list[Path]:
    return sorted(path for path in DRIVER_DIR.rglob("*") if path.is_file() and "__pycache__" not in path.parts)


def drivers_hash() -> str:
    h = hashlib.sha256()
    for path in driver_files():
        h.update(path.relative_to(rb.REPO_ROOT).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def boundary_hashes(boundaries: list[dict]) -> dict:
    return {
        f"{case['dir']}/boundary.json": hashlib.sha256(entry["path"].read_bytes()).hexdigest()
        for entry in boundaries
        for case in (entry["case"],)
    }


def boundary_case_hashes(boundaries: list[dict]) -> dict:
    return {entry["case"]["id"]: entry["case"]["case_hash"] for entry in boundaries}


def specimen_hashes(boundaries: list[dict]) -> dict:
    return nr.specimen_hashes([entry["case"] for entry in boundaries])


def replace_ensures(port_text: str, atom: str, ensures: str) -> str:
    if not ensures or "\n" in ensures or ";" in ensures:
        raise ValueError("candidate ensures must be one non-empty expression")
    parts = split_port(port_text, atom)
    if parts is None:
        raise ValueError(f"atom {atom!r} not found in port")
    prelude, header, body = parts
    replaced, count = re.subn(
        r"(?m)^(\s*ensures:\s*).*?;\s*$",
        lambda match: f"{match.group(1)}{ensures};",
        header,
        count=1,
    )
    if count != 1:
        raise ValueError(f"atom {atom!r} has no single-line ensures")
    return prelude + replaced + body


def pin_header(header: str, values: dict) -> str:
    pins = pin_requires(header, values)
    pinned, count = re.subn(
        r"(?m)^(\s*requires:\s*)(.*?)\s*;\s*$",
        lambda match: f"{match.group(1)}({match.group(2)}) && {pins};",
        header,
        count=1,
    )
    if count != 1:
        raise ValueError("atom has no single-line requires")
    return pinned


def append_parameter(header: str, name: str, value_type: str) -> str:
    opening = header.find("(")
    closing = header.find(")", opening + 1)
    if opening < 0 or closing < 0:
        raise ValueError("atom header has no parameter list")
    if any(param_name == name for param_name, _ in atom_params(header)):
        raise ValueError(f"atom already has parameter {name!r}")
    separator = ", " if header[opening + 1:closing].strip() else ""
    return header[:closing] + f"{separator}{name}: {value_type}" + header[closing:]


def synthetic_text(prelude: str, header: str, body: str) -> str:
    return prelude + header + "body: {\n        " + body + "\n    }\n"


def build_free_result_text(case: dict, values: dict, ensures: str | None = None) -> str:
    port_text = case["ports"]["fixed"]
    if ensures is not None:
        port_text = replace_ensures(port_text, case["atom"], ensures)
    parts = split_port(port_text, case["atom"])
    if parts is None:
        raise ValueError(f"atom {case['atom']!r} not found in fixed port")
    prelude, header, _ = parts
    header = pin_header(header, values)
    return_type = atom_return_type(header)
    if return_type in {"i64", "bool", "Str"}:
        header = append_parameter(header, "native_result", return_type)
        body = "native_result"
    else:
        fields = struct_field_types(prelude, return_type)
        body_fields = []
        for name, field_type in fields:
            parameter = f"native_{name}"
            header = append_parameter(header, parameter, field_type)
            body_fields.append(f"{name}: {parameter}")
        body = f"{return_type} {{ " + ", ".join(body_fields) + " }"
    return synthetic_text(prelude, header, body)


def build_constant_result_text(case: dict, values: dict, model_result: object,
                               ensures: str | None = None) -> str:
    port_text = case["ports"]["fixed"]
    if ensures is not None:
        port_text = replace_ensures(port_text, case["atom"], ensures)
    parts = split_port(port_text, case["atom"])
    if parts is None:
        raise ValueError(f"atom {case['atom']!r} not found in fixed port")
    prelude, header, _ = parts
    header = pin_header(header, values)
    return_type = atom_return_type(header)
    validate_model_result(case, model_result)
    if return_type in {"i64", "bool", "Str"}:
        body = boundary_result_literal(case, model_result, return_type)
    else:
        fields = struct_field_types(prelude, return_type)
        body = f"{return_type} {{ " + ", ".join(
            f"{name}: {boundary_result_literal(case, model_result[name], field_type)}"
            for name, field_type in fields) + " }"
    return synthetic_text(prelude, header, body)


def native_language_has_unbounded_integers(case: dict) -> bool:
    return case.get("language") == "python"


def boundary_result_literal(case: dict, value: object, value_type: str) -> str:
    if native_language_has_unbounded_integers(case) and value_type == "i64" and isinstance(value, int):
        if value > I64[1]:
            return f"{mm_literal(I64[1])} + {mm_literal(value - I64[1])}"
        if value < I64[0]:
            return f"{mm_literal(I64[0])} - {mm_literal(I64[0] - value)}"
    return mm_literal(value)


def validate_model_value(value: object, value_type: str, where: str,
                         allow_out_of_range: bool = False) -> None:
    if value_type == "Str":
        if not isinstance(value, str):
            raise ValueError(f"{where} must be a string")
        mm_literal(value)
    elif value_type == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"{where} must be a boolean")
    elif value_type == "i64":
        if (isinstance(value, bool) or not isinstance(value, int)
                or (not allow_out_of_range and not I64[0] <= value <= I64[1])):
            raise ValueError(f"{where} must be an i64")
    elif value_type == "[i64]":
        if not isinstance(value, list):
            raise ValueError(f"{where} must be an i64 array")
        for item in value:
            validate_model_value(item, "i64", where)
        mm_literal(value)
    else:
        raise ValueError(f"{where} has unsupported type {value_type}")


def validate_model_result(case: dict, value: object) -> None:
    return_type = atom_return_type(case["header"])
    if return_type in {"i64", "bool", "Str"}:
        validate_model_value(value, return_type, "model_result",
                             allow_out_of_range=native_language_has_unbounded_integers(case))
        return
    fields = struct_field_types(case["prelude"], return_type)
    if not isinstance(value, dict):
        raise ValueError(f"model_result for {return_type} must be an object")
    expected = {name for name, _ in fields}
    if set(value) != expected:
        raise ValueError(f"model_result fields for {return_type} must be exactly {sorted(expected)}")
    for name, field_type in fields:
        validate_model_value(
            value[name], field_type, f"model_result.{name}",
            allow_out_of_range=native_language_has_unbounded_integers(case))


def run_solidity_model(case: dict, tree: Path, request: dict, timeout: int) -> dict:
    values = request["values"]
    native_values = dict(values)
    if case["id"] == "SOL03-D03":
        native_values["active_period"] = (request.get("setup") or {}).get("active_period", False)
    args = ", ".join(nr.sol_literal(value) for value in native_values.values())
    if case["id"] in {"SOL01-D05", "SOL01-D06"}:
        test = (
            "    function test_0() public {\n"
            f"        (bool succeeded, uint256 value) = boundary_{case['id'].replace('-', '_')}({args});\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", succeeded ? \"true:\" : \"false:\", "
            "boundaryDecimal(value)));\n"
            "    }\n"
        )
    elif case["id"] in {"SOL02-D06", "SOL02-D07", "SOL03-D03"}:
        test = (
            "    function test_0() public {\n"
            f"        bool succeeded = boundary_{case['id'].replace('-', '_')}({args});\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", succeeded ? \"true\" : \"false\"));\n"
            "    }\n"
        )
    elif case["id"] in {"SOL01-D02", "SOL01-D08", "SOL02-D08"}:
        test = (
            "    function test_0() public {\n"
            f"        (bool succeeded, uint256 value) = boundary_{case['id'].replace('-', '_')}({args});\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", succeeded ? \"true\" : \"false\", "
            "\":\", boundaryDecimal(value)));\n"
            "    }\n"
        )
    elif case["id"] == "SOL03-D02":
        test = (
            "    function test_0() public {\n"
            f"        (bool succeeded, uint256 value) = boundary_SOL03_D02({args});\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", succeeded ? \"true\" : \"false\", "
            "\":\", boundaryDecimal(value)));\n"
            "    }\n"
        )
    elif case["id"] in {"SOL01-D03", "SOL03-D01"}:
        test = (
            "    function test_0() public {\n"
            f"        uint256 value = boundary_{case['id'].replace('-', '_')}({args});\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", boundaryDecimal(value)));\n"
            "    }\n"
        )
    elif case["id"] in {"SOL01-D07", "SOL03-D08"}:
        test = (
            "    function test_0() public {\n"
            f"        (bool succeeded, uint256 owed) = boundary_{case['id'].replace('-', '_')}({args});\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", succeeded ? \"true\" : \"false\", "
            "\":\", boundaryDecimal(owed)));\n"
            "    }\n"
        )
    else:
        test = (
            "    function test_0() public {\n"
            f"        (bool succeeded, uint256 bidOf, uint256 pending) = boundary_SOL02_D11({args});\n"
            "        if (!succeeded) revert(\"BOUNDARY_UNREPRESENTABLE\");\n"
            "        revert(string.concat(\"BOUNDARY_RESULT:\", boundaryDecimal(bidOf), \":\", boundaryDecimal(pending)));\n"
            "    }\n"
        )
    driver = (DRIVER_DIR / "solidity" / "sol-01-token-vault.sol.in"
              if case["id"] in {"SOL01-D02", "SOL01-D08"}
              else DRIVER_DIR / "solidity" / "sol-02-auction-wave3.sol.in"
              if case["id"] == "SOL02-D08"
              else DRIVER_DIR / "solidity" / f"{case['specimen']}.sol.in")
    results = nr.run_foundry_suite(
        case["specimen"], tree, driver,
        "BoundaryChecks", [(0, case["id"], test)], timeout)
    result = results.get("test_0()")
    if result is None:
        raise RuntimeError(f"solidity/{case['specimen']}: boundary test failed")
    reason = result.get("reason") or ""
    if result.get("status") == "Failure" and reason == "BOUNDARY_UNREPRESENTABLE":
        return {"case": case["id"], "model_result": None,
                "observed": f"{case['id']} -> reverted"}
    if case["id"] in {"SOL01-D05", "SOL01-D06"}:
        match = re.fullmatch(r"BOUNDARY_RESULT:(true|false):(\d+)", reason)
        if result.get("status") != "Failure" or not match:
            raise RuntimeError(f"Solidity {case['id']} boundary driver did not return a recognized result")
        succeeded, value = match.groups()
        value = int(value)
        return {"case": case["id"], "model_result": value,
                "observed": (f"{case['id']} -> accepted, value {value}" if succeeded == "true"
                             else f"{case['id']} -> reverted, failure value {value}")}
    if case["id"] in {"SOL02-D06", "SOL02-D07", "SOL03-D03"}:
        match = re.fullmatch(r"BOUNDARY_RESULT:(true|false)", reason)
        if result.get("status") != "Failure" or not match:
            raise RuntimeError(f"Solidity {case['id']} boundary driver did not return a recognized result")
        succeeded = match.group(1) == "true"
        return {"case": case["id"], "model_result": succeeded,
                "observed": (f"{case['id']} -> accepted, result true" if succeeded
                             else f"{case['id']} -> reverted, failure value false")}
    if case["id"] in {"SOL01-D02", "SOL01-D08", "SOL02-D08"}:
        match = re.fullmatch(r"BOUNDARY_RESULT:(true|false):(\d+)", reason)
        if result.get("status") != "Failure" or not match:
            raise RuntimeError(f"Solidity {case['id']} boundary driver did not return a recognized result")
        succeeded, value = match.groups()
        return {
            "case": case["id"],
            "model_result": {"ok": succeeded == "true", "value": int(value)},
            "observed": f"{case['id']} -> {'accepted' if succeeded == 'true' else 'reverted'}, value {value}",
        }
    if case["id"] in {"SOL01-D03", "SOL03-D01"}:
        match = re.fullmatch(r"BOUNDARY_RESULT:(\d+)", reason)
        if result.get("status") != "Failure" or not match:
            raise RuntimeError(f"Solidity {case['id']} boundary driver did not return a recognized result")
        value = int(match.group(1))
        return {
            "case": case["id"],
            "model_result": value,
            "observed": f"{case['id']} -> value {value}",
        }
    if case["id"] in {"SOL01-D07", "SOL03-D08"}:
        match = re.fullmatch(r"BOUNDARY_RESULT:(true|false):(\d+)", reason)
        if result.get("status") != "Failure" or not match:
            raise RuntimeError(f"Solidity {case['id']} boundary driver did not return a recognized result")
        succeeded, owed = match.groups()
        return {
            "case": case["id"],
            "model_result": {"ok": succeeded == "true", "owed": int(owed)},
            "observed": f"{case['id']} -> {'accepted' if succeeded == 'true' else 'reverted'}, owed {owed}",
        }
    if case["id"] == "SOL03-D02":
        match = re.fullmatch(r"BOUNDARY_RESULT:(true|false):(\d+)", reason)
        if result.get("status") != "Failure" or not match:
            raise RuntimeError("Solidity staking boundary driver did not return a recognized result")
        succeeded, value = match.groups()
        return {
            "case": case["id"],
            "model_result": {"ok": succeeded == "true", "value": int(value)},
            "observed": f"earned -> {'accepted' if succeeded == 'true' else 'reverted'}, value {value}",
        }
    if result.get("status") == "Failure" and reason == "BOUNDARY_UNREPRESENTABLE":
        return {"case": case["id"], "model_result": None,
                "observed": "bid reverted or supported setup was unavailable"}
    match = re.fullmatch(r"BOUNDARY_RESULT:(\d+):(\d+)", reason)
    if result.get("status") != "Failure" or not match:
        raise RuntimeError("Solidity boundary driver did not return a recognized result")
    bid_of, pending = int(match.group(1)), int(match.group(2))
    return {
        "case": case["id"],
        "model_result": {"bid_of": bid_of, "pending": pending},
        "observed": f"bid -> bid_of {bid_of}, pending {pending}",
    }


def run_native_model(case: dict, tree: Path, item: dict, timeout: int) -> dict:
    request = {"case": case["id"], "values": item["values"]}
    if item.get("setup"):
        request["setup"] = item["setup"]
    if case["language"] == "solidity":
        row = run_solidity_model(case, tree, request, timeout)
    else:
        rows = nr.run_native_driver(case["language"], case["specimen"], tree, [request],
                                    driver_root=DRIVER_DIR, timeout=timeout)
        row = rows.get(case["id"])
    if row is None or row.get("case", case["id"]) != case["id"]:
        raise RuntimeError(f"{case['language']} boundary driver returned no row for {case['id']}")
    model_result = row.get("model_result")
    if not isinstance(row.get("observed"), str):
        raise RuntimeError(f"{case['language']} boundary driver returned no observed text")
    if model_result is not None:
        validate_model_result(case, model_result)
    return {"model_result": model_result, "observed": row["observed"]}


def compact_verdict(result: dict) -> dict:
    return {key: result[key] for key in
            ("outcome", "status", "failure_kind", "diagnostics", "seconds", "budget_seconds") if key in result}


def classify_row(row: dict) -> str:
    free_outcome = row.get("free_result", {}).get("outcome")
    if free_outcome == "proven":
        return "unconstrained"
    if free_outcome != "refuted":
        return "inconclusive"
    if row.get("native", {}).get("model_result") is None:
        return "unrepresentable"
    constant_outcome = row.get("constant_result", {}).get("outcome")
    if constant_outcome == "proven":
        return "admits"
    if constant_outcome == "refuted":
        return "contradicts"
    return "inconclusive"


def evaluate_input(case: dict, item: dict, native: dict, mumei_bin: str, timeout: int,
                   ensures: str | None = None) -> dict:
    effective_ensures = ensures if ensures is not None else rb.header_ensures(case["header"])
    if effective_ensures is None:
        raise ValueError(f"{case['id']}: no single-line ensures")
    free_text = build_free_result_text(case, item["values"], effective_ensures)
    free_result = compact_verdict(rb.verify_text(mumei_bin, free_text, timeout))
    row = {
        "case": case["id"],
        "input": item["name"],
        "values": item["values"],
        "ensures": effective_ensures,
        "native": native,
        "free_result": free_result,
    }
    if free_result["outcome"] == "refuted" and native["model_result"] is not None:
        constant_text = build_constant_result_text(case, item["values"], native["model_result"], effective_ensures)
        row["constant_result"] = compact_verdict(rb.verify_text(mumei_bin, constant_text, timeout))
    row["classification"] = classify_row(row)
    return row


def run_boundaries(boundaries: list[dict], mumei_bin: str, timeout: int,
                   ensures: str | None = None, driver_timeout: int = 60) -> list[dict]:
    cache = {}
    rows = []
    for entry in boundaries:
        case = entry["case"]
        tree = rb.fixed_tree(rb.SPECIMENS_ROOT / case["language"] / case["specimen"], cache)
        for item in entry["inputs"]:
            native = run_native_model(case, tree, item, driver_timeout)
            rows.append(evaluate_input(case, item, native, mumei_bin, timeout, ensures))
    return rows


def render_markdown(doc: dict) -> str:
    lines = [
        "# Native boundary replay",
        "",
        "For each pinned input, a free result checks whether the contract constrains the result; "
        "if constrained, the native fixed result is checked against the contract.",
        "",
        "| Case | Input | Native fixed observation | Model result | Free-result check | Native-result check | Classification |",
        "|---|---|---|---:|---|---|---|",
    ]
    for row in doc.get("rows", []):
        observed = row["native"]["observed"].replace("|", "\\|").replace("`", "\\`")
        model_result = json.dumps(row["native"]["model_result"], ensure_ascii=True, separators=(",", ":"))
        free_status = f"{row['free_result']['outcome']} ({row['free_result']['status']})"
        constant = row.get("constant_result")
        constant_status = f"{constant['outcome']} ({constant['status']})" if constant else "not needed"
        lines.append(f"| `{row['case']}` | `{row['input']}` | `{observed}` | {model_result} | "
                     f"{free_status} | {constant_status} | **{row['classification']}** |")
    lines.extend(["", f"Verifier: `{doc.get('verifier', {}).get('version') or 'unknown'}`.",
                  f"Boundary inputs: {len(doc.get('rows', []))}.", ""])
    return "\n".join(lines)


def expected_row_keys(boundaries: list[dict]) -> list[tuple[str, str]]:
    return [(entry["case"]["id"], item["name"]) for entry in boundaries for item in entry["inputs"]]


def check(doc: dict | None, boundaries: list[dict], only: str | None = None) -> list[str]:
    if doc is None:
        return [f"{relative(RESULT_PATH)} is missing"]
    problems = []
    selected = [entry for entry in boundaries if only is None or entry["case"]["id"] == only]
    expected_cases = boundary_case_hashes(selected)
    stored_cases = doc.get("case_hashes", {})
    for case_id, digest in expected_cases.items():
        if stored_cases.get(case_id) != digest:
            problems.append(f"{case_id}: case changed since boundary replay was recorded")
    if only is None and set(stored_cases) != set(expected_cases):
        problems.append("boundary case records do not match boundary.json files")
    expected_boundaries = boundary_hashes(selected)
    stored_boundaries = doc.get("boundary_hashes", {})
    for name, digest in expected_boundaries.items():
        if stored_boundaries.get(name) != digest:
            problems.append(f"{name} changed since boundary replay was recorded")
    if only is None and set(stored_boundaries) != set(expected_boundaries):
        problems.append("boundary.json hash records do not match boundary inputs")
    if doc.get("drivers_hash") != drivers_hash():
        problems.append("boundary drivers changed since the replay was recorded")
    expected_specimens = specimen_hashes(selected)
    stored_specimens = doc.get("specimen_hashes", {})
    for name, digest in expected_specimens.items():
        if stored_specimens.get(name) != digest:
            problems.append(f"{name}: native code changed since boundary replay was recorded")
    if only is None and set(stored_specimens) != set(expected_specimens):
        problems.append("specimen hash records do not match boundary cases")

    expected = expected_row_keys(selected)
    rows = doc.get("rows", [])
    actual = [(row.get("case"), row.get("input")) for row in rows if only is None or row.get("case") == only]
    if sorted(actual) != sorted(expected) or len(actual) != len(set(actual)):
        problems.append("boundary rows do not match boundary.json inputs one to one")
    inputs = {(entry["case"]["id"], item["name"]): item
              for entry in selected for item in entry["inputs"]}
    for row in rows:
        key = (row.get("case"), row.get("input"))
        if key not in inputs:
            if only is None:
                problems.append(f"unexpected boundary row {key}")
            continue
        item = inputs[key]
        if row.get("values") != item["values"]:
            problems.append(f"{key[0]}/{key[1]}: stored values differ from boundary.json")
        case = next(entry["case"] for entry in selected if entry["case"]["id"] == key[0])
        if row.get("ensures") != rb.header_ensures(case["header"]):
            problems.append(f"{key[0]}/{key[1]}: stored ensures differ from the fixed port")
        if row.get("classification") != classify_row(row):
            problems.append(f"{key[0]}/{key[1]}: stored classification does not follow from observations")
        if row.get("classification") not in PASS_KINDS:
            problems.append(f"{key[0]}/{key[1]}: failing boundary classification "
                            f"{row.get('classification')!r}")
    if not MARKDOWN_PATH.is_file() or MARKDOWN_PATH.read_text() != render_markdown(doc):
        problems.append(f"{relative(MARKDOWN_PATH)} is out of date")
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="check the committed boundary results offline")
    parser.add_argument("--only", help="run or check one case id")
    parser.add_argument("--candidate-ensures", help="probe a candidate ensures clause without writing artifacts")
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN") or shutil.which("mumei"),
                        help="mumei binary (default: $MUMEI_BIN, then mumei on PATH)")
    parser.add_argument("--timeout", type=int, default=120, help="seconds per mumei verification")
    parser.add_argument("--driver-timeout", type=int, default=60, help="seconds for native boundary driver")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.candidate_ensures and not args.only:
        parser.error("--candidate-ensures requires --only ID")
    if args.candidate_ensures and args.check:
        parser.error("--candidate-ensures cannot be combined with --check")
    cases, errors = rb.load_cases()
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    try:
        boundaries = load_boundaries(cases, args.only)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if args.check:
        try:
            doc = json.loads(RESULT_PATH.read_text()) if RESULT_PATH.is_file() else None
        except (OSError, json.JSONDecodeError) as error:
            print(f"error: cannot read {relative(RESULT_PATH)}: {error}", file=sys.stderr)
            return 1
        problems = check(doc, boundaries, args.only)
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        if not problems:
            count = len(doc["rows"]) if args.only is None else sum(
                row["case"] == args.only for row in doc["rows"])
            print(f"ok: {count} boundary inputs")
        return 1 if problems else 0
    if not args.mumei_bin:
        parser.error("no mumei binary: pass --mumei-bin or set MUMEI_BIN")
    try:
        rows = run_boundaries(
            boundaries, args.mumei_bin, args.timeout, args.candidate_ensures, args.driver_timeout)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    failed = [row for row in rows if row["classification"] not in PASS_KINDS]
    if args.candidate_ensures is not None:
        print(json.dumps({"case": args.only, "candidate_ensures": args.candidate_ensures, "rows": rows}, indent=2))
        return 1 if failed else 0
    doc = {
        "schema": "mumei-demo.native-boundary-replay/v1",
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verifier": rb.verifier_identity(args.mumei_bin),
        "case_hashes": boundary_case_hashes(boundaries),
        "boundary_hashes": boundary_hashes(boundaries),
        "drivers_hash": drivers_hash(),
        "specimen_hashes": specimen_hashes(boundaries),
        "rows": rows,
    }
    ec.atomic_replace_pair_best_effort(
        RESULT_PATH,
        (json.dumps(doc, indent=2) + "\n").encode("utf-8"),
        MARKDOWN_PATH,
        render_markdown(doc).encode("utf-8"),
    )
    print(json.dumps({"inputs": len(rows), "passing": len(rows) - len(failed), "failing": len(failed)}, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
