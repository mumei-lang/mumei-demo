"""Unit tests for the pure functions in scripts/run_specimen_audits.py.

No subprocess or real audit calls: the module is imported by path and fed
hand-built defects docs / audit dicts.
"""

import copy
import importlib.util
import io
import itertools
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "run_specimen_audits.py"

spec = importlib.util.spec_from_file_location("run_specimen_audits", SCRIPT)
rsa = importlib.util.module_from_spec(spec)
sys.modules["run_specimen_audits"] = rsa
spec.loader.exec_module(rsa)

WORKSHEET_SCRIPT = REPO_ROOT / "scripts" / "extract_adjudication_worksheet.py"
worksheet_spec = importlib.util.spec_from_file_location("extract_adjudication_worksheet", WORKSHEET_SCRIPT)
eaw = importlib.util.module_from_spec(worksheet_spec)
sys.modules["extract_adjudication_worksheet"] = eaw
worksheet_spec.loader.exec_module(eaw)


# --- names_function -------------------------------------------------------

def test_names_function_backticked():
    assert rsa.names_function("Python function `transfer` can be called twice", "transfer")


def test_names_function_word_boundaries():
    assert not rsa.names_function("transfer_all moves everything", "transfer")
    assert not rsa.names_function("do_transfer moves money", "transfer")


def test_names_function_qualified_names():
    assert rsa.names_function("withdraw lacks a balance check", "Vault.withdraw")
    assert rsa.names_function("apply_fee ignores zero", "bank::apply_fee")



def test_hardcoded_secret_binding_ignores_non_assignment_anchor():
    assert rsa.hardcoded_secret_bindings('const adminToken = "sentinel"') == ["adminToken"]
    assert rsa.hardcoded_secret_bindings('ADMIN_TOKEN = "sentinel"') == ["ADMIN_TOKEN"]
    assert rsa.hardcoded_secret_bindings('if token != ADMIN_TOKEN {') == ["ADMIN_TOKEN"]


def test_names_defect_hardcoded_secret_matches_binding_not_package():
    defect = {
        "function": "main",
        "category": "hardcoded-secret",
        "anchor": 'const adminToken = "sentinel"',
    }
    assert rsa.names_defect("Go hardcoded credential constant `adminToken` is stored directly in source", defect)
    assert not rsa.names_defect("Go hardcoded credential constant in package main is stored directly in source", defect)


# --- category_hit ----------------------------------------------------------

def test_category_hit_overflow():
    assert rsa.category_hit("possible arithmetic overflow in add", "integer-overflow")
    assert not rsa.category_hit("reentrant call", "integer-overflow")


def test_category_hit_unchecked_call_detector_messages():
    assert rsa.category_hit(
        "Solidity function `payFee` discards the success flag of a low-level value call at line 3",
        "unchecked-call",
    )
    assert rsa.category_hit(
        "Solidity function `getReward` discards the boolean return of an ERC20-like token transfer at line 9",
        "unchecked-call",
    )


def test_category_hit_logic_error_never_hits():
    assert not rsa.category_hit("overflow bounds index inject", "logic-error")


def test_category_hit_denial_of_service_not_todos():
    assert not rsa.category_hit("several todos left in the queue", "denial-of-service")
    assert rsa.category_hit("unbounded loop leads to denial of service",
                            "denial-of-service")


# --- rewrite_paths ---------------------------------------------------------

def test_rewrite_paths_nested():
    obj = {
        "source_file": "/tmp/x/py-01/app.py",
        "items": ["/tmp/x/py-01/a", {"deep": ["/tmp/x/py-01/b", 3, None]}],
        "n": 5,
    }
    out = rsa.rewrite_paths(obj, "/tmp/x/py-01", "specimens/python/py-01")
    assert out == {
        "source_file": "specimens/python/py-01/app.py",
        "items": [
            "specimens/python/py-01/a",
            {"deep": ["specimens/python/py-01/b", 3, None]},
        ],
        "n": 5,
    }


# --- score -----------------------------------------------------------------

def _defect(did, func, category, file="app.py"):
    return {
        "id": did,
        "file": file,
        "function": func,
        "line": 1,
        "anchor": "x",
        "class": "bug",
        "category": category,
        "cwe": None,
        "title": did,
        "description": did,
        "trigger": "t",
        "observed": "o",
        "repro": "r_" + did.lower().replace("-", "_"),
    }


def _audit():
    return {
        "file_results": [
            {
                "source_file": "specimens/python/py-01-demo/app.py",
                "verification_violations": [
                    "Python function `transfer` can cause integer overflow",
                    "Python function `helper` returns early",
                    "Python function `stray` has no caller",
                    "check transfer: Z3 Counter-example: a=1",
                    "model check: Z3 Counter-example: z=9",
                    "Z3 Counter-example: int32(len(locations))=0",
                ],
                "counterexample_values": [
                    {"function_name": "transfer", "counterexample": {"a": 1}}
                ],
            },
            {"source_file": "specimens/python/py-01-demo/other.py"},
        ],
    }


def _defects_doc():
    return {
        "defects": [
            _defect("PY01-D01", "transfer", "integer-overflow"),
            _defect("PY01-D02", "helper", "logic-error"),
            _defect("PY01-D03", "cleanup", "resource-leak"),
            _defect("PY01-D04", "untouched", "null-dereference", file="other.py"),
        ]
    }


def test_score_statuses():
    scored = rsa.score(_defects_doc(), _audit(), "specimens/python/py-01-demo")
    by_id = {r["id"]: r for r in scored["defects"]}
    assert by_id["PY01-D01"]["status"] == "detected"
    assert by_id["PY01-D02"]["status"] == "function_flagged"
    assert by_id["PY01-D03"]["status"] == "missed"
    assert by_id["PY01-D04"]["status"] == "missed"


def test_score_unmatched_findings():
    scored = rsa.score(_defects_doc(), _audit(), "specimens/python/py-01-demo")
    texts = [f["text"] for f in scored["unmatched_findings"]]
    assert any("stray" in t for t in texts)
    assert not any("Z3 Counter-example" in t for t in texts)
    assert not any("counterexample for" in t for t in texts)


# --- counts / write_summary ------------------------------------------------

def test_counts():
    results = [
        {"status": "detected"},
        {"status": "detected"},
        {"status": "function_flagged"},
        {"status": "missed"},
        {"status": "missed"},
    ]
    assert rsa.counts(results) == {
        "total": 5, "detected": 2, "function_flagged": 1,
        "missed": 2,
    }


def _coverage(specimen, language, defects):
    return {
        "specimen": specimen,
        "language": language,
        "counts": rsa.counts(defects),
        "defects": defects,
        "unmatched_findings": [],
    }


def test_write_summary(tmp_path):
    meta = {
        "mumei_agent_commit": "aaa",
        "mumei_commit": "bbb",
        "mumei_version": "mumei 0.1",
        "llm_configured": False,
        "command": "cmd",
        "generated_at": "2025-01-01T00:00:00Z",
    }
    d = lambda status, cat: {"status": status, "category": cat,
                             "in_target_category": cat in rsa.TARGET_CATEGORIES}
    coverages = [
        _coverage("py-01-a", "python", [
            d("detected", "integer-overflow"),
            d("detected", "sql-injection"),
            d("missed", "path-traversal"),
        ]),
        _coverage("rs-01-b", "rust", [
            d("function_flagged", "division-by-zero"),
            d("missed", "error-handling"),
        ]),
    ]
    out = tmp_path / "AUDIT_SUMMARY.md"
    rsa.write_summary(coverages, meta, out)
    text = out.read_text()
    assert "| **Total** | **5** | **2** | **1** | **2** | **1/2** | **0** |" in text
    assert "| python | 3 | 2 (67%) | 2 (67%) | 1/1 (100%) |" in text
    assert "| rust | 2 | 0 (0%) | 1 (50%) | 0/1 (0%) |" in text
    assert "| [py-01-a](python/py-01-a/audit/audit.md) | 3 | 2 | 0 | 1 | 1/1 | 0 |" in text
    assert "`insecure-randomness`" in text
    assert "`timing-side-channel`" in text


# --- aggregate / history / scoreboard ---------------------------------------

def test_timing_side_channel_is_an_audit_target_not_a_contract_bench_target():
    assert "timing-side-channel" in rsa.TARGET_CATEGORIES
    assert "timing-side-channel" not in rsa.CONTRACT_BENCH_TARGET_CATEGORIES


def test_insecure_randomness_is_an_audit_target_not_a_contract_bench_target():
    assert "insecure-randomness" in rsa.TARGET_CATEGORIES
    assert "insecure-randomness" not in rsa.CONTRACT_BENCH_TARGET_CATEGORIES


def test_insecure_randomness_scoring_keyword_covers_timestamp_credential_message():
    assert rsa.category_hit(
        "Go function `loginHandler` generates credential material from a timestamp at line 34",
        "insecure-randomness",
    )
    assert rsa.category_hit(
        "Python function `make_share_token` generates credential material with direct weak randomness at line 25",
        "insecure-randomness",
    )
    assert rsa.category_hit(
        "Solidity function `drawWinner` derives random winner selection from predictable block entropy at line 6",
        "insecure-randomness",
    )


def test_aggregate_numbers():
    d = lambda status, cat: {"status": status, "category": cat,
                             "in_target_category": cat in rsa.TARGET_CATEGORIES}
    coverages = [
        _coverage("py-01-a", "python", [
            d("detected", "integer-overflow"),
            d("detected", "sql-injection"),
            d("missed", "path-traversal"),
        ]),
        _coverage("rs-01-b", "rust", [
            d("function_flagged", "division-by-zero"),
            d("missed", "error-handling"),
        ]),
    ]
    agg = rsa.aggregate(coverages)
    assert agg["totals"] == {"total": 5, "detected": 2, "function_flagged": 1,
                            "missed": 2,
                            "target_total": 2, "target_detected": 1, "unmatched": 0}
    assert agg["by_language"]["python"] == {"total": 3, "detected": 2, "flagged": 2,
                                            "target_total": 1, "target_detected": 1}
    assert agg["by_language"]["rust"]["flagged"] == 1
    assert agg["by_category"]["integer-overflow"] == {
        "total": 1, "detected": 1, "function_flagged": 0,
        "missed": 0, "in_target": True}
    assert agg["by_category"]["sql-injection"]["in_target"] is False


def _run(agent="aaaaaaa1111", mumei="bbbbbbb2222", corpus_hash="h1",
         date="2025-01-02", detected=3, total=10, flagged_extra=1,
         tgt_total=5, tgt_det=2, llm=True):
    return {
        "generated_at": f"{date}T00:00:00Z",
        "mumei_agent_commit": agent,
        "mumei_commit": mumei,
        "mumei_version": "mumei 0.1",
        "llm_configured": llm,
        "llm": llm,
        "corpus": {"specimens": 2, "defects": total, "hash": corpus_hash},
        "totals": {"total": total, "detected": detected,
                   "function_flagged": flagged_extra,
                   "missed": total - detected - flagged_extra,
                   "target_total": tgt_total, "target_detected": tgt_det},
        "by_language": {
            "python": {"total": 6, "detected": 2, "flagged": 3,
                       "target_total": 3, "target_detected": 1},
            "rust": {"total": 4, "detected": 1, "flagged": 1,
                     "target_total": 2, "target_detected": 1},
        },
        "by_category": {"integer-overflow": {"total": 2, "detected": 1,
                                             "in_target": True}},
        "specimens": {"py-01-a": {"language": "python", "total": 6, "detected": 2,
                                  "function_flagged": 1}},
    }


def test_record_run_append_and_replace(tmp_path):
    hp = tmp_path / "history.json"
    rsa.record_run(hp, _run())
    # same (agent, mumei, corpus hash) -> replaces, not appends
    rsa.record_run(hp, _run(detected=4))
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 1
    assert hist["runs"][0]["totals"]["detected"] == 4
    # different corpus hash -> appends
    rsa.record_run(hp, _run(corpus_hash="h2", date="2025-01-03"))
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 2
    # different agent commit -> appends
    rsa.record_run(hp, _run(agent="ccccccc3333", corpus_hash="h2", date="2025-01-04"))
    assert len(json.loads(hp.read_text())["runs"]) == 3
    # file is written with sorted keys
    assert '"by_category"' in hp.read_text()





def _parse(svg):
    return ET.fromstring(svg)


def test_svg_by_language_parses_and_labels():
    svg = rsa.svg_by_language({False: None, True: None})
    root = _parse(svg)
    assert "No benchmark runs yet" in ET.tostring(root, encoding="unicode")
    run = _run(llm=False)
    svg = rsa.svg_by_language(rsa.latest_by_mode([run]))
    root = _parse(svg)
    text = ET.tostring(root, encoding="unicode")
    assert "Specimen benchmark — detection by language" in text
    assert "aaaaaaa" in text  # sha7 subtitle
    assert "python" in text and "rust" in text and "overall" in text
    assert "2/6 · 33%" in text  # detected bar label
    assert "With LLM (not run yet)" in text
    assert root.attrib["viewBox"].startswith("0 0 ")


def test_svg_history_zero_one_three_runs():
    # zero runs -> placeholder
    svg = rsa.svg_history([])
    assert "No benchmark runs yet" in ET.tostring(_parse(svg), encoding="unicode")

    ns = "{http://www.w3.org/2000/svg}"
    one = _run()
    svg = rsa.svg_history([one])
    root = _parse(svg)
    text = ET.tostring(root, encoding="unicode")
    assert "aaaaaaa" in text and "2025-01-02" in text
    # single run: points but no polyline
    assert not any(e.tag == f"{ns}polyline" for e in root.iter())
    assert any(e.tag == f"{ns}circle" for e in root.iter())

    three = [_run(date="2025-01-02"),
             _run(agent="ddddddd4444", corpus_hash="h2", date="2025-02-03"),
             _run(agent="eeeeeee5555", corpus_hash="h3", date="2025-03-04")]
    svg = rsa.svg_history(three)
    root = _parse(svg)
    assert sum(1 for e in root.iter() if e.tag == f"{ns}polyline") == 3
    text = ET.tostring(root, encoding="unicode")
    assert "detected or flagged" in text
    assert "eeeeeee" in text


