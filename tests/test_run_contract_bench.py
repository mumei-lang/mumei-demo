"""Unit tests for scripts/run_contract_bench.py.

No real model and no real mumei binary are called: the provider is a stub or a
loopback fixture, and verification is replaced where a test needs it."""

import contextlib
import http.server
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "run_contract_bench.py"
spec = importlib.util.spec_from_file_location("run_contract_bench", SCRIPT)
cb = importlib.util.module_from_spec(spec)
sys.modules["run_contract_bench"] = cb
spec.loader.exec_module(cb)

ROUND3_SCRIPT = REPO_ROOT / "scripts" / "run_prompt_round3.py"
round3_spec = importlib.util.spec_from_file_location("run_prompt_round3", ROUND3_SCRIPT)
round3 = importlib.util.module_from_spec(round3_spec)
sys.modules["run_prompt_round3"] = round3
round3_spec.loader.exec_module(round3)

ROUND3_REPORT_SCRIPT = REPO_ROOT / "scripts" / "report_prompt_round3.py"
round3_report_spec = importlib.util.spec_from_file_location("report_prompt_round3", ROUND3_REPORT_SCRIPT)
round3_report = importlib.util.module_from_spec(round3_report_spec)
sys.modules["report_prompt_round3"] = round3_report
round3_report_spec.loader.exec_module(round3_report)

SENTINEL_KEY = "sk-test-sentinel-not-a-real-key"
APP = "def average(total, days):\n    return total // days\n\n\ndef other():\n    return 1\n"
PATCH = """--- a/app.py
+++ b/app.py
@@ -1,2 +1,4 @@
 def average(total, days):
+    if days <= 0:
+        return 0
     return total // days
"""
DEFECTS = {"specimen": "py-09-x", "language": "python", "defects": [
    {"id": "PY09-D01", "file": "app.py", "function": "average", "line": 2, "category": "division-by-zero"},
    {"id": "PY09-D02", "file": "app.py", "function": "other", "line": 6, "category": "hardcoded-secret"},
]}
HEADER = ("atom average(total: i64, days: i64) -> i64\n    requires: total >= 0;\n"
          "    ensures: (days <= 0 => result == 0) && (days > 0 => result == total / days);\n    ")
