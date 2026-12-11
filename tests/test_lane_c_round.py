"""Tests for scripts/lane_c_round.py (pre-registered Lane C round driver).

No LLM, network or real audit: the runner invocation is replaced by a fake
that writes (or does not write) with-LLM artifacts into a scratch worktree.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "lane_c_round.py"
spec = importlib.util.spec_from_file_location("lane_c_round", SCRIPT)
lcr = importlib.util.module_from_spec(spec)
sys.modules["lane_c_round"] = lcr
spec.loader.exec_module(lcr)

SECRET = "sk-fake-sentinel-0123456789"
REL = "specimens/rust/rs-01-bank-core"


def coverage(detected=2, total=10, false_alarms=3, agent="newagent"):
    return {"counts": {"detected": detected, "total": total, "function_flagged": 1,
                       "missed": total - detected - 1},
            "fixed": {"false_alarms": false_alarms},
            "meta": {"mumei_agent_commit": agent}}


def audit(statuses=("full", "partial"), gaps=1, llm_calls=2):
    files = [{"extraction_status": s, "spec_extraction_gaps": [{}] * (gaps if s == "partial" else 0)}
             for s in statuses]
    return {"file_results": files, "extraction_summary": {"status": "partial" if "partial" in statuses else "full_success"},
            "llm_usage": {"calls": llm_calls} if llm_calls is not None else None}


def provenance_sidecar(run_id="run-test", event_count=2, capture_schema=None):
    capture_schema = capture_schema or lcr.LLM_PROVENANCE_CAPTURE_SCHEMA
    rows = [{"schema": capture_schema, "record_type": "run_start", "run_id": run_id}]
    events = []
    for index in range(1, event_count + 1):
        event = {"schema": capture_schema, "record_type": "event", "run_id": run_id,
                 "sequence": index, "status": "success"}
        if capture_schema == "mumei-agent.llm-provenance/v2":
            event.update({"request_id": None, "request_id_capture_state": "absent", "request_id_source": "none",
                          "request_id_header_names": []})
        events.append(event)
    rows.extend(events)
    rows.append({"schema": capture_schema, "record_type": "run_end",
                 "run_id": run_id, "event_count": event_count})
    return "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)


def write_provenance_tree(out_dir, sidecar_factory=None, capture_schema=None):
    sidecar_factory = sidecar_factory or provenance_sidecar
    entries = []
    specs = [
        ("audit.json", out_dir / lcr.LLM_PROVENANCE_JSON_SIDECAR, lcr.LLM_PROVENANCE_JSON_SIDECAR, "run-audit-json"),
        ("audit.md", out_dir / lcr.LLM_PROVENANCE_MARKDOWN_SIDECAR, lcr.LLM_PROVENANCE_MARKDOWN_SIDECAR,
         "run-audit-markdown"),
        ("fixed/audit.json", out_dir / "fixed" / lcr.LLM_PROVENANCE_JSON_SIDECAR,
         f"fixed/{lcr.LLM_PROVENANCE_JSON_SIDECAR}", "run-fixed-json"),
        ("fixed/audit.md", out_dir / "fixed" / lcr.LLM_PROVENANCE_MARKDOWN_SIDECAR,
         f"fixed/{lcr.LLM_PROVENANCE_MARKDOWN_SIDECAR}", "run-fixed-markdown"),
    ]
    capture_schema = capture_schema or lcr.LLM_PROVENANCE_CAPTURE_SCHEMA
    for output, path, relative, run_id in specs:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(sidecar_factory(run_id, capture_schema=capture_schema))
        data = path.read_bytes()
        entries.append({"output": output, "path": relative, "sha256": lcr.sha256_bytes(data),
                        "bytes": len(data), "run_id": run_id,
                        "event_count": json.loads(data.decode().splitlines()[-1])["event_count"]})
    binding_schema = ("mumei-demo.lane-c-llm-provenance-binding/v1"
                      if capture_schema == "mumei-agent.llm-provenance/v2"
                      else lcr.LLM_PROVENANCE_BINDING_SCHEMA)
    return {"schema": binding_schema,
            "capture_schema": capture_schema,
            "evidence_boundary": lcr.LLM_PROVENANCE_EVIDENCE_BOUNDARY,
            "artifacts": entries}


def make_worktree(tmp_path, rels=(REL,)):
    wt = tmp_path / "wt"
    for rel in rels:
        (wt / rel).mkdir(parents=True)
        (wt / rel / "DEFECTS.json").write_text("{}")
    return wt


class FakeInvoke:
    """Outcome script: list of 'fail'/'ok' consumed per call."""

    def __init__(self, outcomes, stderr="x: audit exited 2", leak=False, path_echo=None):
        self.outcomes = list(outcomes)
        self.calls = 0
        self.stderr = stderr
        self.leak = leak
        self.path_echo = path_echo

    def __call__(self, cmd, cwd, timeout):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        rel = cmd[-1]
        out_dir = Path(cwd) / rel / "audit" / "with-llm"
        stdout = f"ran {rel} {self.path_echo or ''}"
        if self.leak:
            stdout += SECRET
        if outcome in ("ok", "no-llm-fixed", "no-llm-zero"):
            (out_dir / "fixed").mkdir(parents=True, exist_ok=True)
            cov = coverage()
            (out_dir / "audit.json").write_text(
                json.dumps(audit(llm_calls=0 if outcome == "no-llm-zero" else 2)))
            (out_dir / "fixed" / "audit.json").write_text(
                json.dumps(audit(("full",), llm_calls=None if outcome == "no-llm-fixed" else 2)))
            (out_dir / "audit.md").write_text(f"report {self.path_echo or ''}")
            (out_dir / "fixed" / "audit.md").write_text("fixed report")
            if "--llm-provenance" in cmd:
                capture_schema = lcr.LLM_PROVENANCE_CAPTURE_SCHEMA
                if "--llm-provenance-schema-version" in cmd:
                    index = cmd.index("--llm-provenance-schema-version")
                    if cmd[index + 1] == "2":
                        capture_schema = "mumei-agent.llm-provenance/v2"
                cov["meta"]["llm_provenance_capture"] = True
                cov["meta"]["llm_provenance_capture_schema"] = capture_schema
                cov["llm_provenance"] = write_provenance_tree(out_dir, capture_schema=capture_schema)
            (out_dir / "coverage.json").write_text(json.dumps(cov))
            return 0, stdout, ""
        if outcome == "partial-write":
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "audit.json").write_text("{}")
        return 1, stdout, self.stderr


def run_one(tmp_path, invoke, max_attempts=3, wt=None, replacements=None, cmd=None):
    wt = wt or make_worktree(tmp_path)
    round_dir = tmp_path / "round"
    cmd = cmd or ["py", REL]
    return lcr.measure_specimen(REL, round_dir, wt, cmd, max_attempts, 10,
                                replacements or {}, [SECRET], invoke), round_dir, wt


@pytest.mark.parametrize("outcome,where", [("no-llm-fixed", "fixed/audit.json"),
                                           ("no-llm-zero", "audit.json")])
def test_audit_without_llm_calls_is_a_failed_attempt(tmp_path, outcome, where):
    inv = FakeInvoke([outcome, "ok"])
    res, rd, _ = run_one(tmp_path, inv)
    assert res == {"specimen": REL, "status": "measured", "attempts": 2}
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert rows[0]["outcome"] == "failed" and rows[0]["exit_code"] == 0
    assert rows[0]["failure_signature"] == f"no LLM calls recorded in {where}"
    assert rows[1]["outcome"] == "success"


def test_audits_without_llm_calls_exhaust_the_cap(tmp_path):
    res, rd, _ = run_one(tmp_path, FakeInvoke(["no-llm-fixed"] * 3), max_attempts=3)
    assert res["status"] == "not_measured"
    assert not (rd / "artifacts" / REL).exists()


def test_audits_without_llm_calls_lists_every_report(tmp_path):
    (tmp_path / "fixed").mkdir()
    (tmp_path / "audit.json").write_text(json.dumps({"llm_usage": {"calls": 3}}))
    (tmp_path / "fixed" / "audit.json").write_text(json.dumps({"llm_usage": None}))
    assert lcr.audits_without_llm_calls(tmp_path) == ["fixed/audit.json"]
    (tmp_path / "audit.json").write_text(json.dumps({}))
    assert lcr.audits_without_llm_calls(tmp_path) == ["audit.json", "fixed/audit.json"]


def test_first_success_stops_and_vendors(tmp_path):
    inv = FakeInvoke(["ok", "ok"])
    res, rd, _ = run_one(tmp_path, inv)
    assert res == {"specimen": REL, "status": "measured", "attempts": 1}
    assert inv.calls == 1
    assert (rd / "artifacts" / REL / "coverage.json").is_file()
    assert (rd / "artifacts" / REL / "fixed" / "audit.json").is_file()


def test_retries_until_success_and_logs_every_attempt(tmp_path):
    inv = FakeInvoke(["fail", "fail", "ok"])
    res, rd, _ = run_one(tmp_path, inv, max_attempts=5)
    assert res["attempts"] == 3 and res["status"] == "measured"
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert [r["outcome"] for r in rows] == ["failed", "failed", "success"]
    assert rows[0]["failure_signature"] == "x: audit exited 2"
    assert rows[2]["failure_signature"] is None
    for n in (1, 2, 3):
        assert (rd / "invocations" / REL / f"attempt-{n:02d}.stderr").is_file()


def test_cap_exhausted_is_not_measured_not_dropped(tmp_path):
    inv = FakeInvoke(["fail"] * 3)
    res, rd, _ = run_one(tmp_path, inv, max_attempts=3)
    assert res == {"specimen": REL, "status": "not_measured", "attempts": 3}
    assert not (rd / "artifacts" / REL).exists()
    assert len(lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")) == 3


def test_nonzero_exit_with_coverage_is_failure(tmp_path):
    def inv(cmd, cwd, timeout):
        out = Path(cwd) / REL / "audit" / "with-llm"
        out.mkdir(parents=True, exist_ok=True)
        (out / "coverage.json").write_text("{}")
        return 2, "", "boom"
    res, _, _ = run_one(tmp_path, inv, max_attempts=1)
    assert res["status"] == "not_measured"


def test_zero_exit_without_coverage_is_failure(tmp_path):
    res, _, _ = run_one(tmp_path, lambda c, w, t: (0, "", ""), max_attempts=1)
    assert res["status"] == "not_measured"


def test_stale_partial_output_removed_before_each_attempt(tmp_path):
    wt = make_worktree(tmp_path)
    stale = wt / REL / "audit" / "with-llm"
    stale.mkdir(parents=True)
    (stale / "coverage.json").write_text(json.dumps(coverage(detected=9)))
    inv = FakeInvoke(["partial-write"])
    res, _, _ = run_one(tmp_path, inv, max_attempts=1, wt=wt)
    assert res["status"] == "not_measured"
    assert not (stale / "coverage.json").exists()


def test_resume_never_reruns_success(tmp_path):
    inv = FakeInvoke(["ok"])
    _, rd, wt = run_one(tmp_path, inv)
    inv2 = FakeInvoke([])
    res = lcr.measure_specimen(REL, rd, wt, ["py", REL], 3, 10, {}, [SECRET], inv2)
    assert res["status"] == "measured" and inv2.calls == 0


def test_resume_counts_recorded_failures_toward_cap(tmp_path):
    _, rd, wt = run_one(tmp_path, FakeInvoke(["fail", "fail"]), max_attempts=2)
    inv = FakeInvoke(["ok"])
    res = lcr.measure_specimen(REL, rd, wt, ["py", REL], 3, 10, {}, [SECRET], inv)
    assert res["attempts"] == 3 and inv.calls == 1


def test_secret_in_log_fails_closed_and_writes_nothing(tmp_path):
    with pytest.raises(SystemExit) as exc:
        run_one(tmp_path, FakeInvoke(["fail"], leak=True))
    assert SECRET not in str(exc.value)
    assert list((tmp_path / "round").rglob("attempt-01.std*")) == []
    assert not (tmp_path / "round" / "invocations" / REL / "attempts.jsonl").exists()


def test_secret_in_both_streams_writes_neither(tmp_path):
    inv = FakeInvoke(["fail"], leak=True, stderr="err " + SECRET)
    with pytest.raises(SystemExit):
        run_one(tmp_path, inv)
    for p in (tmp_path / "round").rglob("*"):
        if p.is_file():
            assert SECRET.encode() not in p.read_bytes()


def test_secret_in_artifact_removes_artifact_dir(tmp_path):
    def inv(cmd, cwd, timeout):
        rc, out, err = FakeInvoke(["ok"])(cmd, cwd, timeout)
        (Path(cwd) / REL / "audit" / "with-llm" / "audit.md").write_text("k=" + SECRET)
        return rc, out, err
    with pytest.raises(SystemExit) as exc:
        run_one(tmp_path, inv)
    assert SECRET not in str(exc.value)
    assert not (tmp_path / "round" / "artifacts" / REL).exists()


def test_interrupted_attempt_counts_toward_cap(tmp_path):
    wt = make_worktree(tmp_path)
    rd = tmp_path / "round"
    log_dir = rd / "invocations" / REL
    log_dir.mkdir(parents=True)
    (log_dir / "attempt-01.started").write_text("2026-12-06T00:00:00Z\n")
    inv = FakeInvoke(["fail"])
    res = lcr.measure_specimen(REL, rd, wt, ["py", REL], 2, 10, {}, [SECRET], inv)
    assert res == {"specimen": REL, "status": "not_measured", "attempts": 2}
    rows = lcr.load_attempts(log_dir / "attempts.jsonl")
    assert rows[0]["failure_signature"].startswith("interrupted") and rows[0]["exit_code"] is None
    assert inv.calls == 1
    assert list(log_dir.glob("*.started")) == []


def test_completed_attempt_leaves_no_marker(tmp_path):
    _, rd, _ = run_one(tmp_path, FakeInvoke(["fail", "ok"]))
    assert list((rd / "invocations" / REL).glob("*.started")) == []


def test_paths_redacted_in_logs_and_artifacts(tmp_path):
    wt = make_worktree(tmp_path)
    inv = FakeInvoke(["ok"], path_echo=str(wt))
    _, rd, _ = run_one(tmp_path, inv, wt=wt, replacements={str(wt): "<worktree>"})
    assert str(wt) not in (rd / "invocations" / REL / "attempt-01.stdout").read_text()
    assert "<worktree>" in (rd / "artifacts" / REL / "audit.md").read_text()


def test_redact_prefers_longest_match():
    text = lcr.redact_paths("/a/b/c and /a/b", {"/a/b": "<short>", "/a/b/c": "<long>"})
    assert text == "<long> and <short>"


def test_secret_values_ignores_empty_and_short():
    assert lcr.secret_values({"LLM_API_KEY": "", "OPENAI_API_KEY": "abc"}) == []
    assert lcr.secret_values({"LLM_API_KEY": SECRET}) == [SECRET]


def test_failure_signature_last_nonempty_line():
    assert lcr.failure_signature("a\n\nb: audit exited 2\n\n") == "b: audit exited 2"
    assert lcr.failure_signature("") is None


def test_extraction_profile_counts():
    prof = lcr.extraction_profile(audit(("full", "partial", "partial"), gaps=2))
    assert prof == {"directory_status": "partial", "file_status_counts": {"full": 1, "partial": 2},
                    "spec_extraction_gaps": 4}
    assert lcr.extraction_profile({})["directory_status"] == "unreported"
    legacy = lcr.extraction_profile({"file_results": [{"spec_extracted": True}, {"spec_extracted": False}]})
    assert legacy["file_status_counts"] == {"failed": 1, "full": 1}


def test_sum_cohort_symmetric_and_none_false_alarms():
    rows = [{"specimen": "a", "x": {"detected": 1, "total": 4, "fixed_false_alarms_raw": 2},
             "y": {"detected": 0, "total": 4, "fixed_false_alarms_raw": None}},
            {"specimen": "b", "x": {"detected": 3, "total": 6, "fixed_false_alarms_raw": 1},
             "y": {"detected": 2, "total": 6, "fixed_false_alarms_raw": 5}}]
    out = lcr.sum_cohort(rows, "x", "y", lambda r: True)
    assert out["x"] == {"detected": 4, "total": 10, "rate": 0.4, "fixed_false_alarms_raw": 3}
    assert out["y"]["fixed_false_alarms_raw"] is None
    empty = lcr.sum_cohort(rows, "x", "y", lambda r: False)
    assert empty["x"]["rate"] is None and empty["specimens"] == []


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _summary_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    other = "specimens/go/go-02-logscan-cli"
    for rel, cov in ((REL, coverage(1, 12, 12, "oldagent")), (other, coverage(0, 10, 9, "oldagent"))):
        p = repo / rel / "audit" / "with-llm"
        p.mkdir(parents=True)
        (p / "coverage.json").write_text(json.dumps(cov))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "baseline")
    (repo / other / "audit" / "with-llm" / "coverage.json").write_text(json.dumps(coverage(2, 10, 7, "r1agent")))
    _git(repo, "commit", "-qam", "round1")
    return repo, other


def _round(tmp_path, specimens, outcomes, max_attempts=2):
    rd = tmp_path / "round"
    wt = make_worktree(tmp_path, specimens)
    for rel, outs in zip(specimens, outcomes):
        lcr.measure_specimen(rel, rd, wt, ["py", rel], max_attempts, 10, {}, [SECRET], FakeInvoke(outs))
    (rd / "run.json").write_text(json.dumps({"protocol": {"specimens": list(specimens),
                                                          "max_attempts": max_attempts},
                                             "pins": {}}))
    return rd


def test_build_summary_symmetric_cohorts(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [REL, other], [["fail", "ok"], ["ok"]])
    s = lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")
    rows = {r["specimen"]: r for r in s["rows"]}
    assert rows[REL]["status"] == "measured" and rows[REL]["success_attempt"] == 2
    assert rows[REL]["round1"] is None and rows[REL]["round1_status"] == "not_measured"
    assert rows[REL]["prior_not_measured"] is True
    assert rows[other]["round1_status"] == "measured"
    base = s["cohorts"]["round2_vs_baseline_symmetric"]
    assert base["specimens"] == [REL, other]
    assert base["baseline"]["detected"] == 1 and base["baseline"]["total"] == 22
    r1 = s["cohorts"]["round2_vs_round1_symmetric"]
    assert r1["specimens"] == [other] and r1["round1"]["detected"] == 2
    assert s["cohorts"]["prior_not_measured_vs_baseline"]["specimens"] == [REL]
    assert s["status_counts"] == {"measured": 2, "not_measured": 0, "incomplete": 0}
    assert all(len(i["sha256"]) == 64 and i["git_blob"] for i in s["inputs"])


def test_build_summary_not_measured_excluded_from_cohorts(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [REL, other], [["fail", "fail"], ["ok"]])
    s = lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")
    assert s["status_counts"]["not_measured"] == 1
    assert s["cohorts"]["round2_vs_baseline_symmetric"]["specimens"] == [other]
    row = next(r for r in s["rows"] if r["specimen"] == REL)
    assert row["failure_signatures"] == ["x: audit exited 2"]


def test_build_summary_incomplete_when_cap_not_reached(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [REL], [["fail"]], max_attempts=1)
    doc = json.loads((rd / "run.json").read_text())
    doc["protocol"]["max_attempts"] = 5
    (rd / "run.json").write_text(json.dumps(doc))
    s = lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")
    assert s["rows"][0]["status"] == "incomplete"


def test_build_summary_rejects_double_success(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [other], [["ok"]])
    att = rd / "invocations" / other / "attempts.jsonl"
    att.write_text(att.read_text() * 2)
    with pytest.raises(SystemExit, match="more than one successful"):
        lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")


def test_build_summary_rejects_attempt_after_success(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [other], [["ok"]])
    att = rd / "invocations" / other / "attempts.jsonl"
    row = json.loads(att.read_text())
    row.update(outcome="failed", attempt=2, failure_signature="late")
    att.write_text(att.read_text() + json.dumps(row) + "\n")
    with pytest.raises(SystemExit, match="after a success"):
        lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")


def test_build_summary_rejects_prior_not_measured_with_round1_coverage(tmp_path):
    repo, other = _summary_repo(tmp_path)
    (repo / REL / "audit" / "with-llm" / "coverage.json").write_text(json.dumps(coverage(agent="r1agent")))
    _git(repo, "commit", "-qam", "bad")
    rd = _round(tmp_path, [REL], [["ok"]])
    with pytest.raises(SystemExit, match="pre-registered prior not_measured"):
        lcr.build_summary(rd, repo, "HEAD~2", "HEAD", "r1agent")


def test_manifest_lists_every_file_but_itself(tmp_path):
    rd = tmp_path / "r"
    (rd / "a").mkdir(parents=True)
    (rd / "a" / "x.json").write_text("1")
    (rd / "y.txt").write_text("22")
    (rd / lcr.MANIFEST_NAME).write_text("old")
    out = lcr.write_manifest(rd).read_text().splitlines()
    assert [ln.split("  ")[2] for ln in out] == ["a/x.json", "y.txt"]
    assert out[1].split("  ")[1] == "2"


def test_cmd_run_refuses_without_key(tmp_path, monkeypatch):
    for name in lcr.SECRET_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    wt = make_worktree(tmp_path)
    args = lcr.build_parser().parse_args(["--round-dir", str(tmp_path / "r"), "--worktree", str(wt)])
    args.mumei_agent_repo, args.mumei_repo = str(tmp_path), str(tmp_path)
    with pytest.raises(SystemExit, match="no provider key"):
        lcr.cmd_run(args)


def test_cmd_run_rejects_unknown_specimen(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    args = lcr.build_parser().parse_args(["specimens/x/nope", "--round-dir", str(tmp_path / "r"),
                                          "--worktree", str(wt)])
    args.mumei_agent_repo, args.mumei_repo = str(tmp_path), str(tmp_path)
    with pytest.raises(SystemExit, match="not a specimen"):
        lcr.cmd_run(args)


def _agent_with_provenance(tmp_path):
    audit_py = tmp_path / "agent" / "audit.py"
    audit_py.parent.mkdir(parents=True, exist_ok=True)
    if not audit_py.exists():
        audit_py.write_text('"--llm-provenance-output"\n')
    validator = audit_py.parent / "llm_provenance.py"
    if not validator.exists():
        validator.write_text('def validate_jsonl_bytes(data):\n    return []\n')


def _agent_with_provenance_v2(tmp_path):
    _agent_with_provenance(tmp_path)
    audit_py = tmp_path / "agent" / "audit.py"
    audit_py.write_text('"--llm-provenance-output"\n"--llm-provenance-schema-version"\n')
    validator = audit_py.parent / "llm_provenance.py"
    validator.write_text('SCHEMA_V2 = "mumei-agent.llm-provenance/v2"\ndef validate_jsonl_bytes(data):\n    return []\n')


def _run_args(tmp_path, wt, extra=()):
    _agent_with_provenance(tmp_path)
    args = lcr.build_parser().parse_args(["--round-dir", str(tmp_path / "r"), "--worktree", str(wt),
                                          "--mumei-bin", "/bin/echo", "--jobs", "2", *extra])
    args.mumei_agent_repo, args.mumei_repo = str(tmp_path), str(tmp_path)
    return args


def test_cmd_run_end_to_end_with_fake_invoke(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
    other = "specimens/go/go-02-logscan-cli"
    wt = make_worktree(tmp_path, (REL, other))
    outcomes = {REL: ["fail", "ok"], other: ["ok"]}

    def inv(cmd, cwd, timeout):
        return FakeInvoke([outcomes[cmd[-1]].pop(0)])(cmd, cwd, timeout)
    assert lcr.cmd_run(_run_args(tmp_path, wt), invoke=inv) == 0
    run_doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert run_doc["protocol"]["specimens"] == [other, REL]
    assert run_doc["pins"]["llm_base_url_host"] == "openrouter.ai"
    assert run_doc["pins"]["llm_key_set"] is True
    assert run_doc["pins"]["openai_api_key_set"] is False
    assert SECRET not in (tmp_path / "r" / "run.json").read_text()
    assert str(tmp_path) not in run_doc["protocol"]["command"]
    assert "measured after 2 attempt(s)" in capsys.readouterr().out


def test_cmd_run_pin_change_requires_new_round(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.setenv("LLM_MODEL", "model-a")
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"]))
    monkeypatch.setenv("LLM_MODEL", "model-b")
    with pytest.raises(SystemExit, match="pins differ.*llm_model"):
        lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([]))


def test_cmd_run_resume_same_pins_records_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"]))
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([]))
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert len(doc["resumed_at"]) == 1


def test_normalize_specimen_variants_and_duplicates(tmp_path, monkeypatch):
    wt = make_worktree(tmp_path)
    assert lcr.normalize_specimen(wt, "./" + REL) == REL
    assert lcr.normalize_specimen(wt, str(wt / REL) + "/") == REL
    with pytest.raises(SystemExit, match="not inside"):
        lcr.normalize_specimen(wt, str(tmp_path))
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    args = lcr.build_parser().parse_args([REL, "./" + REL, "--round-dir", str(tmp_path / "r"),
                                          "--worktree", str(wt)])
    args.mumei_agent_repo, args.mumei_repo = str(tmp_path), str(tmp_path)
    with pytest.raises(SystemExit, match="duplicate"):
        lcr.cmd_run(args)


def test_build_summary_rejects_unresolvable_rev(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [other], [["ok"]])
    with pytest.raises(SystemExit, match="does not resolve"):
        lcr.build_summary(rd, repo, "HEAD~5", "HEAD", "r1agent")


def test_cmd_run_protocol_change_requires_new_round(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"]))
    with pytest.raises(SystemExit, match="protocol differs"):
        lcr.cmd_run(_run_args(tmp_path, wt, ("--max-attempts", "3")), invoke=FakeInvoke([]))


def test_prior_not_measured_constant_is_the_round1_set():
    assert {Path(p).name for p in lcr.PRIOR_NOT_MEASURED} == {
        "rs-01-bank-core", "sol-03-staking-rewards", "go-01-inventory-api",
        "go-03-auth-gateway", "ts-03-invoice-cli"}
    for rel in lcr.PRIOR_NOT_MEASURED:
        assert (REPO_ROOT / rel / "DEFECTS.json").is_file()


def test_discover_specimens_matches_corpus():
    found = lcr.discover_specimens(REPO_ROOT)
    assert len(found) == 21 and all(f.startswith("specimens/") for f in found)
    assert set(lcr.PRIOR_NOT_MEASURED) <= set(found)


def test_main_summarize_requires_revs(tmp_path):
    with pytest.raises(SystemExit):
        lcr.main(["--round-dir", str(tmp_path), "--summarize", "--baseline-rev", "HEAD"])


def test_main_summarize_rejects_specimens(tmp_path):
    with pytest.raises(SystemExit):
        lcr.main([REL, "--round-dir", str(tmp_path), "--summarize", "--baseline-rev", "a",
                  "--round1-rev", "b", "--round1-agent-prefix", "c"])


def test_main_run_requires_worktree(tmp_path):
    with pytest.raises(SystemExit):
        lcr.main(["--round-dir", str(tmp_path)])


PREREG = REPO_ROOT / "docs" / "analysis" / "2026-12-06-lane-c-round2-preregistration.md"


def test_preregistration_matches_driver_constants():
    text = PREREG.read_text(encoding="utf-8")
    assert f"retry cap: {lcr.DEFAULT_MAX_ATTEMPTS} attempts per specimen" in text
    assert f"{lcr.DEFAULT_JOBS} specimens in parallel" in text
    assert f"{lcr.DEFAULT_TIMEOUT} s per" in text
    assert f"{4 * lcr.DEFAULT_TIMEOUT + 300} s per runner invocation" in text
    for rel in lcr.PRIOR_NOT_MEASURED:
        assert f"`{rel}`" in text


def test_preregistration_pins_agent_commits_with_partial_extraction():
    text = PREREG.read_text(encoding="utf-8")
    for short in ("3aae5c05", "69a1a1f2", "4f59d7b1", "3fd3498e", "fb5b4652", "412032fa", "3cd149c4"):
        assert short in text
    assert "openai/gpt-6-luna" in text and "https://openrouter.ai/api/v1" in text


def test_preregistration_does_not_edit_round1_record():
    import subprocess as sp
    base = sp.run(["git", "-C", str(REPO_ROOT), "merge-base", "HEAD", "origin/main"],
                  capture_output=True, text=True)
    if base.returncode != 0:
        pytest.skip("origin/main not available")
    changed = sp.run(["git", "-C", str(REPO_ROOT), "diff", "--name-only", base.stdout.strip(), "HEAD", "--",
                      "docs/analysis/2026-12-06-lane-c-llm-remeasurement.md", "specimens"],
                     capture_output=True, text=True, check=True).stdout.split()
    assert changed == []


def test_build_summary_marks_absent_round1(tmp_path):
    repo, other = _summary_repo(tmp_path)
    new = "specimens/python/py-09-new"
    rd = _round(tmp_path, [new], [["ok"]])
    s = lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")
    row = s["rows"][0]
    assert row["round1_status"] == "absent" and row["baseline"] is None
    assert s["cohorts"]["round2_vs_baseline_symmetric"]["specimens"] == []
    assert s["round2_corpus"] == {"specimens": 1, "detected": 2, "total": 10}


def test_interrupted_attempt_removes_unscanned_artifact_copy(tmp_path):
    wt = make_worktree(tmp_path)
    rd = tmp_path / "round"
    log_dir = rd / "invocations" / REL
    log_dir.mkdir(parents=True)
    (log_dir / "attempt-01.started").write_text("2026-12-06T00:00:00Z\n")
    dest, staging = lcr.artifact_dirs(rd, REL)
    for d in (dest, staging):
        d.mkdir(parents=True)
        (d / "coverage.json").write_text(SECRET)
    res = lcr.measure_specimen(REL, rd, wt, ["py", REL], 1, 10, {}, [SECRET], FakeInvoke([]))
    assert res["status"] == "not_measured"
    assert not dest.exists() and not staging.exists()
    assert SECRET not in lcr.write_manifest(rd).read_text()


def test_success_leaves_no_staging_dir(tmp_path):
    _, rd, _ = run_one(tmp_path, FakeInvoke(["ok"]))
    dest, staging = lcr.artifact_dirs(rd, REL)
    assert dest.is_dir() and not staging.exists()


def test_cmd_run_pins_model_from_agent_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    wt = make_worktree(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=model-a\nLLM_BASE_URL=https://openrouter.ai/api/v1\n")
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"]))
    pins = json.loads((tmp_path / "r" / "run.json").read_text())["pins"]
    assert pins["llm_model"] == "model-a" and pins["llm_base_url_host"] == "openrouter.ai"
    env_file.write_text("LLM_MODEL=model-b\nLLM_BASE_URL=https://other.example/v1\n")
    with pytest.raises(SystemExit, match="pins differ.*llm_base_url_host, llm_model"):
        lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([]))


def test_resolve_bin_follows_path(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "mumei"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.chdir(tmp_path)
    assert lcr.resolve_bin("mumei") == str(exe.resolve())
    assert lcr.resolve_bin("./bin/mumei") == str(exe.resolve())
    (tmp_path / "other").write_text("#!/bin/sh\n")
    (tmp_path / "other").chmod(0o755)
    with pytest.raises(SystemExit, match="not found on PATH"):
        lcr.resolve_bin("other")


def _agent_with_temperature(tmp_path):
    ref = tmp_path / "agent" / "env_reference.py"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text('EnvVar("LLM_TEMPERATURE", "llm", "value", "", "llm_temperature", "x"),\n')


class EnvCapturingInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        import os
        self.seen = os.environ.get("LLM_TEMPERATURE")
        return super().__call__(cmd, cwd, timeout)


def test_cmd_run_temperature_sets_env_and_records_it(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    _agent_with_temperature(tmp_path)
    wt = make_worktree(tmp_path)
    inv = EnvCapturingInvoke(["ok"])
    assert lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-temperature", "0"]), invoke=inv) == 0
    assert inv.seen == "0"
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert doc["protocol"]["llm_temperature"] == 0.0
    assert doc["pins"]["llm_temperature"] == "0"


def test_cmd_run_temperature_overrides_agent_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    _agent_with_temperature(tmp_path)
    (tmp_path / ".env").write_text("LLM_TEMPERATURE=0.7\n")
    wt = make_worktree(tmp_path)
    inv = EnvCapturingInvoke(["ok"])
    lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-temperature", "0"]), invoke=inv)
    assert inv.seen == "0"
    assert json.loads((tmp_path / "r" / "run.json").read_text())["pins"]["llm_temperature"] == "0"


def test_cmd_run_temperature_refused_without_agent_support(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    wt = make_worktree(tmp_path)
    with pytest.raises(SystemExit, match="no LLM_TEMPERATURE setting"):
        lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-temperature", "0"]), invoke=FakeInvoke([]))
    assert not (tmp_path / "r").exists()


@pytest.mark.parametrize("raw", ["-0.5", "nan", "inf"])
def test_cmd_run_temperature_rejects_invalid(tmp_path, monkeypatch, raw):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    _agent_with_temperature(tmp_path)
    wt = make_worktree(tmp_path)
    with pytest.raises(SystemExit, match="finite number"):
        lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-temperature", raw]), invoke=FakeInvoke([]))


def test_cmd_run_without_temperature_keeps_protocol_shape(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    wt = make_worktree(tmp_path)
    inv = EnvCapturingInvoke(["ok"])
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=inv)
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert inv.seen is None
    assert "llm_temperature" not in doc["protocol"] and "llm_temperature" not in doc["pins"]


def test_cmd_run_resumes_round_recorded_without_temperature_pin(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"]))
    run_path = tmp_path / "r" / "run.json"
    before = json.loads(run_path.read_text())
    assert "llm_temperature" not in before["pins"]
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([]))
    assert json.loads(run_path.read_text())["pins"] == before["pins"]


def test_cmd_run_temperature_change_requires_new_round(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    _agent_with_temperature(tmp_path)
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-temperature", "0"]), invoke=FakeInvoke(["ok"]))
    with pytest.raises(SystemExit, match="protocol differs"):
        lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-temperature", "0.5"]), invoke=FakeInvoke([]))


def _prior_round_repo(repo, other):
    """Commit a round-2 style evidence dir with artifacts for `other` only."""
    art = repo / "evidence" / "r2" / "artifacts" / other
    art.mkdir(parents=True)
    (art / "coverage.json").write_text(json.dumps(coverage(3, 10, 4, "r2agent")))
    (repo / "evidence" / "r2" / "run.json").write_text("{}")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "round2")


def test_build_summary_prior_round_dir_comparison(tmp_path):
    repo, other = _summary_repo(tmp_path)
    _prior_round_repo(repo, other)
    rd = _round(tmp_path, [REL, other], [["ok"], ["ok"]])
    s = lcr.build_summary(rd, repo, "HEAD~2", "HEAD~1", "r1agent", label="round3",
                          prior_rounds=(("round2", "HEAD", "evidence/r2/"),))
    rows = {r["specimen"]: r for r in s["rows"]}
    assert rows[other]["round2_status"] == "measured" and rows[other]["round2"]["detected"] == 3
    assert rows[REL]["round2_status"] == "not_measured" and rows[REL]["round2"] is None
    assert rows[REL]["round3"]["detected"] == 2
    c = s["cohorts"]["round3_vs_round2_symmetric"]
    assert c["specimens"] == [other] and c["round2"]["detected"] == 3 and c["round3"]["detected"] == 2
    assert set(s["cohorts"]) == {"round3_vs_baseline_symmetric", "round3_vs_round1_symmetric",
                                 "round3_vs_round2_symmetric", "prior_not_measured_vs_baseline"}
    assert s["round3_corpus"] == {"specimens": 2, "detected": 4, "total": 20}
    assert s["round_label"] == "round3" and s["prior_rounds"][0]["round_dir"] == "evidence/r2"
    assert len(s["prior_rounds"][0]["rev"]) == 40
    assert any(i["label"] == "round2" and i["path"] == f"evidence/r2/artifacts/{other}/coverage.json"
               for i in s["inputs"])


def test_build_summary_default_label_keeps_round2_shape(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [other], [["ok"]])
    s = lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent")
    assert set(s["cohorts"]) == {"round2_vs_baseline_symmetric", "round2_vs_round1_symmetric",
                                 "prior_not_measured_vs_baseline"}
    assert "round2_corpus" in s and s["prior_rounds"] == []


@pytest.mark.parametrize("label,prior", [("round1", ()), ("baseline", ()), ("status", ()),
                                         ("round_2", ()), ("Round3", ()),
                                         ("round3", (("baseline", "HEAD", "d"),)),
                                         ("round3", (("status", "HEAD", "d"),)),
                                         ("round2", (("round2", "HEAD", "d"),)),
                                         ("round3", (("round2", "HEAD", "d"), ("round2", "HEAD", "e")))])
def test_build_summary_rejects_colliding_labels(tmp_path, label, prior):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [other], [["ok"]])
    with pytest.raises(SystemExit, match="collide"):
        lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent", label=label, prior_rounds=prior)


def test_build_summary_rejects_prior_round_dir_missing_at_rev(tmp_path):
    repo, other = _summary_repo(tmp_path)
    _prior_round_repo(repo, other)
    rd = _round(tmp_path, [other], [["ok"]])
    with pytest.raises(SystemExit, match="not a round evidence directory"):
        lcr.build_summary(rd, repo, "HEAD~2", "HEAD~1", "r1agent", label="round3",
                          prior_rounds=(("round2", "HEAD", "evidence/typo"),))
    with pytest.raises(SystemExit, match="not a round evidence directory"):
        lcr.build_summary(rd, repo, "HEAD~2", "HEAD~1", "r1agent", label="round3",
                          prior_rounds=(("round2", "HEAD~1", "evidence/r2"),))


def test_build_summary_rejects_unresolvable_prior_round_rev(tmp_path):
    repo, other = _summary_repo(tmp_path)
    rd = _round(tmp_path, [other], [["ok"]])
    with pytest.raises(SystemExit):
        lcr.build_summary(rd, repo, "HEAD~1", "HEAD", "r1agent", label="round3",
                          prior_rounds=(("round2", "no-such-rev", "d"),))


@pytest.mark.parametrize("spec,expected", [("round2=abc:docs/x", ("round2", "abc", "docs/x")),
                                           ("r=a^:d:e", ("r", "a^", "d:e"))])
def test_parse_prior_round(spec, expected):
    assert lcr.parse_prior_round(spec) == expected


@pytest.mark.parametrize("spec", ["round2", "round2=abc", "=abc:d", "round2=:d", "round2=abc:"])
def test_parse_prior_round_rejects_malformed(spec):
    with pytest.raises(SystemExit, match="LABEL=REV:ROUND_DIR"):
        lcr.parse_prior_round(spec)


# --- LLM provenance capture protocol -------------------------------------------


def test_cmd_run_new_round_defaults_to_provenance_capture(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    assert lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"])) == 0
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert doc["protocol"]["llm_provenance_capture"] is True
    assert "llm_provenance_schema_version" not in doc["protocol"]
    assert "--llm-provenance" in doc["protocol"]["command"]
    assert "--llm-provenance-schema-version" not in doc["protocol"]["command"]
    artifact = tmp_path / "r" / "artifacts" / REL
    assert (artifact / lcr.LLM_PROVENANCE_JSON_SIDECAR).is_file()
    assert (artifact / lcr.LLM_PROVENANCE_MARKDOWN_SIDECAR).is_file()
    assert (artifact / "fixed" / lcr.LLM_PROVENANCE_JSON_SIDECAR).is_file()
    assert (artifact / "fixed" / lcr.LLM_PROVENANCE_MARKDOWN_SIDECAR).is_file()
    binding = json.loads((artifact / "coverage.json").read_text())["llm_provenance"]
    assert binding["schema"] == lcr.LLM_PROVENANCE_BINDING_SCHEMA
    assert len(binding["artifacts"]) == 4
    assert "operational provenance only" in binding["evidence_boundary"]


def test_runner_command_schema_v2_includes_explicit_version():
    cmd = lcr.runner_command(REL, "/bin/echo", "agent", "mumei", 10,
                             llm_provenance=True, llm_provenance_schema_version=2)
    assert "--llm-provenance" in cmd
    index = cmd.index("--llm-provenance-schema-version")
    assert cmd[index + 1] == "2"


def test_runner_command_rejects_invalid_schema_version_type():
    for value in (True, 1.0, "2", 0, 3, None):
        with pytest.raises(ValueError, match="unsupported LLM provenance schema version"):
            lcr.runner_command(REL, "/bin/echo", "agent", "mumei", 10,
                               llm_provenance=True, llm_provenance_schema_version=value)


def test_runner_command_schema_v1_omits_version_for_backward_compatibility():
    cmd = lcr.runner_command(REL, "/bin/echo", "agent", "mumei", 10,
                             llm_provenance=True, llm_provenance_schema_version=1)
    assert "--llm-provenance" in cmd
    assert "--llm-provenance-schema-version" not in cmd


def _worktree_with_schema_v2_runner(worktree):
    runner = worktree / "scripts" / "run_specimen_audits.py"
    runner.parent.mkdir(parents=True, exist_ok=True)
    runner.write_text('"--llm-provenance-schema-version"\n'
                      '"mumei-demo.lane-c-llm-provenance-binding/v1"\n'
                      '"mumei-agent.llm-provenance/v2"\n')


def test_cmd_run_explicit_schema_v1_records_key_without_command_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    args = _run_args(tmp_path, wt, ["--llm-provenance-schema-version", "1"])
    assert lcr.cmd_run(args, invoke=FakeInvoke(["ok"])) == 0
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert doc["protocol"]["llm_provenance_schema_version"] == 1
    assert "--llm-provenance-schema-version" not in doc["protocol"]["command"]
    assert lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([])) == 0


def test_worktree_schema_support_rejects_non_plain_int_version(tmp_path):
    wt = make_worktree(tmp_path)
    _worktree_with_schema_v2_runner(wt)
    assert lcr.worktree_supports_llm_provenance_schema(wt, 2) is True
    assert lcr.worktree_supports_llm_provenance_schema(wt, True) is False
    assert lcr.worktree_supports_llm_provenance_schema(wt, "2") is False


def test_cmd_run_schema_v2_records_protocol_and_v1_binding(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    _worktree_with_schema_v2_runner(wt)
    args = _run_args(tmp_path, wt, ["--llm-provenance-schema-version", "2"])
    _agent_with_provenance_v2(tmp_path)
    assert lcr.cmd_run(args, invoke=FakeInvoke(["ok"])) == 0
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert doc["protocol"]["llm_provenance_capture"] is True
    assert doc["protocol"]["llm_provenance_schema_version"] == 2
    assert "--llm-provenance-schema-version 2" in doc["protocol"]["command"]
    artifact = tmp_path / "r" / "artifacts" / REL
    cov = json.loads((artifact / "coverage.json").read_text())
    binding = cov["llm_provenance"]
    assert binding["schema"] == "mumei-demo.lane-c-llm-provenance-binding/v1"
    assert binding["capture_schema"] == "mumei-agent.llm-provenance/v2"
    assert cov["meta"]["llm_provenance_capture_schema"] == "mumei-agent.llm-provenance/v2"


def test_cmd_run_schema_v2_refused_without_worktree_runner_support(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    args = _run_args(tmp_path, wt, ["--llm-provenance-schema-version", "2"])
    inv = FakeInvoke(["ok"])
    with pytest.raises(SystemExit, match="mumei-demo runner lacks LLM provenance schema v2 support"):
        lcr.cmd_run(args, invoke=inv)
    assert inv.calls == 0


def test_cmd_run_schema_v2_refused_without_agent_support(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    _worktree_with_schema_v2_runner(wt)
    args = _run_args(tmp_path, wt, ["--llm-provenance-schema-version", "2"])
    inv = FakeInvoke(["ok"])
    with pytest.raises(SystemExit, match="lacks LLM provenance schema v2 support"):
        lcr.cmd_run(args, invoke=inv)
    assert inv.calls == 0


def test_cmd_run_schema_version_requires_provenance_capture(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    args = _run_args(tmp_path, wt, ["--no-llm-provenance", "--llm-provenance-schema-version", "2"])
    with pytest.raises(SystemExit, match="requires provenance capture"):
        lcr.cmd_run(args, invoke=FakeInvoke(["ok"]))


def test_cmd_run_schema_v2_change_requires_new_round(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    _worktree_with_schema_v2_runner(wt)
    args = _run_args(tmp_path, wt, ["--llm-provenance-schema-version", "2"])
    _agent_with_provenance_v2(tmp_path)
    lcr.cmd_run(args, invoke=FakeInvoke(["ok"]))
    with pytest.raises(SystemExit, match="protocol differs"):
        lcr.cmd_run(_run_args(tmp_path, wt, ["--llm-provenance-schema-version", "1"]), invoke=FakeInvoke([]))


def test_cmd_run_resumes_schema_v2_round_without_repeating_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    _worktree_with_schema_v2_runner(wt)
    args = _run_args(tmp_path, wt, ["--llm-provenance-schema-version", "2"])
    _agent_with_provenance_v2(tmp_path)
    lcr.cmd_run(args, invoke=FakeInvoke(["ok"]))
    assert lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([])) == 0
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert doc["protocol"]["llm_provenance_schema_version"] == 2
    assert len(doc["resumed_at"]) == 1


def test_cmd_run_explicit_no_provenance_keeps_precapture_shape(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    assert lcr.cmd_run(_run_args(tmp_path, wt, ["--no-llm-provenance"]), invoke=FakeInvoke(["ok"])) == 0
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert doc["protocol"]["llm_provenance_capture"] is False
    assert "--llm-provenance" not in doc["protocol"]["command"]
    artifact = tmp_path / "r" / "artifacts" / REL
    assert not (artifact / lcr.LLM_PROVENANCE_JSON_SIDECAR).exists()
    assert "llm_provenance" not in json.loads((artifact / "coverage.json").read_text())


def test_cmd_run_provenance_refused_without_agent_support(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    args = _run_args(tmp_path, wt)
    (tmp_path / "agent" / "audit.py").unlink()
    inv = FakeInvoke(["ok"])
    with pytest.raises(SystemExit, match="lacks LLM provenance schema v1 support"):
        lcr.cmd_run(args, invoke=inv)
    assert inv.calls == 0


def test_cmd_run_resumes_precapture_round_without_agent_support(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt, ["--no-llm-provenance"]), invoke=FakeInvoke(["ok"]))
    run_path = tmp_path / "r" / "run.json"
    before = json.loads(run_path.read_text())
    del before["protocol"]["llm_provenance_capture"]  # pre-capture round shape
    run_path.write_text(json.dumps(before))
    (tmp_path / "agent" / "audit.py").unlink()
    assert lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke([])) == 0
    doc = json.loads((tmp_path / "r" / "run.json").read_text())
    assert "llm_provenance_capture" not in doc["protocol"]


def test_cmd_run_disabling_recorded_provenance_requires_new_round(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    wt = make_worktree(tmp_path)
    lcr.cmd_run(_run_args(tmp_path, wt), invoke=FakeInvoke(["ok"]))
    with pytest.raises(SystemExit, match="protocol differs"):
        lcr.cmd_run(_run_args(tmp_path, wt, ["--no-llm-provenance"]), invoke=FakeInvoke([]))


class TamperedProvenanceInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        rc, stdout, stderr = super().__call__(cmd, cwd, timeout)
        if rc == 0 and self.calls == 1:
            out_dir = Path(cwd) / cmd[-1] / "audit" / "with-llm"
            sidecar = out_dir / lcr.LLM_PROVENANCE_JSON_SIDECAR
            sidecar.write_text(sidecar.read_text().replace("run-audit-json", "run-audit-json-tampered"))
        return rc, stdout, stderr


def test_provenance_digest_mismatch_is_a_failed_attempt(tmp_path):
    inv = TamperedProvenanceInvoke(["ok", "ok"])
    res, rd, _ = run_one(tmp_path, inv, cmd=["py", "--llm-provenance", REL])
    assert res == {"specimen": REL, "status": "measured", "attempts": 2}
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert rows[0]["outcome"] == "failed"
    assert "coverage binding sha256 mismatch" in rows[0]["failure_signature"]
    assert rows[1]["outcome"] == "success"


class MissingProvenanceBindingInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        rc, stdout, stderr = super().__call__(cmd, cwd, timeout)
        if rc == 0 and self.calls == 1:
            out_dir = Path(cwd) / cmd[-1] / "audit" / "with-llm"
            coverage_path = out_dir / "coverage.json"
            cov = json.loads(coverage_path.read_text())
            del cov["llm_provenance"]
            coverage_path.write_text(json.dumps(cov))
        return rc, stdout, stderr


def test_missing_provenance_coverage_binding_is_a_failed_attempt(tmp_path):
    res, rd, _ = run_one(tmp_path, MissingProvenanceBindingInvoke(["ok", "ok"]),
                          cmd=["py", "--llm-provenance", REL])
    assert res["status"] == "measured" and res["attempts"] == 2
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert "lacks an exact provenance binding" in rows[0]["failure_signature"]


class ExtraProvenanceSidecarInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        rc, stdout, stderr = super().__call__(cmd, cwd, timeout)
        if rc == 0 and self.calls == 1:
            out_dir = Path(cwd) / cmd[-1] / "audit" / "with-llm"
            (out_dir / "nested").mkdir()
            (out_dir / "nested" / lcr.LLM_PROVENANCE_JSON_SIDECAR).write_text(provenance_sidecar("run-extra"))
        return rc, stdout, stderr


def test_unbound_extra_provenance_sidecar_is_a_failed_attempt(tmp_path):
    res, rd, _ = run_one(tmp_path, ExtraProvenanceSidecarInvoke(["ok", "ok"]),
                         cmd=["py", "--llm-provenance", REL])
    assert res["status"] == "measured" and res["attempts"] == 2
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert "unbound provenance sidecar" in rows[0]["failure_signature"]


class ZeroEventProvenanceInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        rc, stdout, stderr = super().__call__(cmd, cwd, timeout)
        if rc == 0 and self.calls == 1:
            out_dir = Path(cwd) / cmd[-1] / "audit" / "with-llm"
            sidecar = out_dir / lcr.LLM_PROVENANCE_JSON_SIDECAR
            sidecar.write_text(provenance_sidecar("run-audit-json", event_count=0))
            coverage_path = out_dir / "coverage.json"
            cov = json.loads(coverage_path.read_text())
            row = next(row for row in cov["llm_provenance"]["artifacts"] if row["output"] == "audit.json")
            data = sidecar.read_bytes()
            row["sha256"] = lcr.sha256_bytes(data)
            row["bytes"] = len(data)
            row["event_count"] = 0
            coverage_path.write_text(json.dumps(cov))
        return rc, stdout, stderr


def test_zero_event_json_capture_is_not_accepted_as_measured(tmp_path):
    res, rd, _ = run_one(tmp_path, ZeroEventProvenanceInvoke(["ok", "ok"]),
                         cmd=["py", "--llm-provenance", REL])
    assert res["status"] == "measured" and res["attempts"] == 2
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert rows[0]["outcome"] == "failed"
    assert "capture count below usage-reporting LLM calls" in rows[0]["failure_signature"]
    assert rows[1]["outcome"] == "success"


class NoSuccessEventProvenanceInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        rc, stdout, stderr = super().__call__(cmd, cwd, timeout)
        if rc == 0 and self.calls == 1:
            out_dir = Path(cwd) / cmd[-1] / "audit" / "with-llm"
            sidecar = out_dir / lcr.LLM_PROVENANCE_JSON_SIDECAR
            rows = [json.loads(line) for line in sidecar.read_text().splitlines()]
            for row in rows[1:-1]:
                row["status"] = "error"
            sidecar.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
            coverage_path = out_dir / "coverage.json"
            cov = json.loads(coverage_path.read_text())
            row = next(row for row in cov["llm_provenance"]["artifacts"] if row["output"] == "audit.json")
            data = sidecar.read_bytes()
            row["sha256"] = lcr.sha256_bytes(data)
            row["bytes"] = len(data)
            coverage_path.write_text(json.dumps(cov))
        return rc, stdout, stderr


def test_error_only_json_capture_is_not_accepted_as_measured(tmp_path):
    res, rd, _ = run_one(tmp_path, NoSuccessEventProvenanceInvoke(["ok", "ok"]),
                         cmd=["py", "--llm-provenance", REL])
    rows = lcr.load_attempts(rd / "invocations" / REL / "attempts.jsonl")
    assert res["status"] == "measured" and res["attempts"] == 2
    assert "no successful captured LLM event" in rows[0]["failure_signature"]


class SecretProvenanceInvoke(FakeInvoke):
    def __call__(self, cmd, cwd, timeout):
        rc, stdout, stderr = super().__call__(cmd, cwd, timeout)
        if rc == 0:
            out_dir = Path(cwd) / cmd[-1] / "audit" / "with-llm"
            coverage_path = out_dir / "coverage.json"
            cov = json.loads(coverage_path.read_text())
            for row in cov["llm_provenance"]["artifacts"]:
                path = out_dir / row["path"]
                text = path.read_text().replace(row["run_id"], SECRET)
                path.write_text(text)
                data = path.read_bytes()
                row["run_id"] = SECRET
                row["sha256"] = lcr.sha256_bytes(data)
                row["bytes"] = len(data)
            coverage_path.write_text(json.dumps(cov))
        return rc, stdout, stderr


def test_provenance_sidecars_are_secret_scanned_before_vendoring(tmp_path):
    with pytest.raises(SystemExit, match="provider key value"):
        run_one(tmp_path, SecretProvenanceInvoke(["ok"]), cmd=["py", "--llm-provenance", REL])
    rd = tmp_path / "round"
    assert not (rd / "artifacts" / REL).exists()
    for path in rd.rglob("*"):
        if path.is_file():
            assert SECRET not in path.read_text(errors="ignore")


def test_lane_provenance_rejects_non_object_coverage_json(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "coverage.json").write_text("[]\n")
    assert lcr.llm_provenance_artifact_problems(out) == ["coverage.json lacks an exact provenance binding"]


def test_lane_provenance_cross_check_uses_agent_validator(tmp_path):
    out = tmp_path / "out"
    (out / "fixed").mkdir(parents=True)
    cov = coverage()
    cov["meta"]["llm_provenance_capture"] = True
    cov["llm_provenance"] = write_provenance_tree(out)
    (out / "coverage.json").write_text(json.dumps(cov))
    agent_repo = tmp_path / "agent-repo"
    validator = agent_repo / "agent" / "llm_provenance.py"
    validator.parent.mkdir(parents=True)
    validator.write_text('def validate_jsonl_bytes(data):\n    return ["authoritative rejection"]\n')
    problems = lcr.llm_provenance_artifact_problems(out, agent_repo)
    assert any("authoritative rejection" in problem for problem in problems)


def test_lane_provenance_accepts_real_mumei_agent_sidecars(tmp_path):
    agent_repo = REPO_ROOT.parent / "mumei-agent"
    module_path = agent_repo / "agent" / "llm_provenance.py"
    if not module_path.is_file():
        pytest.skip("sibling mumei-agent checkout unavailable")
    module_spec = importlib.util.spec_from_file_location("real_mumei_agent_llm_provenance", module_path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)

    def real_sidecar(run_id, capture_schema=None):
        recorder = module.LLMProvenanceRecorder(run_id=run_id)
        for _ in range(2):
            recorder.record_openai_response(
                SimpleNamespace(id="gen-test", _request_id="req-test"), model="model-test")
        return "\n".join(recorder.jsonl_lines()) + "\n"

    out = tmp_path / "out"
    (out / "fixed").mkdir(parents=True)
    (out / "audit.json").write_text(json.dumps(audit(llm_calls=2)))
    (out / "fixed" / "audit.json").write_text(json.dumps(audit(("full",), llm_calls=2)))
    cov = coverage()
    cov["meta"]["llm_provenance_capture"] = True
    cov["llm_provenance"] = write_provenance_tree(out, real_sidecar)
    (out / "coverage.json").write_text(json.dumps(cov))

    assert lcr.llm_provenance_artifact_problems(out, agent_repo) == []


def test_lane_provenance_accepts_real_mumei_agent_v2_sidecars(tmp_path):
    agent_repo = REPO_ROOT.parent / "mumei-agent"
    module_path = agent_repo / "agent" / "llm_provenance.py"
    if not module_path.is_file():
        pytest.skip("sibling mumei-agent checkout unavailable")
    module_spec = importlib.util.spec_from_file_location("real_mumei_agent_llm_provenance_v2", module_path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    if not hasattr(module, "SCHEMA_V2"):
        pytest.skip("sibling mumei-agent predates schema v2")

    def real_v2_sidecar(run_id, capture_schema=None):
        recorder = module.LLMProvenanceRecorder(run_id=run_id, schema_version=2)
        for index in range(2):
            recorder.record_openai_response(
                SimpleNamespace(id=f"gen-test-{index}", _request_id=f"req-test-{index}"),
                model="model-test", response_headers={})
        return "\n".join(recorder.jsonl_lines()) + "\n"

    out = tmp_path / "out"
    (out / "fixed").mkdir(parents=True)
    (out / "audit.json").write_text(json.dumps(audit(llm_calls=2)))
    (out / "fixed" / "audit.json").write_text(json.dumps(audit(("full",), llm_calls=2)))
    cov = coverage()
    cov["meta"]["llm_provenance_capture"] = True
    cov["meta"]["llm_provenance_capture_schema"] = "mumei-agent.llm-provenance/v2"
    cov["llm_provenance"] = write_provenance_tree(
        out, real_v2_sidecar, capture_schema="mumei-agent.llm-provenance/v2")
    (out / "coverage.json").write_text(json.dumps(cov))

    assert cov["llm_provenance"]["schema"] == "mumei-demo.lane-c-llm-provenance-binding/v1"
    assert lcr.llm_provenance_artifact_problems(out, agent_repo) == []


def test_lane_provenance_rejects_v1_binding_with_v2_capture_schema(tmp_path):
    out = tmp_path / "out"
    cov = coverage()
    cov["meta"]["llm_provenance_capture"] = True
    cov["meta"]["llm_provenance_capture_schema"] = "mumei-agent.llm-provenance/v2"
    cov["llm_provenance"] = write_provenance_tree(
        out, capture_schema="mumei-agent.llm-provenance/v2")
    cov["llm_provenance"]["schema"] = lcr.LLM_PROVENANCE_BINDING_SCHEMA
    (out / "coverage.json").write_text(json.dumps(cov))

    assert lcr.llm_provenance_artifact_problems(out) == ["provenance binding capture schema mismatch"]


@pytest.mark.parametrize("meta_schema,expected", [
    (None, "coverage meta does not pin the non-v1 provenance capture schema"),
    ("mumei-agent.llm-provenance/v1", "coverage meta provenance capture schema mismatch"),
])
def test_lane_provenance_rejects_v2_metadata_schema_mismatch(tmp_path, meta_schema, expected):
    out = tmp_path / "out"
    cov = coverage()
    cov["meta"]["llm_provenance_capture"] = True
    if meta_schema is not None:
        cov["meta"]["llm_provenance_capture_schema"] = meta_schema
    cov["llm_provenance"] = write_provenance_tree(
        out, capture_schema="mumei-agent.llm-provenance/v2")
    (out / "coverage.json").write_text(json.dumps(cov))

    assert lcr.llm_provenance_artifact_problems(out) == [expected]

def test_lane_provenance_rejects_explicit_null_capture_schema_metadata_for_v1(tmp_path):
    out = tmp_path / "out"
    cov = coverage()
    cov["meta"]["llm_provenance_capture"] = True
    cov["meta"]["llm_provenance_capture_schema"] = None
    cov["llm_provenance"] = write_provenance_tree(out)
    (out / "coverage.json").write_text(json.dumps(cov))

    assert lcr.llm_provenance_artifact_problems(out) == ["coverage meta provenance capture schema mismatch"]


def test_schema_version_is_rejected_for_summarize(tmp_path, capsys):
    parser = lcr.build_parser()
    args = ["--summarize", "--round-dir", str(tmp_path / "r"), "--baseline-rev", "a",
            "--round1-rev", "b", "--round1-agent-prefix", "c", "--llm-provenance-schema-version", "2"]
    namespace = parser.parse_args(args)
    assert namespace.llm_provenance_schema_version == 2
    with pytest.raises(SystemExit) as exc:
        lcr.main(args)
    assert exc.value.code == 2
    assert "--llm-provenance-schema-version only applies to a run" in capsys.readouterr().err


def test_lane_c_provenance_binding_schema_docs_pin_versioned_boundaries():
    v0 = (REPO_ROOT / "docs" / "schemas" / "lane-c-llm-provenance-binding-v0.md").read_text(encoding="utf-8")
    v1 = (REPO_ROOT / "docs" / "schemas" / "lane-c-llm-provenance-binding-v1.md").read_text(encoding="utf-8")
    assert "`capture_schema` — exactly `mumei-agent.llm-provenance/v1`" in v0
    assert "`capture_schema` — exactly `mumei-agent.llm-provenance/v2`" in v1
    assert "`schema` — exactly `mumei-demo.lane-c-llm-provenance-binding/v1`" in v1
    assert "capture-path facts only" in v1
    assert "Neither state proves provider emission, provider non-emission" in " ".join(v1.split())
    assert "wholesale or unselected response headers" in v1
    assert "4bd93e39687621f74a34ffe72ec00b2a803249f3" in v1
    assert "never proves correctness" in v1