def test_update_scoreboard_block_idempotent_and_missing(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# head\n\n<!-- scoreboard:start -->\nold\n<!-- scoreboard:end -->\n\n# tail\n")
    rsa.update_scoreboard_block(readme, "BLOCK")
    first = readme.read_text()
    assert "# head" in first and "# tail" in first and "BLOCK" in first
    rsa.update_scoreboard_block(readme, "BLOCK2")
    second = readme.read_text()
    assert "\nBLOCK\n" not in second and "BLOCK2" in second
    # re-render same content is idempotent
    rsa.update_scoreboard_block(readme, "BLOCK2")
    assert readme.read_text() == second

    readme.write_text("no markers here\n")
    with pytest.raises(SystemExit):
        rsa.update_scoreboard_block(readme, "X")


def test_render_only_end_to_end(tmp_path):
    scoreboard = tmp_path / "scoreboard"
    scoreboard.mkdir()
    (scoreboard / "history.json").write_text(
        json.dumps({"schema": 1, "runs": [_run()]}))
    spec_readme = tmp_path / "specimens_README.md"
    spec_readme.write_text("# s\n<!-- scoreboard:start -->\nx\n<!-- scoreboard:end -->\n")
    top_readme = tmp_path / "README.md"
    top_readme.write_text("# t\n<!-- scoreboard:start -->\nx\n<!-- scoreboard:end -->\n")

    rc = rsa.main([
        "--render-only",
        "--scoreboard-dir", str(scoreboard),
        "--specimens-readme", str(spec_readme),
        "--top-readme", str(top_readme),
    ])
    assert rc == 0
    _parse((scoreboard / "by_language.svg").read_text())
    _parse((scoreboard / "history.svg").read_text())
    spec_text = spec_readme.read_text()
    assert "## Scoreboard" in spec_text
    assert "python" in spec_text and "**Total**" in spec_text
    assert "Recent runs" in spec_text and "aaaaaaa" in spec_text
    top_text = top_readme.read_text()
    assert "### Specimen benchmark" in top_text
    assert "3/10 detected" in top_text


def test_category_hit_ignores_generic_audit_wording():
    access = ("Solidity function `finalize` is an externally callable state-mutating function "
              "with no access-control guard")
    reentrancy = ("Solidity function `bid` may be vulnerable to reentrancy: verified "
                  "guard-state-machine trace shows an external call reachable in the Unlocked state")
    lowering = "encoding-gap: f: spec_lowering_failed: Verification Error: Expected bool for =="
    assert not rsa.category_hit(access, "invalid-state-transition")
    assert not rsa.category_hit(reentrancy, "invalid-state-transition")
    assert not rsa.category_hit(reentrancy, "race-condition")
    assert not rsa.category_hit(lowering, "error-handling")
    assert rsa.category_hit(access, "access-control")
    assert rsa.category_hit(reentrancy, "reentrancy")


# --- corpus_info / audit_failure ---------------------------------------------

def _mini_specimen(root):
    d = root / "python" / "py-01-x"
    d.mkdir(parents=True)
    (d / "DEFECTS.json").write_text(json.dumps({
        "specimen": "py-01-x", "language": "python", "kind": "cli",
        "summary": "x", "defects": [_defect("PY01-D01", "f", "logic-error")],
    }))
    (d / "app.py").write_text("def f():\n    return 1\n")
    return d


def test_corpus_info_tracks_source_changes(tmp_path):
    d = _mini_specimen(tmp_path)
    c1 = rsa.corpus_info(tmp_path)
    assert c1["specimens"] == 1 and c1["defects"] == 1
    # editing a source file changes the hash even with DEFECTS.json unchanged
    (d / "app.py").write_text("def f():\n    return 2\n")
    c2 = rsa.corpus_info(tmp_path)
    assert c2["hash"] != c1["hash"]
    assert c2["defects"] == c1["defects"]
    # editing audit/ output does not change the hash
    (d / "audit").mkdir()
    (d / "audit" / "coverage.json").write_text("{}")
    c3 = rsa.corpus_info(tmp_path)
    assert c3["hash"] == c2["hash"]



def test_audit_failure():
    good = {"success": False, "errors": [], "skipped_rate_limited_files": []}
    # audit["success"]=False is normal (issues found), not a failure
    assert rsa.audit_failure(0, 0, good) is None
    assert "exited 3" in rsa.audit_failure(3, 0, good)
    assert "markdown" in rsa.audit_failure(0, 1, good)
    assert "boom" in rsa.audit_failure(0, 0, {"errors": ["boom"]})
    assert "rate-limited" in rsa.audit_failure(
        0, 0, {"skipped_rate_limited_files": ["a.py"]})


# --- adjudications -----------------------------------------------------------

ADJ = [{
    "defect": "PY01-D01",
    "finding_contains": "integer overflow",
    "verdict": "not_category_evidence",
    "reason": "the cast warning is not evidence of the missing precondition",
}]


def test_score_adjudication_downgrades():
    scored = rsa.score(_defects_doc(), _audit(), "specimens/python/py-01-demo",
                       adjudications=ADJ)
    by_id = {r["id"]: r for r in scored["defects"]}
    assert by_id["PY01-D01"]["status"] == "function_flagged"
    assert by_id["PY01-D01"]["adjudicated"] == [
        "the cast warning is not evidence of the missing precondition"]
    # the finding is still reported on the defect
    assert any("overflow" in f for f in by_id["PY01-D01"]["findings"])
    # unaffected defects carry no key
    assert "adjudicated" not in by_id["PY01-D02"]


def test_score_nonmatching_adjudication_noop():
    adj = [dict(ADJ[0], finding_contains="no such text")]
    scored = rsa.score(_defects_doc(), _audit(), "specimens/python/py-01-demo",
                       adjudications=adj)
    by_id = {r["id"]: r for r in scored["defects"]}
    assert by_id["PY01-D01"]["status"] == "detected"
    assert "adjudicated" not in by_id["PY01-D01"]


def test_load_adjudications_unknown_id(tmp_path):
    d = _mini_specimen(tmp_path)
    (tmp_path / "scoreboard").mkdir()
    (tmp_path / "scoreboard" / "adjudications.json").write_text(json.dumps({
        "adjudications": [{"defect": "ZZ99-D01",
                           "finding_contains": "x",
                           "verdict": "not_category_evidence",
                           "reason": "y"}]}))
    with pytest.raises(SystemExit, match="unknown defect"):
        rsa.load_adjudications(tmp_path)
    # a valid file for the known defect loads fine
    (tmp_path / "scoreboard" / "adjudications.json").write_text(json.dumps({
        "adjudications": [{"defect": "PY01-D01",
                           "finding_contains": "x",
                           "verdict": "not_category_evidence",
                           "reason": "y"}]}))
    assert len(rsa.load_adjudications(tmp_path)) == 1


def test_record_run_target_definition_hash_in_key(tmp_path):
    hp = tmp_path / "history.json"
    current = rsa.target_definition_hash()
    versioned = {**_run(), "target_definition_hash": current,
                 "target_categories": rsa.target_definition()}
    rsa.record_run(hp, versioned)
    changed = {**versioned, "target_definition_hash": f"{current}-changed",
               "generated_at": "2025-01-03T00:00:00Z"}
    rsa.record_run(hp, changed)
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 2

    same = {**changed, "totals": {**changed["totals"], "detected": 9},
            "generated_at": "2025-01-04T00:00:00Z"}
    rsa.record_run(hp, same)
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 2
    assert hist["runs"][-1]["totals"]["detected"] == 9


def test_record_run_does_not_replace_legacy_unversioned_target_definition(tmp_path):
    hp = tmp_path / "history.json"
    legacy = _run()
    assert "target_definition_hash" not in legacy
    rsa.record_run(hp, legacy)
    versioned = {**_run(date="2025-01-03"), "target_definition_hash": rsa.target_definition_hash(),
                 "target_categories": rsa.target_definition()}
    rsa.record_run(hp, versioned)
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 2
    assert "target_definition_hash" not in hist["runs"][0]
    assert hist["runs"][1]["target_definition_hash"] == rsa.target_definition_hash()


def test_record_run_scoring_hash_in_key(tmp_path):
    hp = tmp_path / "history.json"
    rsa.record_run(hp, _run())
    # unchanged scoring -> replaces
    rsa.record_run(hp, _run(detected=4))
    assert len(json.loads(hp.read_text())["runs"]) == 1
    # changed adjudications content -> new scoring_hash -> appends
    rsa.record_run(hp, _run(date="2025-01-05", detected=4))
    hist = json.loads(hp.read_text())
    entry = dict(hist["runs"][-1], scoring_hash="deadbeef")
    rsa.record_run(hp, entry)
    assert len(json.loads(hp.read_text())["runs"]) == 2
    # older entry without scoring_hash is treated as the empty-file hash:
    # an entry hashing b"" still replaces it
    import hashlib
    last = dict(entry, scoring_hash=hashlib.sha256(b"").hexdigest(),
                generated_at="2025-01-06T00:00:00Z")
    # does NOT match 'deadbeef' -> appends
    rsa.record_run(hp, last)
    assert len(json.loads(hp.read_text())["runs"]) == 3
    # a fresh no-hash entry does NOT replace a deadbeef-scored run... but
    # matches the last (empty-hash) entry, so it replaces that one
    rsa.record_run(hp, dict(last))
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 3


def test_scoring_hash_missing_and_present(tmp_path):
    import hashlib
    assert rsa.scoring_hash(tmp_path) == hashlib.sha256(b"").hexdigest()
    (tmp_path / "scoreboard").mkdir()
    (tmp_path / "scoreboard" / "adjudications.json").write_text('{"adjudications":[]}')
    assert rsa.scoring_hash(tmp_path) == hashlib.sha256(
        b'{"adjudications":[]}').hexdigest()


def test_record_run_llm_modes_stay_separate(tmp_path):
    hp = tmp_path / "history.json"
    rsa.record_run(hp, _run(llm=False))
    # a with-LLM run on the same key appends instead of replacing
    rsa.record_run(hp, _run(llm=True, date="2025-01-03", detected=5))
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 2
    assert [rsa.entry_llm(r) for r in hist["runs"]] == [False, True]
    # a rerun in one mode replaces only that mode's entry
    rsa.record_run(hp, _run(llm=True, date="2025-01-04", detected=7))
    hist = json.loads(hp.read_text())
    assert len(hist["runs"]) == 2
    assert hist["runs"][1]["totals"]["detected"] == 7
    assert hist["runs"][0]["totals"]["detected"] == 3
    # older entries without an `llm` key infer the mode from llm_configured
    legacy = _run(llm=False, detected=9)
    del legacy["llm"]
    assert rsa.entry_llm(legacy) is False
    rsa.record_run(hp, legacy)
    hist = json.loads(hp.read_text())
    # the legacy run keys as no-LLM, so it replaces that mode's latest entry in
    # place, even though a with-LLM run came after it
    assert len(hist["runs"]) == 2
    assert [rsa.entry_llm(r) for r in hist["runs"]] == [False, True]
    assert [r["totals"]["detected"] for r in hist["runs"]] == [9, 7]
    # a new key in one mode still appends
    rsa.record_run(hp, _run(llm=False, agent="ddddddd4444", date="2025-01-05"))
    assert [rsa.entry_llm(r) for r in json.loads(hp.read_text())["runs"]] == [False, True, False]


def test_latest_by_mode_picks_newest_per_mode():
    runs = [_run(llm=False, date="2025-01-02"),
            _run(llm=False, date="2025-02-01", detected=8),
            _run(llm=True, date="2025-01-05", detected=1)]
    modes = rsa.latest_by_mode(runs)
    assert modes[False]["totals"]["detected"] == 8
    assert modes[True]["totals"]["detected"] == 1


def test_readme_blocks_no_llm_run_shows_llm_placeholder():
    block = rsa.readme_block_specimens({"runs": [_run(llm=False)]})
    assert "With LLM detected" in block
    assert "not run yet" in block
    assert "—" in block
    assert "| LLM |" in block
    top = rsa.readme_block_top({"runs": [_run(llm=False)]})
    assert "No LLM — 2025-01-02" in top
    assert "3/10 detected" in top
    assert "With LLM: not run yet" in top


def test_top_readme_doc_link_is_absolute_but_chart_stays_relative():
    top = rsa.readme_block_top({"runs": []})
    assert ("[specimens/README.md#scoreboard]"
            "(https://github.com/mumei-lang/mumei-demo/blob/main/specimens/README.md#scoreboard)") in top
    assert "![Detection by language](specimens/scoreboard/by_language.svg)" in top


def test_readme_blocks_llm_run_fills_columns():
    block = rsa.readme_block_specimens(
        {"runs": [_run(llm=False), _run(llm=True, date="2025-01-03", detected=5)]})
    assert "5/10 (50%)" in block
    assert "not run yet" not in block
    top = rsa.readme_block_top(
        {"runs": [_run(llm=False), _run(llm=True, detected=5)]})
    assert "With LLM — " in top
    assert "5/10 detected" in top


def test_svg_modes_parse():
    ns = "{http://www.w3.org/2000/svg}"
    both = [_run(llm=False), _run(llm=True, date="2025-01-03", corpus_hash="h2")]
    for runs in ([_run(llm=False)], both):
        root = _parse(rsa.svg_by_language(rsa.latest_by_mode(runs)))
        text = ET.tostring(root, encoding="unicode")
        assert "detected" in text
        hist = _parse(rsa.svg_history(runs))
        htext = ET.tostring(hist, encoding="unicode")
        assert "(not run yet)" in htext or "with LLM" in htext
    # two runs in different modes: each mode's series gets its own points
    root = _parse(rsa.svg_history(both))
    assert any(e.tag == f"{ns}circle" for e in root.iter())


def test_svg_history_shared_x_axis_per_mode():
    # two no-LLM runs with one with-LLM run in between: all three land on
    # distinct global-index x positions and each series marks only its own runs
    ns = "{http://www.w3.org/2000/svg}"
    runs = [_run(llm=False, date="2025-01-02"),
            _run(llm=True, date="2025-01-03", corpus_hash="h2", agent="ddddddd4444"),
            _run(llm=False, date="2025-01-04", corpus_hash="h3", agent="eeeeeee5555")]
    root = _parse(rsa.svg_history(runs))
    label_xs = sorted({
        float(e.attrib["x"]) for e in root.iter(f"{ns}text")
        if e.attrib.get("text-anchor") == "middle" and "y" in e.attrib
    })
    assert len(label_xs) == 3
    # the with-LLM run is the middle one on the shared axis
    middle_x = label_xs[1]
    llm_circles = [e for e in root.iter(f"{ns}circle")]
    assert any(float(c.attrib["cx"]) == middle_x for c in llm_circles)
    text = ET.tostring(root, encoding="unicode")
    assert "2025-01-03 · With LLM" in text
    assert "2025-01-02 · No LLM" in text


# --- llm_configured ---------------------------------------------------------

def test_llm_configured_env_parsing(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    repo = tmp_path / "agent"
    repo.mkdir()
    # no .env at all
    assert rsa.llm_configured(repo) is False
    # empty .env
    (repo / ".env").write_text("")
    assert rsa.llm_configured(repo) is False
    # unrelated key only
    (repo / ".env").write_text("LLM_MODEL=x\n")
    assert rsa.llm_configured(repo) is False
    # explicitly empty key
    (repo / ".env").write_text('LLM_API_KEY=""\n')
    assert rsa.llm_configured(repo) is False
    # OPENAI_API_KEY in .env
    (repo / ".env").write_text("OPENAI_API_KEY=sk-test\n")
    assert rsa.llm_configured(repo) is True
    # export prefix + quotes + comments
    (repo / ".env").write_text('# c\nexport LLM_API_KEY="sk-q"\n')
    assert rsa.llm_configured(repo) is True
    # env var wins without .env
    (repo / ".env").unlink()
    monkeypatch.setenv("LLM_API_KEY", "sk-env")
    assert rsa.llm_configured(repo) is True


# --- LLM opt-in enforcement --------------------------------------------------

def test_run_audit_blanks_provider_keys_without_opt_in(monkeypatch, tmp_path):
    """Without explicit allowance the child audit never sees a provider key,
    even when the parent environment has one — machinery enforcement of the
    corpus rule that LLM audits never run unasked."""
    monkeypatch.setenv("LLM_API_KEY", "sk-live")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-live-too")
    captured = {}

    def fake_run(cmd, cwd, env, capture_output, text, timeout):
        captured["env"] = env
        class Proc:
            returncode = 0
            stdout = "{}"
            stderr = ""
        return Proc()

    monkeypatch.setattr(rsa.subprocess, "run", fake_run)
    rsa.run_audit(tmp_path, "/bin/true", tmp_path, "json", 5)
    assert captured["env"]["LLM_API_KEY"] == ""
    assert captured["env"]["OPENAI_API_KEY"] == ""
    # explicit opt-in preserves the keys
    rsa.run_audit(tmp_path, "/bin/true", tmp_path, "json", 5, allow_llm=True)
    assert captured["env"]["LLM_API_KEY"] == "sk-live"
    assert captured["env"]["OPENAI_API_KEY"] == "sk-live-too"


def test_run_audit_blank_keys_block_dotenv_reenablement():
    """Empty-string blanking is deliberate: python-dotenv never overrides an
    existing variable, so the agent repo's .env cannot re-enable a provider,
    and llm_configured's non-empty check treats blank as absent."""
    # documented invariant — pinning it because the enforcement depends on it
    assert rsa.llm_configured.__doc__ is not None
    import inspect
    src = inspect.getsource(rsa.run_audit)
    assert 'env["LLM_API_KEY"] = ""' in src


def test_parser_with_llm_flag_defaults_off():
    args = rsa.build_parser().parse_args([])
    assert args.with_llm is False
    args = rsa.build_parser().parse_args(["--with-llm"])
    assert args.with_llm is True


def test_main_with_llm_without_keys_fails_closed(monkeypatch):
    """--with-llm with no provider key must refuse before any audit runs —
    a no-LLM run must never be recorded in the with-LLM lane."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="with-llm"):
        rsa.main(["--with-llm", "--mumei-bin", "/bin/true"])


# --- defects cell with mixed corpora ----------------------------------------

def test_readme_defects_cell_mixed_modes():
    nollm = _run(llm=False)
    llm = _run(llm=True, date="2025-01-03")
    # drop `rust` from the no-LLM run's language table and shrink its totals
    nollm["by_language"] = {"python": {"total": 6, "detected": 2, "flagged": 3,
                                     "target_total": 3, "target_detected": 1}}
    llm["by_language"]["rust"]["total"] = 5
    llm["totals"]["total"] = 175
    block = rsa.readme_block_specimens({"runs": [nollm, llm]})
    rust_row = next(l for l in block.splitlines() if l.startswith("| rust"))
    # the with-LLM run's total shows for a language the no-LLM run lacks
    assert "| rust | 5 |" in rust_row
    total_row = next(l for l in block.splitlines() if l.startswith("| **Total**"))
    # 10 vs 175: both modes' totals are shown, each labelled
    assert "10 (No LLM) / 175 (With LLM)" in total_row
    python_row = next(l for l in block.splitlines() if l.startswith("| python"))
    assert "| python | 6 |" in python_row


# --- legend bounds ----------------------------------------------------------

def _legend_elements(svg):
    root = _parse(svg)
    ns = "{http://www.w3.org/2000/svg}"
    items = []
    for e in root.iter():
        if e.tag not in (f"{ns}rect", f"{ns}text"):
            continue
        y = float(e.attrib.get("y", -1))
        items.append((float(e.attrib.get("x", 0)), y,
                      float(e.attrib.get("width", 0)),
                      e.attrib.get("font-size", ""), e.attrib.get("fill", "")))
    return items, root


def test_svg_legends_fit_viewbox_both_modes():
    import re
    runs = [_run(llm=False), _run(llm=True, date="2025-01-03", corpus_hash="h2")]
    for svg in (rsa.svg_by_language(rsa.latest_by_mode(runs)),
                rsa.svg_history(runs)):
        m = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
        W, H = int(m.group(1)), int(m.group(2))
        # legend zone = bottom ~120px of the canvas
        for x, y, w, fs, fill in _legend_elements(svg)[0]:
            if y < H - 130:
                continue
            est_w = w if w else 6.5 * 40  # text width is approximated anyway
            assert x <= W, f"element at x={x} exceeds W={W}: {svg[:80]}"
            assert y + 12 <= H, f"element at y={y} exceeds H={H}"


# --- finding-level precision -------------------------------------------------

LABEL = "specimens/python/py-01-demo"


def _review(contains, verdict="false_positive", specimen="py-01-demo", file="app.py",
            reason="r"):
    return {"specimen": specimen, "file": file, "finding_contains": contains,
            "verdict": verdict, "reason": reason}


def _doc(specimen="py-01-demo"):
    return {**_defects_doc(), "specimen": specimen}


def _statuses(scored):
    return {f["text"]: f["status"] for f in scored["findings"]}


def test_is_supporting():
    assert rsa.is_supporting({"kind": "counterexample_values", "text": "x"})
    assert rsa.is_supporting({"kind": "verification_violations",
                              "text": "check f: Z3 Counter-example: a=1"})
    assert not rsa.is_supporting({"kind": "verification_violations", "text": "f overflows"})


def test_score_findings_exclude_supporting_entries():
    scored = rsa.score(_doc(), _audit(), LABEL)
    texts = [f["text"] for f in scored["findings"]]
    assert len(texts) == 3
    assert not any("Counter-example" in t or "counterexample for" in t for t in texts)


def test_score_findings_unreviewed_by_default():
    scored = rsa.score(_doc(), _audit(), LABEL)
    st = _statuses(scored)
    assert st["Python function `transfer` can cause integer overflow"] == "defect_evidence"
    assert st["Python function `helper` returns early"] == "unreviewed"
    assert st["Python function `stray` has no caller"] == "unreviewed"
    assert scored["finding_counts"] == {"total": 3, "defect_evidence": 1, "real": 0,
                                        "false_positive": 0, "unreviewed": 2}
    assert scored["reviews_used"] == []


def test_score_findings_reviews_apply():
    reviews = [_review("`helper` returns early", "real", reason="early return skips audit"),
               _review("`stray` has no caller")]
    scored = rsa.score(_doc(), _audit(), LABEL, finding_reviews=reviews)
    st = _statuses(scored)
    assert st["Python function `helper` returns early"] == "real"
    assert st["Python function `stray` has no caller"] == "false_positive"
    helper = next(f for f in scored["findings"] if "helper" in f["text"])
    assert helper["reason"] == "early return skips audit"
    assert scored["finding_counts"]["unreviewed"] == 0
    assert sorted(map(tuple, scored["reviews_used"])) == sorted(rsa.review_key(r) for r in reviews)


def test_score_findings_review_never_overrides_category_evidence():
    reviews = [_review("integer overflow")]
    scored = rsa.score(_doc(), _audit(), LABEL, finding_reviews=reviews)
    assert _statuses(scored)["Python function `transfer` can cause integer overflow"] == \
        "defect_evidence"
    assert scored["reviews_used"] == []


@pytest.mark.parametrize("review", [
    _review("`stray` has no caller", specimen="py-02-other"),
    _review("`stray` has no caller", file="other.py"),
    _review("text that appears nowhere"),
])
def test_score_findings_review_scope(review):
    scored = rsa.score(_doc(), _audit(), LABEL, finding_reviews=[review])
    assert _statuses(scored)["Python function `stray` has no caller"] == "unreviewed"
    assert scored["reviews_used"] == []


def test_score_findings_same_verdict_overlap_marks_both_used():
    reviews = [_review("`stray`"), _review("has no caller")]
    scored = rsa.score(_doc(), _audit(), LABEL, finding_reviews=reviews)
    assert _statuses(scored)["Python function `stray` has no caller"] == "false_positive"
    assert len(scored["reviews_used"]) == 2


def test_score_findings_conflicting_verdicts_fail():
    reviews = [_review("`stray`", "real"), _review("has no caller", "false_positive")]
    with pytest.raises(SystemExit, match="conflicting finding reviews"):
        rsa.score(_doc(), _audit(), LABEL, finding_reviews=reviews)


def test_score_findings_one_review_can_cover_several_findings():
    scored = rsa.score(_doc(), _audit(), LABEL,
                       finding_reviews=[_review("Python function `")])
    assert scored["finding_counts"] == {"total": 3, "defect_evidence": 1, "real": 0,
                                        "false_positive": 2, "unreviewed": 0}


def test_score_findings_adjudicated_defect_hit_is_no_longer_evidence():
    adj = [{"defect": "PY01-D01", "verdict": "not_category_evidence",
            "finding_contains": "integer overflow", "reason": "r"}]
    scored = rsa.score(_doc(), _audit(), LABEL, adj)
    assert _statuses(scored)["Python function `transfer` can cause integer overflow"] == \
        "unreviewed"


def test_score_findings_counts_add_up():
    scored = rsa.score(_doc(), _audit(), LABEL,
                       finding_reviews=[_review("`stray`")])
    fc = scored["finding_counts"]
    assert fc["total"] == sum(fc[s] for s in rsa.FINDING_STATUSES) == len(scored["findings"])


def test_score_findings_no_file_results():
    scored = rsa.score(_doc(), {}, LABEL)
    assert scored["findings"] == []
    assert scored["finding_counts"]["total"] == 0


@pytest.mark.parametrize("fc, expected", [
    (None, None),
    ({}, None),
    ({"total": 0}, None),
    ({"total": 4, "defect_evidence": 1, "real": 1, "false_positive": 2, "unreviewed": 0},
     (0.5, 0.5)),
    ({"total": 4, "defect_evidence": 1, "real": 0, "false_positive": 1, "unreviewed": 2},
     (0.25, 0.75)),
    ({"total": 2, "defect_evidence": 0, "real": 0, "false_positive": 0, "unreviewed": 2},
     (0.0, 1.0)),
])
def test_precision_range(fc, expected):
    assert rsa.precision_range(fc) == expected


@pytest.mark.parametrize("fc, expected", [
    (None, "—"),
    ({"total": 0, "defect_evidence": 0, "real": 0, "false_positive": 0, "unreviewed": 0}, "n/a"),
    ({"total": 3, "defect_evidence": 1, "real": 0, "false_positive": 2, "unreviewed": 0}, "33%"),
    ({"total": 4, "defect_evidence": 1, "real": 0, "false_positive": 1, "unreviewed": 2},
     "25%–75%"),
    ({"total": 1, "defect_evidence": 1, "real": 0, "false_positive": 0, "unreviewed": 0}, "100%"),
])
def test_fmt_precision(fc, expected):
    assert rsa.fmt_precision(fc) == expected


def test_stale_reviews():
    used = _review("used")
    unused = _review("unused")
    other_specimen = _review("x", specimen="py-09-unscored")
    coverages = [{"specimen": "py-01-demo", "reviews_used": [list(rsa.review_key(used))]}]
    assert rsa.stale_reviews(coverages, [used, unused, other_specimen]) == [unused]
    assert rsa.stale_reviews([], [unused]) == []



def test_stale_reviews_recomputes_usage_without_conflicting_on_saved_coverage():
    real = _review("overlap", "real", specimen="py-01-demo")
    false_positive = _review("overlap text", "false_positive", specimen="py-01-demo")
    coverages = [{"specimen": "py-01-demo", "findings": [
        {"file": "app.py", "kind": "verification_violations", "text": "overlap text", "status": "unreviewed"}],
        "reviews_used": []}]
    assert rsa.stale_reviews(coverages, [real, false_positive]) == []


def _fc(total, ev, real, fp, unrev):
    return {"total": total, "defect_evidence": ev, "real": real,
            "false_positive": fp, "unreviewed": unrev}


def test_aggregate_findings_sum_and_tolerate_old_coverages():
    a = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(3, 1, 1, 1, 0)}
    b = {**_coverage("rs-01-b", "rust", []), "finding_counts": _fc(2, 0, 0, 1, 1)}
    old = _coverage("go-01-c", "go", [])
    assert rsa.aggregate([a, b, old])["findings"] == _fc(5, 1, 1, 2, 1)
    assert rsa.aggregate([])["findings"] == _fc(0, 0, 0, 0, 0)


def _summary_meta():
    return {"mumei_agent_commit": "aaa", "mumei_commit": "bbb", "mumei_version": "mumei 0.1",
            "llm_configured": False, "command": "cmd", "generated_at": "2025-01-01T00:00:00Z"}


def test_adjudication_state():
    assert rsa.adjudication_state(0, 0) == {
        "state": "complete", "unreviewed_findings": 0, "stale_finding_reviews": 0,
        "review_basis": "current_reviewed_rulings"}
    assert rsa.adjudication_state(2, 1) == {
        "state": "incomplete", "unreviewed_findings": 2, "stale_finding_reviews": 1,
        "review_basis": "runner_score"}


def test_aggregate_adjudication_includes_fixed_variant_unreviewed():
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(2, 1, 0, 0, 1),
           "fixed": _fixed(fc=_fc(1, 0, 0, 0, 1))}
    state = rsa.aggregate_adjudication(rsa.aggregate([cov]), 2)
    assert state["state"] == "incomplete"
    assert state["unreviewed_findings"] == 2
    assert state["stale_finding_reviews"] == 2


def test_write_summary_precision_and_findings(tmp_path):
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(3, 1, 1, 0, 1),
           "findings": [
               {"file": "app.py", "kind": "verification_violations", "text": "f overflows",
                "status": "defect_evidence"},
               {"file": "app.py", "kind": "verification_violations", "text": "g | leaks",
                "status": "real", "reason": "g leaks a handle"},
               {"file": "app.py", "kind": "verification_violations", "text": "h is odd",
                "status": "unreviewed"},
           ]}
    out = tmp_path / "AUDIT_SUMMARY.md"
    stale = [_review("vanished text", specimen="py-01-a")]
    rsa.write_summary([cov], _summary_meta(), out, stale)
    text = out.read_text()
    assert "Findings: 3 — defect evidence 1, real 1, false positive 0, unreviewed 1; " \
           "precision 67%–100%." in text
    assert "g leaks a handle" in text
    assert "h is odd" in text
    assert "g \\| leaks" in text
    assert "vanished text" in text
    assert "Finding adjudication: incomplete — unreviewed finding count 1; stale finding review count 1." in text
    assert "runner scores, not a fresh human-confirmed adjudication" in text
    assert "f overflows" not in text.split("## Findings that are not defect evidence")[1]


def test_write_summary_without_stale_has_no_stale_section(tmp_path):
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(0, 0, 0, 0, 0),
           "findings": []}
    out = tmp_path / "AUDIT_SUMMARY.md"
    rsa.write_summary([cov], _summary_meta(), out)
    text = out.read_text()
    assert "Stale" not in text and "stale finding" not in text.lower()
    assert "precision n/a" in text
    assert "Finding adjudication: complete — all non-evidence findings have up-to-date rulings." in text


def test_history_entry_records_findings_and_rescore():
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(2, 1, 0, 1, 0)}
    meta = {**_summary_meta(), "rescored_at": "2025-02-01T00:00:00Z"}
    entry = rsa.history_entry([cov], meta, {"specimens": 1, "defects": 0, "hash": "h"}, "s", 2)
    assert entry["findings"] == _fc(2, 1, 0, 1, 0)
    assert entry["stale_finding_reviews"] == 2
    assert entry["adjudication"] == {
        "state": "incomplete", "unreviewed_findings": 0, "stale_finding_reviews": 2,
        "review_basis": "runner_score"}
    assert entry["rescored_at"] == "2025-02-01T00:00:00Z"
    plain = rsa.history_entry([cov], _summary_meta(), {"specimens": 1, "defects": 0, "hash": "h"}, "s")
    assert "rescored_at" not in plain
    assert plain["stale_finding_reviews"] == 0
    assert plain["adjudication"]["state"] == "complete"
    assert plain["target_categories"] == sorted(rsa.TARGET_CATEGORIES)
    assert plain["target_definition_hash"] == rsa.target_definition_hash()


def test_readme_recent_runs_show_target_count_and_denominator():
    run = _run(date="2025-01-01", llm=False, tgt_total=79, tgt_det=20)
    block = rsa.readme_block_specimens({"runs": [run]})
    assert "| Target detected |" in block
    assert "| 20/79 (25%) |" in block


def test_readme_blocks_show_precision_and_dash_for_old_runs():
    old = _run(date="2025-01-01", llm=False)
    new = {**_run(date="2025-01-02", llm=False), "findings": _fc(4, 1, 1, 1, 1),
           "rescored_at": "2025-01-05T00:00:00Z"}
    history = {"schema": 2, "runs": [old, new]}
    spec = rsa.readme_block_specimens(history)
    assert "| Precision |" in spec
    assert "2025-01-02 (rescored 2025-01-05)" in spec
    assert "50%–75%" in spec
    assert "| — |" in spec
    assert "Findings — no LLM: 4" in spec
    top = rsa.readme_block_top(history)
    assert "precision 50%–75% of 4 findings" in top


def test_readme_block_top_omits_precision_for_old_runs():
    top = rsa.readme_block_top({"schema": 1, "runs": [_run(llm=False)]})
    assert "precision" not in top


def _write_finding_reviews(root, reviews):
    (root / "scoreboard").mkdir(exist_ok=True)
    (root / "scoreboard" / "adjudications.json").write_text(
        json.dumps({"adjudications": [], "finding_reviews": reviews}))


def test_load_finding_reviews_absent_file(tmp_path):
    assert rsa.load_finding_reviews(tmp_path) == []


def test_load_finding_reviews_valid(tmp_path):
    _mini_specimen(tmp_path)
    reviews = [_review("x", specimen="py-01-x"), _review("y", "real", specimen="py-01-x")]
    _write_finding_reviews(tmp_path, reviews)
    assert rsa.load_finding_reviews(tmp_path) == reviews


@pytest.mark.parametrize("bad, message", [
    ({"verdict": "maybe"}, "unsupported verdict"),
    ({"verdict": "not_category_evidence"}, "unsupported verdict"),
    ({"specimen": "py-99-nope"}, "unknown specimen"),
    ({"file": "missing.py"}, "unknown file"),
    ({"reason": ""}, "missing or empty 'reason'"),
    ({"reason": "   "}, "missing or empty 'reason'"),
    ({"finding_contains": None}, "missing or empty 'finding_contains'"),
    ({"verdict": 1}, "missing or empty 'verdict'"),
])
def test_load_finding_reviews_rejects(tmp_path, bad, message):
    _mini_specimen(tmp_path)
    _write_finding_reviews(tmp_path, [{**_review("x", specimen="py-01-x"), **bad}])
    with pytest.raises(SystemExit, match=message):
        rsa.load_finding_reviews(tmp_path)


def test_load_finding_reviews_rejects_missing_field(tmp_path):
    _mini_specimen(tmp_path)
    r = _review("x", specimen="py-01-x")
    del r["file"]
    _write_finding_reviews(tmp_path, [r])
    with pytest.raises(SystemExit, match="missing or empty 'file'"):
        rsa.load_finding_reviews(tmp_path)


def test_load_finding_reviews_rejects_duplicates(tmp_path):
    _mini_specimen(tmp_path)
    _write_finding_reviews(tmp_path, [_review("x", specimen="py-01-x"),
                                      _review("x", "real", specimen="py-01-x")])
    with pytest.raises(SystemExit, match="duplicate finding review"):
        rsa.load_finding_reviews(tmp_path)


def test_scoring_hash_changes_with_finding_reviews(tmp_path):
    _mini_specimen(tmp_path)
    _write_finding_reviews(tmp_path, [])
    before = rsa.scoring_hash(tmp_path)
    _write_finding_reviews(tmp_path, [_review("x", specimen="py-01-x")])
    assert rsa.scoring_hash(tmp_path) != before


# --- --rescore ------------------------------------------------------------------

RESCORE_META = {"mumei_agent_commit": "aaaaaaa1111", "mumei_commit": "bbbbbbb2222",
                "mumei_version": "mumei 0.1", "llm_configured": False, "command": "cmd",
                "generated_at": "2025-01-01T00:00:00Z"}


def _rescore_tree(tmp_path, monkeypatch, meta=RESCORE_META, rc=0):
    specimens = tmp_path / "specimens"
    d = _mini_specimen(specimens)
    audit_dir = d / "audit"
    audit_dir.mkdir()
    (audit_dir / "audit.json").write_text(json.dumps({"file_results": [{
        "source_file": "specimens/python/py-01-x/app.py",
        "verification_violations": ["Python function `f` returns a constant",
                                    "Python function `g` overflows"],
    }]}))
    (audit_dir / "coverage.json").write_text(json.dumps(
        {"meta": meta, "audit_exit_code": rc, "audit_markdown_exit_code": rc}))
    monkeypatch.setattr(rsa, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rsa, "SPECIMENS_ROOT", specimens)
    _git_track(tmp_path)
    return specimens, d


def _git_track(root):
    if not (root / ".git").exists():
        subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)


def test_rescore_specimen_keeps_meta_and_exit_codes(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch, rc=3)
    cov = rsa.rescore_specimen(d, [], [_review("`g` overflows", "real", specimen="py-01-x")])
    assert cov["meta"] == RESCORE_META
    assert cov["audit_exit_code"] == 3 and cov["audit_markdown_exit_code"] == 3
    assert cov["counts"]["function_flagged"] == 1
    assert cov["finding_counts"] == _fc(2, 0, 1, 0, 1)
    assert cov["source_hash"] == rsa.specimen_hash(d)
    written = json.loads((d / "audit" / "coverage.json").read_text())
    assert "finding_counts" not in written  # rescore_specimen never writes


def test_rescore_specimen_warns_on_legacy_coverage_without_hash(tmp_path, monkeypatch, capsys):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    rsa.rescore_specimen(d, [], [])
    assert "predates source hashes" in capsys.readouterr().err


def test_rescore_specimen_accepts_matching_hash(tmp_path, monkeypatch, capsys):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "source_hash": rsa.specimen_hash(d)}))
    cov = rsa.rescore_specimen(d, [], [])
    assert cov["source_hash"] == rsa.specimen_hash(d)
    assert "predates" not in capsys.readouterr().err


@pytest.mark.parametrize("edit", ["source", "defects", "new_tracked_file", "removed_file"])
def test_rescore_specimen_refuses_changed_specimen(tmp_path, monkeypatch, edit):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "source_hash": rsa.specimen_hash(d)}))
    if edit == "source":
        (d / "app.py").write_text((d / "app.py").read_text() + "# edited\n")
    elif edit == "defects":
        (d / "DEFECTS.json").write_text((d / "DEFECTS.json").read_text() + "\n")
    elif edit == "new_tracked_file":
        (d / "extra.py").write_text("x = 1\n")
        _git_track(tmp_path)
    else:
        (d / "app.py").unlink()
    with pytest.raises(SystemExit, match="changed since the audit"):
        rsa.rescore_specimen(d, [], [])


def test_input_hash_separates_defect_catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(rsa, "REPO_ROOT", tmp_path)
    d = _mini_specimen(tmp_path / "specimens")
    _git_track(tmp_path)
    full_before = rsa.specimen_hash(d)
    input_before = rsa.specimen_input_hash(d)
    catalog_before = rsa.defect_catalog_hash(d)
    (d / "DEFECTS.json").write_text((d / "DEFECTS.json").read_text() + "\n")
    assert rsa.specimen_hash(d) != full_before
    assert rsa.specimen_input_hash(d) == input_before
    assert rsa.defect_catalog_hash(d) != catalog_before
    (d / "app.py").write_text((d / "app.py").read_text() + "# edited\n")
    assert rsa.specimen_input_hash(d) != input_before


def test_rescore_v2_specimen_ignores_defect_catalog_for_raw_freshness(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "input_hash": rsa.specimen_input_hash(d)}))
    (d / "DEFECTS.json").write_text((d / "DEFECTS.json").read_text() + "\n")
    cov = rsa.rescore_specimen(d, [], [])
    assert cov["input_hash"] == rsa.specimen_input_hash(d)
    assert cov["defect_catalog_hash"] == rsa.defect_catalog_hash(d)
    assert cov["source_hash"] == rsa.specimen_hash(d)


def test_rescore_v2_specimen_refuses_changed_raw_input(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "input_hash": rsa.specimen_input_hash(d)}))
    (d / "app.py").write_text((d / "app.py").read_text() + "# edited\n")
    with pytest.raises(SystemExit, match="changed since the audit"):
        rsa.rescore_specimen(d, [], [])


def test_specimen_hash_ignores_untracked_and_audit_files(tmp_path, monkeypatch):
    monkeypatch.setattr(rsa, "REPO_ROOT", tmp_path)
    d = _mini_specimen(tmp_path / "specimens")
    _git_track(tmp_path)
    before = rsa.specimen_hash(d)
    (d / "Cargo.lock").write_text("lock")
    (d / "bin").mkdir()
    (d / "bin" / "app").write_text("binary")
    assert rsa.specimen_hash(d) == before
    (d / "audit").mkdir()
    (d / "audit" / "audit.json").write_text("{}")
    subprocess.run(["git", "-C", str(tmp_path), "add", str(d / "audit")], check=True)
    assert rsa.specimen_hash(d) == before
    (d / "app.py").write_text("def f():\n    return 2\n")
    assert rsa.specimen_hash(d) != before


def test_specimen_hash_covers_file_names(tmp_path, monkeypatch):
    monkeypatch.setattr(rsa, "REPO_ROOT", tmp_path)
    a, b = tmp_path / "a", tmp_path / "b"
    for d, name in ((a, "one.py"), (b, "two.py")):
        d.mkdir()
        (d / name).write_text("x = 1\n")
    _git_track(tmp_path)
    assert rsa.specimen_hash(a) != rsa.specimen_hash(b)


def _rescore_args(tmp_path):
    for name in ("specimens_README.md", "README.md"):
        (tmp_path / name).write_text("# x\n<!-- scoreboard:start -->\nx\n<!-- scoreboard:end -->\n")
    return ["--rescore",
            "--summary", str(tmp_path / "AUDIT_SUMMARY.md"),
            "--scoreboard-dir", str(tmp_path / "specimens" / "scoreboard"),
            "--specimens-readme", str(tmp_path / "specimens_README.md"),
            "--top-readme", str(tmp_path / "README.md")]


def test_main_rescore_end_to_end(tmp_path, monkeypatch, capsys):
    specimens, _ = _rescore_tree(tmp_path, monkeypatch)
    _write_finding_reviews(specimens, [
        _review("`g` overflows", "real", specimen="py-01-x"),
        _review("`f` returns a constant", specimen="py-01-x"),
        _review("wording that changed", specimen="py-01-x"),
    ])
    assert rsa.main(_rescore_args(tmp_path)) == 0
    err = capsys.readouterr().err
    assert "stale finding review" in err and "wording that changed" in err
    history = json.loads((specimens / "scoreboard" / "history.json").read_text())
    run = history["runs"][-1]
    assert history["schema"] == rsa.HISTORY_SCHEMA
    assert run["generated_at"] == RESCORE_META["generated_at"]
    assert run["rescored_at"]
    assert run["findings"] == _fc(2, 0, 1, 1, 0)
    assert run["stale_finding_reviews"] == 1
    assert "precision 50% of 2 findings" in (tmp_path / "README.md").read_text()
    assert "wording that changed" in (tmp_path / "AUDIT_SUMMARY.md").read_text()


def test_main_rescore_twice_replaces_run(tmp_path, monkeypatch):
    specimens, _ = _rescore_tree(tmp_path, monkeypatch)
    args = _rescore_args(tmp_path)
    assert rsa.main(args) == 0
    assert rsa.main(args) == 0
    history = json.loads((specimens / "scoreboard" / "history.json").read_text())
    assert len(history["runs"]) == 1
    _write_finding_reviews(specimens, [_review("`g` overflows", specimen="py-01-x")])
    assert rsa.main(args) == 0
    history = json.loads((specimens / "scoreboard" / "history.json").read_text())
    assert len(history["runs"]) == 2
    assert history["runs"][-1]["findings"]["false_positive"] == 1


def test_main_rescore_rejects_specimen_args(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rsa.main(_rescore_args(tmp_path) + [str(d)])
    assert exc.value.code == 2


def test_main_rescore_and_render_only_are_exclusive(tmp_path, monkeypatch):
    _rescore_tree(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rsa.main(_rescore_args(tmp_path) + ["--render-only"])
    assert exc.value.code == 2


def test_main_rescore_rejects_mixed_runs(tmp_path, monkeypatch):
    specimens, _ = _rescore_tree(tmp_path, monkeypatch)
    d2 = specimens / "python" / "py-02-y"
    d2.mkdir()
    (d2 / "DEFECTS.json").write_text(json.dumps({
        "specimen": "py-02-y", "language": "python", "kind": "cli", "summary": "y",
        "defects": [_defect("PY02-D01", "f", "logic-error")]}))
    (d2 / "app.py").write_text("def f():\n    return 1\n")
    (d2 / "audit").mkdir()
    (d2 / "audit" / "audit.json").write_text(json.dumps({"file_results": []}))
    (d2 / "audit" / "coverage.json").write_text(json.dumps(
        {"meta": {**RESCORE_META, "generated_at": "2025-03-01T00:00:00Z"}}))
    before = {p: p.read_text() for p in specimens.glob("*/*/audit/coverage.json")}
    with pytest.raises(SystemExit, match="different runs"):
        rsa.main(_rescore_args(tmp_path))
    assert {p: p.read_text() for p in before} == before
    assert not (specimens / "scoreboard" / "history.json").exists()


def test_main_rescore_failure_on_later_specimen_writes_nothing(tmp_path, monkeypatch):
    specimens, _ = _rescore_tree(tmp_path, monkeypatch)
    d2 = specimens / "python" / "py-02-y"
    d2.mkdir()
    (d2 / "DEFECTS.json").write_text(json.dumps({
        "specimen": "py-02-y", "language": "python", "kind": "cli", "summary": "y",
        "defects": [_defect("PY02-D01", "f", "logic-error")]}))
    (d2 / "app.py").write_text("def f():\n    return 1\n")
    before = {p: p.read_text() for p in specimens.glob("*/*/audit/coverage.json")}
    with pytest.raises(SystemExit, match="nothing to rescore"):
        rsa.main(_rescore_args(tmp_path))
    assert {p: p.read_text() for p in before} == before


def test_main_rescore_writes_coverage_with_source_hash(tmp_path, monkeypatch):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    assert rsa.main(_rescore_args(tmp_path)) == 0
    written = json.loads((d / "audit" / "coverage.json").read_text())
    assert written["source_hash"] == rsa.specimen_hash(d)
    assert written["meta"] == RESCORE_META
    (d / "app.py").write_text("def f():\n    return 3\n")
    with pytest.raises(SystemExit, match="changed since the audit"):
        rsa.main(_rescore_args(tmp_path))


def test_committed_finding_reviews_load_and_are_not_stale():
    reviews = rsa.load_finding_reviews(rsa.SPECIMENS_ROOT)
    coverages = [json.loads(p.read_text())
                 for p in sorted(rsa.SPECIMENS_ROOT.glob("*/*/audit/coverage.json"))]
    coverages += rsa.load_complementary_coverages(coverages, llm=False)
    assert rsa.stale_reviews(coverages, reviews) == []
    for cov in coverages:
        fc = cov["finding_counts"]
        assert fc["total"] == sum(fc[s] for s in rsa.FINDING_STATUSES)


# --- fixed variants ----------------------------------------------------------

def test_score_fixed_reports_still_reported_and_false_alarms():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL)
    assert fx["defects"] == 4
    assert fx["still_reported"] == ["PY01-D01"]
    assert fx["still_function_flagged"] == ["PY01-D02"]
    assert fx["finding_counts"] == _fc(3, 0, 0, 0, 3)
    assert fx["false_alarms"] == 3


def test_score_fixed_decomposes_verification_violations_as_code_evidence():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL)
    assert fx["code_evidence_false_alarms"] == 3
    assert fx["non_code_kind_counts"] == {}


def test_score_fixed_counts_non_code_kinds_without_merging_semantics():
    audit = {"file_results": [{
        "source_file": f"{LABEL}/app.py",
        "cross_validation_gaps": ["spec precondition assumed, not enforced, by `helper`"],
        "spec_health_issues": ["spec for `helper` is vacuous"],
        "trusted_atoms": ["trusted atom `helper`"],
    }]}
    fx = rsa.score_fixed(_doc(), audit, LABEL)

    assert fx["false_alarms"] == 3
    assert fx["code_evidence_false_alarms"] == 0
    assert fx["non_code_kind_counts"] == {
        "cross_validation_gaps": 1,
        "spec_health_issues": 1,
        "trusted_atoms": 1,
    }


def test_fixed_kind_breakdown_uses_requested_headline_shape():
    assert rsa.fixed_kind_breakdown({
        "code_evidence_false_alarms": 0,
        "non_code_kind_counts": {"cross_validation_gaps": 1},
    }) == "0 code-evidence false alarms; 1 cross-validation spec diagnostic"
    assert rsa.fixed_kind_breakdown({}) == "kind decomposition unavailable"


def test_fixed_kind_counts_real_code_evidence_but_keeps_non_code_kinds_visible():
    findings = [
        {"kind": "verification_violations", "status": "real"},
        {"kind": "verification_violations", "status": "false_positive"},
        {"kind": "cross_validation_gaps", "status": "real"},
        {"kind": "cross_validation_gaps", "status": "unreviewed"},
        {"kind": "trusted_atoms", "status": "unreviewed"},
    ]
    assert rsa.fixed_kind_counts(findings) == {
        "code_evidence_false_alarms": 1,
        "non_code_kind_counts": {"cross_validation_gaps": 2, "trusted_atoms": 1},
    }


def test_score_fixed_never_counts_category_evidence():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL)
    assert "defect_evidence" not in {f["status"] for f in fx["findings"]}


def test_score_fixed_real_review_is_not_a_false_alarm():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL, [], [_review("`stray` has no caller", "real")])
    assert fx["finding_counts"] == _fc(3, 0, 1, 0, 2)
    assert fx["false_alarms"] == 2
    assert fx["reviews_used"] == [["py-01-demo", "app.py", "`stray` has no caller"]]


def test_score_fixed_false_positive_review_still_a_false_alarm():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL, [], [_review("`stray` has no caller")])
    assert fx["finding_counts"]["false_positive"] == 1
    assert fx["false_alarms"] == 3


def test_score_fixed_review_can_mark_still_reported_finding_real():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL, [],
                         [_review("`transfer` can cause integer overflow", "real")])
    assert fx["still_reported"] == ["PY01-D01"]
    assert fx["false_alarms"] == 2


def test_score_fixed_honours_not_category_evidence():
    adj = [{"defect": "PY01-D01", "verdict": "not_category_evidence",
            "finding_contains": "integer overflow", "reason": "x"}]
    fx = rsa.score_fixed(_doc(), _audit(), LABEL, adj)
    assert fx["still_reported"] == []
    assert "PY01-D01" in fx["still_function_flagged"]


def test_score_fixed_clean_audit():
    fx = rsa.score_fixed(_doc(), {"file_results": [{"source_file": f"{LABEL}/app.py"}]}, LABEL)
    assert fx["still_reported"] == [] and fx["still_function_flagged"] == []
    assert fx["finding_counts"] == _fc(0, 0, 0, 0, 0)
    assert fx["false_alarms"] == 0


def test_score_fixed_reviews_scoped_to_specimen():
    fx = rsa.score_fixed(_doc(), _audit(), LABEL, [],
                         [_review("`stray` has no caller", "real", specimen="py-02-other")])
    assert fx["finding_counts"]["real"] == 0


def _fixed(defects=4, still=("PY01-D01",), fc=None, false_alarms=None):
    fc = fc or _fc(3, 0, 1, 0, 2)
    return {"defects": defects, "still_reported": list(still), "still_function_flagged": [],
            "finding_counts": fc, "findings": [], "reviews_used": [],
            "false_alarms": fc["total"] - fc["real"] if false_alarms is None else false_alarms}


def test_aggregate_fixed_totals():
    a = {**_coverage("py-01-a", "python", []), "fixed": _fixed()}
    b = {**_coverage("ts-01-b", "typescript", []),
         "fixed": _fixed(defects=2, still=(), fc=_fc(1, 0, 0, 0, 1))}
    plain = _coverage("go-01-c", "go", [])
    fx = rsa.aggregate([a, b, plain])["fixed"]
    assert fx == {"specimens": 2, "defects": 6, "still_reported": 1, "findings": 4,
                  "real": 1, "false_alarms": 3, "unreviewed": 3,
                  "code_evidence_false_alarms": 0, "non_code_kind_counts": {}}


def test_aggregate_fixed_empty():
    fx = rsa.aggregate([_coverage("go-01-c", "go", [])])["fixed"]
    assert fx["specimens"] == 0 and fx["false_alarms"] == 0


def test_aggregate_fixed_derives_decomposition_from_legacy_coverage_rows():
    fixed = _fixed()
    fixed["findings"] = [
        {"kind": "verification_violations", "status": "false_positive"},
        {"kind": "cross_validation_gaps", "status": "unreviewed"},
        {"kind": "trusted_atoms", "status": "false_positive"},
    ]
    cov = {**_coverage("go-01-a", "go", []), "fixed": fixed}
    fx = rsa.aggregate([cov])["fixed"]

    assert fx["code_evidence_false_alarms"] == 1
    assert fx["non_code_kind_counts"] == {"cross_validation_gaps": 1, "trusted_atoms": 1}


def test_write_summary_fixed_section(tmp_path):
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(0, 0, 0, 0, 0),
           "findings": [], "fixed": _fixed()}
    plain = {**_coverage("go-01-c", "go", []), "finding_counts": _fc(0, 0, 0, 0, 0), "findings": []}
    out = tmp_path / "AUDIT_SUMMARY.md"
    rsa.write_summary([cov, plain], _summary_meta(), out)
    text = out.read_text()
    assert "## Fixed variants" in text
    assert "(python/py-01-a/audit/fixed/audit.md) | 4 | 3 | 1 | 2 | 0 | — | PY01-D01 |" in text
    assert "Fixed variants: 1 of 2 specimens; 2 legacy false alarms on fixed code (0 code-evidence false alarms; 0 non-code findings)." in text
    assert "go-01-c" not in text.split("## Fixed variants")[1].split("## Per language")[0]


def test_write_summary_without_fixed_has_no_fixed_table(tmp_path):
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(0, 0, 0, 0, 0), "findings": []}
    out = tmp_path / "AUDIT_SUMMARY.md"
    rsa.write_summary([cov], _summary_meta(), out)
    assert "## Fixed variants" not in out.read_text()


def test_history_entry_fixed_only_when_present():
    corpus = {"specimens": 1, "defects": 0, "hash": "h"}
    cov = {**_coverage("py-01-a", "python", []), "fixed": _fixed()}
    entry = rsa.history_entry([cov], _summary_meta(), corpus, "s")
    assert entry["fixed"]["specimens"] == 1 and entry["fixed"]["false_alarms"] == 2
    plain = rsa.history_entry([_coverage("py-01-a", "python", [])], _summary_meta(), corpus, "s")
    assert "fixed" not in plain


def test_stale_reviews_counts_fixed_variant_usage():
    key = ["py-01-a", "app.py", "only on fixed"]
    cov = {**_coverage("py-01-a", "python", []), "reviews_used": [],
           "fixed": {**_fixed(), "reviews_used": [key], "findings": [
               {"file": "app.py", "kind": "verification_violations",
                "text": "only on fixed", "status": "real"}]}}
    review = _review("only on fixed", specimen="py-01-a")
    assert rsa.stale_reviews([cov], [review]) == []
    assert rsa.stale_reviews([_coverage("py-01-a", "python", [])], [review]) == [review]


def test_stale_reviews_ignores_obsolete_usage_when_findings_are_recorded():
    obsolete = _review("old wording", specimen="py-01-a")
    cov = {**_coverage("py-01-a", "python", []),
           "reviews_used": [list(rsa.review_key(obsolete))],
           "findings": [{"file": "app.py", "kind": "verification_violations",
                         "text": "new wording", "status": "unreviewed"}]}
    assert rsa.stale_reviews([cov], [obsolete]) == [obsolete]


def test_fmt_fixed():
    assert rsa.fmt_fixed(None) == "—"
    assert rsa.fmt_fixed({"false_alarms": 5, "specimens": 7}) == "5 / 7 specimens"


def test_readme_blocks_show_fixed_variants():
    old = _run(date="2025-01-01", llm=False)
    new = {**_run(date="2025-01-02", llm=False),
           "fixed": {"specimens": 7, "defects": 70, "still_reported": 2, "findings": 9,
                     "real": 1, "false_alarms": 8}}
    spec = rsa.readme_block_specimens({"schema": 2, "runs": [old, new]})
    assert "| False alarms on fixed code |" in spec
    assert "| 8 / 7 specimens |" in spec
    assert "Fixed variants — no LLM: 7 specimens (70 defects fixed)" in spec
    assert "8 legacy false alarms in 9 findings on fixed code" in spec
    old_row = [ln for ln in spec.splitlines() if ln.startswith("| 2025-01-01")][0]
    assert old_row.endswith("| — | unknown — rescore |")
    top = rsa.readme_block_top({"schema": 2, "runs": [old, new]})
    assert "8 legacy false alarms on fixed code (kind decomposition unavailable; 7 specimens)" in top


def test_readme_specimens_explains_rescore_does_not_rewrite_history():
    spec = rsa.readme_block_specimens({"schema": 2, "runs": [_run()]})
    assert "appends a new history entry" in spec
    assert "older rows remain historical" in spec
    assert "stay `unknown` when they predate readiness recording" in spec


def test_readme_blocks_show_adjudication_states():
    complete = {**_run(date="2025-01-01", llm=False),
                "adjudication": {"state": "complete", "unreviewed_findings": 0,
                                  "stale_finding_reviews": 0,
                                  "review_basis": "current_reviewed_rulings"}}
    incomplete = {**_run(date="2025-01-02", llm=True),
                  "adjudication": {"state": "incomplete", "unreviewed_findings": 2,
                                    "stale_finding_reviews": 1,
                                    "review_basis": "runner_score"}}
    spec = rsa.readme_block_specimens({"schema": 2, "runs": [complete, incomplete]})
    assert "| Adjudication |" in spec
    assert "| complete |" in spec
    assert "| incomplete (2 unreviewed, 1 stale) |" in spec
    top = rsa.readme_block_top({"schema": 2, "runs": [complete, incomplete]})
    assert "adjudication incomplete (2 unreviewed, 1 stale)" in top
    assert "adjudication complete" not in top


def test_readme_block_top_omits_fixed_for_runs_without_it():
    assert "fixed code" not in rsa.readme_block_top({"schema": 2, "runs": [_run(llm=False)]})


def _write_fixed_audit(d, violations):
    (d / "fixed.patch").write_text("x")
    (d / "audit" / "fixed").mkdir(parents=True, exist_ok=True)
    (d / "audit" / "fixed" / "audit.json").write_text(json.dumps({"file_results": [{
        "source_file": "specimens/python/py-01-x/app.py",
        "verification_violations": violations,
    }]}))


def test_rescore_specimen_scores_fixed_audit(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fixed_audit(d, ["Python function `f` returns a constant"])
    cov = rsa.rescore_specimen(d, [], [])
    assert cov["fixed"]["finding_counts"]["total"] == 1
    assert cov["fixed"]["false_alarms"] == 1
    written = json.loads((d / "audit" / "coverage.json").read_text())
    assert "fixed" not in written  # rescore_specimen never writes


def test_rescore_specimen_requires_fixed_audit_when_patch_exists(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    (d / "fixed.patch").write_text("x")
    with pytest.raises(SystemExit, match="no audit/fixed/audit.json"):
        rsa.rescore_specimen(d, [], [])


def test_rescore_specimen_without_patch_has_no_fixed(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    assert "fixed" not in rsa.rescore_specimen(d, [], [])


def test_main_rescore_records_fixed_and_review_used_only_on_fixed(tmp_path, monkeypatch, capsys):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fixed_audit(d, ["Python function `h` is reported only after the patch"])
    _write_finding_reviews(specimens, [
        _review("only after the patch", "real", specimen="py-01-x"),
    ])
    assert rsa.main(_rescore_args(tmp_path)) == 0
    assert "stale finding review" not in capsys.readouterr().err
    run = json.loads((specimens / "scoreboard" / "history.json").read_text())["runs"][-1]
    assert run["fixed"] == {"specimens": 1, "defects": 1, "still_reported": 0, "findings": 1,
                            "real": 1, "false_alarms": 0, "unreviewed": 0,
                            "code_evidence_false_alarms": 0, "non_code_kind_counts": {}}
    assert "## Fixed variants" in (tmp_path / "AUDIT_SUMMARY.md").read_text()
    assert "0 legacy false alarms on fixed code (0 code-evidence false alarms; 0 non-code findings; 1 specimens)" in (tmp_path / "README.md").read_text()


# --- fixed variant audit plumbing -------------------------------------------

def _git_specimen(tmp_path, monkeypatch, patch: str | None):
    import subprocess as sp
    specimens = tmp_path / "specimens"
    d = _mini_specimen(specimens)
    if patch is not None:
        (d / "fixed.patch").write_text(patch)
    sp.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    sp.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    monkeypatch.setattr(rsa, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rsa, "SPECIMENS_ROOT", specimens)
    return d


MINI_FIX = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,2 @@
 def f():
-    return 1
+    return 2
"""


def test_audit_files_excludes_fixed_patch(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, MINI_FIX)
    names = {f.relative_to(d).as_posix() for f in rsa.audit_files(d)}
    assert names == {"app.py"}
    assert "fixed.patch" in {f.name for f in rsa.tracked_files(d)}


@pytest.mark.parametrize("out_dir", rsa.OUTPUT_DIRS)
def test_tracked_files_skip_benchmark_outputs(tmp_path, monkeypatch, out_dir):
    import subprocess as sp
    d = _git_specimen(tmp_path, monkeypatch, None)
    before = rsa.specimen_hash(d)
    (d / out_dir).mkdir(exist_ok=True)
    (d / out_dir / "record.json").write_text("{}")
    sp.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert {f.relative_to(d).as_posix() for f in rsa.audit_files(d)} == {"app.py"}
    assert rsa.specimen_hash(d) == before


def test_apply_fixed_patch(tmp_path):
    work = tmp_path / "w"
    work.mkdir()
    (work / "app.py").write_text("def f():\n    return 1\n")
    patch = tmp_path / "fixed.patch"
    patch.write_text(MINI_FIX)
    rsa.apply_fixed_patch(patch, work)
    assert "return 2" in (work / "app.py").read_text()


def test_apply_fixed_patch_failure(tmp_path):
    work = tmp_path / "w"
    work.mkdir()
    (work / "app.py").write_text("def f():\n    return 9\n")
    patch = tmp_path / "fixed.patch"
    patch.write_text(MINI_FIX)
    with pytest.raises(SystemExit, match="does not apply"):
        rsa.apply_fixed_patch(patch, work)


def _fake_run_audit(seen):
    def fake(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False):
        src = (target / "app.py").read_text()
        seen.append((fmt, "return 2" in src, (target / "fixed.patch").exists()))
        text = ("Python function `f` returns a constant" if "return 1" in src
                else "Python function `f` is reported after the patch")
        if fmt == "markdown":
            return 0, f"# report for {target}\n{text}\n", ""
        return 0, json.dumps({"file_results": [{"source_file": f"{target}/app.py",
                                                "verification_violations": [text]}]}), ""
    return fake


def test_run_audit_disables_finding_exit_failure(tmp_path, monkeypatch):
    calls = []

    def fake_run(cmd, cwd, env, capture_output, text, timeout):
        calls.append((cmd, cwd, env, capture_output, text, timeout))
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(rsa.subprocess, "run", fake_run)
    rc, stdout, stderr = rsa.run_audit(tmp_path, "/trusted/mumei", tmp_path / "specimen", "json", 12)

    assert (rc, stdout, stderr) == (0, "{}", "")
    cmd, cwd, env, capture_output, text, timeout = calls[0]
    assert cmd[:5] == ["uv", "run", "python", "-m", "agent"]
    assert cmd[-4:] == ["--format", "json", "--fail-on", "never"]
    assert env["MUMEI_BIN"] == "/trusted/mumei"
    assert cwd == tmp_path
    assert capture_output is True and text is True and timeout == 12


def test_audit_specimen_audits_original_and_fixed(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, MINI_FIX)
    seen = []
    monkeypatch.setattr(rsa, "run_audit", _fake_run_audit(seen))
    cov = rsa.audit_specimen(d, tmp_path, "mumei", 5, RESCORE_META)
    assert seen == [("json", False, False), ("markdown", False, False),
                    ("json", True, False), ("markdown", True, False)]
    assert cov["finding_counts"]["total"] == 1
    assert cov["fixed"]["finding_counts"]["total"] == 1
    assert cov["fixed"]["false_alarms"] == 1
    fixed_json = json.loads((d / "audit" / "fixed" / "audit.json").read_text())
    assert fixed_json["file_results"][0]["source_file"] == "specimens/python/py-01-x/app.py"
    md = (d / "audit" / "fixed" / "audit.md").read_text()
    assert "specimens/python/py-01-x" in md and str(tmp_path / "w") not in md
    assert "return 1" in (d / "app.py").read_text()


def test_audit_specimen_without_patch_skips_fixed(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, None)
    seen = []
    monkeypatch.setattr(rsa, "run_audit", _fake_run_audit(seen))
    cov = rsa.audit_specimen(d, tmp_path, "mumei", 5, RESCORE_META)
    assert len(seen) == 2 and "fixed" not in cov
    assert not (d / "audit" / "fixed").exists()


def test_audit_specimen_fixed_audit_failure_is_fatal(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, MINI_FIX)
    good = _fake_run_audit([])

    def flaky(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False):
        if "return 2" in (target / "app.py").read_text():
            return 2, "", "boom"
        return good(agent_repo, mumei_bin, target, fmt, timeout)
    monkeypatch.setattr(rsa, "run_audit", flaky)
    with pytest.raises(SystemExit, match=r"\(fixed\)"):
        rsa.audit_specimen(d, tmp_path, "mumei", 5, RESCORE_META)


def test_write_summary_lists_findings_on_fixed_code(tmp_path):
    fx = {**_fixed(), "findings": [
        {"file": "app.py", "kind": "verification_violations", "text": "g | still flagged",
         "status": "unreviewed"},
        {"file": "app.py", "kind": "verification_violations", "text": "h race", "status": "real"},
        {"file": "app.py", "kind": "verification_violations", "text": "k odd",
         "status": "false_positive"},
    ]}
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(0, 0, 0, 0, 0),
           "findings": [], "fixed": fx}
    out = tmp_path / "AUDIT_SUMMARY.md"
    rsa.write_summary([cov], _summary_meta(), out)
    text = out.read_text()
    assert "| py-01-a | `app.py` | `verification_violations` | legacy false alarm | g \\| still flagged |" in text
    assert "| py-01-a | `app.py` | `verification_violations` | real | h race |" in text
    assert "| py-01-a | `app.py` | `verification_violations` | legacy false alarm | k odd |" in text


def test_write_summary_fixed_without_findings_has_no_finding_table(tmp_path):
    cov = {**_coverage("py-01-a", "python", []), "finding_counts": _fc(0, 0, 0, 0, 0),
           "findings": [], "fixed": _fixed(fc=_fc(0, 0, 0, 0, 0))}
    out = tmp_path / "AUDIT_SUMMARY.md"
    rsa.write_summary([cov], _summary_meta(), out)
    assert "Finding on fixed code" not in out.read_text()


def test_rescore_refuses_after_fixed_patch_changes(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    (d / "fixed.patch").write_text(MINI_FIX)
    _git_track(tmp_path)
    (d / "audit" / "fixed").mkdir()
    (d / "audit" / "fixed" / "audit.json").write_text(json.dumps({"file_results": []}))
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "source_hash": rsa.specimen_hash(d)}))
    rsa.rescore_specimen(d, [], [])
    (d / "fixed.patch").write_text(MINI_FIX.replace("return 2", "return 3"))
    with pytest.raises(SystemExit, match="changed since the audit"):
        rsa.rescore_specimen(d, [], [])