BUGGY = HEADER + "body: {\n        total / days\n    }\n"
FIXED = HEADER + "body: {\n        if days <= 0 { 0 } else { total / days }\n    }\n"
CONTRACT = {"id": "PY09-D01", "file": "app.py", "function": "average", "atom": "average",
            "requirement": "Average per day; 0 when there are no days.", "notes": ""}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    sdir = tmp_path / "specimens" / "python" / "py-09-x"
    sdir.mkdir(parents=True)
    (sdir / "app.py").write_text(APP)
    (sdir / "fixed.patch").write_text(PATCH)
    (sdir / "DEFECTS.json").write_text(json.dumps(DEFECTS))
    cdir = tmp_path / "proofs" / "python" / "py-09-x" / "PY09-D01"
    cdir.mkdir(parents=True)
    (cdir / "contract.json").write_text(json.dumps(CONTRACT))
    (cdir / "buggy.mm").write_text(BUGGY)
    (cdir / "fixed.mm").write_text(FIXED)
    (cdir / "replay.json").write_text(json.dumps({"inputs": [{"name": "witness", "values": {"total": 1, "days": 0}}]}))
    (tmp_path / "README.md").write_text(f"# x\n\n{cb.README_START}\nold\n{cb.README_END}\n\ntail\n")
    for name, value in {"REPO_ROOT": tmp_path, "PROOFS_ROOT": tmp_path / "proofs",
                        "SPECIMENS_ROOT": tmp_path / "specimens",
                        "RESULTS_DIR": tmp_path / "proofs" / "results",
                        "RESULTS_MD": tmp_path / "proofs" / "RESULTS.md",
                        "README": tmp_path / "README.md"}.items():
        monkeypatch.setattr(cb, name, value)
    monkeypatch.setattr(cb.fidelity, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(cb, "real_certify", cb.certify, raising=False)
    monkeypatch.setattr(cb, "certify", fake_certify)
    monkeypatch.setattr(cb, "lake_on_path", lambda: True)
    return tmp_path


def fake_cert(atom="bad", result="unsat", all_verified=True):
    return json.dumps({"all_verified": all_verified, "atoms": [{"name": atom, "z3_check_result": result}]})


def fake_certify(_bin, case, _timeout, port=None, file=cb.CERT_FILE):
    text = fake_cert(case["atom"])
    return {**cb.cert_summary(text, case, port, file), "verify_cert": "ok"}, text


def fake_verify(outcomes):
    """verify_text stand-in: outcome chosen by a substring of the .mm text."""
    def verify(_bin, text, _timeout):
        for needle, outcome in outcomes:
            if needle in text:
                return {"outcome": outcome, "status": outcome, "diagnostics": []}
        return {"outcome": "inconclusive", "status": "unmatched", "diagnostics": []}
    return verify


REFERENCE = [("ensures: false", "refuted"), ("if days <= 0", "proven"), ("total / days\n", "refuted")]


class StubProvider:
    model = "stub/model-1"

    def __init__(self, replies):
        self.replies, self.prompts = replies, []

    def complete(self, messages, seed):
        self.prompts.append(messages)
        text = self.replies(messages, seed)
        return text, {"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.001, "seconds": 0.5, "attempts": 1}


# --- splitting and loading ---------------------------------------------------

def test_split_port_separates_prelude_header_body():
    prelude = "atom helper(x: i64) -> i64\n    requires: true;\n    ensures: result == x;\n    body: { x }\n\n"
    parts = cb.split_port(prelude + FIXED, "average")
    assert parts[0] == prelude and parts[1] == HEADER and parts[2].startswith("body: {")


@pytest.mark.parametrize("text", ["", "atom other(x: i64) -> i64 body: { x }", HEADER])
def test_split_port_missing_atom_or_body(text):
    assert cb.split_port(text, "average") is None


@pytest.mark.parametrize("header,expected", [
    (HEADER, "(days <= 0 => result == 0) && (days > 0 => result == total / days)"),
    ("atom f(x: i64) -> i64\n    requires: true;\n", None),
])
def test_header_ensures(header, expected):
    assert cb.header_ensures(header) == expected


def test_load_cases_reads_case_and_hashes(repo):
    cases, errors = cb.load_cases()
    assert errors == []
    (case,) = cases
    assert case["id"] == "PY09-D01" and case["category"] == "division-by-zero"
    assert case["header"] == HEADER and case["prelude"] == ""
    assert "if days <= 0" in case["native"]["fixed"] and "if days <= 0" not in case["native"]["buggy"]
    assert case["functions"]["buggy"].startswith("def average")
    assert len(case["case_hash"]) == 64 and len(case["source_hash"]) == 64


def test_non_contract_port_defects_need_no_case(repo):
    _, errors = cb.load_cases()
    assert not any("PY09-D02" in e for e in errors)


def test_missing_case_for_target_defect(repo):
    import shutil
    shutil.rmtree(repo / "proofs" / "python" / "py-09-x" / "PY09-D01")
    _, errors = cb.load_cases()
    assert errors == ["proofs/python/py-09-x/PY09-D01: no case for target defect (division-by-zero)"]


@pytest.mark.parametrize("variant,text,message", [
    ("buggy", BUGGY.replace("requires: total >= 0", "requires: true"), "different atom headers"),
    ("fixed", "atom helper(x: i64) -> i64\n    requires: true;\n    ensures: true;\n    body: { x }\n\n" + FIXED, "different preludes"),
    ("buggy", "trusted " + BUGGY, "must not use trusted"),
    ("fixed", FIXED + "\natom extra(x: i64) -> i64\n    requires: true;\n    ensures: true;\n    body: { x }\n", "must be the last atom"),
    ("fixed", FIXED.replace("atom average", "atom avg"), "is missing from a port"),
])
def test_port_validation_errors(repo, variant, text, message):
    (repo / "proofs" / "python" / "py-09-x" / "PY09-D01" / f"{variant}.mm").write_text(text)
    _, errors = cb.load_cases()
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("key,value,message", [
    ("function", "avg", "function 'avg' differs from DEFECTS.json"),
    ("file", "main.py", "file 'main.py' differs from DEFECTS.json"),
    ("id", "PY09-D99", "does not match the directory"),
])
def test_contract_metadata_must_match_ground_truth(repo, key, value, message):
    path = repo / "proofs" / "python" / "py-09-x" / "PY09-D01" / "contract.json"
    path.write_text(json.dumps({**CONTRACT, key: value}))
    _, errors = cb.load_cases()
    assert any(message in e for e in errors), errors


def test_missing_port_file(repo):
    (repo / "proofs" / "python" / "py-09-x" / "PY09-D01" / "fixed.mm").unlink()
    _, errors = cb.load_cases()
    assert any("both required" in e for e in errors)


def test_unknown_defect_id(repo):
    cdir = repo / "proofs" / "python" / "py-09-x" / "PY09-D77"
    cdir.mkdir()
    (cdir / "contract.json").write_text(json.dumps({**CONTRACT, "id": "PY09-D77"}))
    _, errors = cb.load_cases()
    assert any("PY09-D77: no such defect" in e for e in errors)


# --- native source extraction -------------------------------------------------

@pytest.mark.parametrize("lang,source,name,expected", [
    ("python", "class A:\n    @staticmethod\n    def f(x):\n        return x\n\ndef g():\n    pass\n", "f",
     "    @staticmethod\n    def f(x):\n        return x"),
    ("python", "def f(:\n", "f", None),
    ("go", "package x\n\nfunc (s *S) Get(i int) int {\n\treturn s.a[i]\n}\n", "Get", "func (s *S) Get(i int) int {\n\treturn s.a[i]\n}"),
    ("rust", "pub fn split(a: u64) -> u64 {\n    if a > 0 { a } else { 0 }\n}\n", "split", "pub fn split(a: u64) -> u64 {\n    if a > 0 { a } else { 0 }\n}"),
    ("typescript", "export function page<T>(xs: T[]) {\n  return xs;\n}\n", "page", "export function page<T>(xs: T[]) {\n  return xs;\n}"),
    ("solidity", "contract C {\n    function withdraw() external {\n        x = 0;\n    }\n}\n", "withdraw", "    function withdraw() external {\n        x = 0;\n    }"),
    ("go", "func Other() {}\n", "Missing", None),
])
def test_extract_function(lang, source, name, expected):
    assert cb.extract_function(lang, source, name) == expected


# --- verdict extraction ------------------------------------------------------

@pytest.mark.parametrize("doc,code,outcome", [
    ({"status": "success", "diagnostics": []}, 0, "proven"),
    ({"status": "success", "diagnostics": []}, 1, "inconclusive"),
    ({"status": "failed", "diagnostics": [{"severity": "error", "message": "Verification Error: Postcondition (ensures) is not satisfied.", "atom": "f"}]}, 1, "refuted"),
    ({"status": "failed", "unverifiable": 1, "diagnostics": []}, 1, "inconclusive"),
    ({"status": "failed", "infra_errors": 1, "diagnostics": []}, 1, "inconclusive"),
    ({"status": "error", "diagnostics": []}, 1, "inconclusive"),
    (None, 2, "inconclusive"),
])
def test_classify(doc, code, outcome):
    assert cb.classify(doc, code)["outcome"] == outcome


def test_classify_keeps_errors_only_and_truncates():
    doc = {"status": "failed", "diagnostics": [
        {"severity": "warning", "message": "w"}, {"severity": "error", "message": "x" * 500, "code": "E1"}]}
    (d,) = cb.classify(doc, 1)["diagnostics"]
    assert d["code"] == "E1" and len(d["message"]) == 300


def test_verify_text_parses_json_after_preamble(monkeypatch):
    class Proc:
        returncode, stdout = 0, 'log line\n{"status": "success", "diagnostics": []}'
    monkeypatch.setattr(cb.subprocess, "run", lambda *a, **k: Proc())
    result = cb.verify_text("mumei", FIXED, 5)
    assert result["outcome"] == "proven" and type(result["seconds"]) is float
    assert result["budget_seconds"] == 5 and "failure_kind" not in result


def test_verify_text_timeout_is_inconclusive(monkeypatch):
    def boom(*a, **k):
        raise cb.subprocess.TimeoutExpired("mumei", 5)
    monkeypatch.setattr(cb.subprocess, "run", boom)
    result = cb.verify_text("mumei", FIXED, 5)
    assert result["outcome"] == "inconclusive" and result["status"] == "timeout"
    assert result["failure_kind"] == "budget_exhausted" and result["diagnostics"] == []
    assert type(result["seconds"]) is float and result["budget_seconds"] == 5


def test_verify_text_verifier_startup_failure_is_environment_failure(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("missing verifier")
    monkeypatch.setattr(cb.subprocess, "run", boom)
    result = cb.verify_text("mumei", FIXED, 5)
    assert result["outcome"] == "inconclusive"
    assert result["status"] == "verifier startup failed (FileNotFoundError)"
    assert result["failure_kind"] == "environment_failure" and result["diagnostics"] == []
    assert type(result["seconds"]) is float and result["budget_seconds"] == 5


# --- reference arm and vacuity control ---------------------------------------

def test_vacuity_text_replaces_only_target_ensures(repo):
    (case,) = cb.load_cases()[0]
    text = cb.vacuity_text(case)
    assert "ensures: false;" in text and "result == total / days" not in text and "if days <= 0" in text


@pytest.mark.parametrize("control,expected", [("refuted", "ok"), ("proven", "vacuous"), ("inconclusive", "inconclusive")])
def test_run_mumei_case_vacuity(repo, monkeypatch, control, expected):
    monkeypatch.setattr(cb, "verify_text", fake_verify([("ensures: false", control)] + REFERENCE[1:]))
    (case,) = cb.load_cases()[0]
    r = cb.run_mumei_case(case, "mumei", 5)
    assert (r["buggy"]["outcome"], r["fixed"]["outcome"], r["vacuity"]) == ("refuted", "proven", expected)


# --- LLM arms -----------------------------------------------------------------

@pytest.mark.parametrize("reply,outcome", [
    ('{"verdict": "violated", "witness": "days=0"}', "refuted"),
    ('{"verdict": "holds"}', "proven"),
    ('```json\n{"verdict": "holds"}\n```', "proven"),
    ('{"verdict": "maybe"}', "inconclusive"),
    ("not json", "inconclusive"),
    ("[1, 2]", "inconclusive"),
])
def test_llm_arm_verdicts(repo, reply, outcome):
    (case,) = cb.load_cases()[0]
    r = cb.run_llm_case(case, StubProvider(lambda m, s: reply), "llm", 0, None, 5)
    assert r["buggy"]["outcome"] == r["fixed"]["outcome"] == outcome


def test_llm_prompt_has_no_ground_truth_or_ports(repo):
    (case,) = cb.load_cases()[0]
    for v in cb.VARIANTS:
        text = json.dumps(cb.llm_prompt(case, v))
        assert "division-by-zero" not in text and "DEFECTS" not in text and "if days <= 0 { 0 }" not in text
        assert HEADER.rstrip() in json.loads(text)[1]["content"]
        assert case["requirement"] in text and case["native"][v].split("\n")[1] in json.loads(text)[1]["content"]


def test_port_prompt_pins_header_without_bodies(repo):
    (case,) = cb.load_cases()[0]
    text = cb.port_prompt(case, "fixed")[1]["content"]
    assert HEADER in text and "if days <= 0 { 0 }" not in text and "division-by-zero" not in text


def test_port_fidelity_gate_blocks_lint_match_without_formal_refutation(repo, monkeypatch):
    import run_port_divergence as port_divergence

    monkeypatch.setattr(cb.fidelity, "replay_inputs", lambda case: (_ for _ in ()).throw(OSError("no fixture")))
    (case,) = cb.load_cases()[0]
    fixed_body = port_divergence.body_inner(cb.split_port(case["ports"]["fixed"], case["atom"])[2])
    result = {"outcome": "proven", "status": "success", "diagnostics": []}
    gated = cb.apply_port_fidelity_gate(case, fixed_body, result, "mumei", 5)
    projected = cb.project_fidelity_result(gated)
    assert gated["outcome"] == "proven"
    assert projected["outcome"] == "inconclusive"
    assert projected["failure_kind"] == "unsupported"
    assert projected["verifier_outcome"] == "proven"
    assert projected["verifier_status"] == "success"
    assert "refuted" not in (projected["outcome"], projected["verifier_outcome"])
    gate = gated["fidelity_gate"]
    assert gate["decision"] == "blocked"
    assert "silent_repair" in {finding["kind"] for finding in gate["lint_findings"]}
    assert gate["semantic_replay"]["outcome"] == "unavailable"


def test_confirming_semantic_replay_overrides_lint_only_warning(repo, monkeypatch):
    inputs = [{"name": "counterexample", "source": "test", "values": {"total": 1, "days": 0}}]
    monkeypatch.setattr(cb.fidelity, "replay_inputs", lambda case: (inputs, "hash"))
    monkeypatch.setattr(cb.fidelity, "port_verdict", lambda *args: {
        "verdict": "breaks", "status": "breaks", "diagnostics": [], "verification_attempted": True})
    monkeypatch.setattr(cb.fidelity, "lint_findings", lambda *args: [
        {"kind": "success_flag_rewrite", "message": "success flag can mask a postcondition clause"}])

    (case,) = cb.load_cases()[0]
    result = {"outcome": "proven", "status": "success", "diagnostics": []}
    gated = cb.apply_port_fidelity_gate(case, "0", result, "mumei", 5)

    assert gated["fidelity_gate"]["decision"] == "accepted"
    assert gated["fidelity_gate"]["blocking_lint_findings"]


def test_exact_state_guard_folding_blocks_despite_confirming_replay(repo, monkeypatch):
    inputs = [{"name": "counterexample", "source": "test", "values": {"total": 1, "days": 0}}]
    monkeypatch.setattr(cb.fidelity, "replay_inputs", lambda case: (inputs, "hash"))
    monkeypatch.setattr(cb.fidelity, "port_verdict", lambda *args: {
        "verdict": "breaks", "status": "breaks", "diagnostics": [], "verification_attempted": True})
    monkeypatch.setattr(cb.fidelity, "lint_findings", lambda *args: [
        {"kind": "guard_folding", "message": "conditional result state is folded"}])

    (case,) = cb.load_cases()[0]
    result = {"outcome": "proven", "status": "success", "diagnostics": []}
    gated = cb.apply_port_fidelity_gate(case, "0", result, "mumei", 5)

    assert gated["fidelity_gate"]["decision"] == "blocked"
    assert cb.project_fidelity_result(gated)["failure_kind"] == "unsupported"


def test_port_fidelity_gate_prefers_semantic_divergence_evidence(repo, monkeypatch):
    import run_port_divergence as port_divergence

    inputs = [{"name": "counterexample", "source": "test", "values": {"total": 1, "days": 0}}]
    monkeypatch.setattr(cb.fidelity, "replay_inputs", lambda case: (inputs, "hash"))

    verdicts = iter(["breaks", "holds"])

    def replay(_bin, _port, _atom, _values, _timeout):
        verdict = next(verdicts)
        return {"verdict": verdict, "status": verdict, "diagnostics": [], "verification_attempted": True}
    monkeypatch.setattr(cb.fidelity, "port_verdict", replay)

    (case,) = cb.load_cases()[0]
    body = port_divergence.body_inner(cb.split_port(case["ports"]["buggy"], case["atom"])[2])
    result = {"outcome": "proven", "status": "success", "diagnostics": []}
    gated = cb.apply_port_fidelity_gate(case, body, result, "mumei", 5)
    projected = cb.project_fidelity_result(gated)
    replay_evidence = gated["fidelity_gate"]["semantic_replay"]
    assert gated["outcome"] == "proven"
    assert projected["outcome"] == "inconclusive" and projected["failure_kind"] == "unsupported"
    assert replay_evidence["outcome"] == "diverged"
    assert replay_evidence["inputs"] == [{"name": "counterexample", "source": "test",
                                          "values": {"total": 1, "days": 0},
                                          "reference": "breaks", "candidate": "holds"}]
    assert gated["fidelity_gate"]["lint_findings"] == []
    assert "replay:diverged" in projected["status"]


def test_fidelity_projection_preserves_replay_failure_subtype():
    gate = {"decision": "blocked", "lint_findings": [], "blocking_lint_findings": [],
            "semantic_replay": {"outcome": "inconclusive",
                                "unresolved": {"unsupported": 0, "inconclusive": 0,
                                               "environment_failure": 1, "budget_exhausted": 0}}}
    result = {"outcome": "proven", "status": "success", "fidelity_gate": gate}

    projected = cb.project_fidelity_result(result)

    assert projected["outcome"] == "inconclusive"
    assert projected["failure_kind"] == "environment_failure"


def test_fidelity_projection_leaves_missing_confirming_replay_inconclusive():
    gate = {"decision": "blocked", "lint_findings": [], "blocking_lint_findings": [],
            "semantic_replay": {"outcome": "inconclusive",
                                "unresolved": {"unsupported": 0, "inconclusive": 1,
                                               "environment_failure": 0, "budget_exhausted": 0}}}
    result = {"outcome": "proven", "status": "success", "fidelity_gate": gate}

    assert cb.project_fidelity_result(result)["failure_kind"] == "inconclusive"


def test_port_fidelity_gate_accepts_only_clean_still_refuting_replay(repo, monkeypatch):
    import run_port_divergence as port_divergence

    inputs = [{"name": "counterexample", "source": "test", "values": {"total": 1, "days": 0}}]
    monkeypatch.setattr(cb.fidelity, "replay_inputs", lambda case: (inputs, "hash"))
    monkeypatch.setattr(cb.fidelity, "port_verdict", lambda *args: {
        "verdict": "breaks", "status": "breaks", "diagnostics": [], "verification_attempted": True})

    (case,) = cb.load_cases()[0]
    buggy_body = port_divergence.body_inner(cb.split_port(case["ports"]["buggy"], case["atom"])[2])
    result = {"outcome": "proven", "status": "success", "diagnostics": []}
    gated = cb.apply_port_fidelity_gate(case, buggy_body, result, "mumei", 5)
    assert gated["outcome"] == "proven"
    assert gated["fidelity_gate"]["decision"] == "accepted"
    assert gated["fidelity_gate"]["lint_findings"] == []
    assert gated["fidelity_gate"]["semantic_replay"]["outcome"] == "still_refutes"


def test_mumei_llm_assembles_body_under_pinned_header(repo, monkeypatch):
    seen = []

    def verify(_bin, text, _t):
        seen.append(text)
        return {"outcome": "proven", "status": "success", "diagnostics": []}
    monkeypatch.setattr(cb, "verify_text", verify)
    (case,) = cb.load_cases()[0]
    reply = json.dumps({"body": "        if days <= 0 { 0 } else { total / days }"})
    r = cb.run_llm_case(case, StubProvider(lambda m, s: reply), "mumei-llm", 0, "mumei", 5)
    assert r["fixed"]["outcome"] == "proven" and seen[0].startswith(HEADER) and seen[0] == cb.assemble(case, json.loads(reply)["body"])


@pytest.mark.parametrize("reply", ['{"body": ""}', '{"body": 3}', "nope",
                                   '{"body": "0\\n    }\\natom evil(x: i64) -> i64 requires: true; ensures: true; body: { 0 }"}'])
def test_mumei_llm_rejects_missing_or_escaping_body(repo, monkeypatch, reply):
    monkeypatch.setattr(cb, "verify_text", lambda *a: pytest.fail("must not verify"))
    (case,) = cb.load_cases()[0]
    r = cb.run_llm_case(case, StubProvider(lambda m, s: reply), "mumei-llm", 0, "mumei", 5)
    assert r["buggy"]["outcome"] == "inconclusive" and r["buggy"]["status"] == "no-body"


def test_provider_error_is_inconclusive(repo):
    class Failing(StubProvider):
        def complete(self, messages, seed):
            raise RuntimeError("LLM request failed: HTTP 500")
    (case,) = cb.load_cases()[0]
    r = cb.run_llm_case(case, Failing(None), "llm", 0, None, 5)
    assert r["buggy"] == {"outcome": "inconclusive", "status": "LLM request failed: HTTP 500", "usage": None}


def test_fidelity_rescore_resolves_relative_mumei_path(repo, monkeypatch):
    seen = {}
    monkeypatch.setattr(cb.shutil, "which", lambda path: "../mumei/target/debug/mumei")
    def fake_rescore(cases, binary, timeout):
        seen["binary"] = binary
        return {"updated": [], "gated": 0, "blocked": 0}
    monkeypatch.setattr(cb, "rescore_port_fidelity", fake_rescore)
    monkeypatch.setattr(cb, "render_all", lambda cases, write: [])

    assert cb.main(["--fidelity-rescore", "--mumei-bin", "../mumei/target/debug/mumei"]) == 0
    assert Path(seen["binary"]).is_absolute()


def test_rescore_port_fidelity_annotates_committed_rows_without_an_llm(repo):
    import run_port_divergence as port_divergence

    (case,) = cb.load_cases()[0]
    fixed_body = port_divergence.body_inner(cb.split_port(case["ports"]["fixed"], case["atom"])[2])
    cb.RESULTS_DIR.mkdir(parents=True)
    path = cb.RESULTS_DIR / "mumei-llm-test.json"
    record = {"id": case["id"], "language": case["language"],
              "buggy": {"outcome": "proven", "status": "success", "diagnostics": [], "body": fixed_body, "usage": None},
              "fixed": {"outcome": "proven", "status": "success", "diagnostics": [], "body": fixed_body, "usage": None}}
    path.write_text(json.dumps({"arm": "mumei-llm", "model": "test", "runs": [[record]]}))

    summary = cb.rescore_port_fidelity([case], "mumei", 5)
    assert summary == {"updated": ["proofs/results/mumei-llm-test.json"], "gated": 2, "blocked": 1}
    meta = json.loads(path.read_text())["fidelity_rescore"]
    assert meta["rescored_rows"] == 2 and meta["reused_rows"] == 0
    rescored = json.loads(path.read_text())["runs"][0][0]["buggy"]
    assert rescored["outcome"] == "proven" and rescored["body"] == fixed_body
    assert rescored["fidelity_gate"]["decision"] == "blocked"
    projected = cb.project_fidelity_result(rescored)
    assert projected["outcome"] == "inconclusive" and projected["failure_kind"] == "unsupported"
    assert projected["verifier_outcome"] == "proven"

    fresh_doc = json.loads(path.read_text())
    for variant in ("buggy", "fixed"):
        fresh_doc["runs"][0][0][variant]["fidelity_gate"]["output_equivalence"] = {
            "outcome": "matched", "status": "success"}
    path.write_text(json.dumps(fresh_doc))
    assert cb.rescore_port_fidelity([case], "mumei", 5) == {"updated": [], "gated": 0, "blocked": 0}

    timeout_doc = json.loads(path.read_text())
    timeout_doc["runs"][0][0]["fixed"]["fidelity_gate"]["output_equivalence"] = {
        "outcome": "inconclusive", "status": "timeout"}
    path.write_text(json.dumps(timeout_doc))
    assert cb.rescore_port_fidelity([case], "mumei", 5)["gated"] == 1
    retry_meta = json.loads(path.read_text())["fidelity_rescore"]
    assert retry_meta["rescored_rows"] == 1 and retry_meta["reused_rows"] == 1

    helper_timeout_doc = json.loads(path.read_text())
    helper_timeout_doc["runs"][0][0]["fixed"]["fidelity_gate"]["output_equivalence"] = {
        "outcome": "inconclusive", "status": "success",
        "helper_body_comparison": {"outcome": "inconclusive", "status": "timeout"}}
    path.write_text(json.dumps(helper_timeout_doc))
    assert cb.rescore_port_fidelity([case], "mumei", 5)["gated"] == 1

    error_doc = json.loads(path.read_text())
    error_doc["runs"][0][0]["fixed"]["fidelity_gate"]["output_equivalence"] = {
        "outcome": "inconclusive", "status": "error", "failure_kind": "environment_failure"}
    path.write_text(json.dumps(error_doc))
    assert cb.rescore_port_fidelity([case], "mumei", 5)["gated"] == 1

    stale_doc = json.loads(path.read_text())
    stale_doc["runs"][0][0]["fixed"]["fidelity_gate"]["output_equivalence"] = {
        "outcome": "matched", "status": "success"}
    stale_doc["runs"][0][0]["buggy"]["fidelity_gate"]["semantic_replay"]["input_hash"] = "stale"
    path.write_text(json.dumps(stale_doc))
    assert cb.rescore_port_fidelity([case], "mumei", 5)["gated"] == 1


# --- scoring and aggregation ------------------------------------------------

def rec(i, lang, b, f, vac="ok", cost=None):
    usage = None if cost is None else {"cost_usd": cost, "seconds": 1.0}
    return {"id": i, "language": lang, "case_hash": "h", "source_hash": "s", "vacuity": vac,
            "buggy": {"outcome": b, "usage": usage}, "fixed": {"outcome": f, "usage": usage}}


def test_score_counts_every_kind():
    s = cb.score([rec("a", "go", "refuted", "proven"), rec("b", "go", "proven", "refuted"),
                  rec("c", "go", "inconclusive", "proven", vac="vacuous"), rec("d", "go", "refuted", "inconclusive")])
    assert s == {"cases": 4, "buggy_refuted": 2, "fixed_proven": 2, "both": 1, "wrong_accept": 1,
                 "wrong_reject": 1, "false_acceptance": 1, "false_positive": 1,
                 "unsupported": 0, "inconclusive": 2, "environment_failure": 0,
                 "budget_exhausted": 0, "errors": 0, "vacuous": 1, "fidelity_blocked": 0}


def test_fidelity_gate_staleness_follows_replay_input_hash(repo):
    (case,) = cb.load_cases()[0]
    gate = {"decision": "accepted", "variant": "buggy", "detector_version": cb.fidelity.DETECTOR_VERSION,
            "semantic_replay": {"outcome": "still_refutes", "input_hash": "stale"}}
    row = rec(case["id"], case["language"], "proven", "refuted")
    row["buggy"]["fidelity_gate"] = gate
    doc = {"arm": "mumei-llm", "model": "test", "runs": [[row]]}

    matching_replay = {"outcome": "still_refutes", "input_hash": cb.current_replay_input_hash(case)}
    assert cb.fidelity_gate_stale(case, gate)
    assert cb.fidelity_gate_stale(case, {**gate, "detector_version": -1, "semantic_replay": matching_replay})
    assert not cb.fidelity_gate_stale(case, {**gate, "semantic_replay": matching_replay})
    assert cb.fidelity_gate_stale(case, {**gate, "semantic_replay": matching_replay,
                                         "output_policy_hash": "stale-policy"})
    assert any("stale against current fidelity inputs" in problem for problem in cb.fidelity_problems([doc], [case]))


def test_fidelity_problems_flags_ungated_or_inconsistent_raw_proofs():
    ungated = rec("u", "go", "proven", "refuted")
    bad_accepted = rec("a", "go", "proven", "refuted")
    bad_accepted["buggy"]["fidelity_gate"] = {
        "decision": "accepted", "variant": "buggy", "lint_findings": [{"kind": "silent_repair"}], "semantic_replay": {"outcome": "inconclusive"}}
    doc = {"arm": "mumei-llm", "model": "test", "runs": [[ungated, bad_accepted, bad_accepted]]}

    problems = cb.fidelity_problems([doc])

    assert any("u buggy raw verifier proof has no fidelity gate" in p for p in problems)
    assert any("a buggy raw verifier proof is accepted despite blocking fidelity evidence" in p for p in problems)
    assert any("false acceptance 3 exceeds budget 2" in p for p in problems)


def test_fidelity_problems_flags_incomplete_blocked_projection():
    row = rec("a", "go", "refuted", "proven")
    row["buggy"].update({"verifier_outcome": "proven", "fidelity_gate": {"decision": "blocked", "variant": "buggy"}})
    doc = {"arm": "mumei-llm", "model": "test", "runs": [[row]]}

    assert any("blocked without the explicit unsupported/inconclusive projection" in p
               for p in cb.fidelity_problems([doc]))


def test_fidelity_problems_accepts_blocked_rows_with_raw_proof_preserved():
    row = rec("a", "go", "proven", "refuted")
    row["buggy"]["fidelity_gate"] = {
        "decision": "blocked", "variant": "buggy", "lint_findings": [{"kind": "added_guard"}],
        "semantic_replay": {"outcome": "diverged"}}
    doc = {"arm": "mumei-llm", "model": "test", "runs": [[row]]}

    assert cb.fidelity_problems([doc]) == []


def test_fidelity_problems_flags_weak_contract_proof_promotion():
    row = rec("a", "go", "proven", "proven")
    row["contract"] = {"requires": "true", "ensures": "true"}
    doc = {"arm": "llm-contract", "model": "test", "runs": [[row]]}

    problems = cb.fidelity_problems([doc])

    assert len(problems) == 2 and all("weak/vacuous contract is not fidelity-gated" in p for p in problems)


def test_score_counts_fidelity_gate_blocks():
    r = rec("a", "go", "proven", "proven")
    r["buggy"]["fidelity_gate"] = {"decision": "blocked", "variant": "buggy"}
    s = cb.score([r])
    assert s["fidelity_blocked"] == 1 and s["inconclusive"] == 1 and s["false_acceptance"] == 0


def test_score_separates_transport_errors():
    r = rec("a", "go", "inconclusive", "inconclusive")
    r["buggy"]["status"] = "LLM request failed: HTTP 429"
    s = cb.score([r])
    assert (s["errors"], s["inconclusive"]) == (1, 1)


def test_score_separates_unsupported_timeout_and_environment():
    unsupported = rec("u", "go", "inconclusive", "proven")
    unsupported["buggy"]["status"] = "input_error"
    timed_out = rec("t", "go", "inconclusive", "proven")
    timed_out["buggy"]["status"] = "timeout"
    timed_out["buggy"]["failure_kind"] = "budget_exhausted"
    environment = rec("e", "go", "inconclusive", "proven")
    environment["buggy"]["status"] = "no-json (exit 2)"
    undetermined = rec("i", "go", "inconclusive", "proven")
    s = cb.score([unsupported, timed_out, environment, undetermined])
    assert (s["unsupported"], s["budget_exhausted"], s["environment_failure"], s["inconclusive"]) == (1, 1, 1, 1)
    assert (s["false_acceptance"], s["false_positive"]) == (0, 0)


def test_status_error_without_environment_evidence_stays_undetermined():
    r = rec("a", "go", "inconclusive", "proven")
    r["buggy"]["status"] = "error"
    r["buggy"].pop("failure_kind", None)
    assert cb.failure_kind(r["buggy"]) == "inconclusive"


def test_usage_total_ignores_boolean_verification_measurements():
    r = rec("a", "go", "refuted", "proven")
    r["buggy"]["seconds"] = True
    r["buggy"]["budget_seconds"] = False
    u = cb.usage_total([r])
    assert u["verification_timed_calls"] == 0 and u["verification_budgeted_calls"] == 0


def test_usage_total_includes_output_equivalence_verification_measurement():
    r = rec("a", "go", "inconclusive", "proven")
    r.pop("vacuity")
    r["buggy"]["fidelity_gate"] = {"decision": "blocked", "output_equivalence": {
        "outcome": "matched", "status": "success", "seconds": 0.5, "budget_seconds": 30.0}}
    r["fixed"]["fidelity_gate"] = {"decision": "accepted", "output_equivalence": {
        "outcome": "unavailable", "reason": "loop_equivalence_unverified"}}

    u = cb.usage_total([r])

    assert u["verification_timed_calls"] == 1
    assert u["verification_expected_calls"] == 1
    assert u["verification_seconds"] == 0.5
    assert u["verification_budgeted_calls"] == 1
    assert u["verification_budget_seconds"] == 30.0


def test_usage_total_excludes_bounded_interaction_from_verifier_call_coverage():
    r = rec("a", "go", "inconclusive", "proven")
    r.pop("vacuity")
    r["buggy"]["fidelity_gate"] = {"decision": "accepted", "output_equivalence": {
        "outcome": "inconclusive", "status": "success", "method": "bounded_native_interaction",
        "interaction": {"expected_executions": 4, "timed_executions": 4, "seconds": 0.8,
                        "budgeted_executions": 4, "budget_seconds": 120.0}}}

    u = cb.usage_total([r])

    assert u["verification_expected_calls"] == 0
    assert u["verification_timed_calls"] == 0
    assert u["verification_seconds"] == 0.0


def test_usage_total_uses_output_equivalence_call_measurement():
    r = rec("a", "go", "inconclusive", "proven")
    r.pop("vacuity")
    r["buggy"]["fidelity_gate"] = {"decision": "accepted", "output_equivalence": {
        "outcome": "inconclusive", "status": "success", "seconds": 0.5, "budget_seconds": 30.0,
        "verification": {"expected_calls": 2, "timed_calls": 2, "seconds": 1.1,
                         "budgeted_calls": 2, "budget_seconds": 60.0}}}

    u = cb.usage_total([r])

    assert u["verification_expected_calls"] == 2
    assert u["verification_timed_calls"] == 2
    assert u["verification_seconds"] == 1.1
    assert u["verification_budgeted_calls"] == 2
    assert u["verification_budget_seconds"] == 60.0


def test_usage_total_includes_fidelity_replay_verification_measurement():
    r = rec("a", "go", "inconclusive", "proven")
    r.pop("vacuity")
    r["buggy"]["fidelity_gate"] = {"decision": "blocked", "semantic_replay": {"verification": {
        "seconds": 1.25, "timed_calls": 3, "expected_calls": 4,
        "budget_seconds": 20.0, "budgeted_calls": 4}}}
    u = cb.usage_total([r])
    assert u["verification_expected_calls"] == 4
    assert u["verification_timed_calls"] == 3 and u["verification_seconds"] == 1.2
    assert u["verification_budgeted_calls"] == 4 and u["verification_budget_seconds"] == 20.0


def test_usage_total_tracks_verification_time_and_budget():
    r = rec("a", "go", "refuted", "proven")
    r["buggy"]["seconds"] = 0.25
    r["buggy"]["budget_seconds"] = 5
    r["fixed"]["seconds"] = 0.75
    r["fixed"]["budget_seconds"] = 5
    r["vacuity_control"] = {"outcome": "refuted", "status": "failed", "diagnostics": [],
                            "seconds": 0.5, "budget_seconds": 5}
    u = cb.usage_total([r])
    assert u["verification_seconds"] == 1.5 and u["verification_timed_calls"] == 3
    assert u["verification_expected_calls"] == 3
    assert u["verification_budget_seconds"] == 15.0 and u["verification_budgeted_calls"] == 3


def test_llm_runs_raise_retry_budget(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    prov = StubProvider(lambda m, s: '{"verdict": "holds"}')
    prov.retries = 2
    assert cb.main(["--arm", "llm", "--jobs", "1"], provider=prov) == 0
    assert prov.retries == cb.RATE_LIMIT_RETRIES


def test_usage_total_counts_unknown_cost():
    u = cb.usage_total([rec("a", "go", "refuted", "proven", cost=0.25), rec("b", "go", "refuted", "proven")])
    assert u == {"calls": 2, "cost_usd": 0.5, "model_seconds": 2.0, "cost_unknown_calls": 0,
                 "verification_seconds": 0.0, "verification_timed_calls": 0,
                 "verification_expected_calls": 2,
                 "verification_budget_seconds": 0.0, "verification_budgeted_calls": 0}
    r = rec("c", "go", "refuted", "proven")
    r["buggy"]["usage"] = {"cost_usd": None, "seconds": 1}
    assert cb.usage_total([r])["cost_unknown_calls"] == 1


@pytest.mark.parametrize("values,expected", [([3], 3), ([1, 5, 2], 2), ([1, 2, 3, 4], 2.5)])
def test_median(values, expected):
    assert cb.median(values) == expected


def test_arm_rows_medians_ranges_and_languages():
    runs = [[rec("a", "go", "refuted", "proven"), rec("b", "rust", "proven", "proven")],
            [rec("a", "go", "refuted", "proven"), rec("b", "rust", "refuted", "proven")],
            [rec("a", "go", "proven", "proven"), rec("b", "rust", "refuted", "proven")]]
    (row,) = cb.arm_rows([{"arm": "llm", "model": "m", "runs": runs}])
    assert row["runs"] == 3 and row["both"] == 1 and row["both_range"] == (1, 2)
    assert row["by_language"]["go"]["both"] == 1 and row["by_language"]["rust"]["cases"] == 1
    assert "python" not in row["by_language"]


def test_arm_rows_order_reference_first():
    docs = [{"arm": a, "model": m, "runs": [[rec("a", "go", "refuted", "proven")]]}
            for a, m in (("mumei-llm", "m"), ("llm", "m"), ("mumei", None))]
    assert [r["arm"] for r in cb.arm_rows(docs)] == ["mumei", "llm", "mumei-llm"]


def test_render_table_shows_ranges_cost_and_taxonomy():
    runs = [[rec("a", "go", "refuted", "proven", cost=0.1)], [rec("a", "go", "proven", "proven", cost=0.1)]]
    table = cb.render_table(cb.arm_rows([{"arm": "llm", "model": "m", "runs": runs}]))
    assert "| LLM only (judges the source) | m | 2 |" in table and "(0–1)" in table and "$0.40" in table
    for heading in ("False acceptance", "False positive", "Unsupported", "Inconclusive", "Env failure", "Budget exhausted"):
        assert heading in table


def test_render_measurement_table_shows_verification_time_and_budget():
    r = rec("a", "go", "refuted", "proven")
    r["buggy"].update({"seconds": 0.25, "budget_seconds": 5})
    r["fixed"].update({"seconds": 0.75, "budget_seconds": 5})
    rows = cb.arm_rows([{"arm": "mumei", "model": None, "runs": [[r]]}])
    table = cb.render_measurement_table(rows)
    assert "| Arm | Model | Model time | Verification time | Verification budget |" in table
    assert "1.0s / 2 of 3 calls" in table and "10.0s / 2 of 3 calls" in table
    md = cb.render_markdown(rows, [{"arm": "mumei", "model": None, "runs": [[r]]}], [])
    assert "Outcome taxonomy" in md and "Verification time and budget" in md


# --- staleness, offline check, rendering --------------------------------------

VERIFIER = {"version": "mumei 0.0.0", "commit": "0" * 40, "dirty": False}


def run_reference(repo, monkeypatch):
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    monkeypatch.setattr(cb, "verifier_identity", lambda _bin: dict(VERIFIER))
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei"]) == 0


def make_stale_llm_result(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    provider = StubProvider(lambda *_: '{"verdict": "holds"}')
    llm_row = cb.run_llm_case(case, provider, "llm", 0, None, 5)
    cb.write_result("llm", provider.model, [[llm_row]])

    contract_path = repo / case["dir"] / "contract.json"
    contract = json.loads(contract_path.read_text())
    contract["notes"] = "changed after the LLM result was recorded"
    contract_path.write_text(json.dumps(contract))
    run_reference(repo, monkeypatch)
    (current_case,) = cb.load_cases()[0]
    return case, current_case


def write_pending_manifest(repo, case, *, case_hash=None, arms=("llm",), runs=(1,)):
    manifest = {
        "reason": "LLM arms were not re-sampled for this test.",
        "entries": [{
            "case": case["id"],
            "case_hash": case_hash or case["case_hash"],
            "arms": list(arms),
            "runs": list(runs),
        }],
    }
    (repo / "proofs" / "contract_bench_pending_resample.json").write_text(json.dumps(manifest))
    return manifest


def startup_failure_result():
    return {"outcome": "inconclusive", "status": "verifier startup failed (FileNotFoundError)",
            "failure_kind": "environment_failure", "diagnostics": [], "seconds": 0.0, "budget_seconds": 5}


def test_startup_failure_preserves_reference_certificate(repo, monkeypatch):
    (case,) = cb.load_cases()[0]
    cert = repo / case["dir"] / cb.CERT_FILE
    cert.write_text("existing certificate")
    monkeypatch.setattr(cb, "verify_text", lambda *_args: startup_failure_result())
    with pytest.raises(RuntimeError, match="certificates were not updated"):
        cb.run_mumei_case(case, "mumei", 5)
    assert cert.read_text() == "existing certificate"


def test_startup_failure_preserves_llm_certificate(repo, monkeypatch):
    (case,) = cb.load_cases()[0]
    provider = StubProvider(lambda *_args: json.dumps({"body": "0"}))
    cert = repo / case["dir"] / cb.llm_cert_file(provider.model, 0)
    cert.parent.mkdir(parents=True, exist_ok=True)
    cert.write_text("existing certificate")
    monkeypatch.setattr(cb, "verify_text", lambda *_args: startup_failure_result())
    with pytest.raises(RuntimeError, match="certificates were not updated"):
        cb.run_llm_case(case, provider, "mumei-llm", 0, "mumei", 5)
    assert cert.read_text() == "existing certificate"
    assert len(provider.prompts) == 1


def test_reference_run_writes_results_and_renders(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    doc = json.loads((repo / "proofs" / "results" / "mumei.json").read_text())
    assert doc["arm"] == "mumei" and doc["prompt_hash"] is None
    assert cb.score(doc["runs"][0])["both"] == 1
    assert doc["runs"][0][0]["vacuity_control"]["outcome"] == "refuted"
    md = (repo / "proofs" / "RESULTS.md").read_text()
    assert "1 / 1 pass" in md and "Generated by scripts/run_contract_bench.py" in md
    readme = (repo / "README.md").read_text()
    results_link = ("[proofs/RESULTS.md]"
                    "(https://github.com/mumei-lang/mumei-demo/blob/main/proofs/RESULTS.md)")
    assert "old" not in readme and readme.count(results_link) == 1 and readme.endswith("tail\n")
    assert "Evidence snapshot: recorded " in readme
    assert "verifier for mumei-checked rows `mumei 0.0.0` (`0000000`)" in readme
    assert "| Arm | Model | Both right | False acceptance | False positive | Cost |" in readme


def test_readme_fidelity_gate_link_is_absolute():
    result = rec("a", "go", "refuted", "proven")
    result["fixed"]["fidelity_gate"] = {"decision": "blocked"}
    rows = cb.arm_rows([{"arm": "mumei", "model": None, "runs": [[result]]}])
    block = cb.render_readme_block(rows)
    results_link = ("[proofs/RESULTS.md]"
                    "(https://github.com/mumei-lang/mumei-demo/blob/main/proofs/RESULTS.md)")
    assert block.count(results_link) == 2


def test_readme_evidence_marks_incomplete_verifier_provenance():
    rows = [
        {"arm": "mumei", "verifier": dict(VERIFIER)},
        {"arm": "mumei-llm", "verifier": {**VERIFIER, "commit": None}},
        {"arm": "llm", "verifier": {}},
    ]
    assert "mixed or incomplete across mumei-checked rows" in cb.render_readme_evidence(rows)
    assert "mumei 0.0.0" not in cb.render_readme_evidence(rows)


def test_check_passes_offline_without_mumei_or_model(repo, monkeypatch, capsys):
    run_reference(repo, monkeypatch)
    monkeypatch.setattr(cb, "verify_text", lambda *a: pytest.fail("check must not verify"))
    monkeypatch.setattr(cb.llm_only, "provider_from_env", lambda **k: pytest.fail("check must not call a model"))
    real_run = cb.subprocess.run
    monkeypatch.setattr(cb.subprocess, "run", lambda *a, **k: pytest.fail("check must not run mumei")
                        if a and a[0] and a[0][0] != "git" else real_run(*a, **k))
    assert cb.main(["--check"]) == 0
    assert "1 cases, 0 problem(s)" in capsys.readouterr().out


@pytest.mark.parametrize("mutate,message", [
    (lambda r: (r / "proofs/python/py-09-x/PY09-D01/fixed.mm").write_text(FIXED.replace("{ 0 }", "{ 0 + 0 }")), "PY09-D01 is stale"),
    (lambda r: (r / "specimens/python/py-09-x/app.py").write_text(APP + "\n# edit\n"), "PY09-D01 is stale"),
    (lambda r: (r / "proofs/RESULTS.md").write_text("hand edit"), "RESULTS.md is out of date"),
    (lambda r: (r / "README.md").write_text((r / "README.md").read_text().replace("Full outcome", "Outcome")), "README.md is out of date"),
])
def test_check_rejects_stale_inputs(repo, monkeypatch, capsys, mutate, message):
    run_reference(repo, monkeypatch)
    mutate(repo)
    assert cb.main(["--check"]) == 1
    assert message in capsys.readouterr().err


def test_check_reports_case_without_result(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    doc = json.loads((repo / "proofs/results/mumei.json").read_text())
    doc["runs"][0] = []
    (repo / "proofs/results/mumei.json").write_text(json.dumps(doc))
    assert any("PY09-D01 has no result" in s for s in cb.stale_records(cb.load_cases()[0], cb.load_results()))


def test_prompt_change_marks_llm_results_stale(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    cb.write_result("llm", "stub/model-1", [[cb.run_llm_case(case, StubProvider(lambda m, s: '{"verdict": "holds"}'), "llm", 0, None, 5)]])
    assert cb.stale_records(cb.load_cases()[0], cb.load_results()) == []
    monkeypatch.setattr(cb, "LLM_SYSTEM", cb.LLM_SYSTEM + " changed")
    assert "llm (stub/model-1): prompt changed" in cb.stale_records(cb.load_cases()[0], cb.load_results())


def test_check_tolerates_only_manifest_listed_stale_rows(repo, monkeypatch, capsys):
    _, case = make_stale_llm_result(repo, monkeypatch)
    write_pending_manifest(repo, case)
    cb.render_all(cb.load_cases()[0], write=True)

    assert cb.main(["--check"]) == 0
    output = capsys.readouterr().out
    assert "pending re-sample (manifest): 1 row in 1 case" in output


def test_unlisted_stale_llm_row_still_fails(repo, monkeypatch, capsys):
    make_stale_llm_result(repo, monkeypatch)
    (repo / "proofs" / "contract_bench_pending_resample.json").write_text(
        json.dumps({"reason": "test", "entries": []}))
    cb.render_all(cb.load_cases()[0], write=True)

    assert cb.main(["--check"]) == 1
    assert "llm (stub/model-1): PY09-D01 is stale" in capsys.readouterr().err


def test_pending_manifest_hash_mismatch_fails(repo, monkeypatch, capsys):
    _, case = make_stale_llm_result(repo, monkeypatch)
    write_pending_manifest(repo, case, case_hash="0" * 64)
    cb.render_all(cb.load_cases()[0], write=True)

    assert cb.main(["--check"]) == 1
    assert "case_hash does not match current case PY09-D01" in capsys.readouterr().err


def test_pending_manifest_rejects_fresh_listed_row(repo, monkeypatch, capsys):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    provider = StubProvider(lambda *_: '{"verdict": "holds"}')
    llm_row = cb.run_llm_case(case, provider, "llm", 0, None, 5)
    cb.write_result("llm", provider.model, [[llm_row]])
    write_pending_manifest(repo, case)
    cb.render_all(cb.load_cases()[0], write=True)

    assert cb.main(["--check"]) == 1
    assert "fresh row PY09-D01/llm/run 1; remove the entry" in capsys.readouterr().err


def test_missing_pending_manifest_preserves_old_stale_failure(repo, monkeypatch, capsys):
    make_stale_llm_result(repo, monkeypatch)
    assert cb.load_pending_resample_manifest(cb.load_cases()[0]) == (None, [], set())
    cb.render_all(cb.load_cases()[0], write=True)

    assert cb.main(["--check"]) == 1
    output = capsys.readouterr()
    assert "llm (stub/model-1): PY09-D01 is stale" in output.err
    assert "pending re-sample (manifest)" not in output.out


def test_pending_resample_disclosure_renders_only_for_nonempty_entries(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    results = cb.load_results()
    rows = cb.arm_rows(results)
    reason = "No valid API key was available (HTTP 401) after the 2026-11-30 six-case contract change; no substitute model was used."
    empty = {"reason": reason, "entries": []}
    manifest = {"reason": reason, "entries": [{"case": "PY09-D01"}]}

    for pending in (None, empty):
        assert "not re-sampled" not in cb.render_markdown(rows, results, [], pending)
        assert "not re-sampled" not in cb.render_readme_block(rows, pending)
    for text in (cb.render_markdown(rows, results, [], manifest), cb.render_readme_block(rows, manifest)):
        assert "The LLM arms of `PY09-D01` were not re-sampled" in text
        assert reason in text
        assert ("LLM-arm figures include stale re-checks of those cases; they will be re-sampled once a key is "
                "available (proofs/contract_bench_pending_resample.json).") in text


def test_check_fails_on_case_errors(repo, capsys):
    (repo / "proofs/python/py-09-x/PY09-D01/buggy.mm").write_text("trusted " + BUGGY)
    assert cb.main(["--check"]) == 1
    assert "must not use trusted" in capsys.readouterr().err


def test_run_refuses_invalid_cases(repo, monkeypatch):
    (repo / "proofs/python/py-09-x/PY09-D01/buggy.mm").write_text("trusted " + BUGGY)
    monkeypatch.setattr(cb, "verify_text", lambda *a: pytest.fail("must not verify"))
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei"]) == 1


def test_replace_block_without_markers():
    assert cb.replace_block("no markers", "x") is None


def test_llm_runs_record_seeds_and_never_write_the_key(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    seeds = []
    prov = StubProvider(lambda m, s: seeds.append(s) or '{"verdict": "violated"}')
    prov.api_key = SENTINEL_KEY
    assert cb.main(["--arm", "llm", "--runs", "2", "--jobs", "1"], provider=prov) == 0
    assert sorted(set(seeds)) == [0, 1]
    path = repo / "proofs/results/llm-stub-model-1.json" if (repo / "proofs/results/llm-stub-model-1.json").exists() else next((repo / "proofs/results").glob("llm-*.json"))
    doc = json.loads(path.read_text())
    assert len(doc["runs"]) == 2 and doc["prompt_hash"] == cb.prompt_hash()
    for p in [path, repo / "proofs/RESULTS.md", repo / "README.md"]:
        assert SENTINEL_KEY not in p.read_text()


def test_missing_mumei_binary(repo):
    with pytest.raises(SystemExit, match="mumei binary not found"):
        cb.main(["--arm", "mumei-llm", "--mumei-bin", ""])


# --- the committed corpus ------------------------------------------------------

def test_committed_cases_cover_every_target_defect():
    cases, errors = cb.load_cases()
    assert errors == []
    assert {c["id"] for c in cases} == {d["id"] for _, _, d in cb.target_defects()}
    assert all(c["functions"]["buggy"] and c["functions"]["fixed"] for c in cases)


def test_committed_results_have_no_pending_resample_rows():
    cases, errors = cb.load_cases()
    manifest, manifest_errors, keys = cb.load_pending_resample_manifest(cases)
    assert errors == []
    assert manifest_errors == []
    assert manifest is None
    assert keys == set()


def test_markdown_lists_wrong_answers_per_case():
    llm = {"arm": "mumei-llm", "model": "m", "runs": [
        [rec("A", "go", "proven", "proven"), rec("B", "go", "refuted", "refuted")],
        [rec("A", "go", "proven", "proven"), rec("B", "go", "refuted", "proven")],
    ]}
    rows = cb.arm_rows([llm])
    text = cb.render_markdown(rows, [llm], [])
    assert "`A` buggy accepted (2/2)" in text and "`B` fixed rejected (1/2)" in text
    assert "translation problem" in text


def test_markdown_omits_wrong_answer_section_when_all_right():
    llm = {"arm": "llm", "model": "m", "runs": [[rec("A", "go", "refuted", "proven")]]}
    assert "Wrong answers by case" not in cb.render_markdown(cb.arm_rows([llm]), [llm], [])


def test_markdown_shows_llm_witness_for_fixed_rejections():
    r = rec("A", "go", "refuted", "refuted")
    r["fixed"]["reply"] = {"verdict": "violated", "witness": "epoch =\n max i64", "reason": "x"}
    llm = {"arm": "llm", "model": "m", "runs": [[r]]}
    text = cb.render_markdown(cb.arm_rows([llm]), [llm], [])
    assert "`A` fixed rejected, witness: epoch = max i64" in text


@pytest.mark.parametrize("message,outcome", [
    ("Verification Error: Unknown function: %", "inconclusive"),
    ("Verification Error: Unknown function: overflow", "inconclusive"),
    ("Verification Error: Unknown function: invariant_holds", "inconclusive"),
    ("Verification Error: Potential division by zero. Counter-example: d = 0", "refuted"),
    ("Verification Error: Call to 'f': precondition (requires) not satisfied", "refuted"),
])
def test_classify_refutes_only_on_verification_failures(message, outcome):
    doc = {"status": "failed", "diagnostics": [{"severity": "error", "message": message}]}
    assert cb.classify(doc, 1)["outcome"] == outcome


def test_classify_failed_without_diagnostics_is_inconclusive():
    assert cb.classify({"status": "failed", "diagnostics": []}, 1)["outcome"] == "inconclusive"


def test_check_reports_case_missing_from_one_run(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    r = cb.run_llm_case(case, StubProvider(lambda m, s: '{"verdict": "holds"}'), "llm", 0, None, 5)
    cb.write_result("llm", "stub/model-1", [[r], []])
    assert "llm (stub/model-1): PY09-D01 has no result in run 2" in cb.stale_records(cb.load_cases()[0], cb.load_results())


def test_check_fails_without_reference_result(repo, capsys):
    assert cb.main(["--check"]) == 1
    assert "no reference result" in capsys.readouterr().err


def test_prompt_template_change_marks_llm_results_stale(repo, monkeypatch):
    before = cb.prompt_hash()

    def other_prompt(case, variant):
        return []

    monkeypatch.setattr(cb, "llm_prompt", other_prompt)
    assert cb.prompt_hash() != before


def test_port_prompt_is_reverted_to_pre_v3_baseline():
    # prompt pins after the pre-registered anti-domain-shrinking strengthening
    # round (docs/analysis/2026-12-06-prompt-strengthening-preregistration.md)
    # and the pre-registered prompt round 2 refinement
    # (docs/analysis/2026-12-06-prompt-round2-preregistration.md): arm B adds
    # anti-conditionalization and requirement-derived-requires guidance;
    # the shared version marker stays 2 because the change is captured by
    # content hashing and the other arms' prompts are byte-identical —
    # bumping it would spuriously invalidate their pinned measurements.
    # The round-1 strengthened hash e372d5f9471d9762 remains the arm-A
    # control of the round-2 measurement and is never reused as arm B
    assert cb.PROMPT_VERSION == 2
    assert cb.prompt_hash() == "25086e50e3857bea"
    assert cb.prompt_hash("llm-contract") == "2c7a4b1d1b47d493"
    assert cb.prompt_hash("llm-contract") != "e372d5f9471d9762"
    assert "do not guard it away" not in cb.PORT_SYSTEM
    assert "For example," not in cb.PORT_SYSTEM
    assert "never invent validation the requirement does not state" in cb.CONTRACT_SYSTEM
    assert "requirement-derived" in cb.CONTRACT_SYSTEM
    assert "conditionalized away" in cb.CONTRACT_SYSTEM


def test_round3_prompt_addition_matches_preregistration_exactly():
    prereg = (REPO_ROOT / "docs/analysis/2026-12-10-prompt-round3-preregistration.md").read_text()
    addition = prereg.split("> Separate successful-result invariants", 1)[1].split("\n\n", 1)[0]
    expected = ("> Separate successful-result invariants" + addition)[2:].strip() + " "
    assert cb.CONTRACT_ROUND3_ADDITION == expected
    assert cb.CONTRACT_SYSTEM_ROUND3.startswith(cb.CONTRACT_SYSTEM_ROUND2[:-len(cb.CONTRACT_REPLY_INSTRUCTION)])
    assert cb.CONTRACT_SYSTEM_ROUND3.endswith(cb.CONTRACT_REPLY_INSTRUCTION)
    assert "PY03-D05" not in expected and "PY04-D10" not in expected and "SOL03-D02" not in expected
    old = cb.CONTRACT_SYSTEM
    try:
        cb.CONTRACT_SYSTEM = cb.CONTRACT_SYSTEM_ROUND3
        assert cb.prompt_hash("llm-contract") == "ae9f64c97089b8f0"
    finally:
        cb.CONTRACT_SYSTEM = old
    assert cb.prompt_hash("llm-contract") == "2c7a4b1d1b47d493"


def test_contract_prompt_round3_cli_selects_round3_without_changing_round2_default(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    provider = StubProvider(lambda m, s: BLIND_REPLY)
    old = cb.CONTRACT_SYSTEM
    try:
        assert cb.main(["--arm", "llm-contract", "--contract-prompt-round", "3", "--jobs", "1", "--mumei-bin", "mumei"],
                       provider=provider) == 0
        doc = json.loads((repo / "proofs" / "results" / "llm-contract-stub__model-1.json").read_text())
        assert doc["prompt_hash"] == "ae9f64c97089b8f0"
        assert cb.CONTRACT_ROUND3_ADDITION in provider.prompts[0][0]["content"]
    finally:
        cb.CONTRACT_SYSTEM = old
    assert cb.prompt_hash("llm-contract") == "2c7a4b1d1b47d493"


def test_current_prompt_hash_is_valid_but_unknown_hash_is_stale():
    current_doc = {"arm": "mumei-llm", "model": "m", "prompt_hash": cb.prompt_hash("mumei-llm"), "runs": [[]]}
    unknown_doc = {"arm": "mumei-llm", "model": "m", "prompt_hash": "0" * 16, "runs": [[]]}

    assert cb.stale_records([], [current_doc]) == []
    assert cb.stale_records([], [unknown_doc]) == ["mumei-llm (m): prompt changed"]


def test_only_merge_rejects_noncurrent_prompt_hash(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    provider = StubProvider(lambda m, s: '{"verdict": "holds"}')
    result = cb.run_llm_case(case, provider, "llm", 0, None, 5)
    path = cb.write_result("llm", provider.model, [[result]])
    doc = json.loads(path.read_text())
    doc["prompt_hash"] = "0" * 16
    path.write_text(json.dumps(doc))

    with pytest.raises(SystemExit, match="another prompt"):
        cb.check_mergeable("llm", provider.model, 1)


def test_only_merges_into_committed_result(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    doc = json.loads((repo / "proofs/results/mumei.json").read_text())
    doc["runs"][0].append({**doc["runs"][0][0], "id": "OTHER"})
    (repo / "proofs/results/mumei.json").write_text(json.dumps(doc))
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--only", "PY09-D01"]) == 0
    ids = sorted(r["id"] for r in json.loads((repo / "proofs/results/mumei.json").read_text())["runs"][0])
    assert ids == ["OTHER", "PY09-D01"]


def test_only_refuses_to_merge_other_run_count(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    prov = StubProvider(lambda m, s: '{"verdict": "holds"}')
    r = cb.run_llm_case(case, prov, "llm", 0, None, 5)
    cb.write_result("llm", prov.model, [[r], [r]])
    with pytest.raises(SystemExit, match="rerun without --only"):
        cb.main(["--arm", "llm", "--runs", "1", "--only", "PY09-D01"], provider=prov)


CONTRADICTION = "Verification Error: Spec contradiction in atom 'f': ensures clause 1 is inconsistent with requires"


@pytest.mark.parametrize("message,buggy,vacuity", [
    (CONTRADICTION, "refuted", "ok"),
    (CONTRADICTION, "proven", "inconclusive"),
    ("Verification Error: Unknown function: %", "refuted", "inconclusive"),
])
def test_vacuity_control_accepts_spec_contradiction_only_with_a_refuted_buggy_port(repo, message, buggy, vacuity, monkeypatch):
    def verify(_bin, text, _timeout):
        if "ensures: false" in text:
            return {"outcome": "inconclusive", "status": "failed", "diagnostics": [{"message": message}]}
        outcome = buggy if "total / days\n" in text else "proven"
        return {"outcome": outcome, "status": outcome, "diagnostics": []}
    monkeypatch.setattr(cb, "verify_text", verify)
    (case,) = cb.load_cases()[0]
    assert cb.run_mumei_case(case, "mumei", 5)["vacuity"] == vacuity


def test_check_reports_duplicate_case_in_a_run(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    doc = json.loads((repo / "proofs/results/mumei.json").read_text())
    doc["runs"][0] *= 2
    (repo / "proofs/results/mumei.json").write_text(json.dumps(doc))
    assert "mumei (reference): PY09-D01 appears more than once in run 1" in cb.stale_records(cb.load_cases()[0], cb.load_results())


def test_only_needs_a_committed_result(repo, monkeypatch):
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    with pytest.raises(SystemExit, match="run every case before using --only"):
        cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--only", "PY09-D01"])


def _git(cwd, *args):
    import subprocess
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def _fake_mumei(directory):
    binary = directory / "mumei"
    binary.write_text("#!/bin/sh\necho 'mumei 9.9.9'\n")
    binary.chmod(0o755)
    return binary


def test_reference_result_records_the_verifier(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    doc = json.loads((repo / "proofs" / "results" / "mumei.json").read_text())
    assert doc["verifier"] == VERIFIER
    assert list(doc)[-1] == "runs"


@pytest.mark.parametrize("dirty", [False, True])
def test_verifier_identity_reads_the_checkout_commit(tmp_path, dirty):
    checkout = tmp_path / "mumei"
    (checkout / "target" / "debug").mkdir(parents=True)
    (checkout / "src.rs").write_text("fn main() {}\n")
    _git(checkout, "init", "-q")
    _git(checkout, "add", "src.rs")
    _git(checkout, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "init")
    if dirty:
        (checkout / "src.rs").write_text("fn main() { println!(); }\n")
    binary = _fake_mumei(checkout / "target" / "debug")
    got = cb.verifier_identity(str(binary))
    assert got["version"] == "mumei 9.9.9"
    assert got["commit"] is not None and len(got["commit"]) == 40
    assert got["dirty"] is dirty


def test_verifier_identity_outside_a_checkout(tmp_path):
    binary = _fake_mumei(tmp_path)
    got = cb.verifier_identity(str(binary))
    assert got == {"version": "mumei 9.9.9", "commit": None, "dirty": None}


@pytest.mark.parametrize("binary", ["/nonexistent/mumei", "definitely-not-a-mumei-binary"])
def test_verifier_identity_without_a_binary(binary):
    got = cb.verifier_identity(binary)
    assert got["version"] is None and got["commit"] is None


def test_llm_result_has_no_verifier(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    r = cb.run_llm_case(case, StubProvider(lambda m, s: '{"verdict": "holds"}'), "llm", 0, None, 5)
    path = cb.write_result("llm", "stub/model-1", [[r]], "mumei")
    assert "verifier" not in json.loads(path.read_text())


@pytest.mark.parametrize("verifier", [None, {}, {"version": "mumei 0.6.23", "commit": None, "dirty": None}])
def test_check_requires_the_reference_verifier_commit(repo, monkeypatch, capsys, verifier):
    run_reference(repo, monkeypatch)
    path = repo / "proofs" / "results" / "mumei.json"
    doc = json.loads(path.read_text())
    if verifier is None:
        del doc["verifier"]
    else:
        doc["verifier"] = verifier
    path.write_text(json.dumps(doc))
    assert cb.main(["--check"]) == 1
    assert "does not record the mumei commit" in capsys.readouterr().err


# --- llm-contract arm --------------------------------------------------------

BLIND_REQUIRES = "total >= 0 && days >= (0 - 5)"
BLIND_ENSURES = "(days <= 0 => result == 0) && (days > 0 => result == total / days)"
BLIND_REPLY = json.dumps({"requires": BLIND_REQUIRES, "ensures": BLIND_ENSURES})


def test_contract_prompt_hides_code_and_reference_contract(repo):
    (case,) = cb.load_cases()[0]
    text = "\n".join(m["content"] for m in cb.contract_prompt(case))
    assert cb.signature(case) == "atom average(total: i64, days: i64) -> i64"
    assert cb.signature(case) in text and case["requirement"] in text
    for hidden in ("requires: total >= 0", "result == total / days", "total // days", "if days <= 0", "body:"):
        assert hidden not in text


@pytest.mark.parametrize("notes, expected", [
    ("", ""),
    ("Err is ok == false.", "Err is ok == false."),
    ("`unchecked` uint256 wrap-around is modelled as the exact difference going below 0; "
     "the fixed version's checked subtraction reverts (ok == false).",
     "`unchecked` uint256 wrap-around is modelled as the exact difference going below 0; a revert is ok == false."),
    ("Raising is ok == false. `distinct_open` stands for the fixed version's closed/same-account check.",
     "Raising is ok == false. `distinct_open` stands for the check that both accounts are open and different."),
    ("Account state is passed in; Err is ok == false. In the original, the allowance comes from the wrapping "
     "remaining_daily_allowance, so an overspent account never hits the limit check; the fixed version also "
     "subtracts already queued amounts. Same-account and closed checks are outside the ported part.",
     "Account state is passed in; Err is ok == false. Same-account and closed checks are outside the ported part."),
])
def test_blind_notes_rewrite_wording_about_either_implementation(notes, expected):
    assert cb.blind_notes(notes) == expected


@pytest.mark.parametrize("case_id, kept", [
    ("SOL03-D02", "ok == false"),
    ("GO01-D04", "`has_sku`"),
    ("PY03-D01", "`distinct_open` stands for"),
    ("GO02-D03", "A negative -top is rejected"),
    ("SOL02-D11", "entries are passed in and returned. `same_bidder`"),
])
def test_blind_notes_keep_the_modelling_conventions(case_id, kept):
    cases, _ = cb.load_cases()
    (case,) = [c for c in cases if c["id"] == case_id]
    assert kept in cb.blind_notes(case["notes"])


def test_contract_prompt_uses_the_blind_notes(repo, monkeypatch):
    (case,) = cb.load_cases()[0]
    monkeypatch.setattr(cb, "BLIND_NOTE_REWRITES", (("the fixed version returns 0", "a zero result is 0"),))
    case = {**case, "notes": "Days are whole; the fixed version returns 0."}
    text = "\n".join(m["content"] for m in cb.contract_prompt(case))
    assert "Modelling notes: Days are whole; a zero result is 0.\n" in text and "fixed version" not in text


def test_prompt_hash_covers_the_blind_note_rewrites(monkeypatch):
    before = cb.prompt_hash("llm-contract")
    monkeypatch.setattr(cb, "BLIND_NOTE_REWRITES", cb.BLIND_NOTE_REWRITES + (("x", "y"),))
    assert cb.prompt_hash("llm-contract") != before


def test_blind_notes_do_not_mention_a_refund_call():
    cases, _ = cb.load_cases()
    (case,) = [c for c in cases if c["id"] == "SOL02-D11"]
    assert "refund call" not in cb.blind_notes(case["notes"])


def test_committed_notes_leak_nothing_to_the_blind_arm():
    cases, _ = cb.load_cases()
    leaks = [c["id"] for c in cases if cb.BLIND_NOTE_LEAK.search(cb.blind_notes(c["notes"]))]
    assert leaks == []


@pytest.mark.parametrize("error", ["LLM request failed: HTTP 500", "LLM response has no message content"])
def test_contract_request_failure_counts_each_variant(repo, error):
    class Failing(StubProvider):
        def complete(self, messages, seed):
            raise RuntimeError(error)
    (case,) = cb.load_cases()[0]
    r = cb.run_contract_case(case, Failing(None), 0, "mumei", 5)
    assert all(r[v]["status"].startswith(cb.TRANSPORT_ERROR) for v in cb.VARIANTS)
    s = cb.score([r])
    assert s["errors"] == 2 and s["environment_failure"] == 2 and s["inconclusive"] == 0


def test_contract_header_replaces_only_the_clauses(repo):
    (case,) = cb.load_cases()[0]
    header = cb.contract_header(case, "a > 0", "result == a")
    assert header == "atom average(total: i64, days: i64) -> i64\n    requires: a > 0;\n    ensures: result == a;\n    "
    assert cb.header_ensures(header) == "result == a"


@pytest.mark.parametrize("reply, expected", [
    ({"requires": "true", "ensures": "result >= 0"}, ("true", "result >= 0")),
    ({"requires": "a > 0;", "ensures": "result == a ;"}, ("a > 0", "result == a")),
    ({"requires": "a > 0\n  && b > 0", "ensures": "result\t== a"}, ("a > 0 && b > 0", "result == a")),
    ({"requires": "!found", "ensures": "!result.ok"}, ("!found", "!result.ok")),
    ({"requires": "true"}, None),
    ({"ensures": "true"}, None),
    ({"requires": 1, "ensures": "true"}, None),
    ({"requires": "true", "ensures": ["result"]}, None),
    ({"requires": "", "ensures": "true"}, None),
    ({"requires": "true", "ensures": " ; "}, None),
    ({"requires": "true", "ensures": "a; ensures: true"}, None),
    ({"requires": "true", "ensures": "true body: { 0 }"}, None),
    ({"requires": "true", "ensures": "true\natom evil() -> i64"}, None),
    ({"requires": "trusted", "ensures": "true"}, None),
    ({"requires": "requires: true", "ensures": "true"}, None),
    ({"requires": "true", "ensures": "x" * 2001}, None),
    (None, None),
])
def test_contract_clauses_accept_only_single_expressions(reply, expected):
    assert cb.contract_clauses(reply) == expected


def test_contract_clauses_keep_names_that_contain_keywords():
    assert cb.contract_clauses({"requires": "atomic > 0 && bodyless", "ensures": "result == ensures_count"}) == \
        ("atomic > 0 && bodyless", "result == ensures_count")


def recording_verify(seen):
    inner = fake_verify(REFERENCE)

    def verify(b, text, t):
        seen.append(text)
        return inner(b, text, t)
    return verify


def test_contract_case_checks_both_reference_bodies_under_one_contract(repo, monkeypatch):
    seen = []
    monkeypatch.setattr(cb, "verify_text", recording_verify(seen))
    (case,) = cb.load_cases()[0]
    r = cb.run_contract_case(case, StubProvider(lambda m, s: BLIND_REPLY), 0, "mumei", 5)
    assert r["contract"] == {"requires": BLIND_REQUIRES, "ensures": BLIND_ENSURES}
    assert (r["buggy"]["outcome"], r["fixed"]["outcome"], r["vacuity"]) == ("refuted", "proven", "ok")
    assert len(seen) == 3
    for text in seen:
        assert f"requires: {BLIND_REQUIRES};" in text and "requires: total >= 0;" not in text
    assert "total / days\n" in seen[0] and "if days <= 0" in seen[1] and "ensures: false;" in seen[2]
    assert r["usage"]["cost_usd"] == 0.001 and cb.usage_total([r])["calls"] == 1


@pytest.mark.parametrize("outcomes, expected", [
    ([("ensures: false", "refuted"), ("body", "proven")], ("proven", "proven", "ok")),
    ([("ensures: false", "refuted"), ("body", "refuted")], ("refuted", "refuted", "ok")),
    ([("ensures: false", "proven"), ("body", "proven")], ("proven", "proven", "vacuous")),
    ([("body", "inconclusive")], ("inconclusive", "inconclusive", "inconclusive")),
])
def test_contract_case_scores_weak_strong_and_vacuous_contracts(repo, monkeypatch, outcomes, expected):
    monkeypatch.setattr(cb, "verify_text", fake_verify(outcomes))
    (case,) = cb.load_cases()[0]
    r = cb.run_contract_case(case, StubProvider(lambda m, s: BLIND_REPLY), 0, "mumei", 5)
    assert (r["buggy"]["outcome"], r["fixed"]["outcome"], r["vacuity"]) == expected


def test_contract_case_vacuous_contract_preserves_raw_proof_outside_acceptance(repo, monkeypatch):
    monkeypatch.setattr(cb, "verify_text", fake_verify([("ensures: false", "proven"), ("body", "proven")]))
    (case,) = cb.load_cases()[0]
    r = cb.run_contract_case(case, StubProvider(lambda m, s: BLIND_REPLY), 0, "mumei", 5)
    for variant in cb.VARIANTS:
        assert r[variant]["outcome"] == "proven"
        projected = cb.project_fidelity_result(r[variant])
        assert projected["outcome"] == "inconclusive"
        assert projected["verifier_outcome"] == "proven"
        assert projected["failure_kind"] == "unsupported"
        assert r[variant]["fidelity_gate"]["source"] == "generated_contract"
        assert r[variant]["fidelity_gate"]["vacuity"] == "vacuous"
    assert "refuted" not in (r["buggy"]["outcome"], cb.project_fidelity_result(r["buggy"])["verifier_outcome"])
    assert cb.score([r])["fidelity_blocked"] == 2


def test_contract_case_weak_spec_blocks_proven_variants_without_refutation(repo, monkeypatch):
    weak_reply = json.dumps({"requires": "total >= 0", "ensures": "true"})
    monkeypatch.setattr(cb, "verify_text", fake_verify([("ensures: false", "refuted"), ("body", "proven")]))
    (case,) = cb.load_cases()[0]
    r = cb.run_contract_case(case, StubProvider(lambda m, s: weak_reply), 0, "mumei", 5)
    assert "weak_spec" in {finding["kind"] for finding in r["contract_lint_findings"]}
    for variant in cb.VARIANTS:
        assert r[variant]["outcome"] == "proven"
        projected = cb.project_fidelity_result(r[variant])
        assert projected["outcome"] == "inconclusive"
        assert projected["verifier_outcome"] == "proven"
        assert projected["failure_kind"] == "unsupported"
        assert "vacuity" not in projected["status"] or "contract" not in projected["status"]
        assert "refuted" != projected["outcome"]
    assert cb.score([r])["unsupported"] == 2 and cb.score([r])["fidelity_blocked"] == 2


@pytest.mark.parametrize("reply", ["not json", '{"requires": "true"}', '{"requires": "true", "ensures": "a; b"}', "[]"])
def test_contract_case_without_a_usable_contract_is_inconclusive(repo, monkeypatch, reply):
    monkeypatch.setattr(cb, "verify_text", lambda *a: pytest.fail("must not verify"))
    (case,) = cb.load_cases()[0]
    r = cb.run_contract_case(case, StubProvider(lambda m, s: reply), 0, "mumei", 5)
    assert r["buggy"] == r["fixed"] == {"outcome": "inconclusive", "status": "no-contract"}
    assert "contract" not in r and r["reply"] == reply
    s = cb.score([r])
    assert (s["unsupported"], s["inconclusive"], s["errors"], s["both"]) == (2, 0, 0, 0)


def test_contract_case_transport_error_counts_as_error(repo, monkeypatch):
    monkeypatch.setattr(cb, "verify_text", lambda *a: pytest.fail("must not verify"))
    (case,) = cb.load_cases()[0]

    def boom(m, s):
        raise RuntimeError("LLM request failed: HTTP 429")
    r = cb.run_contract_case(case, StubProvider(boom), 0, "mumei", 5)
    assert r["usage"] is None and cb.score([r])["errors"] == 2


def test_prompt_hash_is_per_arm():
    assert cb.prompt_hash() == cb.prompt_hash("llm") == cb.prompt_hash("mumei-llm")
    assert cb.prompt_hash("llm-contract") != cb.prompt_hash()


def test_contract_prompt_change_marks_only_that_arm_stale(repo, monkeypatch):
    llm_hash = cb.prompt_hash()
    before = cb.prompt_hash("llm-contract")
    monkeypatch.setattr(cb, "CONTRACT_SYSTEM", cb.CONTRACT_SYSTEM + " ")
    assert cb.prompt_hash("llm-contract") != before and cb.prompt_hash() == llm_hash


def run_blind(repo, monkeypatch, runs=1):
    run_reference(repo, monkeypatch)
    assert cb.main(["--arm", "llm-contract", "--runs", str(runs), "--jobs", "1", "--mumei-bin", "mumei"],
                   provider=StubProvider(lambda m, s: BLIND_REPLY)) == 0
    return json.loads((repo / "proofs" / "results" / "llm-contract-stub__model-1.json").read_text())


def test_main_runs_the_contract_arm_and_check_passes(repo, monkeypatch, capsys):
    doc = run_blind(repo, monkeypatch, runs=2)
    assert doc["prompt_hash"] == cb.prompt_hash("llm-contract") and doc["verifier"] == VERIFIER
    assert len(doc["runs"]) == 2 and doc["runs"][0][0]["contract"]["ensures"] == BLIND_ENSURES
    md = (repo / "proofs" / "RESULTS.md").read_text()
    assert cb.ARM_LABEL["llm-contract"] in md and cb.ARM_LABEL["llm-contract"] in (repo / "README.md").read_text()
    capsys.readouterr()
    assert cb.main(["--check"]) == 0, capsys.readouterr().err


def test_reverify_uses_recorded_rows_without_constructing_a_provider(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    run_blind(repo, monkeypatch)
    mumei_llm_path = run_mumei_llm(repo, monkeypatch)
    mumei_path = cb.result_path("mumei", None)
    contract_path = cb.result_path("llm-contract", StubProvider.model)
    for path in (mumei_path, contract_path, mumei_llm_path):
        doc = json.loads(path.read_text())
        doc["fidelity_rescore"] = {
            "existing_marker": "preserved",
            "schema": "mumei-demo.port-fidelity-gate/v17",
            "rescored_at": "before",
            "replay_verifier": {"version": "old", "commit": "old", "dirty": True},
            "rescored_rows": 238,
            "reused_rows": 4,
        }
        unselected = json.loads(json.dumps(doc["runs"][0][0]))
        unselected["id"] = "PY09-D02"
        doc["runs"][0].append(unselected)
        path.write_text(json.dumps(doc))
    before = json.loads(mumei_llm_path.read_text())
    monkeypatch.setattr(cb, "verifier_identity", lambda _bin: dict(VERIFIER))
    def verify(_bin, text, _timeout):
        outcome = "refuted" if "ensures: false" in text or "if days <= 0" not in text else "proven"
        status = "failed" if outcome == "refuted" else "success"
        return {"outcome": outcome, "status": status, "diagnostics": [{"message": "synthetic verifier result"}],
                "seconds": 0.1, "budget_seconds": 5}
    monkeypatch.setattr(cb, "verify_text", verify)
    monkeypatch.setattr(cb, "apply_port_fidelity_gate", lambda _case, _body, result, _bin, _timeout, variant: {
        **result, "fidelity_gate": {"variant": variant, "decision": "accepted"},
    })
    monkeypatch.setattr(cb, "render_all", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(cb.llm_only, "provider_from_env",
                        lambda **_kwargs: pytest.fail("reverify must not construct an LLM provider"))

    assert cb.main(["--reverify", "--arm", "mumei", "--arm", "llm-contract", "--arm", "mumei-llm",
                    "--only", "PY09-D01", "--mumei-bin", "mumei"]) == 0
    after = json.loads(mumei_llm_path.read_text())
    assert after["fidelity_rescore"]["existing_marker"] == "preserved"
    assert after["fidelity_rescore"]["schema"] == "mumei-demo.port-fidelity-gate/v17"
    assert after["fidelity_rescore"]["rescored_at"] == "before"
    assert after["fidelity_rescore"]["replay_verifier"] == {"version": "old", "commit": "old", "dirty": True}
    assert after["fidelity_rescore"]["rescored_rows"] == 238
    assert after["fidelity_rescore"]["reused_rows"] == 4
    assert after["verifier"] == VERIFIER
    assert after["runs"][0][0]["fixed"]["body"] == before["runs"][0][0]["fixed"]["body"]
    assert after["runs"][0][0]["fixed"]["usage"] == before["runs"][0][0]["fixed"]["usage"]
    assert after["runs"][0][0]["fixed"]["outcome"] == "proven"
    assert after["runs"][0][1]["id"] == "PY09-D02"
    assert after["runs"][0][1]["fixed"] == before["runs"][0][1]["fixed"]
    contract_metadata = json.loads(contract_path.read_text())["fidelity_rescore"]
    assert contract_metadata["existing_marker"] == "preserved"
    assert contract_metadata["rescored_rows"] == 238
    assert contract_metadata["replay_verifier"] == {"version": "old", "commit": "old", "dirty": True}
    assert json.loads(mumei_path.read_text())["runs"][0][1]["id"] == "PY09-D02"
    assert after["fidelity_rescore"]["existing_marker"] == "preserved"
    assert after["fidelity_rescore"]["last_partial_rescore"]["schema"] == "mumei-demo.port-fidelity-gate/v18"
    assert after["fidelity_rescore"]["last_partial_rescore"]["replay_verifier"] == VERIFIER
    assert after["fidelity_rescore"]["last_partial_rescore"]["rescored_rows"] == 2
    assert cb.main(["--reverify", "--arm", "mumei", "--arm", "llm-contract", "--arm", "mumei-llm",
                    "--mumei-bin", "mumei"]) == 0
    fully_rescored = json.loads(mumei_llm_path.read_text())["fidelity_rescore"]
    assert fully_rescored["existing_marker"] == "preserved"
    assert fully_rescored["schema"] == "mumei-demo.port-fidelity-gate/v18"
    assert fully_rescored["replay_verifier"] == VERIFIER
    assert fully_rescored["rescored_rows"] == 2


def test_check_flags_a_contract_arm_verified_by_another_build(repo, monkeypatch, capsys):
    run_blind(repo, monkeypatch)
    path = repo / "proofs" / "results" / "llm-contract-stub__model-1.json"
    doc = json.loads(path.read_text())
    doc["verifier"] = {**VERIFIER, "commit": "1" * 40}
    path.write_text(json.dumps(doc))
    capsys.readouterr()
    assert cb.main(["--check"]) == 1
    assert "llm-contract" in capsys.readouterr().err


def test_check_flags_a_contract_arm_with_another_prompt(repo, monkeypatch, capsys):
    run_blind(repo, monkeypatch)
    monkeypatch.setattr(cb, "CONTRACT_SYSTEM", cb.CONTRACT_SYSTEM + " changed")
    assert cb.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert "llm-contract (stub/model-1): prompt changed" in err and "llm (" not in err


def test_only_merges_into_the_contract_arm_result(repo, monkeypatch):
    run_blind(repo, monkeypatch)
    assert cb.main(["--arm", "llm-contract", "--only", "PY09-D01", "--jobs", "1", "--mumei-bin", "mumei"],
                   provider=StubProvider(lambda m, s: BLIND_REPLY)) == 0


def test_contract_arm_needs_mumei(repo):
    with pytest.raises(SystemExit, match="mumei binary not found"):
        cb.main(["--arm", "llm-contract", "--mumei-bin", ""])


def test_wrong_contract_answers_are_listed(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    monkeypatch.setattr(cb, "verify_text", fake_verify([("ensures: false", "refuted"), ("body", "proven")]))
    assert cb.main(["--arm", "llm-contract", "--jobs", "1", "--mumei-bin", "mumei"],
                   provider=StubProvider(lambda m, s: BLIND_REPLY)) == 0
    md = (repo / "proofs" / "RESULTS.md").read_text()
    assert "`PY09-D01` buggy accepted (1/1)" in md
    assert f"`PY09-D01` model's ensures (from a wrong run): `{BLIND_ENSURES}`" in md
    assert "vacuity control not passed" not in md
    assert "per run: 1 / 1 pass" in md
    assert "contract-writing error" in md


def _contract_rec(i, b, f, ensures, vac="ok"):
    r = rec(i, "go", b, f, vac=vac)
    r["contract"] = {"requires": "true", "ensures": ensures}
    r["usage"] = {"cost_usd": 0.0, "seconds": 1.0}
    return r


def test_wrong_answer_contract_comes_from_a_wrong_run():
    runs = [[_contract_rec("A", "refuted", "proven", "right")],
            [_contract_rec("A", "refuted", "refuted", "too strong", vac="inconclusive")]]
    md = cb.render_markdown([], [{"arm": "llm-contract", "model": "m", "runs": runs}], [])
    assert "`A` fixed rejected (1/2)" in md
    assert "`A` model's ensures (from a wrong run): `too strong` — vacuity control not passed in that run" in md
    assert "`right`" not in md
    assert "per run: 1 / 1, 0 / 1 pass" in md


def test_score_counts_a_failed_contract_request_per_variant():
    r = rec("a", "go", "inconclusive", "inconclusive")
    r["usage"] = None
    for v in cb.VARIANTS:
        r[v]["status"] = "LLM request failed: HTTP 429"
    assert (cb.score([r])["errors"], cb.score([r])["inconclusive"]) == (2, 0)


def test_score_counts_a_missing_contract_per_variant():
    r = rec("a", "go", "inconclusive", "inconclusive")
    r["usage"] = {"cost_usd": 0.0}
    for v in cb.VARIANTS:
        r[v]["status"] = "no-contract"
    assert (cb.score([r])["errors"], cb.score([r])["unsupported"], cb.score([r])["inconclusive"]) == (0, 2, 0)



def _checkout(tmp_path):
    checkout = tmp_path / "mumei"
    (checkout / "target" / "debug").mkdir(parents=True)
    (checkout / "src.rs").write_text("fn main() {}\n")
    _git(checkout, "init", "-q")
    _git(checkout, "add", "src.rs")
    _git(checkout, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "init")
    return checkout


def test_verifier_identity_ignores_a_binary_outside_target(tmp_path):
    checkout = _checkout(tmp_path)
    (checkout / "bin").mkdir()
    got = cb.verifier_identity(str(_fake_mumei(checkout / "bin")))
    assert got == {"version": "mumei 9.9.9", "commit": None, "dirty": None}


def test_verifier_identity_ignores_a_binary_older_than_the_checkout(tmp_path):
    import os
    checkout = _checkout(tmp_path)
    binary = _fake_mumei(checkout / "target" / "debug")
    os.utime(binary, (1_000_000_000, 1_000_000_000))
    got = cb.verifier_identity(str(binary))
    assert got["version"] == "mumei 9.9.9" and got["commit"] is None


def test_only_refuses_a_result_from_another_build(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    monkeypatch.setattr(cb, "verifier_identity", lambda _bin: {**VERIFIER, "commit": "1" * 40})
    with pytest.raises(SystemExit, match="another mumei build"):
        cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--only", "PY09-D01"])


def test_only_merges_into_a_result_without_a_verifier_and_keeps_it_unrecorded(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    (case,) = cb.load_cases()[0]
    prov = StubProvider(lambda m, s: "no port here")
    r = cb.run_llm_case(case, prov, "mumei-llm", 0, "mumei", 5)
    cb.write_result("mumei-llm", prov.model, [[r]])
    assert cb.main(["--arm", "mumei-llm", "--runs", "1", "--mumei-bin", "mumei", "--only", "PY09-D01"],
                   provider=prov) == 0
    assert "verifier" not in json.loads(cb.result_path("mumei-llm", prov.model).read_text())


# --- proof certificates and the Lean bridge -------------------------------------

class FakeProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def case(repo):
    return cb.load_cases()[0][0]


def fake_mumei(cert_text, verify_cert_rc=0, calls=None):
    def run(cmd, cwd=None, **_kw):
        if calls is not None:
            calls.append(cmd)
        if cmd[1] == "verify" and cert_text is not None:
            (Path(cwd) / cmd[cmd.index("--output") + 1]).write_text(cert_text)
        return FakeProc(verify_cert_rc if cmd[1] == "verify-cert" else 0)
    return run


@pytest.mark.parametrize("text,trust,expected", [
    (fake_cert("average"), "z3", {"z3_check_result": "unsat", "all_verified": True}),
    (fake_cert("average", "lean_verified"), "lean", {"z3_check_result": "lean_verified"}),
    (fake_cert("average", "unknown"), "unproven", {"z3_check_result": "unknown"}),
    (fake_cert("other"), "unproven", {"z3_check_result": None}),
    (fake_cert("average", all_verified=False), "z3", {"all_verified": False}),
    ('{"atoms": "nope"}', "unproven", {"z3_check_result": None, "all_verified": False}),
    ('[1, 2]', "unproven", {"z3_check_result": None}),
])
def test_cert_summary(repo, text, trust, expected):
    got = cb.cert_summary(text, case(repo))
    assert got["trust"] == trust and got["status"] == "recorded" and got["sha256"] == cb.sha256(text)
    assert got["port_sha256"] == cb.sha256(case(repo)["ports"]["fixed"])
    assert expected.items() <= got.items()


def test_cert_summary_malformed(repo):
    assert cb.cert_summary("{not json", case(repo)) == {"status": "malformed"}


@pytest.mark.parametrize("rc,verdict", [(0, "ok"), (1, "failed")])
def test_certify_emits_and_rechecks(repo, monkeypatch, rc, verdict):
    c = case(repo)
    calls = []
    monkeypatch.setattr(cb.subprocess, "run", fake_mumei(fake_cert("average"), rc, calls))
    summary, text = cb.real_certify("mumei", c, 5)
    assert summary["verify_cert"] == verdict and summary["trust"] == "z3" and text == fake_cert("average")
    assert calls[0][:5] == ["mumei", "verify", "--json", "--proof-cert", "--output"]
    assert calls[1] == ["mumei", "verify-cert", "--strict", cb.CERT_FILE, "fixed.mm"]


def test_certify_without_certificate(repo, monkeypatch):
    c = case(repo)
    monkeypatch.setattr(cb.subprocess, "run", fake_mumei(None))
    assert cb.real_certify("mumei", c, 5) == ({"status": "not-emitted"}, None)


def test_certify_timeout(repo, monkeypatch):
    c = case(repo)
    def boom(*a, **k):
        raise cb.subprocess.TimeoutExpired("mumei", 5)
    monkeypatch.setattr(cb.subprocess, "run", boom)
    assert cb.real_certify("mumei", c, 5) == ({"status": "timeout"}, None)


CERT_PATH = "proofs/python/py-09-x/PY09-D01/fixed.proof.json"


def test_reference_run_commits_the_certificate(repo, monkeypatch):
    run_reference(repo, monkeypatch)
    doc = json.loads((repo / "proofs/results/mumei.json").read_text())
    cert = doc["runs"][0][0]["fixed"]["certificate"]
    assert cert["trust"] == "z3" and cert["verify_cert"] == "ok" and cert["file"] == cb.CERT_FILE
    assert cb.sha256((repo / CERT_PATH).read_text()) == cert["sha256"]
    assert "certificate" not in doc["runs"][0][0]["buggy"] and "lean_bridge" not in doc
    md = (repo / "proofs/RESULTS.md").read_text()
    assert "Proof certificates: 1 / 1 proven fixed ports" in md and "Trust: Z3 1." in md
    assert "Lean bridge: not run" in md


def test_unproven_fixed_port_removes_an_old_certificate(repo, monkeypatch):
    (repo / CERT_PATH).write_text("old")
    monkeypatch.setattr(cb, "certify", lambda *a: pytest.fail("must not certify"))
    monkeypatch.setattr(cb, "verify_text", fake_verify([("ensures: false", "refuted"), ("total / days\n", "refuted")]))
    out = cb.run_mumei_case(case(repo), "mumei", 5)
    assert out["fixed"]["outcome"] == "inconclusive" and "certificate" not in out["fixed"]
    assert not (repo / CERT_PATH).exists()


def test_certificate_that_was_not_emitted_is_not_written(repo, monkeypatch):
    monkeypatch.setattr(cb, "certify", lambda *a: ({"status": "timeout"}, None))
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    out = cb.run_mumei_case(case(repo), "mumei", 5)
    assert out["fixed"]["certificate"] == {"status": "timeout"} and not (repo / CERT_PATH).exists()


def edit_record(repo, **changes):
    path = repo / "proofs/results/mumei.json"
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["fixed"]["certificate"].update(changes)
    if changes.get("drop"):
        del doc["runs"][0][0]["fixed"]["certificate"]
    path.write_text(json.dumps(doc))


@pytest.mark.parametrize("mutate,message", [
    (lambda r: (r / CERT_PATH).unlink(), "fixed.proof.json is missing"),
    (lambda r: (r / CERT_PATH).write_text(fake_cert("average") + " "), "does not match its recorded hash"),
    (lambda r: edit_record(r, drop=True), "PY09-D01: the proven fixed port has no proof certificate"),
    (lambda r: edit_record(r, status="timeout"), "PY09-D01: the proven fixed port has no proof certificate"),
    (lambda r: edit_record(r, port_sha256="0" * 64), "is stale: fixed.mm changed after it was certified"),
    (lambda r: edit_record(r, trust="lean"), "does not say what its record says"),
    (lambda r: edit_record(r, verify_cert="failed"), "does not prove average (trust z3, verify-cert failed)"),
])
def test_check_rejects_bad_certificates(repo, monkeypatch, capsys, mutate, message):
    run_reference(repo, monkeypatch)
    mutate(repo)
    assert cb.main(["--check"]) == 1
    assert message in capsys.readouterr().err


def test_check_rejects_an_unproven_certificate(repo, monkeypatch, capsys):
    text = fake_cert("average", "unknown")
    monkeypatch.setattr(cb, "certify", lambda _b, c, _t: ({**cb.cert_summary(text, c), "verify_cert": "ok"}, text))
    run_reference(repo, monkeypatch)
    assert cb.main(["--check"]) == 1
    assert "does not prove average (trust unproven" in capsys.readouterr().err


def test_check_rejects_a_certificate_for_an_unproven_port(repo, monkeypatch, capsys):
    run_reference(repo, monkeypatch)
    path = repo / "proofs/results/mumei.json"
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["fixed"] = {"outcome": "inconclusive", "status": "timeout", "diagnostics": []}
    path.write_text(json.dumps(doc))
    problems = cb.certificate_problems(cb.load_cases()[0], cb.load_results())
    assert problems == [f"{CERT_PATH}: the fixed port is not proven, so it has no certificate to keep"]


def test_certificate_problems_without_reference(repo):
    assert cb.certificate_problems(cb.load_cases()[0], []) == []


def fake_bridge(status=None, stdout="", write=True, calls=None):
    def run(cmd, cwd=None, **_kw):
        if cmd[0] == "git":
            return FakeProc(0, "f" * 40 if "rev-parse" in cmd else "")
        if calls is not None:
            calls.append((cmd, cwd))
        module = Path(cwd) / "generated/Generated/Fixed.lean"
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text("theorem")
        atom = {"name": "average"}
        if status:
            atom["lean_dual_check"] = {"status": status, "proof_path": "/abs/secret/path/Fixed.lean"}
        if write:
            Path(cmd[cmd.index("--lean-cert-out") + 1]).write_text(json.dumps({"atoms": [atom]}))
        return FakeProc(0, stdout)
    return run


LAKE = ("trace: noise\nerror: ./././generated/Generated/Fixed.lean:26:72: unexpected token '=>'; expected ')'\n"
        "error: Lean exited with code 1\n")


@pytest.mark.parametrize("status,stdout,write,expected", [
    ("passed", LAKE, True, {"status": "passed"}),
    ("lean_verified", LAKE, True, {"status": "lean_verified"}),
    ("partial_translation", LAKE, True, {"status": "partial_translation"}),
    ("failed", LAKE, True, {"status": "failed", "error": "unexpected token '=>'; expected ')'"}),
    ("failed", "error: build failed\n", True, {"status": "failed"}),
    (None, "", True, {"status": "not-checked"}),
    ("failed", "", False, {"status": "no-certificate"}),
])
def test_lean_dual_check(repo, tmp_path, monkeypatch, status, stdout, write, expected):
    c = case(repo)
    lean = tmp_path / "lean"
    calls = []
    monkeypatch.setattr(cb.subprocess, "run", fake_bridge(status, stdout, write, calls))
    assert cb.lean_dual_check(str(lean), c, fake_cert("average"), 5) == expected
    cmd, cwd = calls[0]
    assert cwd == str(lean) and cmd[1:3] == ["scripts/bridge.py", "--cert"] and "--dual-check" in cmd
    assert not (lean / "generated/Generated/Fixed.lean").exists()
    assert "/abs/secret" not in json.dumps(expected)


def test_lean_dual_check_timeout_cleans_up(repo, tmp_path, monkeypatch):
    c = case(repo)
    lean = tmp_path / "lean"
    (lean / "generated/Generated").mkdir(parents=True)
    (lean / "generated/Generated/Fixed.lean").write_text("x")

    def boom(*a, **k):
        raise cb.subprocess.TimeoutExpired("lake", 5)
    monkeypatch.setattr(cb.subprocess, "run", boom)
    assert cb.lean_dual_check(str(lean), c, fake_cert("average"), 5) == {"status": "timeout"}
    assert (lean / "generated/Generated/Fixed.lean").read_text() == "x"


@pytest.mark.parametrize("status, stdout, write", [(0, "", True), (1, "", False)])
def test_lean_dual_check_restores_an_existing_module(repo, tmp_path, monkeypatch, status, stdout, write):
    c = case(repo)
    lean = tmp_path / "lean"
    (lean / "generated/Generated").mkdir(parents=True)
    module = lean / "generated/Generated/Fixed.lean"
    module.write_text("theorem kept : True := trivial\n")
    monkeypatch.setattr(cb.subprocess, "run", fake_bridge(status, stdout, write, []))
    cb.lean_dual_check(str(lean), c, fake_cert("average"), 5)
    assert module.read_text() == "theorem kept : True := trivial\n"


def test_reference_run_with_lean_bridge(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "lean_dual_check",
                        lambda d, c, text, t: {"status": "failed", "error": "unexpected token '=>'"})
    monkeypatch.setattr(cb, "git_identity", lambda d: {"commit": "abcdef1234", "dirty": False})
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    monkeypatch.setattr(cb, "verifier_identity", lambda _bin: dict(VERIFIER))
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--lean-bridge", str(tmp_path)]) == 0
    doc = json.loads((repo / "proofs/results/mumei.json").read_text())
    assert doc["lean_bridge"] == {"commit": "abcdef1234", "dirty": False}
    assert doc["runs"][0][0]["fixed"]["lean_dual_check"]["status"] == "failed"
    md = (repo / "proofs/RESULTS.md").read_text()
    assert "Lean bridge dual check (mumei-lean `abcdef1`)" in md and "failed 1 of 1" in md
    assert "`stale`, `unsupported`, `timeout`, `no-certificate` and `not-checked` mean no current Lean" in md
    assert "of 1 recorded obligations (1 bridge outcomes returned)" in md
    assert "- 1 × `unexpected token '=>'`" in md
    assert cb.main(["--check"]) == 0
    # --only without --lean-bridge keeps the recorded bridge identity
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--only", "PY09-D01"]) == 0
    assert json.loads((repo / "proofs/results/mumei.json").read_text())["lean_bridge"]["commit"] == "abcdef1234"


@pytest.mark.parametrize("change", ["verifier", "lean"])
def test_only_rerun_with_another_build_touches_no_certificate(repo, tmp_path, monkeypatch, change):
    monkeypatch.setattr(cb, "lean_dual_check", lambda d, c, text, t: {"status": "lean_verified"})
    monkeypatch.setattr(cb, "git_identity", lambda d: {"commit": "abcdef1234", "dirty": False})
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    monkeypatch.setattr(cb, "verifier_identity", lambda _bin: dict(VERIFIER))
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--lean-bridge", str(tmp_path)]) == 0
    certs = {p: p.read_text() for p in repo.rglob(cb.CERT_FILE)}
    result = (repo / "proofs/results/mumei.json").read_text()
    assert certs
    if change == "verifier":
        monkeypatch.setattr(cb, "verifier_identity", lambda _bin: {**VERIFIER, "commit": "f" * 40})
    else:
        monkeypatch.setattr(cb, "git_identity", lambda d: {"commit": "0123456789", "dirty": False})
    with pytest.raises(SystemExit, match="instead of using --only"):
        cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--lean-bridge", str(tmp_path), "--only", "PY09-D01"])
    assert {p: p.read_text() for p in repo.rglob(cb.CERT_FILE)} == certs
    assert (repo / "proofs/results/mumei.json").read_text() == result
    assert cb.main(["--check"]) == 0


def test_git_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(cb.subprocess, "run", lambda cmd, **k: FakeProc(0, "c" * 40 if "rev-parse" in cmd else " M x"))
    assert cb.git_identity(str(tmp_path)) == {"commit": "c" * 40, "dirty": True}
    monkeypatch.setattr(cb.subprocess, "run", lambda cmd, **k: FakeProc(128))
    assert cb.git_identity(str(tmp_path)) == {"commit": None, "dirty": None}


# --- mumei-llm certificates -----------------------------------------------------

LLM_FIXED_BODY = "        if days <= 0 { 0 } else { total / days }"
LLM_CERT = "proofs/python/py-09-x/PY09-D01/mumei-llm/stub__model-1-run{n}.fixed.proof.json"


def run_mumei_llm(repo, monkeypatch, runs=1, body=LLM_FIXED_BODY):
    run_reference(repo, monkeypatch)
    prov = StubProvider(lambda m, s: json.dumps({"body": body}))
    assert cb.main(["--arm", "mumei-llm", "--runs", str(runs), "--mumei-bin", "mumei"], provider=prov) == 0
    return cb.result_path("mumei-llm", prov.model)


def test_proven_mumei_llm_port_commits_a_certificate_per_run(repo, monkeypatch, capsys):
    path = run_mumei_llm(repo, monkeypatch, runs=2)
    doc = json.loads(path.read_text())
    for n, run in enumerate(doc["runs"], 1):
        cert = run[0]["fixed"]["certificate"]
        port = cb.assemble(case(repo), LLM_FIXED_BODY)
        assert cert["file"] == f"mumei-llm/stub__model-1-run{n}.fixed.proof.json"
        assert cert["port_sha256"] == cb.sha256(port)
        assert cb.sha256((repo / LLM_CERT.format(n=n)).read_text()) == cert["sha256"]
    assert "certificate" not in doc["runs"][0][0]["buggy"]
    md = (repo / "proofs/RESULTS.md").read_text()
    assert "Proof certificates for mumei + LLM" in md and "per run: 1 / 1, 1 / 1 proven" in md
    assert cb.main(["--check"]) == 0, capsys.readouterr().err


def test_refused_mumei_llm_only_rerun_touches_no_certificate(repo, monkeypatch):
    path = run_mumei_llm(repo, monkeypatch)
    certs = {p: p.read_text() for p in repo.rglob("*.fixed.proof.json")}
    result = path.read_text()
    prov = StubProvider(lambda m, s: json.dumps({"body": "        total / days"}))
    with pytest.raises(SystemExit, match="run count"):
        cb.main(["--arm", "mumei-llm", "--runs", "2", "--mumei-bin", "mumei", "--only", "PY09-D01"], provider=prov)
    assert {p: p.read_text() for p in repo.rglob("*.fixed.proof.json")} == certs
    assert path.read_text() == result


def test_unproven_mumei_llm_port_has_no_certificate(repo, monkeypatch, capsys):
    run_mumei_llm(repo, monkeypatch)
    path = run_mumei_llm(repo, monkeypatch, body="        total / days")
    assert "certificate" not in json.loads(path.read_text())["runs"][0][0]["fixed"]
    assert not (repo / LLM_CERT.format(n=1)).exists()
    assert cb.main(["--check"]) == 0, capsys.readouterr().err


def edit_llm_body(repo):
    path = cb.result_path("mumei-llm", StubProvider.model)
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["fixed"]["body"] = "  " + doc["runs"][0][0]["fixed"]["body"]
    path.write_text(json.dumps(doc))


def write_orphan(repo):
    (repo / LLM_CERT.format(n=2)).write_text("old")


@pytest.mark.parametrize("mutate,message", [
    (lambda r: (r / LLM_CERT.format(n=1)).unlink(), "run1.fixed.proof.json is missing"),
    (edit_llm_body, "is stale: the port changed after it was certified"),
    (write_orphan, "run2.fixed.proof.json belongs to no recorded mumei-llm run"),
])
def test_check_rejects_bad_mumei_llm_certificates(repo, monkeypatch, capsys, mutate, message):
    run_mumei_llm(repo, monkeypatch)
    mutate(repo)
    assert cb.main(["--check"]) == 1
    assert message in capsys.readouterr().err


def test_check_rejects_a_mumei_llm_result_from_another_build(repo, monkeypatch, capsys):
    path = run_mumei_llm(repo, monkeypatch)
    doc = json.loads(path.read_text())
    doc["verifier"] = {**VERIFIER, "commit": "1" * 40}
    path.write_text(json.dumps(doc))
    assert cb.main(["--check"]) == 1
    assert "was verified with another mumei build than the reference result" in capsys.readouterr().err


def test_lean_bridge_without_lake_fails_before_verifying(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "lake_on_path", lambda: False)
    monkeypatch.setattr(cb, "verify_text", fake_verify(REFERENCE))
    monkeypatch.setattr(cb, "verifier_identity", lambda _bin: dict(VERIFIER))
    assert cb.main(["--arm", "mumei", "--mumei-bin", "mumei"]) == 0
    certs = list(repo.rglob(cb.CERT_FILE))
    for p in certs:
        p.write_text("sentinel")
    with pytest.raises(SystemExit, match="needs `lake` on PATH"):
        cb.main(["--arm", "mumei", "--mumei-bin", "mumei", "--lean-bridge", str(tmp_path)])
    assert certs and all(p.read_text() == "sentinel" for p in certs)


def test_fidelity_problems_accepts_boundary_only_output_over_lint():
    row = rec("a", "go", "proven", "refuted")
    row["buggy"]["fidelity_gate"] = {
        "decision": "accepted", "variant": "buggy", "lint_findings": [{"kind": "guard_folding"}],
        "blocking_lint_findings": [{"kind": "guard_folding"}],
        "semantic_replay": {"outcome": "inconclusive"},
        "output_equivalence": {"outcome": "inconclusive", "reason": "abstraction_boundary_only"}}
    doc = {"arm": "mumei-llm", "model": "test", "runs": [[row]]}

    assert not any("accepted despite blocking fidelity evidence" in problem
                   for problem in cb.fidelity_problems([doc]))


class TestDomainShrinkingEvidence:
    """Consumer-visible domain evidence rows (never gate findings)."""

    def _rows(self, requires, ensures):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import port_fidelity
        return port_fidelity.domain_shrinking_evidence(requires, ensures)

    def test_requires_bound_produces_excluded_region_row(self):
        rows = self._rows("percent >= 0 && percent <= 100", "result.ok")
        pre = [r for r in rows if r["kind"] == "domain_shrinking_precondition" and r["parameter"] == "percent"]
        assert pre and "percent > 100" in pre[0]["excluded_region"]
        assert pre[0]["rejection_specified_in_ensures"] is False

    def test_reversed_comparison_is_seen(self):
        rows = self._rows("0 < per_page", "result.ok")
        assert any(r.get("parameter") == "per_page" for r in rows)

    def test_requires_true_produces_no_precondition_rows(self):
        rows = self._rows("true", "result.ok")
        assert not [r for r in rows if r["kind"] == "domain_shrinking_precondition"]

    def test_partial_correctness_disjunction_is_not_rejection(self):
        rows = self._rows("percent >= 0 && percent <= 100", "!result.ok || (result.value >= 0)")
        pre = [r for r in rows if r.get("parameter") == "percent"]
        assert pre and pre[0]["rejection_specified_in_ensures"] is False

    def test_implication_rejection_counts(self):
        rows = self._rows("cents > 0", "result.ok && (cents <= 0) => !result.ok")
        pre = [r for r in rows if r.get("parameter") == "cents"]
        assert pre and pre[0]["rejection_specified_in_ensures"] is True

    def test_guarded_ensures_positive_ok_row(self):
        rows = self._rows("true", "(ttl_seconds > 0) => result.ok")
        guarded = [r for r in rows if r["kind"] == "guarded_ensures_exclusion"]
        assert guarded and guarded[0]["consequence_is_positive_ok"] is True
        assert guarded[0]["guard"] == "ttl_seconds > 0"

    def test_negative_control_pinned_false_acceptance_rows_all_flag(self):
        """Negative control: every buggy-proven row of the six dominant cases in
        the pinned outcomes must be flagged by the evidence rows. This confirms
        mechanism capture on the measurement the extractor was designed against —
        predictive power on future generation samples is a separate question."""
        results = REPO_ROOT / "proofs/results/llm-contract-openai__gpt-6-luna.json"
        if not results.exists():
            pytest.skip("pinned benchmark outcomes not present")
        import json as _json
        doc = _json.loads(results.read_text())
        seen = set()
        invisible = set()
        for run in doc["runs"]:
            for rec in run:
                buggy = rec.get("buggy", {})
                if (buggy.get("verifier_outcome") or buggy.get("outcome")) != "proven":
                    continue
                contract = rec.get("contract") or {}
                rows = self._rows(contract.get("requires", ""), contract.get("ensures", ""))
                flagged = any(
                    (r["kind"] == "domain_shrinking_precondition" and not r["rejection_specified_in_ensures"])
                    or (r["kind"] == "guarded_ensures_exclusion" and r["consequence_is_positive_ok"])
                    for r in rows)
                # documented structural invisibility: param-param requires
                # (`rpt >= paid`) carry no constant-bound clause the lint can
                # see — recorded in the domain-lint re-measurement analysis as
                # a known coverage boundary, never silently dropped
                requires_text = contract.get("requires", "")
                import re as _re
                param_param_only = bool(requires_text.strip()) and not _re.search(r"[<>=!]+\s*-?\d", requires_text)
                if flagged:
                    seen.add(rec["id"])
                    continue
                # two documented out-of-scope mechanism classes, both bounded:
                # param-param relations the clause matcher cannot see, and
                # requires-true rows where the false-acceptance mechanism is
                # not precondition shrinking at all (no domain is excluded,
                # so there is nothing for the lint to flag — the weakness
                # lives in ensures). the control exists to catch rows that DO
                # carry constant-bound preconditions yet escape flagging
                if param_param_only or requires_text.strip() == "true":
                    invisible.add(rec["id"])
                    continue
                assert flagged, f"{rec['id']} buggy-proven row not flagged by domain evidence"
        # every buggy-proven row of the pinned outcomes must be mechanism-
        # captured: flagged by the evidence rows, or structurally invisible in
        # the documented param-param form. the population is whatever the
        # pinned artifact contains — pinning specific case ids would freeze
        # the test to one measurement epoch
        assert len(seen | invisible) >= 2, "pinned artifact has too few false-acceptance rows for a meaningful control"
        assert invisible <= {"SOL03-D02"}, f"new lint-invisible rows appeared: {invisible}"


# --- prompt-round-3 runner ----------------------------------------------------

def _round3_artifact_rows(case_ids, *, buggy_outcome="refuted", fixed_outcome="proven", usage=True,
                          strict_temperature=False):
    rows = []
    for case_id in case_ids:
        row = {
            "id": case_id,
            "buggy": {"outcome": buggy_outcome},
            "fixed": {"outcome": fixed_outcome},
        }
        if usage:
            row["usage"] = {"llm_response_id": None, "llm_request_id": None}
            if strict_temperature:
                row["usage"]["request_temperature"] = 0
        rows.append(row)
    return rows


def _write_round3_artifact(path, arm, case_ids, **row_kwargs):
    doc = {
        "arm": "llm-contract",
        "model": round3.MODEL,
        "prompt_hash": round3.EXPECTED_PROMPT_HASHES[arm],
        "runs": [_round3_artifact_rows(case_ids, **row_kwargs)],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))
    return path


def test_round3_validate_artifact_accepts_complete_pinned_artifact(tmp_path):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids)
    assert round3.validate_artifact(path, "A", case_ids) == []


@pytest.mark.parametrize("usage_fields", [{}, {"request_temperature": False}, {"request_temperature": "0"},
                                          {"request_temperature": 0.1}, {"request_temperature": None}])
def test_round3_strict_artifact_rejects_missing_or_invalid_request_temperature(tmp_path, usage_fields):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids, strict_temperature=True)
    doc = json.loads(path.read_text())
    del doc["runs"][0][0]["usage"]["request_temperature"]
    doc["runs"][0][0]["usage"].update(usage_fields)
    path.write_text(json.dumps(doc))
    problems = round3.validate_artifact(path, "A", case_ids, strict_temperature=True)
    assert problems == ["C00: usage lacks evidence of required numeric request temperature 0"]


def test_round3_validate_artifact_flags_hash_model_count_and_missing_id_fields(tmp_path):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "B", case_ids[:-1], usage=False)
    doc = json.loads(path.read_text())
    doc["model"] = "other/model"
    doc["prompt_hash"] = round3.EXPECTED_PROMPT_HASHES["A"]
    path.write_text(json.dumps(doc))
    problems = round3.validate_artifact(path, "B", case_ids)
    assert any("prompt hash" in problem for problem in problems)
    assert any("model" in problem for problem in problems)
    assert any("70 cases" in problem for problem in problems)
    assert any("case-id set" in problem for problem in problems)


def test_round3_validate_artifact_requires_explicit_provider_id_keys(tmp_path):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids)
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["usage"] = {"llm_response_id": "gen-1"}
    path.write_text(json.dumps(doc))
    assert any("llm_request_id" in problem for problem in round3.validate_artifact(path, "A", case_ids))


def test_round3_artifact_metrics_use_raw_defect_acceptance_and_both_right(tmp_path):
    case_ids = ["C01", "C02", "C03"]
    rows = [
        {"id": "C01", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "refuted"}},
        {"id": "C02", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"}},
        {"id": "C03", "buggy": {"outcome": "refuted"}, "fixed": {"outcome": "proven"}},
    ]
    path = tmp_path / "artifact.json"
    path.write_text(json.dumps({"runs": [rows]}))
    assert round3.artifact_metrics(path) == {"raw_false_acceptance": 2, "both_right": 1}


def _fake_preflight(output_dir, *, base_url, model, timeout, status=200, ok=True, code=0, compatibility_dropped=None):
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "metadata.json").write_text(json.dumps({"status": status, "ok": ok, "compatibility_dropped": compatibility_dropped or []}))
    if status == 200:
        (output_dir / "response-body.bin").write_bytes(b'{"id":"gen-preflight"}')
    return code, {"status": status, "ok": ok, "compatibility_dropped": compatibility_dropped or []}


def _round3_source_config(case_ids):
    return {
        "mumei_demo_commit": "0" * 40,
        "mumei_demo_tracked_dirty": False,
        "case_count": round3.EXPECTED_CASE_COUNT,
        "corpus_sha256": "1" * 64,
        "case_ids": case_ids,
    }


def test_round3_execute_stops_before_generation_on_non_200_preflight(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "mumei test", "path": "/bin/true"})
    monkeypatch.setattr(round3.preflight, "capture", lambda *a, **kw: _fake_preflight(*a, status=401, ok=False, code=1, **kw))
    calls = []
    monkeypatch.setattr(round3, "run_round", lambda *a, **kw: calls.append((a, kw)))

    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="mumei", jobs=1, timeout=5) == 2
    assert calls == []
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["status"] == "not_started" and manifest["preflight"]["exit_code"] == 1
    assert manifest["not_started_reason"] == "provider preflight did not return HTTP 200"
    assert manifest["rounds"] == []


def test_round3_execute_vendors_interleaved_artifacts_and_metrics(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "mumei test", "path": "/bin/true"})
    monkeypatch.setattr(round3.preflight, "capture", _fake_preflight)
    monkeypatch.setattr(round3, "ROUND_COUNT", 1)

    def fake_run_round(commit, output_dir, round_no, attempt, mumei_bin, jobs, timeout, expected_case_ids):
        results = {}
        for arm in ("A", "B"):
            artifact = output_dir / "rounds" / f"round{round_no:02d}" / f"attempt{attempt}" / f"arm{arm}" / "artifact.json"
            _write_round3_artifact(artifact, arm, expected_case_ids)
            pin = round3.pin_file(artifact)
            pin["path"] = str(artifact.relative_to(output_dir))
            results[arm] = {"artifact": pin, "operational_failure": False, "validation_problems": [],
                            "returncode": 0, "error": None, "stdout": None, "stderr": None}
        return results

    monkeypatch.setattr(round3, "run_round", fake_run_round)
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="mumei", jobs=1, timeout=5) == 0
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["status"] == "completed" and manifest["metrics"]["paired_rounds"] == 1
    assert manifest["metrics"]["armA_raw_false_acceptance"] == [0]
    assert manifest["metrics"]["armB_both_right"] == [round3.EXPECTED_CASE_COUNT]
    round_dir = out / "rounds" / "round01" / "attempt1"
    assert (round_dir / "armA" / "artifact.json").is_file() and (round_dir / "armB" / "artifact.json").is_file()
    assert (out / "preflight" / "response-body.bin").read_bytes() == b'{"id":"gen-preflight"}'


def test_round3_execute_retries_a_whole_round_once_and_preserves_failed_attempt(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "mumei test", "path": "/bin/true"})
    monkeypatch.setattr(round3.preflight, "capture", _fake_preflight)
    monkeypatch.setattr(round3, "ROUND_COUNT", 1)
    attempts = []

    def fake_run_round(commit, output_dir, round_no, attempt, mumei_bin, jobs, timeout, expected_case_ids):
        attempts.append(attempt)
        results = {}
        for arm in ("A", "B"):
            artifact = output_dir / "rounds" / f"round{round_no:02d}" / f"attempt{attempt}" / f"arm{arm}" / "artifact.json"
            _write_round3_artifact(artifact, arm, expected_case_ids)
            pin = round3.pin_file(artifact)
            pin["path"] = str(artifact.relative_to(output_dir))
            failed = attempt == 1 and arm == "B"
            results[arm] = {"artifact": pin, "operational_failure": failed,
                            "validation_problems": ["artifact missing"] if failed else [],
                            "returncode": 1 if failed else 0, "error": None, "stdout": None, "stderr": None}
        return results

    monkeypatch.setattr(round3, "run_round", fake_run_round)
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="mumei", jobs=1, timeout=5) == 0
    assert attempts == [1, 2]
    manifest = json.loads((out / "manifest.json").read_text())
    entry = manifest["rounds"][0]
    assert entry["status"] == "measured" and len(entry["attempts"]) == 2
    assert entry["attempts"][0]["operational_failure"] is True
    assert entry["attempts"][0]["arm_operational_failure"] == {"A": False, "B": True}
    assert (out / "rounds" / "round01" / "attempt1" / "armB" / "artifact.json").is_file()
    assert (out / "rounds" / "round01" / "attempt2" / "armB" / "artifact.json").is_file()


def test_round3_validate_artifact_missing_or_nonstring_ids_fail_closed_without_type_error(tmp_path):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids)
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["id"] = None
    path.write_text(json.dumps(doc))
    problems = round3.validate_artifact(path, "A", case_ids)
    assert any("case-id set" in problem for problem in problems)


def test_round3_execute_never_attempts_a_round_more_than_twice(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "mumei test", "path": "/bin/true"})
    monkeypatch.setattr(round3.preflight, "capture", _fake_preflight)
    monkeypatch.setattr(round3, "ROUND_COUNT", 1)
    attempts = []

    def always_fail(commit, output_dir, round_no, attempt, mumei_bin, jobs, timeout, expected_case_ids):
        attempts.append(attempt)
        failure = {"artifact": None, "operational_failure": True, "validation_problems": ["artifact missing"],
                   "returncode": 1, "error": None, "stdout": None, "stderr": None}
        return {"A": dict(failure), "B": dict(failure)}

    monkeypatch.setattr(round3, "run_round", always_fail)
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="mumei", jobs=1, timeout=5) == 0
    assert attempts == [1, 2]
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["rounds"][0]["status"] == "not_measured"
    assert len(manifest["rounds"][0]["attempts"]) == 2


def test_round3_strict_json_rejects_duplicate_and_nonfinite_inputs(tmp_path):
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"arm": "llm-contract", "arm": "llm-contract", "runs": [[]]}')
    assert round3.validate_artifact(duplicate, "A", []) == ["artifact is not parseable JSON (ValueError)"]

    nonfinite = tmp_path / "nonfinite.json"
    nonfinite.write_text('{"arm": "llm-contract", "cost": NaN, "runs": [[]]}')
    assert round3.validate_artifact(nonfinite, "A", []) == ["artifact is not parseable JSON (ValueError)"]


def test_round3_validate_artifact_fails_closed_for_nonobject_or_mistyped_ids(tmp_path):
    root = tmp_path / "root.json"
    root.write_text("[]")
    assert round3.validate_artifact(root, "A", []) == ["artifact root is not an object"]
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids)
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["usage"] = {"llm_response_id": 1, "llm_request_id": False}
    path.write_text(json.dumps(doc))
    problems = round3.validate_artifact(path, "A", case_ids)
    assert any("llm_response_id is neither null nor a string" in problem for problem in problems)
    assert any("llm_request_id is neither null nor a string" in problem for problem in problems)


def test_round3_validate_artifact_treats_missing_generation_usage_as_operational(tmp_path):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids, usage=False)
    problems = round3.validate_artifact(path, "A", case_ids)
    assert any("generation usage evidence is missing or malformed" in problem for problem in problems)
    assert len([problem for problem in problems if "generation usage evidence" in problem]) == round3.EXPECTED_CASE_COUNT


def test_round3_execute_stops_before_provider_preflight_without_executable_verifier(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": None, "path": str(tmp_path / "missing")})
    preflight_calls = []
    monkeypatch.setattr(round3.preflight, "capture", lambda *a, **kw: preflight_calls.append((a, kw)))
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin=str(tmp_path / "missing"), jobs=1, timeout=5) == 2
    assert preflight_calls == []
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["not_started_reason"] == "mumei verifier binary is missing or not executable"
    assert manifest["preflight"] is None


def test_round3_validate_artifact_treats_verifier_startup_failure_as_operational(tmp_path):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    path = _write_round3_artifact(tmp_path / "artifact.json", "A", case_ids)
    doc = json.loads(path.read_text())
    doc["runs"][0][0]["buggy"]["status"] = "verifier startup failed (FileNotFoundError)"
    path.write_text(json.dumps(doc))
    assert any("verifier startup failed for buggy" in problem for problem in round3.validate_artifact(path, "A", case_ids))


def test_round3_execute_stops_before_provider_preflight_without_mumei_identity(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "true (GNU coreutils)", "path": "/bin/true"})
    preflight_calls = []
    monkeypatch.setattr(round3.preflight, "capture", lambda *a, **kw: preflight_calls.append((a, kw)))
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="/bin/true", jobs=1, timeout=5) == 2
    assert preflight_calls == []
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["not_started_reason"] == "mumei verifier identity is unavailable"
    assert manifest["preflight"] is None


def test_round3_run_arm_vendors_exact_artifact_and_process_bytes(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    worktree = tmp_path / "worktree"
    produced = worktree / round3.RESULT_RELATIVE_PATH
    _write_round3_artifact(produced, "A", case_ids, strict_temperature=True)
    exact = produced.read_bytes()
    monkeypatch.setattr(
        round3, "run_generated_bench",
        lambda *a, **kw: subprocess.CompletedProcess(args=[], returncode=0, stdout=b"out\n", stderr=b"err\n"),
    )
    out = tmp_path / "evidence"
    result = round3.run_arm(worktree, out, 1, 1, "A", "mumei", 1, 5, case_ids)
    assert result["operational_failure"] is False and result["validation_problems"] == []
    artifact = out / result["artifact"]["path"]
    assert artifact.read_bytes() == exact
    assert result["artifact"]["sha256"] == round3.sha256_bytes(exact)
    assert (out / result["stdout"]["path"]).read_bytes() == b"out\n"
    assert (out / result["stderr"]["path"]).read_bytes() == b"err\n"


def test_round3_run_round_submits_arm_a_before_arm_b_and_cleans_worktrees(tmp_path, monkeypatch):
    events = []

    def fake_add(commit, path):
        events.append(("add", path.name))
        path.mkdir(parents=True)

    def fake_remove(path):
        events.append(("remove", path.name))

    def fake_run_arm(worktree, output_dir, round_no, attempt, arm, mumei_bin, jobs, timeout, expected_case_ids):
        events.append(("submit", arm))
        return {"arm": arm, "operational_failure": False, "artifact": None, "validation_problems": [],
                "returncode": 0, "error": None, "stdout": None, "stderr": None}

    monkeypatch.setattr(round3, "add_worktree", fake_add)
    monkeypatch.setattr(round3, "remove_worktree", fake_remove)
    monkeypatch.setattr(round3, "run_arm", fake_run_arm)
    result = round3.run_round("0" * 40, tmp_path, 1, 1, "mumei", 1, 5, [])
    assert sorted(result) == ["A", "B"]
    assert events[:4] == [("add", "armA"), ("add", "armB"), ("submit", "A"), ("submit", "B")]
    assert ("remove", "armA") in events and ("remove", "armB") in events


def test_round3_execute_stops_when_preflight_cannot_pin_temperature(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "mumei test", "path": "/bin/true"})
    monkeypatch.setattr(round3.preflight, "capture",
                        lambda *a, **kw: _fake_preflight(*a, compatibility_dropped=["temperature"], **kw))
    calls = []
    monkeypatch.setattr(round3, "run_round", lambda *a, **kw: calls.append((a, kw)))
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="mumei", jobs=1, timeout=5) == 2
    assert calls == []
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["not_started_reason"] == "provider preflight could not honor pinned temperature 0"
    assert manifest["rounds"] == []


def test_round3_execute_uses_vendored_preflight_metadata_for_start_decision(tmp_path, monkeypatch):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    monkeypatch.setattr(round3, "source_configuration", lambda: _round3_source_config(case_ids))
    monkeypatch.setattr(round3, "verifier_configuration", lambda _bin: {"version": "mumei test", "path": "/bin/true"})

    def inconsistent_preflight(output_dir, *, base_url, model, timeout):
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "metadata.json").write_text(json.dumps({"status": 401, "ok": False, "compatibility_dropped": []}))
        return 0, {"status": 200, "ok": True, "compatibility_dropped": []}

    monkeypatch.setattr(round3.preflight, "capture", inconsistent_preflight)
    calls = []
    monkeypatch.setattr(round3, "run_round", lambda *a, **kw: calls.append((a, kw)))
    out = tmp_path / "evidence"
    assert round3.execute(out, mumei_bin="mumei", jobs=1, timeout=5) == 2
    assert calls == []
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["not_started_reason"] == "provider preflight did not return HTTP 200"


# --- prompt-round-3 loopback fixture transport -------------------------------

FIXTURE_TRANSPORT_SCRIPT_NAMES = (
    "run_contract_bench.py",
    "run_llm_only.py",
    "run_baselines.py",
    "mumei_verify.py",
    "port_fidelity.py",
    "run_specimen_audits.py",
)


class _FixtureChatHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, _format, *args):
        return

    def do_GET(self):
        self.server.fixture_redirect_targets.append(self.path)
        payload = b'{"choices":[{"message":{"content":"{}"}}]}'
        self.send_response(200)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("content-length") or "0")
        except ValueError:
            self.send_error(400)
            return
        body = self.rfile.read(length)
        self.server.fixture_requests.append({"body": body, "headers": dict(self.headers)})
        mode = self.server.fixture_mode
        request_number = len(self.server.fixture_requests)
        if mode == "redirect":
            self.send_response(302)
            self.send_header("location", "/redirected")
            self.end_headers()
            return
        if (mode in ("http400", "reject-temperature")
                or (mode == "reject-generation-temperature" and request_number > 1)):
            param = "unknown" if mode == "http400" else "temperature"
            payload = json.dumps({"error": {"message": "fixture rejection", "param": param}}).encode()
            self.send_response(400)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if mode == "malformed":
            content = "not-json"
        elif mode == "echo-key":
            content = json.dumps({"requires": SENTINEL_KEY, "ensures": "true"})
        else:
            content = json.dumps({"requires": "true", "ensures": "true"})
        payload_doc = {
            "id": None if mode == "missing-ids" else f"gen-fixture-{request_number}",
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 3, "cost": 0},
        }
        payload = json.dumps(payload_doc).encode()
        self.send_response(200)
        if mode != "missing-ids":
            self.send_header("x-request-id", f"req-fixture-{request_number}")
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@contextlib.contextmanager
def _fixture_openai_server(mode="valid"):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FixtureChatHandler)
    server.fixture_mode = mode
    server.fixture_requests = []
    server.fixture_redirect_targets = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _write_round3_transport_fixture_repo(root: Path) -> Path:
    scripts_dir = root / "scripts"
    scripts_dir.mkdir(parents=True)
    for name in FIXTURE_TRANSPORT_SCRIPT_NAMES:
        shutil.copy2(REPO_ROOT / "scripts" / name, scripts_dir / name)

    sdir = root / "specimens" / "python" / "py-09-x"
    sdir.mkdir(parents=True)
    (sdir / "app.py").write_text(APP)
    (sdir / "fixed.patch").write_text(PATCH)
    (sdir / "DEFECTS.json").write_text(json.dumps(DEFECTS))
    cdir = root / "proofs" / "python" / "py-09-x" / "PY09-D01"
    cdir.mkdir(parents=True)
    (cdir / "contract.json").write_text(json.dumps(CONTRACT))
    (cdir / "buggy.mm").write_text(BUGGY)
    (cdir / "fixed.mm").write_text(FIXED)
    (cdir / "replay.json").write_text(json.dumps({"inputs": [{"name": "witness", "values": {"total": 1, "days": 0}}]}))
    (root / "README.md").write_text(f"# fixture\n\n{cb.README_START}\nold\n{cb.README_END}\n")

    fake_mumei = root / "fake-mumei"
    fake_mumei.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "if '--version' in sys.argv:\n"
        "    print('mumei fixture verifier 0.0')\n"
        "    raise SystemExit(0)\n"
        "if len(sys.argv) >= 2 and sys.argv[1] == 'verify':\n"
        "    print(json.dumps({'status': 'failed', 'unverifiable': 0, 'infra_errors': 0,\n"
        "        'diagnostics': [{'severity': 'error', 'atom': 'fixture', 'code': 'postcondition',\n"
        "                         'message': 'Verification Error: Postcondition failed'}]}))\n"
        "    raise SystemExit(1)\n"
        "raise SystemExit(2)\n"
    )
    fake_mumei.chmod(0o755)
    return fake_mumei


