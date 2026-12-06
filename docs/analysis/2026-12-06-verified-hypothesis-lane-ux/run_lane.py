"""Run the pinned audit CLI once and capture alternate views of its result."""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

from agent import audit, audit_sarif
from openai.resources.chat.completions import Completions

MODEL = "openai/gpt-6-luna"
BASE_URL = "https://openrouter.ai/api/v1/"


def run(lane: str, output: Path) -> None:
    if lane not in {"deterministic", "llm"}:
        raise ValueError("expected deterministic or llm lane")
    output.mkdir()
    calls = []
    gates = None
    cli_exit = None
    sdk_create = Completions.create
    exit_code = audit_sarif.audit_exit_code

    def create(resource, **kwargs):
        if lane != "llm" or kwargs.get("model") != MODEL or str(resource._client.base_url) != BASE_URL:
            calls.append({"status": "blocked_unexpected_configuration"})
            raise RuntimeError("unexpected audit LLM configuration")
        kwargs["temperature"] = 0
        call = {"temperature": kwargs["temperature"]}
        calls.append(call)
        try:
            result = sdk_create(resource, **kwargs)
        except Exception as exc:
            call["status"] = "error"
            http_status = getattr(exc, "status_code", None)
            if type(http_status) is int:
                call["http_status"] = http_status
            raise
        call["status"] = "returned"
        return result

    def capture_gate(result, *, fail_on):
        nonlocal gates
        observed = exit_code(result, fail_on=fail_on)
        gates = {fail_on: observed}
        for policy in ("high-confidence", "never"):
            gates[policy] = exit_code(result, fail_on=policy)
        (output / "human.txt").write_text(audit._format_result(result, "human") + "\n", encoding="utf-8")
        return observed

    argv = [
        "agent", "audit", "--code-file", "tiny_ledger.py", "--language", "python",
        "--format", "json", "--output", str(output / "audit.json"),
        "--sarif-output", str(output / "audit.sarif"), "--fail-on", "refuted",
    ]
    try:
        with (
            patch.object(sys, "argv", argv),
            patch.object(Completions, "create", create),
            patch.object(audit_sarif, "audit_exit_code", capture_gate),
        ):
            runpy.run_module("agent", run_name="__main__", alter_sys=True)
    except SystemExit as exc:
        cli_exit = exc.code
        raise
    finally:
        (output / "harness.json").write_text(json.dumps({
            "cli_exit": cli_exit,
            "gate_exit_codes": gates,
            "sdk_calls": calls,
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]).resolve())