# --- with-LLM run metadata ----------------------------------------------------

SENTINEL_KEY = "sk-test-sentinel-not-a-real-key"


def _clear_llm_env(monkeypatch):
    for name in ("LLM_API_KEY", "OPENAI_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("env,dotenv,expected", [
    ({}, "", {"llm_model": "gpt-4o", "llm_endpoint": "api.openai.com"}),
    ({"LLM_MODEL": "openai/gpt-6-luna", "LLM_BASE_URL": "https://openrouter.ai/api/v1"}, "",
     {"llm_model": "openai/gpt-6-luna", "llm_endpoint": "openrouter.ai"}),
    ({}, "LLM_MODEL=qwen\nLLM_BASE_URL=http://localhost:11434/v1\n",
     {"llm_model": "qwen", "llm_endpoint": "localhost"}),
    ({"LLM_MODEL": "env-wins"}, "LLM_MODEL=dotenv\n",
     {"llm_model": "env-wins", "llm_endpoint": "api.openai.com"}),
    ({"LLM_BASE_URL": "https://user:pw@proxy.example.invalid/v1?token=x#f"}, "",
     {"llm_model": "gpt-4o", "llm_endpoint": "proxy.example.invalid"}),
    ({"LLM_BASE_URL": "not a url"}, "", {"llm_model": "gpt-4o", "llm_endpoint": "api.openai.com"}),
])
def test_llm_settings(tmp_path, monkeypatch, env, dotenv, expected):
    _clear_llm_env(monkeypatch)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    (tmp_path / ".env").write_text(dotenv)
    assert rsa.llm_settings(tmp_path) == expected


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _usage_opener(body=None, exc=None, seen=None):
    def opener(req, timeout):
        if seen is not None:
            seen.append(req)
        if exc is not None:
            raise exc
        return _Resp(body.encode())
    return opener