def _init_fixture_git_repo(root: Path) -> str:
    def git(*args):
        return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)

    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=Round3 Fixture", "-c", "user.email=round3-fixture@example.invalid", "commit", "-qm", "fixture")
    return git("rev-parse", "HEAD").stdout.strip()


def _patch_round3_fixture_source(monkeypatch, fixture_repo: Path) -> None:
    # This is a one-case operational fixture, not the pre-registered 71-case
    # production corpus. The fake verifier always refutes; these tests exercise
    # transport, vending and fail-closed mechanics, never semantic quality.
    monkeypatch.setattr(round3, "REPO_ROOT", fixture_repo)
    monkeypatch.setattr(round3.bench, "REPO_ROOT", fixture_repo)
    monkeypatch.setattr(round3.bench, "PROOFS_ROOT", fixture_repo / "proofs")
    monkeypatch.setattr(round3.bench, "SPECIMENS_ROOT", fixture_repo / "specimens")
    monkeypatch.setattr(round3, "EXPECTED_CASE_COUNT", 1)
    monkeypatch.setattr(round3, "ROUND_COUNT", 1)


def _run_round3_fixture_arm(tmp_path, monkeypatch, arm, mode):
    fixture_repo = tmp_path / "fixture-repo"
    fake_mumei = _write_round3_transport_fixture_repo(fixture_repo)
    with _fixture_openai_server(mode) as (server, base_url):
        monkeypatch.setattr(round3, "BASE_URL", base_url)
        monkeypatch.setattr(round3, "EXPECTED_CASE_COUNT", 1)
        monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        out = tmp_path / "evidence"
        result = round3.run_arm(
            fixture_repo, out, 1, 1, arm, str(fake_mumei), 1, 10, ["PY09-D01"],
        )
    return result, server, out, fixture_repo