@pytest.mark.parametrize("body,expected", [
    ('{"data": {"usage": 0.25}}', 0.25),
    ('{"data": {"usage": 3}}', 3.0),
    ('{"data": {"usage": null}}', None),
    ('{"data": {"usage": true}}', None),
    ('{"data": {"usage": "0.2"}}', None),
    ('{"data": {}}', None),
    ('{"data": []}', None),
    ("not json", None),
])
def test_openrouter_usage_reply_shapes(tmp_path, monkeypatch, body, expected):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)
    monkeypatch.setenv("LLM_BASE_URL", "https://openrouter.ai/api/v1/")
    seen = []
    assert rsa.openrouter_usage(tmp_path, _usage_opener(body, seen=seen)) == expected
    assert seen[0].full_url == "https://openrouter.ai/api/v1/key"
    assert seen[0].get_header("Authorization") == f"Bearer {SENTINEL_KEY}"


@pytest.mark.parametrize("exc", [urllib.error.URLError("down"), TimeoutError(),
                                 urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b""))])
def test_openrouter_usage_lookup_failure_is_none(tmp_path, monkeypatch, exc):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", SENTINEL_KEY)
    monkeypatch.setenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
    assert rsa.openrouter_usage(tmp_path, _usage_opener(exc=exc)) is None


@pytest.mark.parametrize("env", [
    {"LLM_BASE_URL": "https://openrouter.ai/api/v1"},
    {"LLM_API_KEY": SENTINEL_KEY},
    {"LLM_API_KEY": SENTINEL_KEY, "LLM_BASE_URL": "https://api.openai.com/v1"},
    {"LLM_API_KEY": SENTINEL_KEY, "LLM_BASE_URL": "https://openrouter.ai.example.invalid/v1"},
])
def test_openrouter_usage_only_for_openrouter_with_key(tmp_path, monkeypatch, env):
    _clear_llm_env(monkeypatch)
    for k, v in env.items():
        monkeypatch.setenv(k, v)

    def opener(req, timeout):
        raise AssertionError("no lookup expected")
    assert rsa.openrouter_usage(tmp_path, opener) is None


def test_openrouter_usage_reads_agent_dotenv(tmp_path, monkeypatch):
    _clear_llm_env(monkeypatch)
    (tmp_path / ".env").write_text(f"LLM_API_KEY={SENTINEL_KEY}\nLLM_BASE_URL=https://openrouter.ai/api/v1\n")
    assert rsa.openrouter_usage(tmp_path, _usage_opener('{"data": {"usage": 1.5}}')) == 1.5


def _llm_meta(**extra):
    return {"mumei_agent_commit": "aaa", "mumei_commit": "bbb", "mumei_version": "mumei 0.1",
            "llm_configured": True, "command": "cmd", "generated_at": "2025-01-01T00:00:00Z",
            **extra}