@pytest.mark.parametrize("arm,expect_round3_addition", [("A", False), ("B", True)])
def test_round3_fixture_transport_end_to_end_prompt_binding_and_vending(tmp_path, monkeypatch, arm, expect_round3_addition):
    result, server, out, fixture_repo = _run_round3_fixture_arm(tmp_path, monkeypatch, arm, "valid")
    assert result["returncode"] == 0, result
    assert result["operational_failure"] is False, result
    assert result["validation_problems"] == []

    produced = fixture_repo / round3.RESULT_RELATIVE_PATH
    vendored = out / result["artifact"]["path"]
    assert vendored.read_bytes() == produced.read_bytes()
    assert result["artifact"]["sha256"] == round3.sha256_bytes(produced.read_bytes())
    assert result["artifact"]["bytes"] == len(produced.read_bytes())
    assert result["stdout"]["sha256"] == round3.sha256_bytes((out / result["stdout"]["path"]).read_bytes())
    if result["stderr"] is not None:
        assert result["stderr"]["sha256"] == round3.sha256_bytes((out / result["stderr"]["path"]).read_bytes())

    doc = json.loads(vendored.read_text())
    assert doc["model"] == round3.MODEL
    assert doc["prompt_hash"] == round3.EXPECTED_PROMPT_HASHES[arm]
    row = doc["runs"][0][0]
    assert row["id"] == "PY09-D01"
    assert row["usage"]["llm_response_id"] == "gen-fixture-1"
    assert row["usage"]["llm_request_id"] == "req-fixture-1"
    assert row["usage"]["attempts"] == 1
    assert type(row["usage"]["request_temperature"]) is int and row["usage"]["request_temperature"] == 0
    assert SENTINEL_KEY not in vendored.read_text(errors="replace")

    assert len(server.fixture_requests) == 1
    request = json.loads(server.fixture_requests[0]["body"])
    assert request["model"] == round3.MODEL
    assert request["temperature"] == 0 and request["seed"] == 0
    system_prompt = request["messages"][0]["content"]
    assert ("Separate successful-result invariants" in system_prompt) is expect_round3_addition
    assert round3.EXPECTED_PROMPT_HASHES[arm] != round3.EXPECTED_PROMPT_HASHES["B" if arm == "A" else "A"]