@pytest.mark.parametrize("extra,present,absent", [
    ({}, [], ["- LLM:", "- Audit time", "- LLM cost"]),
    ({"llm_model": "m/x", "llm_endpoint": "openrouter.ai"}, ["- LLM: `m/x` via `openrouter.ai`"],
     ["- LLM cost"]),
    ({"audit_seconds": 812.4}, ["- Audit time: 812 s"], ["- LLM cost"]),
    ({"llm_cost_usd": 0.12345, "audit_seconds": 1.0}, ["- LLM cost: $0.1235", "- Audit time: 1 s"], []),
    ({"llm_cost_usd": 0.0}, ["- LLM cost: $0.0000"], []),
])
def test_write_summary_llm_lines(tmp_path, extra, present, absent):
    out = tmp_path / "s.md"
    rsa.write_summary([_coverage("py-01-a", "python", [])], _llm_meta(**extra), out)
    text = out.read_text()
    for s in present:
        assert s in text
    for s in absent:
        assert s not in text


def test_history_entry_records_llm_run_stats():
    cov = [_coverage("py-01-a", "python", [])]
    corpus = {"specimens": 1, "defects": 0, "hash": "h"}
    entry = rsa.history_entry(cov, _llm_meta(llm_model="m/x", llm_endpoint="openrouter.ai",
                                             audit_seconds=10.0, llm_cost_usd=0.5), corpus, "s")
    assert (entry["llm_model"], entry["llm_endpoint"]) == ("m/x", "openrouter.ai")
    assert (entry["audit_seconds"], entry["llm_cost_usd"]) == (10.0, 0.5)
    bare = rsa.history_entry(cov, _llm_meta(llm_cost_usd=None), corpus, "s")
    for key in ("llm_model", "llm_endpoint", "audit_seconds", "llm_cost_usd"):
        assert key not in bare


def test_prior_run_stats_skips_unmeasured_rescored_entries():
    measured = {"llm": True, "audit_seconds": 3244.0, "llm_cost_usd": 0.2176}
    rescored = {"llm": True, "rescored_at": "now"}
    assert rsa.prior_run_stats([measured, rescored], True) == {
        "audit_seconds": 3244.0,
        "llm_cost_usd": 0.2176,
    }
    assert rsa.prior_run_stats([{"llm": False, "audit_seconds": 1.0}], True) == {}



def test_prior_run_stats_requires_matching_audit_provenance_when_scoped():
    measured = {"llm": True, "generated_at": "audit-a", "audit_seconds": 20.0}
    assert rsa.prior_run_stats([measured], True, "audit-a") == {"audit_seconds": 20.0}
    assert rsa.prior_run_stats([measured], True, "audit-b") == {}


def test_record_run_rescore_keeps_run_stats(tmp_path):
    hp = tmp_path / "history.json"
    rsa.record_run(hp, {**_run(), "llm": True, "audit_seconds": 9.0, "llm_cost_usd": 0.2})
    rsa.record_run(hp, {**_run(detected=4), "llm": True, "rescored_at": "2025-01-05T00:00:00Z"})
    run = json.loads(hp.read_text())["runs"][-1]
    assert run["totals"]["detected"] == 4
    assert (run["audit_seconds"], run["llm_cost_usd"]) == (9.0, 0.2)


def test_record_run_fresh_run_does_not_inherit_stats(tmp_path):
    hp = tmp_path / "history.json"
    rsa.record_run(hp, {**_run(), "llm": True, "audit_seconds": 9.0, "llm_cost_usd": 0.2})
    rsa.record_run(hp, {**_run(), "llm": True, "audit_seconds": 5.0})
    run = json.loads(hp.read_text())["runs"][-1]
    assert run["audit_seconds"] == 5.0 and "llm_cost_usd" not in run


def test_record_run_rescore_of_other_mode_does_not_inherit(tmp_path):
    hp = tmp_path / "history.json"
    rsa.record_run(hp, {**_run(), "llm": True, "llm_cost_usd": 0.2})
    rsa.record_run(hp, {**_run(), "llm": False, "rescored_at": "x"})
    runs = json.loads(hp.read_text())["runs"]
    assert len(runs) == 2 and "llm_cost_usd" not in runs[-1]


@pytest.mark.parametrize("model,top_expected,spec_expected", [
    ("openai/gpt-6-luna", "With LLM (`openai/gpt-6-luna`) — ", "with LLM (`openai/gpt-6-luna`)"),
    (None, "With LLM — ", "with LLM"),
])
def test_readme_blocks_name_the_llm_model(model, top_expected, spec_expected):
    llm_run = {**_run(date="2025-01-03"), "llm": True}
    if model:
        llm_run["llm_model"] = model
    history = {"runs": [_run(llm=False), llm_run]}
    assert top_expected in rsa.readme_block_top(history)
    spec = rsa.readme_block_specimens(history)
    assert f"Latest run — {spec_expected}: mumei-agent" in spec
    assert "no LLM: mumei-agent" in spec


# --- with-LLM output directory --------------------------------------------------

LLM_META = {**RESCORE_META, "llm_configured": True, "llm_model": "m/x", "llm_endpoint": "openrouter.ai"}


@pytest.mark.parametrize("llm,rel", [(False, "audit"), (True, "audit/with-llm")])
def test_audit_dir(tmp_path, llm, rel):
    assert rsa.audit_dir(tmp_path, llm) == tmp_path / rel


def _add_llm_audit(d, meta=LLM_META):
    out = rsa.audit_dir(d, True)
    out.mkdir(parents=True)
    (out / "audit.json").write_text(json.dumps({"file_results": [{
        "source_file": "specimens/python/py-01-x/app.py",
        "verification_violations": ["Python function `g` overflows"]}]}))
    (out / "coverage.json").write_text(json.dumps(
        {"meta": meta, "audit_exit_code": 0, "audit_markdown_exit_code": 0}))
    _git_track(d.parent.parent.parent)


def test_audit_specimen_with_llm_writes_to_its_own_dir(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, MINI_FIX)
    monkeypatch.setattr(rsa, "run_audit", _fake_run_audit([]))
    rsa.audit_specimen(d, tmp_path, "mumei", 5, LLM_META)
    assert (d / "audit" / "with-llm" / "coverage.json").is_file()
    assert (d / "audit" / "with-llm" / "fixed" / "audit.json").is_file()
    assert not (d / "audit" / "audit.json").exists()
    cov = json.loads((d / "audit" / "with-llm" / "coverage.json").read_text())
    assert cov["meta"]["llm_model"] == "m/x"


def test_write_coverage_routes_by_mode(tmp_path):
    rsa.write_coverage(tmp_path, {"meta": {"llm_configured": False}, "x": 1})
    rsa.write_coverage(tmp_path, {"meta": {"llm": True, "llm_configured": True}, "x": 2})
    assert json.loads((tmp_path / "audit" / "coverage.json").read_text())["x"] == 1
    assert json.loads((tmp_path / "audit" / "with-llm" / "coverage.json").read_text())["x"] == 2


def test_rescore_specimen_reads_the_mode_dir(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _add_llm_audit(d)
    assert rsa.rescore_specimen(d, [], [], llm=False)["finding_counts"]["total"] == 2
    cov = rsa.rescore_specimen(d, [], [], llm=True)
    assert cov["finding_counts"]["total"] == 1 and cov["meta"] == LLM_META


def test_rescore_specimen_with_llm_names_missing_fixed_output(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _add_llm_audit(d)
    (d / "fixed.patch").write_text(MINI_FIX)
    _git_track(tmp_path)
    with pytest.raises(SystemExit, match="audit/with-llm/fixed/audit.json"):
        rsa.rescore_specimen(d, [], [], llm=True)


def test_main_rescore_both_modes(tmp_path, monkeypatch):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    _add_llm_audit(d)
    assert rsa.main(_rescore_args(tmp_path)) == 0
    runs = json.loads((specimens / "scoreboard" / "history.json").read_text())["runs"]
    assert [rsa.entry_llm(r) for r in runs] == [False, True]
    assert runs[1]["llm_model"] == "m/x" and runs[0]["rescored_at"] == runs[1]["rescored_at"]
    assert [r["findings"]["total"] for r in runs] == [2, 1]
    # rescoring again replaces both entries instead of appending
    assert rsa.main(_rescore_args(tmp_path)) == 0
    assert len(json.loads((specimens / "scoreboard" / "history.json").read_text())["runs"]) == 2
    top = (tmp_path / "README.md").read_text()
    assert "No LLM — " in top and "0/" in top and "With LLM (`m/x`) — " in top


def test_main_rescore_without_llm_output_keeps_one_mode(tmp_path, monkeypatch):
    specimens, _ = _rescore_tree(tmp_path, monkeypatch)
    assert rsa.main(_rescore_args(tmp_path)) == 0
    runs = json.loads((specimens / "scoreboard" / "history.json").read_text())["runs"]
    assert [rsa.entry_llm(r) for r in runs] == [False]


def test_main_rescore_refuses_partial_llm_output(tmp_path, monkeypatch):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    other = specimens / "python" / "py-02-y"
    shutil.copytree(d, other)
    doc = json.loads((other / "DEFECTS.json").read_text())
    doc["specimen"] = "py-02-y"
    (other / "DEFECTS.json").write_text(json.dumps(doc))
    _add_llm_audit(d)
    with pytest.raises(SystemExit, match="only some specimens"):
        rsa.main(_rescore_args(tmp_path))


def test_main_rescore_refuses_mixed_llm_runs(tmp_path, monkeypatch):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    other = specimens / "python" / "py-02-y"
    shutil.copytree(d, other)
    doc = json.loads((other / "DEFECTS.json").read_text())
    doc["specimen"] = "py-02-y"
    (other / "DEFECTS.json").write_text(json.dumps(doc))
    _add_llm_audit(d)
    _add_llm_audit(other, {**LLM_META, "llm_model": "m/y"})
    with pytest.raises(SystemExit, match="different runs"):
        rsa.main(_rescore_args(tmp_path))


@pytest.mark.parametrize("name,llm,expected", [
    ("AUDIT_SUMMARY.md", False, "AUDIT_SUMMARY.md"),
    ("AUDIT_SUMMARY.md", True, "AUDIT_SUMMARY_WITH_LLM.md"),
    ("summary.txt", True, "summary_WITH_LLM.txt"),
    ("noext", True, "noext_WITH_LLM"),
])
def test_summary_path(tmp_path, name, llm, expected):
    got = rsa.summary_path(tmp_path / "sub" / name, llm)
    assert got == tmp_path / "sub" / expected


def test_main_rescore_both_modes_keeps_separate_summaries(tmp_path, monkeypatch):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    _add_llm_audit(d)
    history = {"schema": 2, "runs": [
        {**_run(llm=False, date="2025-01-01"), "audit_seconds": 10.0},
        {**_run(llm=True, date="2025-01-01"), "audit_seconds": 20.0, "llm_cost_usd": 0.25},
    ]}
    (specimens / "scoreboard").mkdir(exist_ok=True)
    (specimens / "scoreboard" / "history.json").write_text(json.dumps(history))
    assert rsa.main(_rescore_args(tmp_path)) == 0
    no_llm = (tmp_path / "AUDIT_SUMMARY.md").read_text()
    with_llm = (tmp_path / "AUDIT_SUMMARY_WITH_LLM.md").read_text()
    assert "- Mode: no LLM" in no_llm and "m/x" not in no_llm
    assert "- Mode: with LLM" in with_llm and "`m/x`" in with_llm
    assert "- Audit time: 10 s" in no_llm and "- LLM cost" not in no_llm
    assert "- Audit time: 20 s" in with_llm and "- LLM cost: $0.2500" in with_llm


def test_main_rescore_no_llm_only_writes_no_with_llm_summary(tmp_path, monkeypatch):
    _rescore_tree(tmp_path, monkeypatch)
    assert rsa.main(_rescore_args(tmp_path)) == 0
    assert (tmp_path / "AUDIT_SUMMARY.md").is_file()
    assert not (tmp_path / "AUDIT_SUMMARY_WITH_LLM.md").exists()


def test_load_complementary_coverages_reads_the_opposite_mode(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _add_llm_audit(d)
    cov = {"specimen": "py-01-x", "language": "python"}
    assert rsa.load_complementary_coverages([cov], False)[0]["meta"] == LLM_META
    assert rsa.load_complementary_coverages([cov], True)[0]["meta"] == RESCORE_META


def test_main_rescore_cross_mode_review_is_not_stale(tmp_path, monkeypatch):
    specimens, d = _rescore_tree(tmp_path, monkeypatch)
    _add_llm_audit(d)
    audit_path = d / "audit" / "with-llm" / "audit.json"
    audit = json.loads(audit_path.read_text())
    audit["file_results"][0]["verification_violations"] = ["Python function `h` is llm-only"]
    audit_path.write_text(json.dumps(audit))
    scoreboard = specimens / "scoreboard"
    scoreboard.mkdir(exist_ok=True)
    (scoreboard / "adjudications.json").write_text(json.dumps({"finding_reviews": [
        _review("Python function `h` is llm-only", specimen="py-01-x")]}))

    assert rsa.main(_rescore_args(tmp_path)) == 0
    runs = json.loads((scoreboard / "history.json").read_text())["runs"]
    assert len(runs) == 2
    assert [run["stale_finding_reviews"] for run in runs] == [0, 0]


def test_extract_adjudication_worksheet_lists_unreviewed_and_stale(tmp_path):
    specimens = tmp_path / "specimens"
    d = _mini_specimen(specimens)
    (d / "fixed.patch").write_text("--- a/app.py\n+++ b/app.py\n")
    audit_dir = d / "audit"
    audit_dir.mkdir()
    (audit_dir / "audit.md").write_text("# audit\n")
    text = "Python function `f` returns a constant"
    coverage = {
        "specimen": "py-01-x", "language": "python",
        "meta": {"generated_at": "2026-11-25T00:00:00Z",
                 "mumei_agent_commit": "569f478fe5b35f", "mumei_commit": "a0fc10fdefb3"},
        "findings": [{"file": "app.py", "kind": "verification_violations", "text": text,
                      "status": "unreviewed"}],
        "fixed": {"findings": [
            {"file": "app.py", "kind": "spec_health_issues", "text": text,
             "status": "unreviewed"},
            {"file": "app.py", "kind": "spec_health_issues", "text": text,
             "status": "unreviewed"},
        ]},
        "reviews_used": [],
    }
    (audit_dir / "coverage.json").write_text(json.dumps(coverage))
    scoreboard = specimens / "scoreboard"
    scoreboard.mkdir()
    (scoreboard / "adjudications.json").write_text(json.dumps({"finding_reviews": [{
        "specimen": "py-01-x", "file": "app.py", "finding_contains": "old wording",
        "verdict": "false_positive", "reason": "old reason"}, {
        "specimen": "py-01-x", "file": "app.py", "finding_contains": "llm-only wording",
        "verdict": "false_positive", "reason": "used only by the other mode"}]}))
    llm_audit_dir = audit_dir / "with-llm"
    llm_audit_dir.mkdir()
    (llm_audit_dir / "coverage.json").write_text(json.dumps({
        "specimen": "py-01-x", "language": "python",
        "findings": [{"file": "app.py", "kind": "verification_violations",
                      "text": "prefix llm-only wording suffix", "status": "false_positive"}],
        "fixed": {"findings": []},
        "reviews_used": [],
    }))

    assert eaw.main(["--specimens-root", str(specimens)]) == 0
    out = (specimens / "ADJUDICATION_WORKSHEET.md").read_text()
    assert "Unreviewed review keys: **1**" in out
    assert "covering **3** buggy/fixed finding occurrence(s)" in out
    assert "buggy **1**, fixed **2**" in out
    assert "repeated occurrences" in out
    assert "Stale prior reviews: **1**" in out
    assert "### U1" in out and text in out and "observed in: buggy, fixed" in out
    assert "`spec_health_issues`" in out and "`verification_violations`" in out
    assert '"verdict": "TODO(real or false_positive)"' in out
    assert "### S1" in out and "old wording" in out and "U1" in out
    assert "llm-only wording" not in out
    assert "Other audit mode coverage: **complete**" in out
    assert "[buggy source](python/py-01-x/app.py)" in out
    assert "[fixed patch](python/py-01-x/fixed.patch)" in out
    assert "[audit](" not in out
    assert "mumei-agent `569f478`" in out and "mumei `a0fc10f`" in out

    (llm_audit_dir / "coverage.json").unlink()
    assert eaw.main(["--specimens-root", str(specimens)]) == 0
    out = (specimens / "ADJUDICATION_WORKSHEET.md").read_text()
    assert "Other audit mode coverage: **missing**" in out
    assert "do not remove an `S` entry" in out


def test_extract_adjudication_worksheet_mode_specific_default_and_custom_root(tmp_path):
    specimens = tmp_path / "corpus copy"
    d = _mini_specimen(specimens)
    (d / "fixed.patch").write_text("--- a/app.py\n+++ b/app.py\n")
    audit_dir = d / "audit"
    audit_dir.mkdir()
    finding = {"file": "app.py", "kind": "verification_violations",
               "text": "Python function `f` returns a constant", "status": "unreviewed"}
    coverage = {
        "specimen": "py-01-x", "language": "python", "meta": {},
        "findings": [finding], "fixed": {"findings": [finding]}, "reviews_used": [],
    }
    (audit_dir / "coverage.json").write_text(json.dumps(coverage))
    llm_dir = audit_dir / "with-llm"
    llm_dir.mkdir()
    (llm_dir / "coverage.json").write_text(json.dumps(coverage))
    scoreboard = specimens / "scoreboard"
    scoreboard.mkdir()
    (scoreboard / "adjudications.json").write_text(json.dumps({"finding_reviews": []}))

    assert eaw.main(["--specimens-root", str(specimens)]) == 0
    assert eaw.main(["--specimens-root", str(specimens), "--llm"]) == 0
    assert (specimens / "ADJUDICATION_WORKSHEET.md").read_text() != (
        specimens / "ADJUDICATION_WORKSHEET_WITH_LLM.md").read_text()
    assert "Source: `no LLM`" in (specimens / "ADJUDICATION_WORKSHEET.md").read_text()
    assert "Source: `with LLM`" in (specimens / "ADJUDICATION_WORKSHEET_WITH_LLM.md").read_text()

    outside = tmp_path / "review output" / "worksheet.md"
    outside.parent.mkdir()
    assert eaw.main(["--specimens-root", str(specimens), "--output", str(outside)]) == 0
    out = outside.read_text()
    assert "[buggy source](../corpus%20copy/python/py-01-x/app.py)" in out
    assert "[fixed patch](../corpus%20copy/python/py-01-x/fixed.patch)" in out


@pytest.mark.parametrize(
    "line,expected",
    [
        ('LLM_BASE_URL="https://openrouter.ai/api/v1"  # pinned', "https://openrouter.ai/api/v1"),
        ("LLM_BASE_URL='https://openrouter.ai/api/v1' # pinned", "https://openrouter.ai/api/v1"),
        ("LLM_BASE_URL=https://openrouter.ai/api/v1 # pinned", "https://openrouter.ai/api/v1"),
        ("LLM_BASE_URL=https://openrouter.ai/api/v1#frag", "https://openrouter.ai/api/v1#frag"),
        ('LLM_BASE_URL="https://x.example/a#b"', "https://x.example/a#b"),
        ('LLM_BASE_URL="unterminated', '"unterminated'),
        ('LLM_BASE_URL=""', ""),
    ],
)
def test_dotenv_values_inline_comments(tmp_path, line, expected):
    (tmp_path / ".env").write_text(line + "\n", encoding="utf-8")
    assert rsa._dotenv_values(tmp_path / ".env") == {"LLM_BASE_URL": expected}


def test_llm_settings_quoted_url_with_comment(tmp_path, monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(
        'LLM_MODEL="openai/gpt-6-luna" # round model\n'
        'LLM_BASE_URL="https://openrouter.ai/api/v1" # pinned\n',
        encoding="utf-8",
    )
    assert rsa.llm_settings(tmp_path) == {"llm_model": "openai/gpt-6-luna",
                                          "llm_endpoint": "openrouter.ai"}


@pytest.mark.parametrize(
    "line,expected",
    [
        (r'LLM_MODEL="vendor/m\"x" # c', 'vendor/m"x'),
        (r"LLM_MODEL='vendor/m\'x' # c", "vendor/m'x"),
        (r'LLM_MODEL="a\\b"', "a\\b"),
        (r'LLM_MODEL="tab\there"', "tab\there"),
        (r"LLM_MODEL='raw\n'", r"raw\n"),
    ],
    ids=["dq-escaped-quote", "sq-escaped-quote", "dq-backslash", "dq-tab", "sq-no-decode"],
)
def test_dotenv_values_escapes_match_python_dotenv(tmp_path, line, expected):
    (tmp_path / ".env").write_text(line + "\n", encoding="utf-8")
    assert rsa._dotenv_values(tmp_path / ".env") == {"LLM_MODEL": expected}
    dotenv = pytest.importorskip("dotenv")
    assert dotenv.dotenv_values(tmp_path / ".env") == {"LLM_MODEL": expected}


def test_llm_settings_escaped_quote_in_userinfo_keeps_real_host(tmp_path, monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(
        r'LLM_BASE_URL="https://user:pa\"ss@openrouter.ai/api/v1" # pinned' + "\n", encoding="utf-8")
    assert rsa.llm_settings(tmp_path)["llm_endpoint"] == "openrouter.ai"


# --- LLM provenance sidecar wiring ---------------------------------------------


def _write_fake_provenance_validator(agent_repo):
    module = agent_repo / "agent" / "llm_provenance.py"
    module.parent.mkdir(parents=True, exist_ok=True)
    module.write_text(
        "def validate_jsonl_bytes(data):\n"
        "    return ['bad'] if b'invalid' in data else []\n"
    )


def _provenance_rows(run_id, event_count=0, capture_schema=None):
    capture_schema = capture_schema or rsa.LLM_PROVENANCE_CAPTURE_SCHEMA
    rows = [{"schema": capture_schema, "record_type": "run_start", "run_id": run_id}]
    events = []
    for index in range(1, event_count + 1):
        event = {"schema": capture_schema, "record_type": "event", "run_id": run_id,
                 "sequence": index, "status": "success"}
        if capture_schema == rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2:
            event.update({"request_id": None, "request_id_capture_state": "absent", "request_id_source": "none",
                          "request_id_header_names": []})
        events.append(event)
    rows.extend(events)
    rows.append({"schema": capture_schema, "record_type": "run_end", "run_id": run_id,
                 "event_count": event_count})
    return "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)


def test_audit_command_description_only_pins_nondefault_schema_version():
    assert "--llm-provenance-schema-version" not in rsa.audit_command_description(True, 1)
    assert rsa.audit_command_description(True, 2).endswith("--llm-provenance-schema-version 2")
    assert "--llm-provenance-schema-version" not in rsa.audit_command_description(False, 2)


def test_llm_provenance_schema_version_validation_rejects_non_plain_int():
    for value in (True, 1.0, "2", 0, 3, None):
        with pytest.raises(ValueError, match="unsupported LLM provenance schema version"):
            rsa.validate_llm_provenance_schema_version(value)
    assert rsa.validate_llm_provenance_schema_version(1) == 1
    assert rsa.validate_llm_provenance_schema_version(2) == 2


def test_run_audit_passes_llm_provenance_output(tmp_path, monkeypatch):
    calls = []

    def fake_run(cmd, cwd, env, capture_output, text, timeout):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(rsa.subprocess, "run", fake_run)
    sidecar = tmp_path / "prov.jsonl"
    rsa.run_audit(tmp_path, "/trusted/mumei", tmp_path / "specimen", "json", 12,
                  provenance_output=sidecar)
    assert calls[0][-2:] == ["--llm-provenance-output", str(sidecar)]


def test_run_audit_passes_llm_provenance_schema_version(tmp_path, monkeypatch):
    calls = []

    def fake_run(cmd, cwd, env, capture_output, text, timeout):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(rsa.subprocess, "run", fake_run)
    sidecar = tmp_path / "prov.jsonl"
    rsa.run_audit(tmp_path, "/trusted/mumei", tmp_path / "specimen", "json", 12,
                  provenance_output=sidecar, provenance_schema_version=2)
    assert calls[0][-4:] == ["--llm-provenance-output", str(sidecar),
                             "--llm-provenance-schema-version", "2"]


def test_audit_specimen_binds_distinct_llm_provenance_sidecars(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, MINI_FIX)
    _write_fake_provenance_validator(tmp_path)
    seen = []

    def fake(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False, provenance_output=None):
        fixed = "return 2" in (target / "app.py").read_text()
        assert provenance_output is not None
        run_id = f"{'fixed' if fixed else 'base'}-{fmt}"
        provenance_output.write_text(_provenance_rows(run_id, event_count=1))
        seen.append((fmt, fixed, run_id))
        rc, stdout, stderr = _fake_run_audit([])(agent_repo, mumei_bin, target, fmt, timeout, allow_llm)
        if fmt == "json":
            audit = json.loads(stdout)
            audit["llm_usage"] = {"calls": 1, "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            stdout = json.dumps(audit)
        return rc, stdout, stderr

    monkeypatch.setattr(rsa, "run_audit", fake)
    rsa.audit_specimen(d, tmp_path, "mumei", 5, LLM_META, llm_provenance=True)
    out = d / "audit" / "with-llm"
    names = [out / rsa.LLM_PROVENANCE_JSON_SIDECAR,
             out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR,
             out / "fixed" / rsa.LLM_PROVENANCE_JSON_SIDECAR,
             out / "fixed" / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR]
    assert all(path.is_file() for path in names)
    assert len({path.read_text().splitlines()[0] for path in names}) == 4
    assert len({path.read_bytes() for path in names}) == 4
    cov = json.loads((out / "coverage.json").read_text())
    binding = cov["llm_provenance"]
    assert binding["schema"] == rsa.LLM_PROVENANCE_BINDING_SCHEMA
    assert binding["capture_schema"] == rsa.LLM_PROVENANCE_CAPTURE_SCHEMA
    assert len(binding["artifacts"]) == 4
    by_output = {row["output"]: row for row in binding["artifacts"]}
    assert set(by_output) == {"audit.json", "audit.md", "fixed/audit.json", "fixed/audit.md"}
    for row in binding["artifacts"]:
        data = (out / row["path"]).read_bytes()
        assert row["sha256"] == hashlib.sha256(data).hexdigest()
        assert row["bytes"] == len(data)
        assert row["event_count"] == 1
    assert "operational provenance only" in binding["evidence_boundary"]
    assert len(seen) == 4


def test_audit_specimen_binds_v2_llm_provenance_sidecars(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, MINI_FIX)
    _write_fake_provenance_validator(tmp_path)
    seen = []

    def fake(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False, provenance_output=None,
             provenance_schema_version=1):
        assert provenance_schema_version == 2
        fixed = "return 2" in (target / "app.py").read_text()
        run_id = f"{'fixed' if fixed else 'base'}-{fmt}"
        provenance_output.write_text(_provenance_rows(
            run_id, event_count=1, capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2))
        seen.append((fmt, fixed, run_id))
        rc, stdout, stderr = _fake_run_audit([])(agent_repo, mumei_bin, target, fmt, timeout, allow_llm)
        if fmt == "json":
            audit = json.loads(stdout)
            audit["llm_usage"] = {"calls": 1, "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            stdout = json.dumps(audit)
        return rc, stdout, stderr

    monkeypatch.setattr(rsa, "run_audit", fake)
    meta = {**LLM_META, "llm_provenance_capture": True,
            "llm_provenance_capture_schema": rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2}
    rsa.audit_specimen(d, tmp_path, "mumei", 5, meta, llm_provenance=True,
                       llm_provenance_schema_version=2)
    out = d / "audit" / "with-llm"
    cov = json.loads((out / "coverage.json").read_text())
    binding = cov["llm_provenance"]
    assert binding["schema"] == rsa.LLM_PROVENANCE_BINDING_SCHEMA_V1
    assert binding["capture_schema"] == rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2
    assert len(binding["artifacts"]) == 4
    assert len(seen) == 4
    for row in binding["artifacts"]:
        first = json.loads((out / row["path"]).read_text().splitlines()[0])
        assert first["schema"] == rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2


def _v2_sidecar_with_event_mutation(tmp_path, mutate):
    rows = [json.loads(line) for line in _provenance_rows(
        "run-v2", event_count=1, capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2).splitlines()]
    mutate(rows[1])
    path = tmp_path / "sidecar.jsonl"
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    return path


@pytest.mark.parametrize(("mutate", "message"), [
    (lambda row: row.update(request_id_capture_state="absent", request_id_source="sdk_fallback"),
     "sdk_fallback source requires unobserved"),
    (lambda row: row.update(request_id_capture_state="unambiguous", request_id_source="none",
                            request_id="req-1", request_id_header_names=["x-request-id"]),
     "unambiguous capture state contradicts"),
    (lambda row: row.update(request_id_capture_state="conflict", request_id_header_names=["x-request-id"]),
     "conflict capture state must carry both"),
    (lambda row: row.update(request_id_capture_state="invalid", request_id="req-1"),
     "conflict or invalid capture state must fail closed"),
    (lambda row: row.update(request_id_header_names="x-request-id"),
     "invalid v2 capture header names"),
])
def test_light_validation_rejects_inconsistent_v2_capture_metadata(tmp_path, mutate, message):
    path = _v2_sidecar_with_event_mutation(tmp_path, mutate)
    assert any(message in problem for problem in rsa.light_validate_llm_provenance_sidecar(path))


def test_light_validation_accepts_unambiguous_v2_header_capture(tmp_path):
    def mutate(row):
        row.update(request_id_capture_state="unambiguous", request_id_source="response_header",
                   request_id="req-positive", request_id_header_names=["x-request-id"])

    path = _v2_sidecar_with_event_mutation(tmp_path, mutate)
    assert rsa.light_validate_llm_provenance_sidecar(path) == []


def test_light_validation_rejects_missing_request_id_key_on_v2_event(tmp_path):
    def mutate(row):
        del row["request_id"]

    path = _v2_sidecar_with_event_mutation(tmp_path, mutate)
    assert any("missing v2 capture metadata request_id" in problem
               for problem in rsa.light_validate_llm_provenance_sidecar(path))


def test_light_validation_rejects_v2_capture_metadata_on_v1_event(tmp_path):
    rows = [json.loads(line) for line in _provenance_rows("run-v1", event_count=1).splitlines()]
    rows[1]["request_id_capture_state"] = "absent"
    path = tmp_path / "sidecar.jsonl"
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    assert any("v1 event carries v2 capture metadata" in problem for problem in rsa.light_validate_llm_provenance_sidecar(path))


def test_light_v2_capture_metadata_matrix_matches_real_mumei_agent_validator(tmp_path):
    agent_repo = REPO_ROOT.parent / "mumei-agent"
    module_path = agent_repo / "agent" / "llm_provenance.py"
    if not module_path.is_file():
        pytest.skip("sibling mumei-agent checkout unavailable")
    module_spec = importlib.util.spec_from_file_location("real_mumei_agent_llm_provenance_matrix", module_path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    if not hasattr(module, "SCHEMA_V2"):
        pytest.skip("sibling mumei-agent predates schema v2")

    recorder = module.LLMProvenanceRecorder(run_id="matrix", schema_version=2)

    class Response:
        id = "gen-matrix"
        _request_id = None

    recorder.record_openai_response(Response(), model="model-test", response_headers={})
    base_rows = [json.loads(line) for line in recorder.jsonl_lines()]
    states = list(rsa.LLM_PROVENANCE_V2_CAPTURE_STATES) + ["bogus"]
    sources = list(rsa.LLM_PROVENANCE_V2_CAPTURE_SOURCES) + ["bogus"]
    header_name_values = [
        [],
        ["x-request-id"],
        ["request-id"],
        ["x-request-id", "request-id"],
        ["request-id", "x-request-id"],
        ["bogus"],
        "x-request-id",
    ]
    checked = 0
    upstream_accepted = 0
    mismatches = []
    sidecar = tmp_path / "matrix.jsonl"
    for state, source, names, request_id in itertools.product(states, sources, header_name_values, [None, "req-1"]):
        rows = copy.deepcopy(base_rows)
        rows[1].update(request_id_capture_state=state, request_id_source=source,
                       request_id_header_names=copy.deepcopy(names), request_id=request_id)
        data = ("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n").encode()
        upstream_problems = module.validate_jsonl_bytes(data)
        sidecar.write_bytes(data)
        light_problems = rsa.light_validate_llm_provenance_sidecar(sidecar)
        checked += 1
        upstream_accepted += not upstream_problems
        if bool(upstream_problems) != bool(light_problems):
            mismatches.append((state, source, names, request_id, upstream_problems, light_problems))
    assert checked == 336
    assert upstream_accepted > 0
    assert mismatches == []


def test_collect_llm_provenance_binding_rejects_mixed_capture_schemas(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "audit.json").write_text(json.dumps({"llm_usage": {"calls": 0}}))
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(
        _provenance_rows("run-v1", capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V1))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(
        _provenance_rows("run-v2", capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2))
    with pytest.raises(SystemExit, match="mixed LLM provenance capture schemas"):
        rsa.collect_llm_provenance_binding(out)


def test_llm_provenance_schema_version_requires_provenance(capsys):
    with pytest.raises(SystemExit) as exc:
        rsa.main(["--with-llm", "--llm-provenance-schema-version", "2"])
    assert exc.value.code == 2
    assert "--llm-provenance-schema-version requires --llm-provenance" in capsys.readouterr().err


def test_agent_supports_llm_provenance_schema_versions(tmp_path):
    agent = tmp_path / "agent"
    agent.mkdir()
    audit_py = agent / "audit.py"
    validator = agent / "llm_provenance.py"
    audit_py.write_text('"--llm-provenance-output"\n')
    validator.write_text('def validate_jsonl_bytes(data):\n    return []\n')
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, 1) is True
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, 2) is False
    audit_py.write_text('"--llm-provenance-output"\n"--llm-provenance-schema-version"\n')
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, 2) is False
    validator.write_text('SCHEMA_V2 = "mumei-agent.llm-provenance/v2"\ndef validate_jsonl_bytes(data):\n    return []\n')
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, 2) is True
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, 3) is False
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, True) is False
    assert rsa.agent_supports_llm_provenance_schema(tmp_path, "2") is False


def test_audit_specimen_missing_llm_provenance_sidecar_fails_closed(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, None)
    _write_fake_provenance_validator(tmp_path)

    def fake(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False, provenance_output=None):
        assert provenance_output is not None
        return _fake_run_audit([])(agent_repo, mumei_bin, target, fmt, timeout, allow_llm)

    monkeypatch.setattr(rsa, "run_audit", fake)
    with pytest.raises(SystemExit, match="provenance sidecar was not written"):
        rsa.audit_specimen(d, tmp_path, "mumei", 5, LLM_META, llm_provenance=True)
    assert not (d / "audit" / "with-llm" / "audit.json").exists()


def test_audit_specimen_invalid_llm_provenance_sidecar_fails_closed(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, None)
    _write_fake_provenance_validator(tmp_path)

    def fake(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False, provenance_output=None):
        provenance_output.write_text("invalid\n")
        return _fake_run_audit([])(agent_repo, mumei_bin, target, fmt, timeout, allow_llm)

    monkeypatch.setattr(rsa, "run_audit", fake)
    with pytest.raises(SystemExit, match="invalid LLM provenance sidecar"):
        rsa.audit_specimen(d, tmp_path, "mumei", 5, LLM_META, llm_provenance=True)
    assert not (d / "audit" / "with-llm" / "audit.json").exists()


def test_llm_provenance_requires_with_llm(capsys):
    with pytest.raises(SystemExit) as exc:
        rsa.main(["--llm-provenance"])
    assert exc.value.code == 2
    assert "--llm-provenance requires --with-llm" in capsys.readouterr().err


def test_llm_provenance_rejects_rescore_or_render_only(capsys):
    for mode in ("--rescore", "--render-only"):
        with pytest.raises(SystemExit) as exc:
            rsa.main(["--with-llm", "--llm-provenance", mode])
        assert exc.value.code == 2
        assert "only applies to a new audit run" in capsys.readouterr().err


def test_fresh_audit_without_provenance_removes_stale_sidecars(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, None)
    out = d / "audit" / "with-llm"
    (out / "fixed").mkdir(parents=True)
    stale = [out / rsa.LLM_PROVENANCE_JSON_SIDECAR,
             out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR,
             out / "fixed" / rsa.LLM_PROVENANCE_JSON_SIDECAR,
             out / "fixed" / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR]
    for path in stale:
        path.write_text("stale\n")
    monkeypatch.setattr(rsa, "run_audit", _fake_run_audit([]))
    rsa.audit_specimen(d, tmp_path, "mumei", 5, LLM_META, llm_provenance=False)
    assert all(not path.exists() for path in stale)
    assert "llm_provenance" not in json.loads((out / "coverage.json").read_text())


def test_rescore_rejects_non_object_run_metadata(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()), "meta": []}))
    with pytest.raises(SystemExit, match="run metadata is not an object"):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)