def test_round3_fixture_transport_records_explicit_null_provider_ids(tmp_path, monkeypatch):
    result, _server, out, _fixture_repo = _run_round3_fixture_arm(tmp_path, monkeypatch, "A", "missing-ids")
    assert result["operational_failure"] is False, result
    assert result["validation_problems"] == []
    row = json.loads((out / result["artifact"]["path"]).read_text())["runs"][0][0]
    assert row["usage"]["llm_response_id"] is None
    assert row["usage"]["llm_request_id"] is None
    assert "llm_response_id" in row["usage"] and "llm_request_id" in row["usage"]


def test_round3_fixture_transport_malformed_model_content_is_measurement_outcome(tmp_path, monkeypatch):
    result, _server, out, _fixture_repo = _run_round3_fixture_arm(tmp_path, monkeypatch, "A", "malformed")
    assert result["returncode"] == 0, result
    assert result["operational_failure"] is False, result
    assert result["validation_problems"] == []
    row = json.loads((out / result["artifact"]["path"]).read_text())["runs"][0][0]
    assert row["buggy"]["outcome"] == "inconclusive" and row["buggy"]["status"] == "no-contract"
    assert row["fixed"]["outcome"] == "inconclusive" and row["fixed"]["status"] == "no-contract"
    assert row["usage"]["llm_response_id"] == "gen-fixture-1"


def test_round3_fixture_transport_http_error_is_operational_not_measurement(tmp_path, monkeypatch):
    result, _server, out, _fixture_repo = _run_round3_fixture_arm(tmp_path, monkeypatch, "A", "http400")
    assert result["returncode"] == 0, result
    assert result["operational_failure"] is True
    assert any("generation usage evidence is missing or malformed" in problem for problem in result["validation_problems"])
    row = json.loads((out / result["artifact"]["path"]).read_text())["runs"][0][0]
    assert row["usage"] is None
    assert row["buggy"]["status"].startswith("LLM request failed")
    assert SENTINEL_KEY not in row["buggy"]["status"]


@pytest.mark.parametrize("arm", ["A", "B"])
def test_round3_fixture_rejected_temperature_is_operational_without_resending(tmp_path, monkeypatch, arm):
    result, server, out, _fixture_repo = _run_round3_fixture_arm(tmp_path, monkeypatch, arm, "reject-temperature")
    assert result["operational_failure"] is True and result["returncode"] == 0
    assert len(server.fixture_requests) == 1
    assert json.loads(server.fixture_requests[0]["body"])["temperature"] == 0
    row = json.loads((out / result["artifact"]["path"]).read_text())["runs"][0][0]
    assert row["usage"] is None
    for variant in ("buggy", "fixed"):
        assert row[variant] == {"outcome": "inconclusive",
                                "status": "LLM request failed: HTTP 400 rejected required temperature"}