def test_rescore_rejects_non_boolean_provenance_capture_metadata(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    cov_path = d / "audit" / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": {**RESCORE_META, "llm_provenance_capture": "true"}}))
    with pytest.raises(SystemExit, match="capture metadata is not boolean"):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)


def test_rescore_preserves_matching_llm_provenance_binding(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fake_provenance_validator(tmp_path)
    out = d / "audit"
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(_provenance_rows("run-json"))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(_provenance_rows("run-markdown"))
    binding = rsa.collect_llm_provenance_binding(out)
    cov_path = out / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": {**RESCORE_META, "llm_provenance_capture": True},
                                    "llm_provenance": binding}))
    cov = rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)
    assert cov["llm_provenance"] == binding


def test_rescore_preserves_matching_v2_llm_provenance_binding(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fake_provenance_validator(tmp_path)
    out = d / "audit"
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(_provenance_rows(
        "run-json", capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(_provenance_rows(
        "run-markdown", capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2))
    binding = rsa.collect_llm_provenance_binding(out)
    cov_path = out / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": {**RESCORE_META, "llm_provenance_capture": True,
                                             "llm_provenance_capture_schema": rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2},
                                    "llm_provenance": binding}))
    cov = rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)
    assert cov["llm_provenance"] == binding
    assert binding["schema"] == rsa.LLM_PROVENANCE_BINDING_SCHEMA_V1


@pytest.mark.parametrize("meta_schema,match", [
    (None, "capture schema metadata is missing"),
    (rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V1, "capture schema metadata and binding are inconsistent"),
])
def test_rescore_rejects_v2_capture_schema_metadata_mismatch(tmp_path, monkeypatch, meta_schema, match):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fake_provenance_validator(tmp_path)
    out = d / "audit"
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(_provenance_rows(
        "run-json", capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(_provenance_rows(
        "run-markdown", capture_schema=rsa.LLM_PROVENANCE_CAPTURE_SCHEMA_V2))
    binding = rsa.collect_llm_provenance_binding(out)
    meta = {**RESCORE_META, "llm_provenance_capture": True}
    if meta_schema is not None:
        meta["llm_provenance_capture_schema"] = meta_schema
    cov_path = out / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": meta, "llm_provenance": binding}))
    with pytest.raises(SystemExit, match=match):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)


def test_rescore_rejects_explicit_null_capture_schema_metadata_for_v1(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fake_provenance_validator(tmp_path)
    out = d / "audit"
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(_provenance_rows("run-json"))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(_provenance_rows("run-markdown"))
    binding = rsa.collect_llm_provenance_binding(out)
    meta = {**RESCORE_META, "llm_provenance_capture": True,
            "llm_provenance_capture_schema": None}
    cov_path = out / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": meta, "llm_provenance": binding}))
    with pytest.raises(SystemExit, match="capture schema metadata and binding are inconsistent"):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)


def test_rescore_refuses_tampered_llm_provenance_binding(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fake_provenance_validator(tmp_path)
    out = d / "audit"
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(_provenance_rows("run-json"))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(_provenance_rows("run-markdown"))
    binding = rsa.collect_llm_provenance_binding(out)
    binding["artifacts"][0]["sha256"] = "0" * 64
    cov_path = out / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": {**RESCORE_META, "llm_provenance_capture": True},
                                    "llm_provenance": binding}))
    with pytest.raises(SystemExit, match="provenance binding does not match"):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)


def test_rescore_rejects_light_valid_but_authoritatively_invalid_sidecar(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch)
    _write_fake_provenance_validator(tmp_path)
    out = d / "audit"
    (out / rsa.LLM_PROVENANCE_JSON_SIDECAR).write_text(_provenance_rows("run-invalid"))
    (out / rsa.LLM_PROVENANCE_MARKDOWN_SIDECAR).write_text(_provenance_rows("run-markdown"))
    binding = rsa.collect_llm_provenance_binding(out)
    cov_path = out / "coverage.json"
    cov_path.write_text(json.dumps({**json.loads(cov_path.read_text()),
                                    "meta": {**RESCORE_META, "llm_provenance_capture": True},
                                    "llm_provenance": binding}))
    with pytest.raises(SystemExit, match="invalid LLM provenance sidecar"):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)


def test_audit_specimen_rejects_capture_below_usage_reporting_calls(tmp_path, monkeypatch):
    d = _git_specimen(tmp_path, monkeypatch, None)
    _write_fake_provenance_validator(tmp_path)

    def fake(agent_repo, mumei_bin, target, fmt, timeout, allow_llm=False, provenance_output=None):
        assert provenance_output is not None
        provenance_output.write_text(_provenance_rows(f"run-{fmt}"))
        rc, stdout, stderr = _fake_run_audit([])(agent_repo, mumei_bin, target, fmt, timeout, allow_llm)
        if fmt == "json":
            audit = json.loads(stdout)
            audit["llm_usage"] = {"calls": 1, "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            stdout = json.dumps(audit)
        return rc, stdout, stderr

    monkeypatch.setattr(rsa, "run_audit", fake)
    with pytest.raises(SystemExit, match="capture count below usage-reporting LLM calls"):
        rsa.audit_specimen(d, tmp_path, "mumei", 5, LLM_META, llm_provenance=True)


def test_rescore_refuses_capture_meta_without_llm_provenance_binding(tmp_path, monkeypatch):
    _, d = _rescore_tree(tmp_path, monkeypatch,
                         meta={**RESCORE_META, "llm_provenance_capture": True})
    _write_fake_provenance_validator(tmp_path)
    with pytest.raises(SystemExit, match="metadata and coverage binding are inconsistent"):
        rsa.rescore_specimen(d, [], [], agent_repo=tmp_path)