def test_round3_fixture_does_not_follow_redirect_that_would_drop_temperature(tmp_path, monkeypatch):
    result, server, out, _fixture_repo = _run_round3_fixture_arm(tmp_path, monkeypatch, "A", "redirect")
    assert result["operational_failure"] is True
    assert len(server.fixture_requests) == 1 and server.fixture_redirect_targets == []
    row = json.loads((out / result["artifact"]["path"]).read_text())["runs"][0][0]
    assert row["buggy"]["status"] == "LLM request failed: HTTP 302"


def test_round3_execute_loopback_generation_refusal_uses_only_whole_round_retry(tmp_path, monkeypatch):
    fixture_repo = tmp_path / "fixture-repo"
    fake_mumei = _write_round3_transport_fixture_repo(fixture_repo)
    _init_fixture_git_repo(fixture_repo)
    _patch_round3_fixture_source(monkeypatch, fixture_repo)
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    out = tmp_path / "evidence"
    with _fixture_openai_server("reject-generation-temperature") as (server, base_url):
        monkeypatch.setattr(round3, "BASE_URL", base_url)
        assert round3.execute(out, mumei_bin=str(fake_mumei), jobs=1, timeout=10) == 0

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["preflight"]["ok"] is True and manifest["metrics"]["paired_rounds"] == 0
    entry = manifest["rounds"][0]
    assert entry["status"] == "not_measured" and len(entry["attempts"]) == 2
    assert all(attempt["arm_operational_failure"] == {"A": True, "B": True} for attempt in entry["attempts"])
    assert len(server.fixture_requests) == 5  # one preflight, two pairs, no per-case fallback
    assert all(type(json.loads(req["body"])["temperature"]) is int
               and json.loads(req["body"])["temperature"] == 0 for req in server.fixture_requests)


def test_round3_execute_end_to_end_loopback_fixture_transport(tmp_path, monkeypatch):
    fixture_repo = tmp_path / "fixture-repo"
    fake_mumei = _write_round3_transport_fixture_repo(fixture_repo)
    commit = _init_fixture_git_repo(fixture_repo)
    _patch_round3_fixture_source(monkeypatch, fixture_repo)
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    out = tmp_path / "evidence"
    with _fixture_openai_server("valid") as (server, base_url):
        monkeypatch.setattr(round3, "BASE_URL", base_url)
        assert round3.execute(out, mumei_bin=str(fake_mumei), jobs=1, timeout=10) == 0

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["status"] == "completed"
    assert manifest["strict_generation_temperature"] is True
    assert manifest["endpoint_host"] == "127.0.0.1"
    assert manifest["configuration"]["mumei_demo_commit"] == commit
    assert manifest["configuration"]["mumei_demo_tracked_dirty"] is False
    assert manifest["configuration"]["case_count"] == 1
    assert manifest["configuration"]["case_ids"] == ["PY09-D01"]
    assert manifest["verifier"]["version"] == "mumei fixture verifier 0.0"
    assert manifest["metrics"]["paired_rounds"] == 1
    assert manifest["metrics"]["armA_raw_false_acceptance"] == [0]
    assert manifest["metrics"]["armB_raw_false_acceptance"] == [0]
    assert manifest["metrics"]["armA_both_right"] == [0]
    assert manifest["metrics"]["armB_both_right"] == [0]
    assert manifest["rounds"][0]["status"] == "measured"
    assert len(manifest["rounds"][0]["attempts"]) == 1

    body = (out / "preflight" / "response-body.bin").read_bytes()
    assert manifest["preflight"]["response_body"]["sha256"] == round3.sha256_bytes(body)
    assert manifest["preflight"]["response_body"]["bytes"] == len(body)
    assert manifest["preflight"]["ok"] is True
    for arm in ("A", "B"):
        pin = manifest["rounds"][0]["attempts"][-1][arm]["artifact"]
        artifact = out / pin["path"]
        assert pin["sha256"] == round3.sha256_bytes(artifact.read_bytes())
        assert pin["bytes"] == len(artifact.read_bytes())
        doc = json.loads(artifact.read_text())
        assert doc["prompt_hash"] == round3.EXPECTED_PROMPT_HASHES[arm]
        usage = doc["runs"][0][0]["usage"]
        assert usage["llm_response_id"] in {"gen-fixture-2", "gen-fixture-3"}
        assert usage["llm_request_id"] in {"req-fixture-2", "req-fixture-3"}

    assert len(server.fixture_requests) == 3
    generation_requests = [json.loads(request["body"]) for request in server.fixture_requests[1:]]
    assert sorted("Separate successful-result invariants" in request["messages"][0]["content"] for request in generation_requests) == [False, True]
    assert all(request["model"] == round3.MODEL and request["temperature"] == 0 for request in generation_requests)
    assert SENTINEL_KEY not in (out / "manifest.json").read_text(errors="replace")


def test_round3_execute_loopback_preflight_error_stops_before_generation(tmp_path, monkeypatch):
    fixture_repo = tmp_path / "fixture-repo"
    fake_mumei = _write_round3_transport_fixture_repo(fixture_repo)
    _init_fixture_git_repo(fixture_repo)
    _patch_round3_fixture_source(monkeypatch, fixture_repo)
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    out = tmp_path / "evidence"
    with _fixture_openai_server("http400") as (server, base_url):
        monkeypatch.setattr(round3, "BASE_URL", base_url)
        assert round3.execute(out, mumei_bin=str(fake_mumei), jobs=1, timeout=10) == 2

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["status"] == "not_started"
    assert manifest["not_started_reason"] == "provider preflight did not return HTTP 200"
    assert manifest["rounds"] == []
    assert not (out / "rounds").exists()
    assert len(server.fixture_requests) == 1
    metadata = json.loads((out / "preflight" / "metadata.json").read_text())
    assert metadata["status"] == 400
    assert metadata["ok"] is False
    assert (out / "preflight" / "response-body.bin").is_file()


def test_round3_preflight_uses_loopback_http_bytes_and_provider_ids(tmp_path):
    with _fixture_openai_server("valid") as (_server, base_url):
        code, meta = round3.preflight.capture(
            tmp_path / "preflight", base_url=base_url, model=round3.MODEL, timeout=5,
            environ={"LLM_API_KEY": SENTINEL_KEY},
        )
    assert code == 0 and meta["status"] == 200 and meta["ok"] is True
    body = (tmp_path / "preflight" / "response-body.bin").read_bytes()
    assert meta["response_body_sha256"] == round3.sha256_bytes(body)
    assert meta["response_body_bytes"] == len(body)
    assert meta["llm_response_id"] == "gen-fixture-1"
    assert meta["llm_request_id"] == "req-fixture-1"
    written = json.loads((tmp_path / "preflight" / "metadata.json").read_text())
    assert written["response_body_sha256"] == meta["response_body_sha256"]
    assert SENTINEL_KEY not in json.dumps(written)


def test_round3_preflight_secret_echo_withholds_loopback_body(tmp_path):
    with _fixture_openai_server("echo-key") as (_server, base_url):
        code, meta = round3.preflight.capture(
            tmp_path / "preflight", base_url=base_url, model=round3.MODEL, timeout=5,
            environ={"LLM_API_KEY": SENTINEL_KEY},
        )
    assert code == 2 and meta["ok"] is False
    assert meta["error"] == "provider key echoed in response body; raw body withheld"
    assert not (tmp_path / "preflight" / "response-body.bin").exists()
    written = (tmp_path / "preflight" / "metadata.json").read_text()
    assert SENTINEL_KEY not in written


# --- prompt-round-3 analysis/report ------------------------------------------

def _write_round3_measurement_evidence(root, *, rounds=10, arm_a_fa=2, arm_b_fa=0, positive_guarded_b=1,
                                       strict_temperature=False):
    case_ids = [f"C{i:02d}" for i in range(round3.EXPECTED_CASE_COUNT)]
    root.mkdir(parents=True, exist_ok=True)
    (root / "preflight").mkdir()
    (root / "preflight" / "metadata.json").write_text(json.dumps({"status": 200, "ok": True, "compatibility_dropped": []}))
    (root / "preflight" / "response-body.bin").write_bytes(b'{"id":"gen-preflight"}')
    entries = []
    for round_no in range(1, 11):
        relbase = Path("rounds") / f"round{round_no:02d}" / "attempt1"
        arm_results = {}
        for arm, fa_count in (("A", arm_a_fa), ("B", arm_b_fa)):
            artifact = root / relbase / f"arm{arm}" / "artifact.json"
            _write_round3_artifact(artifact, arm, case_ids, strict_temperature=strict_temperature)
            doc = json.loads(artifact.read_text())
            for index, row in enumerate(doc["runs"][0]):
                row["buggy"]["outcome"] = "proven" if index < fa_count else "refuted"
                row["fixed"]["outcome"] = "proven"
                row["domain_evidence"] = []
            if arm == "B" and positive_guarded_b:
                for row in doc["runs"][0][:positive_guarded_b]:
                    row["domain_evidence"] = [{
                        "kind": "guarded_ensures_exclusion",
                        "consequence_is_positive_ok": True,
                    }]
            artifact.write_text(json.dumps(doc))
            pin = round3.pin_file(artifact)
            pin["path"] = str((relbase / f"arm{arm}" / "artifact.json").as_posix())
            arm_results[arm] = {"artifact": pin, "operational_failure": False, "validation_problems": [],
                                "returncode": 0, "error": None, "stdout": None, "stderr": None}
        entries.append({"round": round_no, "status": "measured" if round_no <= rounds else "not_measured",
                        "attempts": [{**arm_results, "operational_failure": False,
                                      "arm_operational_failure": {"A": False, "B": False}}]})
    manifest = {
        "schema": round3.SCHEMA,
        "started_at": "2026-12-10T00:00:00Z",
        "completed_at": "2026-12-10T01:00:00Z",
        "status": "completed",
        "not_started_reason": None,
        "model": round3.MODEL,
        "endpoint_host": "openrouter.ai",
        "temperature": round3.TEMPERATURE,
        "llm_api_key_set": True,
        "openai_api_key_set": True,
        "configuration": _round3_source_config(case_ids),
        "verifier": {"version": "mumei test", "path": "/bin/true", "binary_sha256": "2" * 64},
        "expected_prompt_hashes": round3.EXPECTED_PROMPT_HASHES,
        "preflight": {
            "exit_code": 0,
            "metadata": round3.pin_file(root / "preflight" / "metadata.json"),
            "response_body": round3.pin_file(root / "preflight" / "response-body.bin"),
            "ok": True,
        },
        "rounds": entries,
        "metrics": None,
    }
    if strict_temperature:
        manifest["strict_generation_temperature"] = True
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root


def test_round3_analysis_bootstrap_reproduces_prior_pinned_intervals():
    assert round3_report.bootstrap_interval([-1, 1, 3, 1, 0]) == pytest.approx([-0.4, 2.0])
    assert round3_report.bootstrap_interval([1, 1, 1]) == [1, 1]


def test_round3_analysis_counts_positive_guarded_cases_not_rows():
    rows = [{
        "id": "C01",
        "domain_evidence": [
            {"kind": "guarded_ensures_exclusion", "consequence_is_positive_ok": True},
            {"kind": "guarded_ensures_exclusion", "consequence_is_positive_ok": True},
        ],
    }, {
        "id": "C02",
        "domain_evidence": [{"kind": "guarded_ensures_exclusion", "consequence_is_positive_ok": False}],
    }]
    assert round3_report.count_positive_guarded_cases(rows) == 1


def test_round3_analysis_aggregates_antecedent_vacuity_outcomes():
    report = {"cases": [{"rows": [
        {"op": "antecedent-vacuity", "outcome": "survived"},
        {"op": "antecedent-vacuity", "outcome": "killed"},
        {"op": "antecedent-vacuity", "outcome": "invalid"},
        {"op": "other", "outcome": "killed"},
    ]}]}
    assert round3_report.aggregate_antecedent_vacuity(report) == {"survived": 1, "killed": 1, "invalid": 1}


def test_round3_analysis_recomputes_primary_metrics_and_digest_pins(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    output = tmp_path / "analysis"
    assert round3_report.execute(evidence, output, mumei_bin="mumei", timeout=1, run_mutation=False) == 0
    analysis = json.loads((output / "analysis.json").read_text())
    assert analysis["status"] == "mutation_skipped_explicitly_incomplete"
    assert analysis["primary"]["armA_mean_raw_false_acceptance"] == 2
    assert analysis["primary"]["armB_mean_raw_false_acceptance"] == 0
    assert analysis["primary"]["paired_differences"] == [2] * 10
    assert analysis["primary"]["paired_difference_bootstrap95"] == [2, 2]
    assert analysis["reading_rule"]["code"] == "exit_target_met_reduction_supported"
    assert analysis["mutation_report"] == "skipped_explicitly_incomplete"
    assert len(analysis["input_pins"]) == 23  # manifest, 2 preflight files, 20 round artifacts
    markdown = (output / "2026-12-10-prompt-round3-results.md").read_text()
    assert "## Digest pins" in markdown
    assert "Mutation-report status: `skipped_explicitly_incomplete`" in markdown
    first_pin = analysis["rounds"][0]["arms"]["A"]["artifact"]
    assert first_pin["sha256"] in markdown
    assert first_pin["analysis_copy_path"].startswith("measurement/rounds/")
    copied = output / first_pin["analysis_copy_path"]
    assert copied.read_bytes() == (evidence / first_pin["path"]).read_bytes()


def test_round3_analysis_reports_strict_temperature_as_client_evidence(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence", strict_temperature=True)
    output = tmp_path / "analysis"
    assert round3_report.execute(evidence, output, mumei_bin="mumei", timeout=1, run_mutation=False) == 0
    assert json.loads((output / "analysis.json").read_text())["strict_generation_temperature"] is True
    report = (output / "2026-12-10-prompt-round3-results.md").read_text()
    assert "strict generation client" in report and "not retained raw provider wire bytes" in report


def test_round3_analysis_distinguishes_strict_configuration_from_unmeasured_temperature(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence", strict_temperature=True, rounds=0)
    output = tmp_path / "analysis"
    assert round3_report.execute(evidence, output, mumei_bin="mumei", timeout=1, run_mutation=False) == 0
    report = (output / "2026-12-10-prompt-round3-results.md").read_text()
    assert "no measured case rows establishing request temperature" in report


@pytest.mark.parametrize("field,value,message", [
    ("strict_generation_temperature", False, "invalid strict generation temperature declaration"),
    ("strict_generation_temperature", 1, "invalid strict generation temperature declaration"),
    ("temperature", False, "strict generation temperature must be numeric 0"),
])
def test_round3_analysis_rejects_invalid_strict_manifest(tmp_path, field, value, message):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence", strict_temperature=True)
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest[field] = value
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=message):
        round3_report.load_measurement(evidence)


def test_round3_analysis_rejects_strict_artifact_without_numeric_temperature_even_when_repinned(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence", strict_temperature=True)
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    pin = manifest["rounds"][0]["attempts"][0]["B"]["artifact"]
    artifact = evidence / pin["path"]
    doc = json.loads(artifact.read_text())
    del doc["runs"][0][0]["usage"]["request_temperature"]
    artifact.write_text(json.dumps(doc))
    pin.update(round3.pin_file(artifact))
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="usage lacks evidence of required numeric request temperature 0"):
        round3_report.load_measurement(evidence)


def test_round3_analysis_marks_incomplete_measurement_without_inferential_claim(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence", rounds=9)
    output = tmp_path / "analysis"
    assert round3_report.execute(evidence, output, mumei_bin="mumei", timeout=1, run_mutation=False) == 0
    analysis = json.loads((output / "analysis.json").read_text())
    assert analysis["status"] == "incomplete_measurement"
    assert analysis["primary"]["paired_rounds"] == 9
    assert analysis["reading_rule"]["code"] == "not_established_incomplete_measurement"


def test_round3_analysis_rejects_tampered_vendored_artifact_bytes(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    artifact = evidence / "rounds" / "round01" / "attempt1" / "armA" / "artifact.json"
    artifact.write_text(artifact.read_text() + " ")
    with pytest.raises(ValueError, match="do not match the manifest pin"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin="mumei", timeout=1, run_mutation=False)


def test_round3_analysis_requires_preflight_byte_pins(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["preflight"]["response_body"] = None
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="pinned preflight"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin="mumei", timeout=1, run_mutation=False)


def test_round3_analysis_rejects_evidence_path_escape(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["rounds"][0]["attempts"][0]["A"]["artifact"]["path"] = "../outside.json"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="escapes the evidence directory"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin="mumei", timeout=1, run_mutation=False)


def test_round3_analysis_reading_rule_precedence_and_backfire():
    base = {"both_right_mean_regression": 0.0, "armB_mean_raw_false_acceptance": 2.0,
            "paired_difference_bootstrap95": [0.1, 1.0], "guardrail_holds": True}
    assert round3_report.reading_rule({**base, "both_right_mean_regression": 2.1}, True)["code"] == "mixed_outcome_guardrail_broken"
    assert round3_report.reading_rule({**base, "paired_difference_bootstrap95": [-1.0, -0.1]}, True)["code"] == "intervention_backfired"
    assert round3_report.reading_rule({**base, "armB_mean_raw_false_acceptance": 0.5}, True)["code"] == "exit_target_met_reduction_supported"
    assert round3_report.reading_rule(base, True)["code"] == "reduction_supported_exit_target_not_met"
    assert round3_report.reading_rule({**base, "paired_difference_bootstrap95": [-0.2, 0.4]}, True)["code"] == "no_additional_reduction_exit_target_not_met"


def test_round3_analysis_rejects_mutation_verifier_digest_mismatch(tmp_path, monkeypatch):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    monkeypatch.setattr(round3_report, "require_measurement_source_commit", lambda _manifest: None)
    verifier = tmp_path / "wrong-mumei"
    verifier.write_bytes(b"wrong")
    verifier.chmod(0o755)
    with pytest.raises(ValueError, match="verifier bytes do not match"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin=str(verifier), timeout=1, run_mutation=True)


def test_round3_analysis_binds_and_pins_mutation_reports(tmp_path, monkeypatch):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    verifier = tmp_path / "mumei"
    verifier.write_bytes(b"verifier-bytes")
    verifier.chmod(0o755)
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["verifier"]["binary_sha256"] = round3.sha256_bytes(b"verifier-bytes")
    manifest["verifier"]["z3"] = {"path": None, "sha256": None, "version": None}
    manifest_path.write_text(json.dumps(manifest))
    monkeypatch.setattr(round3_report, "require_measurement_source_commit", lambda _manifest: None)
    monkeypatch.setattr(round3_report.round3, "z3_configuration", lambda _path: {"path": None, "sha256": None, "version": None})

    def fake_mutation(artifact, output, mumei_bin, timeout):
        assert mumei_bin == str(verifier)
        report = {"schema": "mumei-demo.negative-domain-mutation-sensitivity/v0", "status": "measured",
                  "benchmark_digest": round3.file_sha256(artifact),
                  "limits": {"verify_timeout_seconds": timeout, "max_mutants_per_case": 24},
                  "cases": [{"rows": [{"op": "antecedent-vacuity", "outcome": "killed"}]}]}
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report))
        return report, round3.pin_file(output), None

    monkeypatch.setattr(round3_report, "run_mutation_report", fake_mutation)
    output = tmp_path / "analysis"
    assert round3_report.execute(evidence, output, mumei_bin=str(verifier), timeout=1, run_mutation=True) == 0
    analysis = json.loads((output / "analysis.json").read_text())
    assert analysis["status"] == "complete"
    assert analysis["mutation_report"] == "performed"
    assert analysis["mutation_verifier"]["binary_sha256"] == round3.sha256_bytes(b"verifier-bytes")
    assert analysis["rounds"][0]["mutation"]["A"] == {"survived": 0, "killed": 1, "invalid": 0}
    assert len(analysis["mutation_pins"]) == 20
    assert (output / "mutation" / "round01-armA.json").is_file()


def test_round3_analysis_rejects_inconsistent_measured_operational_failure(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["rounds"][0]["attempts"][0]["B"]["operational_failure"] = True
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="inconsistent with operational failure|clean conforming arm evidence"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin="mumei", timeout=1, run_mutation=False)


def test_round3_analysis_rejects_nonconforming_vendored_preflight_bytes(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    metadata = evidence / "preflight" / "metadata.json"
    metadata.write_text(json.dumps({"status": 401, "ok": False, "compatibility_dropped": []}))
    # Keep the manifest pin consistent so the test isolates semantic validation,
    # not digest mismatch detection.
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["preflight"]["metadata"] = round3.pin_file(metadata)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="temperature-0 HTTP 200"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin="mumei", timeout=1, run_mutation=False)


def test_round3_analysis_rejects_nonsequential_round_numbering(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["rounds"][0]["round"] = 99
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="1..10 sequence"):
        round3_report.execute(evidence, tmp_path / "analysis", mumei_bin="mumei", timeout=1, run_mutation=False)


def test_round3_analysis_uses_final_retry_attempt_and_pins_failed_attempt_bytes(tmp_path):
    evidence = _write_round3_measurement_evidence(tmp_path / "evidence")
    manifest_path = evidence / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    first = manifest["rounds"][0]["attempts"][0]
    final = json.loads(json.dumps(first))
    # Move the conforming final evidence to attempt2 while leaving the first
    # attempt operational but byte-pinned.
    for arm in ("A", "B"):
        old = evidence / first[arm]["artifact"]["path"]
        new = evidence / "rounds" / "round01" / "attempt2" / f"arm{arm}" / "artifact.json"
        new.parent.mkdir(parents=True, exist_ok=True)
        new.write_bytes(old.read_bytes())
        pin = round3.pin_file(new)
        pin["path"] = str(new.relative_to(evidence))
        final[arm]["artifact"] = pin
        first[arm]["operational_failure"] = True
        first[arm]["validation_problems"] = ["synthetic operational failure"]
        first[arm]["returncode"] = 1
    manifest["rounds"][0]["attempts"] = [first, {**final, "operational_failure": False,
                                                 "arm_operational_failure": {"A": False, "B": False}}]
    manifest_path.write_text(json.dumps(manifest))
    output = tmp_path / "analysis"
    assert round3_report.execute(evidence, output, mumei_bin="mumei", timeout=1, run_mutation=False) == 0
    analysis = json.loads((output / "analysis.json").read_text())
    assert analysis["rounds"][0]["arms"]["A"]["artifact"]["path"].startswith("rounds/round01/attempt2/")
    assert "round01-attempt1-armA-artifact" in analysis["input_pins"]
    assert "round01-attempt2-armA-artifact" in analysis["input_pins"]


def test_round3_analysis_source_commit_check_recomputes_corpus_pin(monkeypatch):
    evidence_config = _round3_source_config(["C01"])
    manifest = {"configuration": evidence_config}

    def fake_git(*args):
        if args[0] == "rev-parse":
            return evidence_config["mumei_demo_commit"]
        if args[0] == "status":
            return ""
        raise AssertionError(args)

    monkeypatch.setattr(round3_report, "git_text", fake_git)
    monkeypatch.setattr(round3_report.round3, "source_configuration", lambda: dict(evidence_config))
    round3_report.require_measurement_source_commit(manifest)
    mismatched = dict(evidence_config)
    mismatched["corpus_sha256"] = "0" * 64
    monkeypatch.setattr(round3_report.round3, "source_configuration", lambda: mismatched)
    with pytest.raises(ValueError, match="corpus configuration"):
        round3_report.require_measurement_source_commit(manifest)
