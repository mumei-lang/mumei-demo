"""I2 manual terminal wizard — attack/test matrix coverage.

All fixtures are synthetic. No network, no LLM, no live measurement, no target
execution, no live witness acquisition. The wizard is a handoff-only convenience
layer: these tests prove fail-closed binding, containment, strict JSON stdout,
digest ordering, correction invalidation, pristine rejection, stdout non-leak,
Track A guard enforcement, and byte-exact canonical generation — never that any
verdict is true.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import evidence_containment as ec  # noqa: E402
import human_intake as hi  # noqa: E402
import human_intake_completion as completion  # noqa: E402
import human_intake_wizard as wiz  # noqa: E402
import release_decision_sheet as release  # noqa: E402
import starlette_positive_control_adjudication as starlette_adj  # noqa: E402
import werkzeug_positive_control_adjudication as werkzeug_adj  # noqa: E402
from test_t7c2_strict_provenance_binding import _z3_backed_cohort  # noqa: E402
from test_track_a_adjudication import _generate as generate_track_a  # noqa: E402

FIXED_NOW = "2026-01-01T00:00:00Z"
PSEUDONYM = "reviewer-hana"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(wiz, "_utcnow", lambda: FIXED_NOW)
    yield


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, obj) -> bytes:
    raw = wiz.canonical_sheet_bytes(obj)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def write_i1_json(path: Path, obj) -> bytes:
    raw = hi.canonical_bytes(obj)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def make_challenge_obj(session_id, workflow, sheet_kind, review_stage, binding, pseudonym=PSEUDONYM, prior=None, nonce=None):
    return {
        "schema": hi.CHALLENGE_SCHEMA,
        "intake_session_id": session_id,
        "workflow": workflow,
        "sheet_kind": sheet_kind,
        "review_stage": review_stage,
        "reviewer_pseudonym": pseudonym,
        "cohort_binding_sha256": binding,
        "challenge_nonce": nonce or "ab" * 16,
        "prior_stage_provenance_sha256": prior,
        "issued_at_utc": FIXED_NOW,
        "privacy_class": "private",
        "boundary": hi.BOUNDARY,
    }


def run_cli(argv, capsys, stdin_text=None, monkeypatch=None):
    if stdin_text is not None and monkeypatch is not None:
        import io

        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
    rc = wiz.main(argv)
    out = capsys.readouterr()
    return rc, out.out, out.err


def parse_stdout(out: str):
    return json.loads(out)


# ---------- T7 fixtures ----------

T7_PACKET_IDS = ["t7pkt-a", "t7pkt-b"]


def t7_packet(packet_id):
    return {
        "schema": "mumei-demo.t7c2-blinded-packet/v0",
        "packet_id": packet_id,
        "prompt": f"synthetic review prompt for {packet_id}",
    }


def t7_template(packet_ids=T7_PACKET_IDS):
    return {
        "schema": wiz.SCHEMA_T7,
        "preregistration": "docs/analysis/synthetic.md",
        "reviewer_id": "",
        "reviewer_is_independent_human": False,
        "not_packet_author_attestation": False,
        "verdicts": [
            {
                "packet_id": packet_id,
                "verdict": "",
                "duration_seconds": None,
                "rationale": "",
                "external_reference": None,
            }
            for packet_id in packet_ids
        ],
    }


# ---------- track A fixtures ----------

TRACKA_PACKET_IDS = ["tapkt-1", "tapkt-2"]


def tracka_packet(packet_id):
    return {
        "schema": "mumei-demo.track-a-oss-blinded-packet/v0",
        "packet_id": packet_id,
        "source_excerpt": f"synthetic pinned source for {packet_id}",
    }


def tracka_blinded_template(packet_ids=TRACKA_PACKET_IDS):
    return {
        "schema": wiz.SCHEMA_TRACK_A_BLINDED,
        "reviewer_id": "",
        "completion_declaration": False,
        "packets": [
            {
                "packet_id": packet_id,
                "review_duration_seconds": None,
                "defect_reports": [],
                "notes": "",
            }
            for packet_id in packet_ids
        ],
        "boundary": "synthetic blinded boundary",
    }


def tracka_unblinded_template(blinded_sha, packet_ids=TRACKA_PACKET_IDS):
    findings = {
        packet_ids[0]: [
            {
                "fingerprint": "aa" * 32,
                "message": "synthetic machine finding one",
                "evidence_tier": "verified_defect_evidence",
                "verification_basis": "z3-counterexample",
                "function_guess": "parse_one",
                "line": 10,
                "adjudication": "",
                "rationale": "",
            }
        ],
        packet_ids[1]: [
            {
                "fingerprint": "bb" * 32,
                "message": "synthetic machine finding two",
                "evidence_tier": "static_warning",
                "verification_basis": "pattern",
                "function_guess": "parse_two",
                "line": 20,
                "adjudication": "",
                "rationale": "",
            }
        ],
    }
    defects = {
        packet_ids[0]: [
            {
                "defect_id": "d-1",
                "description": "synthetic blinded defect one",
                "in_scope": True,
                "confidence": "uncertain",
                "machine_visibility": "",
                "machine_fingerprint": None,
                "rationale": "",
            }
        ],
        packet_ids[1]: [],
    }
    return {
        "schema": wiz.SCHEMA_TRACK_A_UNBLINDED,
        "reviewer_id": PSEUDONYM,
        "completion_declaration": False,
        "blinded_verdicts_sha256": blinded_sha,
        "manifest_sha256": "cc" * 32,
        "packets": [
            {
                "packet_id": packet_id,
                "machine_findings": findings[packet_id],
                "blinded_defects": defects[packet_id],
            }
            for packet_id in packet_ids
        ],
        "boundary": "synthetic unblinded boundary",
    }


def make_provenance_obj(session_id, canonical_sha, workflow="track-a", sheet_kind="blinded-verdicts", review_stage="blinded", pseudonym=PSEUDONYM):
    return {
        "schema": hi.PROVENANCE_SCHEMA,
        "intake_session_id": session_id,
        "workflow": workflow,
        "sheet_kind": sheet_kind,
        "review_stage": review_stage,
        "reviewer_pseudonym": pseudonym,
        "cohort_binding_sha256": "dd" * 32,
        "challenge_artifact_sha256": "ee" * 32,
        "answer_capture_artifact_sha256s": ["ff" * 32],
        "selected_answer_capture_sha256": "ff" * 32,
        "canonical_sheet_sha256": canonical_sha,
        "canonical_sheet_byte_count": 100,
        "validation_artifact_sha256s": ["ab" * 32],
        "attestation_capture_artifact_sha256": "cd" * 32,
        "terminal_state": "sealed",
        "terminal_at_utc": FIXED_NOW,
        "terminal_reason": "",
        "privacy_class": "private",
        "boundary": hi.BOUNDARY,
    }


# ---------- starlette fixtures ----------

STARLETTE_INPUT_TEXT_VULN = "line one\nline two\nline three\nline four\nline five\n"
STARLETTE_INPUT_TEXT_PATCH = "patched one\npatched two\npatched three\n"


def build_starlette_evidence_root(root: Path):
    """Minimal synthetic pinned evidence tree satisfying verify_input_pins and
    derive_packet_rows — two runs, one finding each, four input files."""
    rows_spec = []
    for run_side in ("vulnerable", "patched"):
        for name, text in (("formparsers.py", STARLETTE_INPUT_TEXT_VULN if run_side == "vulnerable" else STARLETTE_INPUT_TEXT_PATCH), ("requests.py", "requests line one\nrequests two\n")):
            rel = Path("inputs") / run_side / "starlette" / name
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
            rows_spec.append((run_side, name, text))
    targets = []
    for run_id, run_side in (("starlette_form_vulnerable", "vulnerable"), ("starlette_form_patched", "patched")):
        files = []
        for side, name, text in rows_spec:
            if side == run_side:
                raw = text.encode("utf-8")
                files.append({"path": f"starlette/{name}", "sha256": sha(raw), "bytes": len(raw)})
        targets.append({"run_id": run_id, "files": files})
    write_json(root / "target_manifest.json", {"schema": "synthetic-target-manifest", "targets": targets})
    write_json(root / "run_manifest.json", {"schema": "synthetic-run-manifest", "runs": list(starlette_adj.RUN_IDS)})

    def finding(run_side, index):
        return {
            "fingerprint": hashlib.sha256(f"fp-{run_side}-{index}".encode()).hexdigest(),
            "source_file": f"/pinned/inputs/{run_side}/starlette/formparsers.py",
            "line": 2,
            "category": "input-validation",
            "severity": "medium",
            "confidence": "uncertain",
            "evidence_tier": "static_warning",
            "verification_basis": "pattern",
            "triage_bucket": "unadjudicated_machine_finding",
            "message": f"synthetic finding {run_side} {index}",
        }

    vuln_finding = finding("vulnerable", 0)
    patch_finding = finding("patched", 0)
    write_json(root / "starlette_form_vulnerable.audit.json", {"schema": "synthetic-audit", "findings": [vuln_finding]})
    write_json(root / "starlette_form_patched.audit.json", {"schema": "synthetic-audit", "findings": [patch_finding]})
    write_json(
        root / "triage_verdicts.json",
        {
            "schema": "synthetic-triage",
            "rows": [
                {
                    "run_id": "starlette_form_vulnerable",
                    "finding_index": 0,
                    "fingerprint": vuln_finding["fingerprint"],
                    "bucket": "unadjudicated_machine_finding",
                    "candidate_match": True,
                },
                {
                    "run_id": "starlette_form_patched",
                    "finding_index": 0,
                    "fingerprint": patch_finding["fingerprint"],
                    "bucket": "unadjudicated_machine_finding",
                    "candidate_match": False,
                },
            ],
        },
    )
    return root


def starlette_packet_and_template(evidence_root: Path):
    packet = starlette_adj.build_packet(evidence_root)
    template = starlette_adj.build_empty_template(evidence_root)
    return packet, template


WERKZEUG_INPUT_TEXT_VULN = "multipart one\nmultipart two\nmultipart three\nmultipart four\n"
WERKZEUG_INPUT_TEXT_PATCH = "patched multipart one\npatched multipart two\n"


def build_werkzeug_evidence_root(root: Path):
    """Minimal synthetic pinned werkzeug evidence tree — nested input layout
    (inputs/<side>/werkzeug/sansio/multipart.py + formparser.py), two runs,
    one finding each. Mirrors the starlette synthetic fixture shape exactly;
    only target-specific literals differ."""
    rows_spec = []
    for run_side in ("vulnerable", "patched"):
        for rel_name, text in (
            ("sansio/multipart.py", WERKZEUG_INPUT_TEXT_VULN if run_side == "vulnerable" else WERKZEUG_INPUT_TEXT_PATCH),
            ("formparser.py", "formparser line one\nformparser two\n"),
        ):
            rel = Path("inputs") / run_side / "werkzeug" / rel_name
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
            rows_spec.append((run_side, rel_name, text))
    targets = []
    for run_id, run_side in (("werkzeug_multipart_vulnerable", "vulnerable"), ("werkzeug_multipart_patched", "patched")):
        files = []
        for side, rel_name, text in rows_spec:
            if side == run_side:
                raw = text.encode("utf-8")
                files.append({"path": f"werkzeug/{rel_name}", "sha256": sha(raw), "bytes": len(raw)})
        targets.append({"run_id": run_id, "files": files})
    write_json(root / "target_manifest.json", {"schema": "synthetic-target-manifest", "targets": targets})
    write_json(root / "run_manifest.json", {"schema": "synthetic-run-manifest", "runs": list(werkzeug_adj.RUN_IDS)})

    def finding(run_side, index):
        return {
            "fingerprint": hashlib.sha256(f"fp-wz-{run_side}-{index}".encode()).hexdigest(),
            "source_file": f"/pinned/inputs/{run_side}/werkzeug/sansio/multipart.py",
            "line": 2,
            "category": "input-validation",
            "severity": "medium",
            "confidence": "uncertain",
            "evidence_tier": "static_warning",
            "verification_basis": "pattern",
            "triage_bucket": "unadjudicated_machine_finding",
            "message": f"synthetic werkzeug finding {run_side} {index}",
        }

    vuln_finding = finding("vulnerable", 0)
    patch_finding = finding("patched", 0)
    write_json(root / "werkzeug_multipart_vulnerable.audit.json", {"schema": "synthetic-audit", "findings": [vuln_finding]})
    write_json(root / "werkzeug_multipart_patched.audit.json", {"schema": "synthetic-audit", "findings": [patch_finding]})
    write_json(
        root / "triage_verdicts.json",
        {
            "schema": "synthetic-triage",
            "rows": [
                {
                    "run_id": "werkzeug_multipart_vulnerable",
                    "finding_index": 0,
                    "fingerprint": vuln_finding["fingerprint"],
                    "bucket": "unadjudicated_machine_finding",
                    "candidate_match": True,
                },
                {
                    "run_id": "werkzeug_multipart_patched",
                    "finding_index": 0,
                    "fingerprint": patch_finding["fingerprint"],
                    "bucket": "unadjudicated_machine_finding",
                    "candidate_match": False,
                },
            ],
        },
    )
    return root


def werkzeug_packet_and_template(evidence_root: Path):
    packet = werkzeug_adj.build_packet(evidence_root)
    template = werkzeug_adj.build_empty_template(evidence_root)
    return packet, template


# ---------- session builder ----------


def setup_session(tmp_path: Path, driver_schema: str, *, with_inputs=True, release_profile=release.CURRENT_RELEASE):
    """Build template + inputs + challenge wired with the exact cohort binding.
    Returns dict of paths/objects."""
    session_dir = tmp_path / "session"
    session_dir.mkdir()
    template_path = tmp_path / "template.json"
    input_paths = []
    extra = {}

    if driver_schema == wiz.SCHEMA_T7:
        template = t7_template()
        inputs = [t7_packet(pid) for pid in T7_PACKET_IDS]
    elif driver_schema == wiz.SCHEMA_TRACK_A_BLINDED:
        template = tracka_blinded_template()
        inputs = [tracka_packet(pid) for pid in TRACKA_PACKET_IDS]
    elif driver_schema == wiz.SCHEMA_TRACK_A_UNBLINDED:
        blinded_sha = "99" * 32
        template = tracka_unblinded_template(blinded_sha)
        inputs = [tracka_packet(pid) for pid in TRACKA_PACKET_IDS]
        extra["blinded_sha"] = blinded_sha
    elif driver_schema == wiz.SCHEMA_STARLETTE:
        evidence_root = build_starlette_evidence_root(tmp_path / "evidence")
        packet, template = starlette_packet_and_template(evidence_root)
        inputs = [packet]
        extra["evidence_root"] = evidence_root
    elif driver_schema == wiz.SCHEMA_WERKZEUG:
        evidence_root = build_werkzeug_evidence_root(tmp_path / "evidence")
        packet, template = werkzeug_packet_and_template(evidence_root)
        inputs = [packet]
        extra["evidence_root"] = evidence_root
    elif driver_schema == wiz.SCHEMA_RELEASE:
        packet = release.build_packet({
            "target_repos": [{"repo": "mumei-lang/mumei", "commit": "1" * 40}],
            "automated_evidence": [{
                "task_id": "fixture", "repo": "mumei-lang/mumei", "commit": "1" * 40,
                "path": "fixture.json", "sha256": "2" * 64,
            }],
            "additional_prerequisites": [{"id": "external-check", "description": "Fixture external check"}],
        }, release=release_profile)
        template = release.draft_sheet(release.canonical_bytes(packet))
        inputs = [packet]
    else:
        raise AssertionError(driver_schema)

    template_raw = write_json(template_path, template)
    template_sha = sha(template_raw)
    input_sha256s = []
    for index, obj in enumerate(inputs):
        path = tmp_path / f"input-{index}.json"
        raw = write_json(path, obj)
        input_paths.append(path)
        input_sha256s.append(sha(raw))

    driver = wiz.DRIVERS[driver_schema]
    binding = wiz.cohort_binding_digest(driver, template_sha, input_sha256s)

    session_id = hashlib.sha256(f"session-{driver_schema}-{tmp_path}".encode()).hexdigest()[:32]
    prior_sha = None
    if driver_schema == wiz.SCHEMA_TRACK_A_UNBLINDED:
        prior_dir = tmp_path / "prior-session"
        prior_dir.mkdir()
        prior_session_id = hashlib.sha256(b"prior-session").hexdigest()[:32]
        provenance = make_provenance_obj(prior_session_id, extra["blinded_sha"])
        prov_raw = write_i1_json(prior_dir / "provenance.json", provenance)
        prior_sha = sha(prov_raw)
        prior_challenge = make_challenge_obj(
            prior_session_id, "track-a", "blinded-verdicts", "blinded", "dd" * 32,
        )
        write_i1_json(prior_dir / "challenge.json", prior_challenge)
        extra["prior_dir"] = prior_dir

    challenge = make_challenge_obj(
        session_id, driver["workflow"], driver["sheet_kind"], driver["review_stage"], binding, prior=prior_sha,
    )
    write_i1_json(session_dir / "challenge.json", challenge)

    return {
        "session_dir": session_dir,
        "template_path": template_path,
        "input_paths": input_paths,
        "template": template,
        "inputs": inputs,
        "binding": binding,
        "driver": driver,
        **extra,
    }


def cli_base(fixture) -> list[str]:
    argv = ["--session-dir", str(fixture["session_dir"]), "--template", str(fixture["template_path"])]
    for path in fixture["input_paths"]:
        argv += ["--input-artifact", str(path)]
    if "prior_dir" in fixture:
        argv += ["--prior-session-dir", str(fixture["prior_dir"])]
    if "evidence_root" in fixture:
        argv += ["--evidence-root", str(fixture["evidence_root"])]
    return argv


def start_session(fixture, capsys) -> tuple[int, str]:
    rc, out, _err = run_cli(["start"] + cli_base(fixture), capsys)
    return rc, out


def answer(fixture, capsys, question_id, literal):
    return run_cli(["answer"] + cli_base(fixture) + ["--question-id", question_id, f"--literal={literal}"], capsys)


def fill_t7_answers(fixture, capsys, verdict="approve_spec_change", rationale="synthetic human rationale"):
    """Drive the full T7 golden sequence through the answer command."""
    assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
    for index in range(len(fixture["template"]["verdicts"])):
        assert answer(fixture, capsys, f"verdicts.{index}.#row_action", "answer_row")[0] == 0
        assert answer(fixture, capsys, f"verdicts.{index}.verdict", verdict)[0] == 0
        assert answer(fixture, capsys, f"verdicts.{index}.duration_seconds", "120")[0] == 0
        assert answer(fixture, capsys, f"verdicts.{index}.rationale", rationale)[0] == 0
        assert answer(fixture, capsys, f"verdicts.{index}.#external_reference_present", "false")[0] == 0
    assert answer(fixture, capsys, "sheet.reviewer_is_independent_human", "true")[0] == 0
    assert answer(fixture, capsys, "sheet.not_packet_author_attestation", "true")[0] == 0


def fill_tracka_blinded_answers(fixture, capsys, reviewer=PSEUDONYM):
    assert answer(fixture, capsys, "sheet.reviewer_id", reviewer)[0] == 0
    for index in range(len(fixture["template"]["packets"])):
        assert answer(fixture, capsys, f"packets.{index}.review_duration_seconds", "300")[0] == 0
        assert answer(fixture, capsys, f"packets.{index}.notes", "synthetic notes")[0] == 0
        assert answer(fixture, capsys, f"packets.{index}.#defect_count", "1")[0] == 0
        base = f"packets.{index}.defect_reports.0"
        assert answer(fixture, capsys, f"{base}.defect_id", f"defect-{index}")[0] == 0
        assert answer(fixture, capsys, f"{base}.description", "synthetic defect description")[0] == 0
        assert answer(fixture, capsys, f"{base}.in_scope", "true")[0] == 0
        assert answer(fixture, capsys, f"{base}.confidence", "uncertain")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_function", "false")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_line_start", "true")[0] == 0
        assert answer(fixture, capsys, f"{base}.line_start", "5")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_line_end", "true")[0] == 0
        assert answer(fixture, capsys, f"{base}.line_end", "9")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_severity", "false")[0] == 0
    assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0


def fill_tracka_unblinded_answers(fixture, capsys):
    for index, packet in enumerate(fixture["template"]["packets"]):
        for finding_index in range(len(packet["machine_findings"])):
            base = f"packets.{index}.machine_findings.{finding_index}"
            assert answer(fixture, capsys, f"{base}.adjudication", "uncertain")[0] == 0
            assert answer(fixture, capsys, f"{base}.rationale", "synthetic adjudication rationale")[0] == 0
        for defect_index in range(len(packet["blinded_defects"])):
            base = f"packets.{index}.blinded_defects.{defect_index}"
            assert answer(fixture, capsys, f"{base}.machine_visibility", "machine_missed")[0] == 0
            assert answer(fixture, capsys, f"{base}.rationale", "synthetic visibility rationale")[0] == 0
    assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0


def fill_starlette_answers(fixture, capsys, decision="positive_control_true_positive"):
    rows = fixture["template"]["rows"]
    for index, row in enumerate(rows):
        use_decision = decision if row["row_id"].endswith("/0") and index == 0 else "pending"
        assert answer(fixture, capsys, f"rows.{index}.decision", use_decision)[0] == 0
        rationale = "synthetic row rationale" if use_decision != "pending" else ""
        lines = "[1, 2]" if use_decision != "pending" else "[]"
        assert answer(fixture, capsys, f"rows.{index}.rationale", rationale)[0] == 0
        assert answer(fixture, capsys, f"rows.{index}.source_lines", lines)[0] == 0
    assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
    assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
    assert answer(fixture, capsys, "sheet.independence_declarations.not_machine_output_producer", "true")[0] == 0
    assert answer(fixture, capsys, "sheet.independence_declarations.not_target_selector", "true")[0] == 0
    assert answer(fixture, capsys, "sheet.independence_declarations.not_audit_implementation_author", "true")[0] == 0


def fill_werkzeug_answers(fixture, capsys, decision="positive_control_true_positive"):
    rows = fixture["template"]["rows"]
    for index, row in enumerate(rows):
        use_decision = decision if index == 0 else "pending"
        assert answer(fixture, capsys, f"rows.{index}.decision", use_decision)[0] == 0
        rationale = "synthetic row rationale" if use_decision != "pending" else ""
        lines = "[1, 2]" if use_decision != "pending" else "[]"
        assert answer(fixture, capsys, f"rows.{index}.rationale", rationale)[0] == 0
        assert answer(fixture, capsys, f"rows.{index}.source_lines", lines)[0] == 0
    assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
    assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
    assert answer(fixture, capsys, "sheet.independence_declarations.not_machine_output_producer", "true")[0] == 0
    assert answer(fixture, capsys, "sheet.independence_declarations.not_target_selector", "true")[0] == 0
    assert answer(fixture, capsys, "sheet.independence_declarations.not_audit_implementation_author", "true")[0] == 0


def finish_session(fixture, capsys):
    return run_cli(["finish"] + cli_base(fixture), capsys)


def _completion(fixture, capsys, command, *opts, source="private-file", rc=0):
    base = cli_base({key: value for key, value in fixture.items() if key != "prior_dir"})
    actual_rc = completion.main([command, *base, "--channel", source, *map(str, opts)])
    captured = capsys.readouterr()
    assert not captured.err
    result = json.loads(captured.out)
    assert actual_rc == rc, result
    return result


def _completion_roundtrip(fixture, capsys, source, *, validator_opts=(), check_fake=False):
    session = fixture["session_dir"]
    assert finish_session(fixture, capsys)[0] == 0
    draft = (session / wiz.DRAFT_FILENAME).read_bytes()
    _completion(fixture, capsys, "export")
    transcript = session / "wizard-answer-transcript.json"
    if source.startswith("github-"):
        transcript = session / "api-answer.json"
        write_json(transcript, {"body": (session / "wizard-answer-transcript.json").read_text(), "id": 1})
    if source in ("devin-chat", "ai-agent-relay"):
        validator_opts = (*validator_opts, "--mediator-identity", "test-relay")
    prepared = _completion(fixture, capsys, "prepare", "--transcript", transcript, *validator_opts, source=source)
    assert prepared["status"] == "digest_presented"
    assert prepared["sheet_sha256"] == sha(draft)
    assert prepared["validation_outcome"] == "valid"
    assert (session / completion.SHEET).read_bytes() == draft
    assert completion._i1(session, "status")["state"] == "VALIDATION_RECORDED"
    statement = prepared["statement_format"].replace("<reviewer|adjudicator>", "reviewer").replace(
        "<declared|not-declared>", "not-declared",
    )
    statement_path = session / "respondent-statement"
    opts = ["--answer-capture-index", prepared["answer_capture_index"], "--validation-index", prepared["validation_index"],
            "--statement-file", statement_path, *validator_opts]
    if check_fake:
        statement_path.write_text(statement.replace(prepared["validation_sha256"], "a" * 64))
        refused = _completion(fixture, capsys, "attest", *opts, source=source, rc=1)
        assert "does not match the presented" in refused["reason"]
        assert not (session / completion.ATTESTATION).exists()
        fake = session / "fake-report.json"
        write_json(fake, {"outcome": "valid", "problems": []})
        fake_validation = completion._i1(
            session, "record-validation", "--sheet", completion.SHEET,
            "--validator-report", str(fake), "--validator-name", "arbitrary",
        )
        statement_path.write_text(statement)
        refused = _completion(
            fixture, capsys, "attest", *opts, "--validation-index", fake_validation["validation_index"],
            source=source, rc=1,
        )
        assert "does not match the fixed validator" in refused["reason"]
        assert not (session / "provenance.json").exists()
    if source.startswith("github-"):
        write_json(statement_path, {"body": statement, "id": 2})
    else:
        statement_path.write_text(statement + "\n")
    sealed = _completion(fixture, capsys, "attest", *opts, source=source)
    assert sealed["status"] == "sealed"
    assert (session / "sealed-sheet.json").read_bytes() == draft
    assert completion.provenance.verify_sheet_provenance(sheet_bytes=draft, session_dir=session)["verdict"] == "bound"
    assert completion._i1(session, "status")["state"] == "SEALED"
    attestation = json.loads((session / completion.ATTESTATION).read_text())
    assert attestation["self_declared_independence"] == "not-declared"
    assert attestation["validation_sha256"] == prepared["validation_sha256"]
    for artifact in (sealed, attestation, json.loads((session / "provenance.json").read_text())):
        assert not {"approval_mode", "human_approved", "production_accepted", "production_acceptance", "apply_production"} & artifact.keys()
    return draft


@pytest.mark.parametrize("schema,fill", [
    (wiz.SCHEMA_STARLETTE, fill_starlette_answers), (wiz.SCHEMA_WERKZEUG, fill_werkzeug_answers),
])
def test_completion_cross_channel_same_bytes(tmp_path, capsys, schema, fill):
    sheets = []
    for source in ("manual-terminal", "ai-agent-relay", "devin-chat", "github-issue-comment", "github-pr-comment"):
        root = tmp_path / source
        root.mkdir()
        fixture = setup_session(root, schema)
        assert start_session(fixture, capsys)[0] == 0
        fill(fixture, capsys)
        sheets.append(_completion_roundtrip(fixture, capsys, source, check_fake=source == "manual-terminal"))
    assert all(sheet == sheets[0] for sheet in sheets)


def _release_answers(fixture, overall, first):
    answers = {"maintainer": PSEUDONYM}
    for index, row in enumerate(fixture["template"]["prerequisites"]):
        answers[f"{row['id']}.decision"] = first if index == 0 else "accept"
        answers[f"{row['id']}.reason"] = "Fixture rationale — explicitly unresolved."
    answers.update({"overall.decision": overall, "overall.reason": "Fixture release rationale."})
    return answers


@pytest.mark.parametrize(("overall", "first"), [("go", "accept"), ("defer", "defer")])
def test_release_intake_is_byte_equal_and_never_confers_authority(tmp_path, capsys, overall, first):
    root = tmp_path / "terminal"
    root.mkdir()
    fixture = setup_session(root, wiz.SCHEMA_RELEASE)
    binding_rc, binding_out, _ = run_cli([
        "binding-digest", "--template", str(fixture["template_path"]), "--input-artifact", str(fixture["input_paths"][0]),
    ], capsys)
    assert binding_rc == 0
    assert json.loads(binding_out)["cohort_binding_sha256"] == fixture["binding"]
    assert start_session(fixture, capsys)[0] == 0
    answers = _release_answers(fixture, overall, first)
    for qid, literal in answers.items():
        rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
        assert rc == 0 and json.loads(out)["question_id"] == qid
        assert answer(fixture, capsys, qid, literal)[0] == 0
    expected = _completion_roundtrip(fixture, capsys, "manual-terminal", check_fake=True)
    packet_raw = fixture["input_paths"][0].read_bytes()
    release.validate_sheet(packet_raw, expected)
    assert json.loads(expected)["boundary"] == release.BOUNDARY

    for source in ("private-file", "ai-agent-relay", "devin-chat", "github-issue-comment", "github-pr-comment"):
        root = tmp_path / source
        root.mkdir()
        fixture = setup_session(root, wiz.SCHEMA_RELEASE)
        assert start_session(fixture, capsys)[0] == 0
        session = fixture["session_dir"]
        public = source.startswith("github-")
        confirm = ("--allow-public-release-comments",) if public else ()
        relay = ("--mediator-identity", "fixture relay") if source in ("ai-agent-relay", "devin-chat") else ()
        raw, literal_file = root / "transcript.json", root / "literal"
        opts = ()
        for qid, literal in answers.items():
            shown = _completion(fixture, capsys, "question", *opts, *confirm, source=source)
            assert shown["question"]["question_id"] == qid
            literal_file.write_text(literal + "\n")
            transcript = _completion(
                fixture, capsys, "answer", *opts, "--question-id", qid, "--answer-file", literal_file,
                *confirm, source=source,
            )
            write_json(raw, transcript)
            opts = ("--transcript", raw)
        assert _completion(fixture, capsys, "question", *opts, *confirm, source=source)["status"] == "ready_to_validate"
        transport = raw
        if public:
            transport = root / "comment.json"
            write_json(transport, {"body": raw.read_text(), "id": 1})
        prepared = _completion(
            fixture, capsys, "prepare", "--transcript", transport, *confirm, *relay, source=source,
        )
        assert prepared["status"] == "digest_presented"
        assert prepared["sheet_sha256"] == sha(expected)
        assert prepared["validation_outcome"] == "valid"
        report = json.loads((session / completion.REPORT).read_bytes())
        assert report["validator_name"] == "release_decision_sheet"
        assert report["validator_script_sha256"] == sha(Path(release.__file__).read_bytes())
        assert report["input_pins"]["release_packet_sha256"] == sha(packet_raw)
        statement = prepared["statement_format"].replace("<reviewer|adjudicator>", "reviewer").replace(
            "<declared|not-declared>", "not-declared",
        )
        if public:
            write_json(literal_file, {"body": statement, "id": 2})
        else:
            literal_file.write_text(statement)
        sealed = _completion(
            fixture, capsys, "attest", "--statement-file", literal_file,
            "--answer-capture-index", prepared["answer_capture_index"], "--validation-index", prepared["validation_index"],
            *confirm, *relay, source=source,
        )
        assert sealed["status"] == "sealed"
        assert (session / "sealed-sheet.json").read_bytes() == expected
        attestation = json.loads((session / completion.ATTESTATION).read_bytes())
        assert attestation["self_declared_role"] == "reviewer"
        assert attestation["self_declared_independence"] == "not-declared"
        assert attestation["statement"] == statement
        provenance = completion.provenance.verify_sheet_provenance(sheet_bytes=expected, session_dir=session)
        assert provenance["verdict"] == "bound" and provenance["workflow"] == hi.RELEASE_DECISION
        for artifact in (sealed, attestation, provenance, report, json.loads(expected)):
            assert not {
                "approval_mode", "human_approved", "production_accepted", "production_acceptance",
                "apply_production", "signing_authority", "release_execution",
            } & artifact.keys()


def test_release_intake_rejects_go_with_defer_before_recording_evidence(tmp_path, capsys):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE)
    assert start_session(fixture, capsys)[0] == 0
    answers = _release_answers(fixture, "go", "accept")
    answers["external-check.decision"] = "defer"
    for qid, literal in answers.items():
        if qid.startswith("overall."):
            break
        assert answer(fixture, capsys, qid, literal)[0] == 0
    rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
    assert rc == 0 and json.loads(out)["enum_values"] == ["defer"]
    assert answer(fixture, capsys, "overall.decision", "go")[0] == 1
    rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
    assert rc == 0 and json.loads(out)["question_id"] == "overall.decision"
    session = fixture["session_dir"]
    state_path = session / wiz.STATE_FILENAME
    state = json.loads(state_path.read_bytes())
    state["answers"].update({qid: {"kind": "value", "value": answers[qid]} for qid in ("overall.decision", "overall.reason")})
    write_json(state_path, state)
    rc, out, err = finish_session(fixture, capsys)
    assert rc == 1 and not err and "overall go cannot override a deferred prerequisite" in out
    first = _completion(fixture, capsys, "question")
    transcript = tmp_path / "transcript"
    doc = {
        "schema": first["schema"], "question_set_sha256": first["question_set_sha256"],
        "generated_at_utc": first["generated_at_utc"],
        "answers": [{"question_id": qid, "answer": answer_value} for qid, answer_value in answers.items()],
    }
    write_json(transcript, {**doc, "answers": doc["answers"][:-2]})
    shown = _completion(fixture, capsys, "question", "--transcript", transcript)["question"]
    assert shown["question_id"] == "overall.decision" and shown["enum_values"] == ["defer"]
    literal_file = tmp_path / "literal"
    literal_file.write_text("go\n")
    refusal = _completion(
        fixture, capsys, "answer", "--transcript", transcript,
        "--question-id", "overall.decision", "--answer-file", literal_file, rc=1,
    )
    assert "invalid answer for overall.decision" in refusal["reason"]
    write_json(transcript, doc)
    failure = _completion(fixture, capsys, "prepare", "--transcript", transcript, rc=1)
    assert "invalid answer for overall.decision" in failure["reason"]
    assert not (session / wiz.DRAFT_FILENAME).exists()
    assert not any(session.glob("completion-*"))
    assert not any(session.glob("capture-*"))
    assert not any(session.glob("validation-*"))


def test_release_wizard_reasks_overall_after_a_prerequisite_is_changed_to_defer(tmp_path, capsys):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE)
    assert start_session(fixture, capsys)[0] == 0
    for qid, literal in _release_answers(fixture, "go", "accept").items():
        assert answer(fixture, capsys, qid, literal)[0] == 0
    assert finish_session(fixture, capsys)[0] == 0
    prerequisite = "external-check"
    assert answer(fixture, capsys, f"{prerequisite}.decision", "defer")[0] == 0
    rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
    assert rc == 0 and json.loads(out)["question_id"] == "overall.decision"
    assert json.loads(out)["enum_values"] == ["defer"]
    assert answer(fixture, capsys, "overall.decision", "defer")[0] == 0
    rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
    assert rc == 0 and json.loads(out)["question_id"] == "overall.reason"


@pytest.mark.parametrize("profile", [release.CURRENT_RELEASE, release.V076_RELEASE], ids=["v077-current", "v076-historical"])
def test_release_wizard_allows_go_after_a_nonblocking_builtin_deferral(tmp_path, capsys, profile):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE, release_profile=profile)
    assert start_session(fixture, capsys)[0] == 0
    answers = _release_answers(fixture, "go", "defer")
    for qid, literal in answers.items():
        if qid.startswith("overall."):
            break
        assert answer(fixture, capsys, qid, literal)[0] == 0
    rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
    question = json.loads(out)
    assert rc == 0 and question["question_id"] == "overall.decision"
    assert question["enum_values"] == ["go", "defer"]
    assert answer(fixture, capsys, "overall.decision", "go")[0] == 0



def test_release_wizard_keeps_legacy_v075_deferrals_blocking(tmp_path, capsys):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE, release_profile=release.LEGACY_RELEASE)
    assert start_session(fixture, capsys)[0] == 0
    answers = _release_answers(fixture, "go", "defer")
    for qid, literal in answers.items():
        if qid.startswith("overall."):
            break
        assert answer(fixture, capsys, qid, literal)[0] == 0
    rc, out, _ = run_cli(["next", *cli_base(fixture)], capsys)
    question = json.loads(out)
    assert rc == 0 and question["question_id"] == "overall.decision"
    assert question["enum_values"] == ["defer"]
    assert answer(fixture, capsys, "overall.decision", "go")[0] == 1


@pytest.mark.parametrize("field", ["maintainer", "overall", "prerequisites", "boundary", "packet_bytes", "packet_question"])
def test_release_intake_refuses_nonblank_or_unbound_template(tmp_path, capsys, field):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE)
    template = fixture["template"]
    packet_path = fixture["input_paths"][0]
    packet = fixture["inputs"][0]
    if field == "maintainer":
        template["maintainer"] = PSEUDONYM
    elif field == "overall":
        template["overall"] = {"decision": "go", "reason": "prefilled"}
    elif field == "prerequisites":
        template["prerequisites"][0]["reason"] = "prefilled"
    elif field == "boundary":
        template["boundary"] = "release authorized"
    elif field == "packet_bytes":
        packet_path.write_bytes(packet_path.read_bytes() + b" ")
    else:
        packet["questions"][0]["answer"] = PSEUDONYM
        template["packet_sha256"] = sha(write_json(packet_path, packet))
    write_json(fixture["template_path"], template)
    rc, out = start_session(fixture, capsys)
    assert rc == 1 and ("exact blank draft" in out or "invalid release packet" in out)
    assert not (fixture["session_dir"] / wiz.STATE_FILENAME).exists()


@pytest.mark.parametrize("source", ["github-issue-comment", "github-pr-comment"])
def test_release_public_paths_require_confirmation(tmp_path, capsys, source):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE)
    assert start_session(fixture, capsys)[0] == 0
    for command, opts in (
        ("question", ()), ("prepare", ("--transcript", tmp_path / "unused")),
        ("attest", ("--statement-file", tmp_path / "unused", "--answer-capture-index", 1, "--validation-index", 1)),
    ):
        result = _completion(fixture, capsys, command, *opts, source=source, rc=1)
        assert "explicit --allow-public-release-comments confirmation" in result["reason"]


def test_release_intake_binds_original_packet_bytes_and_challenge_identity(tmp_path, capsys):
    fixture = setup_session(tmp_path, wiz.SCHEMA_RELEASE)
    packet_path = fixture["input_paths"][0]
    packet_raw = json.dumps(fixture["inputs"][0], separators=(",", ":")).encode()
    packet_path.write_bytes(packet_raw)
    template_raw = write_json(fixture["template_path"], release.draft_sheet(packet_raw))
    binding = wiz.cohort_binding_digest(fixture["driver"], sha(template_raw), [sha(packet_raw)])
    root = tmp_path / "initialized-session"
    challenge = completion._i1(
        root, "init", "--workflow", "release-decision", "--sheet-kind", "release-decision",
        "--review-stage", "single-stage", "--reviewer-pseudonym", PSEUDONYM, "--cohort-binding-sha256", binding,
    )
    assert challenge["status"] == "challenge_issued"
    fixture["session_dir"] = root
    assert start_session(fixture, capsys)[0] == 0
    literal = tmp_path / "identity"
    literal.write_text("different-maintainer")
    response = _completion(fixture, capsys, "answer", "--question-id", "maintainer", "--answer-file", literal, rc=1)
    assert "does not match the challenge reviewer pseudonym" in response["reason"]
    packet_path.write_bytes(release.canonical_bytes(fixture["inputs"][0]))
    assert _completion(fixture, capsys, "question", rc=1)["status"] == "error"


@pytest.mark.parametrize("bad", [
    '{"decision_mode":"auto_provisional","approval_mode":"human_approved"}',
    '{"Decision":{"DecisionMode":"auto_provisional","HumanApproved":true}}',
    '{"weakening_detected":true,"human_approved":true}',
    '{"outcome":"valid","problems":[]}',
    '{"schema":"x","schema":"x"}',
    '{"value":NaN}', '{"value":1e999}',
])
def test_completion_non_transcript_fails_closed(tmp_path, capsys, bad):
    fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
    assert start_session(fixture, capsys)[0] == 0
    source = tmp_path / "untrusted.json"
    source.write_text(bad)
    outcome = _completion(fixture, capsys, "prepare", "--transcript", source, rc=1)
    assert outcome["status"] == "error"
    for pattern in ("capture-*", "validation-*", "completion-*", "provenance.json"):
        assert not list(fixture["session_dir"].glob(pattern))


def test_completion_question_answer_and_strict_replay(tmp_path, capsys):
    fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
    assert start_session(fixture, capsys)[0] == 0
    first = _completion(fixture, capsys, "question")
    assert first["question"]["question_id"] == "sheet.reviewer_id"
    literal = tmp_path / "literal"
    literal.write_text(PSEUDONYM + "\n")
    transcript = _completion(
        fixture, capsys, "answer", "--question-id", "sheet.reviewer_id", "--answer-file", literal,
    )
    raw = tmp_path / "transcript"
    write_json(raw, transcript)
    second = _completion(fixture, capsys, "question", "--transcript", raw)
    assert second["question"]["question_id"] == "packets.0.review_duration_seconds"
    assert second["question_set_sha256"] == first["question_set_sha256"]
    for pairs, digest, message in (
        (transcript["answers"], first["question_set_sha256"], "missing answer"),
        ([{"question_id": "unknown", "answer": PSEUDONYM}], first["question_set_sha256"], "unexpected"),
        (transcript["answers"] * 2, first["question_set_sha256"], "duplicate"),
        (transcript["answers"], "a" * 64, "question-set digest"),
        (transcript["answers"] + [{"question_id": "packets.0.review_duration_seconds", "answer": "1e999"}],
         first["question_set_sha256"], "invalid answer"),
    ):
        write_json(raw, {**transcript, "answers": pairs, "question_set_sha256": digest})
        assert message in _completion(fixture, capsys, "prepare", "--transcript", raw, rc=1)["reason"]
    alias = tmp_path / "alias"
    alias.symlink_to(raw)
    assert "contained regular file" in _completion(fixture, capsys, "prepare", "--transcript", alias, rc=1)["reason"]
    assert "contained regular file" in _completion(
        fixture, capsys, "prepare", "--transcript", tmp_path / "session" / ".." / "transcript", rc=1,
    )["reason"]


@pytest.mark.parametrize("schema", [wiz.SCHEMA_T7, wiz.SCHEMA_TRACK_A_BLINDED, wiz.SCHEMA_TRACK_A_UNBLINDED])
@pytest.mark.parametrize("source", ["github-issue-comment", "github-pr-comment"])
def test_completion_refuses_public_private_workflows(tmp_path, capsys, schema, source):
    fixture = setup_session(tmp_path, schema)
    assert start_session(fixture, capsys)[0] == 0
    for command, options in (
        ("question", ()), ("prepare", ("--transcript", "-")),
        ("attest", ("--statement-file", "-", "--answer-capture-index", "1", "--validation-index", "1")),
    ):
        result = _completion(fixture, capsys, command, *options, source=source, rc=1)
        assert "GitHub comment channels are refused" in result["reason"]


def test_completion_t7_rejects_approval_claims_in_pinned_template(tmp_path, capsys):
    t7 = wiz._t7
    _, packets, _, template = t7.build_blinded_bundle()
    template["Decision"] = {"HumanApproved": True}
    template_path = tmp_path / "template.json"
    packet_paths = [tmp_path / f"packet-{index}.json" for index in range(len(packets))]
    write_json(template_path, template)
    for path, packet in zip(packet_paths, packets, strict=True):
        write_json(path, packet)
    fixture = _completion_fixture(tmp_path / "private", wiz.SCHEMA_T7, template_path, packet_paths)
    assert start_session(fixture, capsys)[0] == 0
    outcome = _completion(fixture, capsys, "question", rc=1)
    assert "closed-world verdict template" in outcome["reason"]


def _completion_fixture(root, schema, template_path, packet_paths, prior_dir=None):
    root.mkdir()
    session = root / "session"
    session.mkdir()
    template_raw = template_path.read_bytes()
    driver = wiz.DRIVERS[schema]
    binding = wiz.cohort_binding_digest(driver, sha(template_raw), [sha(p.read_bytes()) for p in packet_paths])
    prior_sha = None if prior_dir is None else sha((prior_dir / "provenance.json").read_bytes())
    challenge = make_challenge_obj(
        sha(str(root).encode())[:32], driver["workflow"], driver["sheet_kind"], driver["review_stage"],
        binding, prior=prior_sha,
    )
    write_i1_json(session / "challenge.json", challenge)
    data = {
        "session_dir": session,
        "template": json.loads(template_raw),
        "template_path": template_path,
        "input_paths": packet_paths,
    }
    if prior_dir:
        data["prior_dir"] = prior_dir
    return data


def test_completion_track_a_private_stages(tmp_path, capsys):
    output, manifest, _ = generate_track_a(tmp_path)
    capsys.readouterr()
    reviewer = output / "reviewer"
    coordinator = output / "coordinator"
    packet_paths = [reviewer / "packets" / f"{entry['packet_id']}.json" for entry in manifest["packets"]]
    blinded = _completion_fixture(
        tmp_path / "blinded", wiz.SCHEMA_TRACK_A_BLINDED, reviewer / "blinded-verdicts-template.json", packet_paths,
    )
    assert start_session(blinded, capsys)[0] == 0
    fill_tracka_blinded_answers(blinded, capsys)
    _completion_roundtrip(blinded, capsys, "devin-chat", validator_opts=("--private-coordinator-dir", coordinator))
    prior = blinded["session_dir"]
    template_path = tmp_path / "unblinded-template.json"
    assert wiz._ta.main([
        "generate-adjudication-template", "--coordinator-dir", str(coordinator),
        "--blinded-verdicts", str(prior / "sealed-sheet.json"), "--output", str(template_path),
    ]) == 0
    capsys.readouterr()
    unblinded = _completion_fixture(tmp_path / "unblinded", wiz.SCHEMA_TRACK_A_UNBLINDED, template_path, packet_paths, prior)
    assert start_session(unblinded, capsys)[0] == 0
    fill_tracka_unblinded_answers(unblinded, capsys)
    sheet = _completion_roundtrip(
        unblinded, capsys, "ai-agent-relay",
        validator_opts=("--private-coordinator-dir", coordinator, "--prior-session-dir", prior),
    )
    machine_rows = [row for packet in json.loads(sheet)["packets"] for row in packet["machine_findings"]]
    assert machine_rows
    assert all(row["adjudication"] == "uncertain" for row in machine_rows)


def _open_track_a_rehearsal(session, template, packet_paths, capsys, *, prior=None):
    fixture = {
        "session_dir": session,
        "template_path": template,
        "template": json.loads(template.read_bytes()),
        "input_paths": packet_paths,
    }
    packet_args = [arg for path in packet_paths for arg in ("--input-artifact", str(path))]
    rc, out, _ = run_cli(["binding-digest", "--template", str(template), *packet_args], capsys)
    assert rc == 0, out
    kind, stage = ("blinded-verdicts", "blinded") if prior is None else (
        "finding-adjudications", "unblinded-adjudication",
    )
    init_args = []
    if prior is not None:
        fixture["prior_dir"] = prior
        init_args = ["--prior-stage-provenance-sha256", sha((prior / "provenance.json").read_bytes())]
    session.mkdir(mode=0o700)
    assert completion._i1(
        session, "init", "--workflow", "track-a", "--sheet-kind", kind, "--review-stage", stage,
        "--reviewer-pseudonym", "rehearsal-only", "--cohort-binding-sha256",
        json.loads(out)["cohort_binding_sha256"], *init_args,
    )["status"] == "challenge_issued"
    return fixture


def _assert_blank_track_a_rehearsal(fixture, coordinator, capsys, *, prior=None):
    session = fixture["session_dir"]
    rc, out, _ = finish_session(fixture, capsys)
    assert rc == 1 and json.loads(out)["validation_scope"] == "unfinished"
    question = _completion(fixture, capsys, "question")
    transcript = session.parent / f"{session.name}-empty-transcript.json"
    write_json(transcript, {
        **{key: question[key] for key in ("schema", "question_set_sha256", "generated_at_utc")},
        "answers": [],
    })
    prior_args = () if prior is None else ("--prior-session-dir", prior)
    refused = _completion(
        fixture, capsys, "prepare", "--transcript", transcript, "--private-coordinator-dir", coordinator,
        *prior_args, rc=1,
    )
    assert refused["reason"] == f"missing answer for {question['question']['question_id']}"
    assert {path.name for path in session.iterdir()} == {"challenge.json", wiz.STATE_FILENAME}


def test_track_a_intake_rehearsal(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(wiz, "_utcnow", hi.now_utc)
    bundle, manifest, _ = generate_track_a(tmp_path / "rehearsal-only")
    other_bundle, _, _ = generate_track_a(tmp_path / "different-packet-set", salt="cd" * 32)
    capsys.readouterr()
    coordinator = bundle / "coordinator"
    reviewer = bundle / "reviewer"
    packet_paths = sorted((reviewer / "packets").glob("*.json"))
    stage1_template = reviewer / "blinded-verdicts-template.json"
    stage2_template = tmp_path / "rehearsal-stage2.json"

    def unblind(sheet, private_dir=coordinator):
        rc = wiz._ta.main([
            "generate-adjudication-template", "--coordinator-dir", str(private_dir),
            "--blinded-verdicts", str(sheet), "--output", str(stage2_template),
        ])
        return rc, capsys.readouterr()

    stage1 = tmp_path / "rehearsal-stage1"
    blinded = _open_track_a_rehearsal(stage1, stage1_template, packet_paths, capsys)
    assert start_session(blinded, capsys)[0] == 0
    _assert_blank_track_a_rehearsal(blinded, coordinator, capsys)
    rc, out = unblind(stage1_template)
    assert rc == 2 and "completion_declaration is not true" in out.err
    assert not stage2_template.exists()

    fill_tracka_blinded_answers(blinded, capsys, reviewer="rehearsal-only")
    sheet_bytes = _completion_roundtrip(
        blinded, capsys, "manual-terminal", validator_opts=("--private-coordinator-dir", coordinator),
    )
    sealed = stage1 / "sealed-sheet.json"
    assert sealed.read_bytes() == sheet_bytes
    verify_args = completion.provenance.build_parser().parse_args([
        "verify", "--sheet-file", str(sealed), "--session-dir", str(stage1),
    ])
    assert verify_args.func(verify_args) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "bound"
    rc, out = unblind(sealed, other_bundle / "coordinator")
    assert rc == 2 and "packet order/coverage does not exactly match manifest" in out.err
    assert not stage2_template.exists()

    assert unblind(sealed)[0] == 0
    stage2 = tmp_path / "rehearsal-stage2"
    unblinded = _open_track_a_rehearsal(stage2, stage2_template, packet_paths, capsys, prior=stage1)
    template = unblinded["template"]
    assert template["reviewer_id"] == "rehearsal-only"
    assert template["blinded_verdicts_sha256"] == sha(sheet_bytes)
    assert template["manifest_sha256"] == sha((coordinator / "manifest.json").read_bytes())
    assert [row["packet_id"] for row in template["packets"]] == [row["packet_id"] for row in manifest["packets"]]
    assert template["completion_declaration"] is False
    findings = [finding for row in template["packets"] for finding in row["machine_findings"]]
    assert findings and all(finding["adjudication"] == finding["rationale"] == "" for finding in findings)
    assert start_session({**unblinded, "prior_dir": tmp_path}, capsys)[0] == 1
    assert not (stage2 / wiz.STATE_FILENAME).exists()
    assert start_session(unblinded, capsys)[0] == 0
    _assert_blank_track_a_rehearsal(unblinded, coordinator, capsys, prior=stage1)


def test_completion_t7_private_cohort(tmp_path, capsys):
    t7 = wiz._t7
    manifest, packets, key, template = t7.build_blinded_bundle(
        cohort=_z3_backed_cohort(), salt="ab" * 32, rehearsal_only=False, cohort_sha256="17" * 32,
    )
    coordinator = tmp_path / "coordinator"
    coordinator.mkdir()
    evidence = {"manifest.json": manifest, "answer-key.json": key}
    for name, obj in evidence.items():
        (coordinator / name).write_bytes(t7._canonical_json_bytes(obj))
    packet_paths = []
    for packet in packets:
        path = tmp_path / (packet["packet_id"] + ".json")
        path.write_bytes(t7._canonical_json_bytes(packet))
        packet_paths.append(path)
    template_path = tmp_path / "template.json"
    write_json(template_path, template)
    fixture = _completion_fixture(tmp_path / "private", wiz.SCHEMA_T7, template_path, packet_paths)
    assert start_session(fixture, capsys)[0] == 0
    fill_t7_answers(fixture, capsys, verdict="needs_more_context")
    _completion_roundtrip(fixture, capsys, "private-file", validator_opts=("--private-coordinator-dir", coordinator))


def test_completion_private_validation_and_output_containment(tmp_path, capsys):
    root = tmp_path / "starlette"
    root.mkdir()
    fixture = setup_session(root, wiz.SCHEMA_STARLETTE)
    assert start_session(fixture, capsys)[0] == 0
    fill_starlette_answers(fixture, capsys)
    assert finish_session(fixture, capsys)[0] == 0
    _completion(fixture, capsys, "export")
    session = fixture["session_dir"]
    victim = tmp_path / "outside"
    victim.write_bytes(b"untouched")
    (session / completion.SHEET).symlink_to(victim)
    transcript = session / "wizard-answer-transcript.json"
    refused = _completion(fixture, capsys, "prepare", "--transcript", transcript, rc=1)
    assert "containment" in refused["reason"]
    assert victim.read_bytes() == b"untouched"
    assert not list(session.glob("capture-*"))

    root = tmp_path / "track-a"
    root.mkdir()
    fixture = setup_session(root, wiz.SCHEMA_TRACK_A_BLINDED)
    assert start_session(fixture, capsys)[0] == 0
    fill_tracka_blinded_answers(fixture, capsys)
    assert finish_session(fixture, capsys)[0] == 0
    _completion(fixture, capsys, "export")
    session = fixture["session_dir"]
    refused = _completion(
        fixture, capsys, "prepare", "--transcript", session / "wizard-answer-transcript.json", rc=1,
    )
    assert "--private-coordinator-dir" in refused["reason"]
    assert not list(session.glob("validation-*"))


def test_completion_can_correct_failed_validation_in_same_session(tmp_path, capsys):
    fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
    assert start_session(fixture, capsys)[0] == 0
    fill_starlette_answers(fixture, capsys)
    assert finish_session(fixture, capsys)[0] == 0
    _completion(fixture, capsys, "export")
    session = fixture["session_dir"]
    good = session / "wizard-answer-transcript.json"
    bad = tmp_path / "bad-transcript.json"
    transcript = json.loads(good.read_bytes())
    row = next(pair for pair in transcript["answers"] if pair["question_id"] == "rows.0.source_lines")
    row["answer"] = "[1000000]"
    write_json(bad, transcript)
    failed = _completion(fixture, capsys, "prepare", "--transcript", bad, rc=1)
    assert "failed authoritative_evidence_root_validation" in failed["reason"]
    assert not list(session.glob("completion-*"))
    assert not list(session.glob("capture-*"))
    assert not list(session.glob("validation-*"))
    assert _completion(fixture, capsys, "prepare", "--transcript", good)["status"] == "digest_presented"


def test_completion_v1_attestation_survives_later_same_sheet_validation(tmp_path, capsys, monkeypatch):
    fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
    assert start_session(fixture, capsys)[0] == 0
    fill_starlette_answers(fixture, capsys)
    assert finish_session(fixture, capsys)[0] == 0
    _completion(fixture, capsys, "export")
    session = fixture["session_dir"]
    monkeypatch.setattr(hi, "now_utc", lambda: "2026-01-01T00:00:01Z")
    prepared = _completion(fixture, capsys, "prepare", "--transcript", session / "wizard-answer-transcript.json")
    challenge = json.loads((session / "challenge.json").read_bytes())
    statement = hi.attestation_statement(prepared["sheet_sha256"], challenge["challenge_nonce"],
                                        prepared["validation_sha256"], "reviewer", "not-declared")
    write_i1_json(session / completion.ATTESTATION, {
        "schema": hi.BOUND_ATTESTATION_SCHEMA,
        "reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "canonical_sheet_sha256": prepared["sheet_sha256"],
        "challenge_nonce": challenge["challenge_nonce"],
        "validation_sha256": prepared["validation_sha256"],
        "validation_outcome": "valid",
        "self_declared_role": "reviewer",
        "self_declared_independence": "not-declared",
        "statement": statement,
    })
    attestation = completion._i1(
        session, "capture", "--purpose", "attestation", "--raw-file", str(session / completion.ATTESTATION),
        "--channel", "private-file", "--capture-method", "file-receive",
    )
    monkeypatch.setattr(hi, "now_utc", lambda: "2026-01-01T00:00:02Z")
    repeated = _completion(fixture, capsys, "prepare", "--transcript", session / "wizard-answer-transcript.json")
    assert repeated["sheet_sha256"] == prepared["sheet_sha256"]
    assert repeated["validation_sha256"] != prepared["validation_sha256"]
    before_seal = completion._i1(session, "status")
    sealed = completion._i1(
        session, "seal", "--sheet", completion.SHEET, "--answer-capture-index", str(prepared["answer_capture_index"]),
        "--validation-index", str(prepared["validation_index"]),
        "--attestation-capture-index", str(attestation["capture_index"]),
    )
    assert sealed["status"] == "sealed"
    sheet = (session / completion.SHEET).read_bytes()
    verdict = completion.provenance.verify_sheet_provenance(sheet_bytes=sheet, session_dir=session)
    assert verdict["verdict"] == "bound", verdict
    assert before_seal["state"] == "ATTESTATION_CAPTURED"


# ---------- 1. golden question sequences ----------


class TestGoldenSequences:
    def test_t7_golden_sequence(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        rc, _out = start_session(fixture, capsys)
        assert rc == 0
        sequence = []
        while True:
            rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
            assert rc == 0
            payload = parse_stdout(out)
            if payload["status"] == "ready_to_finish":
                break
            sequence.append((payload["question_id"], payload["input_kind"], payload["control_only"]))
            rc, _o, _e = answer(fixture, capsys, payload["question_id"], self._literal_for(payload))
            assert rc == 0
        expected_ids = [
            "sheet.reviewer_id",
            "verdicts.0.#row_action", "verdicts.0.verdict", "verdicts.0.duration_seconds",
            "verdicts.0.rationale", "verdicts.0.#external_reference_present",
            "verdicts.1.#row_action", "verdicts.1.verdict", "verdicts.1.duration_seconds",
            "verdicts.1.rationale", "verdicts.1.#external_reference_present",
            "sheet.reviewer_is_independent_human", "sheet.not_packet_author_attestation",
        ]
        assert [qid for qid, _kind, _c in sequence] == expected_ids
        kinds = {qid: kind for qid, kind, _c in sequence}
        assert kinds["sheet.reviewer_id"] == "nonempty_string"
        assert kinds["verdicts.0.verdict"] == "enum"
        assert kinds["verdicts.0.duration_seconds"] == "number"
        controls = {qid: c for qid, _k, c in sequence}
        assert controls["verdicts.0.#row_action"] is True
        assert controls["verdicts.0.verdict"] is False

    def _literal_for(self, payload):
        qid = payload["question_id"]
        if payload["input_kind"] == "enum":
            return payload["enum_values"][0]
        if payload["input_kind"] == "boolean":
            if payload["control_only"]:
                return "false"
            return "true"
        if payload["input_kind"] == "number":
            return "60"
        if payload["input_kind"] == "integer":
            return "0"
        if qid in ("sheet.reviewer_id", "sheet.adjudicator"):
            return PSEUDONYM
        return "synthetic text"

    def test_t7_external_reference_branch_included_when_true(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        rc, out, _ = answer(fixture, capsys, "verdicts.0.#external_reference_present", "true")
        assert rc == 0
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        plan_ids = self._plan_ids(fixture, capsys)
        assert "verdicts.0.#external_reference_present" in plan_ids
        idx = plan_ids.index("verdicts.0.#external_reference_present")
        assert plan_ids[idx + 1] == "verdicts.0.external_reference"

    def _plan_ids(self, fixture, capsys):
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        input_objects = [json.loads(path.read_bytes().decode("utf-8")) for path in fixture["input_paths"]]
        packet_context, _ = wiz.build_packet_context(fixture["driver"], input_objects)
        plan = wiz.active_question_plan(fixture["driver"], fixture["template"], packet_context, state["answers"])
        return [question["question_id"] for question in plan]

    def test_tracka_blinded_golden_sequence(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "1")[0] == 0
        assert answer(fixture, capsys, "packets.0.defect_reports.0.#has_line_start", "true")[0] == 0
        assert answer(fixture, capsys, "packets.0.defect_reports.0.#has_line_end", "true")[0] == 0
        plan_ids = self._plan_ids(fixture, capsys)
        expected_prefix = [
            "sheet.reviewer_id",
            "packets.0.review_duration_seconds",
            "packets.0.notes",
            "packets.0.#defect_count",
            "packets.0.defect_reports.0.defect_id",
            "packets.0.defect_reports.0.description",
            "packets.0.defect_reports.0.in_scope",
            "packets.0.defect_reports.0.confidence",
            "packets.0.defect_reports.0.#has_function",
            "packets.0.defect_reports.0.#has_line_start",
            "packets.0.defect_reports.0.line_start",
            "packets.0.defect_reports.0.#has_line_end",
            "packets.0.defect_reports.0.line_end",
            "packets.0.defect_reports.0.#has_severity",
        ]
        assert plan_ids[: len(expected_prefix)] == expected_prefix
        assert plan_ids[-1] == "sheet.completion_declaration"

    def test_tracka_unblinded_golden_sequence(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        plan_ids = self._plan_ids(fixture, capsys)
        assert plan_ids[0] == "packets.0.machine_findings.0.adjudication"
        assert plan_ids[1] == "packets.0.machine_findings.0.rationale"
        assert plan_ids[2] == "packets.0.blinded_defects.0.machine_visibility"
        assert "packets.0.blinded_defects.0.machine_fingerprint" not in plan_ids
        assert answer(fixture, capsys, "packets.0.blinded_defects.0.machine_visibility", "machine_detected")[0] == 0
        plan_ids = self._plan_ids(fixture, capsys)
        assert "packets.0.blinded_defects.0.machine_fingerprint" in plan_ids
        fp_pos = plan_ids.index("packets.0.blinded_defects.0.machine_fingerprint")
        rat_pos = plan_ids.index("packets.0.blinded_defects.0.rationale")
        assert fp_pos < rat_pos

    def test_starlette_golden_sequence(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        plan_ids = self._plan_ids(fixture, capsys)
        row_count = len(fixture["template"]["rows"])
        for index in range(row_count):
            base = index * 3
            assert plan_ids[base] == f"rows.{index}.decision"
            assert plan_ids[base + 1] == f"rows.{index}.rationale"
            assert plan_ids[base + 2] == f"rows.{index}.source_lines"
        tail = plan_ids[row_count * 3:]
        # no non-pending decision yet — declaration/identity questions inactive
        assert tail == []
        assert answer(fixture, capsys, "rows.0.decision", "positive_control_true_positive")[0] == 0
        plan_ids = self._plan_ids(fixture, capsys)
        tail = plan_ids[row_count * 3:]
        assert tail[0] == "sheet.adjudicator"
        assert tail[1] == "sheet.#has_conflict_of_interest"
        assert "sheet.conflict_of_interest" not in tail
        assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "true")[0] == 0
        plan_ids = self._plan_ids(fixture, capsys)
        assert "sheet.conflict_of_interest" in plan_ids


# ---------- 2/3. byte fixtures, pins, nonvacuity ----------


class TestCanonicalBytes:
    def test_t7_finish_byte_fixture_and_pin(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0
        payload = parse_stdout(out)
        assert payload["status"] == "draft_generated"
        raw = (fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes()
        assert raw == wiz.canonical_sheet_bytes(json.loads(raw.decode("utf-8")))
        pin_sha = sha(raw)
        assert payload["draft_sha256"] == pin_sha
        assert payload["draft_byte_count"] == len(raw)
        # honest local-shape scope — never a full-validation claim while the
        # authoritative scorer requires coordinator-private answer key material
        assert payload["validation_scope"] == wiz.SCOPE_LOCAL_SHAPE
        # exact byte-structure: sorted keys, two-space indent, trailing newline
        assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
        decoded = json.loads(raw.decode("utf-8"))
        assert decoded["verdicts"][0]["verdict"] == "approve_spec_change"
        assert decoded["verdicts"][0]["duration_seconds"] == 120
        assert decoded["verdicts"][0]["external_reference"] is None
        assert decoded["reviewer_id"] == PSEUDONYM
        assert decoded["reviewer_is_independent_human"] is True

    def test_nonvacuity_single_answer_change_flips_digest(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        first = parse_stdout(out)["draft_sha256"]
        assert answer(fixture, capsys, "verdicts.0.rationale", "different human rationale")[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_is_independent_human", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.not_packet_author_attestation", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        second = parse_stdout(out)["draft_sha256"]
        assert first != second

    def test_tracka_blinded_sheet_structure(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        fill_tracka_blinded_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        raw = (fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes()
        decoded = json.loads(raw.decode("utf-8"))
        defect = decoded["packets"][0]["defect_reports"][0]
        assert defect["confidence"] == "uncertain"
        assert defect["line_start"] == 5 and defect["line_end"] == 9
        assert "function" not in defect
        assert "severity" not in defect
        assert set(defect) == {"defect_id", "description", "in_scope", "confidence", "line_start", "line_end"}

    def test_tracka_unblinded_sheet_structure(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        fill_tracka_unblinded_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        raw = (fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes()
        decoded = json.loads(raw.decode("utf-8"))
        defect = decoded["packets"][0]["blinded_defects"][0]
        assert defect["machine_visibility"] == "machine_missed"
        assert defect["machine_fingerprint"] is None
        finding = decoded["packets"][0]["machine_findings"][0]
        assert finding["adjudication"] == "uncertain"
        # immutable machine fields exactly preserved
        assert finding["message"] == "synthetic machine finding one"
        assert finding["fingerprint"] == "aa" * 32
        assert finding["line"] == 10

    def test_starlette_sheet_structure_and_authoritative_scope(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        fill_starlette_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        payload = parse_stdout(out)
        assert payload["validation_scope"] == wiz.SCOPE_EVIDENCE_ROOT
        raw = (fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes()
        decoded = json.loads(raw.decode("utf-8"))
        assert decoded["rows"][0]["decision"] == "positive_control_true_positive"
        assert decoded["rows"][0]["source_lines"] == [1, 2]
        assert decoded["rows"][1]["decision"] == "pending"
        assert decoded["adjudicator"] == PSEUDONYM
        assert decoded["adjudicated_at_utc"] == FIXED_NOW
        assert decoded["conflict_of_interest"] is None

    def test_fixed_clock_pin_stable_across_runs(self, tmp_path, capsys):
        """Deterministic byte fixture: identical answers + fixed clock produce
        identical canonical bytes across independent sessions."""
        digests = []
        for iteration in range(2):
            sub = tmp_path / f"run{iteration}"
            sub.mkdir()
            fixture = setup_session(sub, wiz.SCHEMA_STARLETTE)
            assert start_session(fixture, capsys)[0] == 0
            fill_starlette_answers(fixture, capsys)
            rc, out, _err = finish_session(fixture, capsys)
            assert rc == 0
            digests.append(parse_stdout(out)["draft_sha256"])
        assert digests[0] == digests[1]


# ---------- 4/5. T7 leave_blank / needs_more_context ----------


class TestT7Semantics:
    def test_leave_blank_rows_byte_exact_template_rows(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.verdict", "approve_spec_change")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.duration_seconds", "30")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.rationale", "rationale")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#external_reference_present", "false")[0] == 0
        assert answer(fixture, capsys, "verdicts.1.#row_action", "leave_blank")[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_is_independent_human", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.not_packet_author_attestation", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        # split cohort possible: blank row remains byte-structure exact template row
        assert decoded["verdicts"][1] == fixture["template"]["verdicts"][1]
        assert decoded["verdicts"][1]["verdict"] == ""
        assert decoded["verdicts"][1]["duration_seconds"] is None

    def test_needs_more_context_roundtrips_exactly(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys, verdict="needs_more_context")
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        assert decoded["verdicts"][0]["verdict"] == "needs_more_context"
        assert decoded["verdicts"][1]["verdict"] == "needs_more_context"
        # never converted to a decisive verdict
        assert decoded["verdicts"][0]["verdict"] not in ("approve_spec_change", "reject_spec_change", "fix_implementation")


# ---------- 6/7/8/9. track A ----------


class TestTrackA:
    def test_zero_defect_count_and_optional_omission(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        for index in range(2):
            assert answer(fixture, capsys, f"packets.{index}.review_duration_seconds", "10")[0] == 0
            assert answer(fixture, capsys, f"packets.{index}.notes", "")[0] == 0
            assert answer(fixture, capsys, f"packets.{index}.#defect_count", "0")[0] == 0
        assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        assert decoded["packets"][0]["defect_reports"] == []
        assert decoded["packets"][0]["notes"] == ""

    def test_duplicate_defect_id_rejected_at_finish(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        for index in range(2):
            assert answer(fixture, capsys, f"packets.{index}.review_duration_seconds", "10")[0] == 0
            assert answer(fixture, capsys, f"packets.{index}.notes", "")[0] == 0
            count = "2" if index == 0 else "0"
            assert answer(fixture, capsys, f"packets.{index}.#defect_count", count)[0] == 0
        if True:
            for defect_index in (0, 1):
                base = f"packets.0.defect_reports.{defect_index}"
                assert answer(fixture, capsys, f"{base}.defect_id", "same-id")[0] == 0
                assert answer(fixture, capsys, f"{base}.description", "dup description")[0] == 0
                assert answer(fixture, capsys, f"{base}.in_scope", "true")[0] == 0
                assert answer(fixture, capsys, f"{base}.confidence", "certain")[0] == 0
                for opt in ("function", "line_start", "line_end", "severity"):
                    assert answer(fixture, capsys, f"{base}.#has_{opt}", "false")[0] == 0
        assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "duplicate defect_id" in out
        assert not (fixture["session_dir"] / "wizard-draft-sheet.json").exists()

    def test_invalid_line_ordering_rejected(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        for index in range(2):
            assert answer(fixture, capsys, f"packets.{index}.review_duration_seconds", "10")[0] == 0
            assert answer(fixture, capsys, f"packets.{index}.notes", "")[0] == 0
            count = "1" if index == 0 else "0"
            assert answer(fixture, capsys, f"packets.{index}.#defect_count", count)[0] == 0
        base = "packets.0.defect_reports.0"
        assert answer(fixture, capsys, f"{base}.defect_id", "d1")[0] == 0
        assert answer(fixture, capsys, f"{base}.description", "desc")[0] == 0
        assert answer(fixture, capsys, f"{base}.in_scope", "true")[0] == 0
        assert answer(fixture, capsys, f"{base}.confidence", "certain")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_function", "false")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_line_start", "true")[0] == 0
        assert answer(fixture, capsys, f"{base}.line_start", "9")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_line_end", "true")[0] == 0
        assert answer(fixture, capsys, f"{base}.line_end", "5")[0] == 0
        assert answer(fixture, capsys, f"{base}.#has_severity", "false")[0] == 0
        assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "line_end before line_start" in out

    def test_uncertain_confidence_roundtrips(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        fill_tracka_blinded_answers(fixture, capsys)
        rc, _out, _err = finish_session(fixture, capsys)
        assert rc == 0
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        assert decoded["packets"][0]["defect_reports"][0]["confidence"] == "uncertain"

    def test_unblinded_immutable_fields_and_uncertain_roundtrip(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        fill_tracka_unblinded_answers(fixture, capsys)
        rc, _out, _err = finish_session(fixture, capsys)
        assert rc == 0
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        original = fixture["template"]["packets"][0]["machine_findings"][0]
        generated = decoded["packets"][0]["machine_findings"][0]
        for key in ("fingerprint", "message", "evidence_tier", "verification_basis", "function_guess", "line"):
            assert generated[key] == original[key]
        assert generated["adjudication"] == "uncertain"
        carried = decoded["packets"][0]["blinded_defects"][0]
        original_carried = fixture["template"]["packets"][0]["blinded_defects"][0]
        for key in ("defect_id", "description", "in_scope", "confidence"):
            assert carried[key] == original_carried[key]
        assert carried["machine_visibility"] == "machine_missed"

    def test_machine_detected_requires_same_packet_fingerprint(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        base = "packets.0.blinded_defects.0"
        assert answer(fixture, capsys, f"{base}.machine_visibility", "machine_detected")[0] == 0
        # wrong fingerprint — not one of this packet's machine findings
        assert answer(fixture, capsys, f"{base}.machine_fingerprint", "00" * 32)[0] == 0
        assert answer(fixture, capsys, f"{base}.rationale", "rationale")[0] == 0
        for index, packet in enumerate(fixture["template"]["packets"]):
            for finding_index in range(len(packet["machine_findings"])):
                fbase = f"packets.{index}.machine_findings.{finding_index}"
                assert answer(fixture, capsys, f"{fbase}.adjudication", "confirmed_defect")[0] == 0
                assert answer(fixture, capsys, f"{fbase}.rationale", "rationale")[0] == 0
        assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "machine_detected requires a fingerprint" in out
        # correction with the exact fingerprint succeeds
        assert answer(fixture, capsys, f"{base}.machine_fingerprint", "aa" * 32)[0] == 0
        assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out

    def test_non_detected_visibility_emits_null_fingerprint(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        base = "packets.0.blinded_defects.0"
        assert answer(fixture, capsys, f"{base}.machine_visibility", "machine_detected")[0] == 0
        assert answer(fixture, capsys, f"{base}.machine_fingerprint", "aa" * 32)[0] == 0
        # correction to machine_missed inactivates the fingerprint answer
        assert answer(fixture, capsys, f"{base}.machine_visibility", "machine_missed")[0] == 0
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        payload = parse_stdout(out)
        assert payload["inactive_answer_count"] == 1

    def test_prior_stage_guard_rejects_mismatches(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        # tamper: replace prior provenance terminal_state while keeping digests
        provenance_path = fixture["prior_dir"] / "provenance.json"
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
        provenance["terminal_state"] = "quarantined"
        provenance["terminal_reason"] = "tampered"
        write_i1_json(provenance_path, provenance)
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        payload = json.loads(out)
        assert payload["status"] == "error"

    def test_prior_stage_missing_refused(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        argv = ["start", "--session-dir", str(fixture["session_dir"]), "--template", str(fixture["template_path"])]
        for path in fixture["input_paths"]:
            argv += ["--input-artifact", str(path)]
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "prior-session-dir" in out

    def test_fake_prior_digest_hard_stop(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        # corrupt one byte of the prior provenance so the digest chain breaks
        provenance_path = fixture["prior_dir"] / "provenance.json"
        raw = bytearray(provenance_path.read_bytes())
        idx = raw.index(b"sealed")
        raw[idx] = ord("x")
        # keep it parseable by rewriting valid json with a different reason-less tweak:
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
        provenance["canonical_sheet_byte_count"] = 101
        write_i1_json(provenance_path, provenance)
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "digest" in out or "prior" in out

    def test_blinded_spoiler_keys_reject_start(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        packet_path = fixture["input_paths"][0]
        packet = json.loads(packet_path.read_bytes().decode("utf-8"))
        packet["answer_key"] = {"nested": "spoiler"}
        write_json(packet_path, packet)
        # recompute binding since input bytes changed
        (tmp_path / "second").mkdir()
        fixture2 = setup_session(tmp_path / "second", wiz.SCHEMA_TRACK_A_BLINDED)
        input_raws = []
        input_shas = []
        for path in fixture2["input_paths"]:
            obj = json.loads(path.read_bytes().decode("utf-8"))
            obj["producer_triage"] = {"leak": True}
            raw = write_json(path, obj)
            input_shas.append(sha(raw))
        template_sha = sha(fixture2["template_path"].read_bytes())
        binding = wiz.cohort_binding_digest(fixture2["driver"], template_sha, input_shas)
        challenge = json.loads((fixture2["session_dir"] / "challenge.json").read_bytes().decode("utf-8"))
        challenge["cohort_binding_sha256"] = binding
        write_i1_json(fixture2["session_dir"] / "challenge.json", challenge)
        rc, out = start_session(fixture2, capsys)
        assert rc == 1
        assert "spoiler key" in out


# ---------- 10/11. starlette + declarations ----------


class TestStarlette:
    def test_pending_rows_remain_pending(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        rows = fixture["template"]["rows"]
        for index in range(len(rows)):
            assert answer(fixture, capsys, f"rows.{index}.decision", "pending")[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.rationale", "")[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.source_lines", "[]")[0] == 0
        # adjudicator/declaration questions never activate for an all-pending sheet
        rc, out, _err = answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)
        assert rc == 1
        assert "not active" in out
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        assert all(row["decision"] == "pending" for row in decoded["rows"])
        # all-pending sheets keep null adjudicator/timestamp/declarations
        assert decoded["adjudicator"] is None
        assert decoded["adjudicated_at_utc"] is None
        assert decoded["independence_declarations"]["not_machine_output_producer"] is None

    def test_candidate_vocabulary_enforced(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        rows = fixture["template"]["rows"]
        # row 0 is the candidate row in the fixture (candidate_match true);
        # decide row 1 (non-candidate) with a candidate-only decision
        candidate_row = None
        noncandidate_row = None
        packet_rows = {row["row_id"]: row for row in fixture["inputs"][0]["rows"]}
        for index, row in enumerate(rows):
            if packet_rows[row["row_id"]]["candidate_match"]:
                candidate_row = index
            else:
                noncandidate_row = index
        assert candidate_row is not None and noncandidate_row is not None
        for index in range(len(rows)):
            decision = "pending"
            if index == noncandidate_row:
                decision = "positive_control_true_positive"
            assert answer(fixture, capsys, f"rows.{index}.decision", decision)[0] == 0
            rationale = "rationale" if decision != "pending" else ""
            lines = "[1]" if decision != "pending" else "[]"
            assert answer(fixture, capsys, f"rows.{index}.rationale", rationale)[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.source_lines", lines)[0] == 0
        assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
        for key in ("not_machine_output_producer", "not_target_selector", "not_audit_implementation_author"):
            assert answer(fixture, capsys, f"sheet.independence_declarations.{key}", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "candidate" in out

    def test_out_of_range_source_lines_rejected_without_clamping(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        rows = fixture["template"]["rows"]
        packet_rows = {row["row_id"]: row for row in fixture["inputs"][0]["rows"]}
        candidate_row = next(
            index for index, row in enumerate(rows) if packet_rows[row["row_id"]]["candidate_match"]
        )
        for index in range(len(rows)):
            decision = "positive_control_true_positive" if index == candidate_row else "pending"
            assert answer(fixture, capsys, f"rows.{index}.decision", decision)[0] == 0
            rationale = "rationale" if decision != "pending" else ""
            lines = "[999999]" if decision != "pending" else "[]"
            assert answer(fixture, capsys, f"rows.{index}.rationale", rationale)[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.source_lines", lines)[0] == 0
        assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
        for key in ("not_machine_output_producer", "not_target_selector", "not_audit_implementation_author"):
            assert answer(fixture, capsys, f"sheet.independence_declarations.{key}", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "outside the pinned source file" in out or "source lines" in out

    def test_false_declarations_cause_validation_failure_not_coercion(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        fill_starlette_answers(fixture, capsys)
        assert answer(fixture, capsys, "sheet.independence_declarations.not_machine_output_producer", "false")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "not exactly true" in out or "independence" in out
        # the false value is preserved in the state, never coerced
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert state["answers"]["sheet.independence_declarations.not_machine_output_producer"]["value"] is False

    def test_t7_false_attestation_fails_honestly(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        assert answer(fixture, capsys, "sheet.reviewer_is_independent_human", "false")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "never corrected" in out


# ---------- 12. lexical rejection ----------


class TestLexicalRejection:
    @pytest.mark.parametrize("literal", ["True", "TRUE", " true", "true ", "yes", "1", "", "falsey"])
    def test_boolean_whitespace_and_spelling_rejected(self, tmp_path, capsys, literal):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = answer(fixture, capsys, "sheet.reviewer_is_independent_human", literal)
        assert rc == 1
        assert "boolean" in out
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "sheet.reviewer_is_independent_human" not in state["answers"]

    @pytest.mark.parametrize("literal", ["Approve_Spec_Change", "approve-spec-change", "approve_spec_change ", " approve_spec_change"])
    def test_enum_spelling_rejected(self, tmp_path, capsys, literal):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        rc, out, _err = answer(fixture, capsys, "verdicts.0.verdict", literal)
        assert rc == 1
        assert "enum" in out

    @pytest.mark.parametrize("literal", ["1e999", "NaN", "Infinity", "-Infinity", " 5", "5 ", "abc", ""])
    def test_nonfinite_and_malformed_number_rejected(self, tmp_path, capsys, literal):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        rc, out, _err = answer(fixture, capsys, "verdicts.0.duration_seconds", literal)
        assert rc == 1
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "verdicts.0.duration_seconds" not in state["answers"]

    @pytest.mark.parametrize("literal", ["1.5", "1e3", " 3", "3 ", "03", "-", ""])
    def test_malformed_integer_rejected(self, tmp_path, capsys, literal):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = answer(fixture, capsys, "packets.0.#defect_count", literal)
        assert rc == 1

    def test_negative_defect_count_range_rejected(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = answer(fixture, capsys, "packets.0.#defect_count", "-1")
        assert rc == 1
        assert ">= 0" in out

    def test_zero_or_negative_review_duration_rejected(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "0")[0] == 1
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "-5")[0] == 1
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "0.5")[0] == 0

    @pytest.mark.parametrize("literal", ["[1, 0]", "[-2]", "[1.5]", '["1"]', "[1,]", "1,2", "[1", "not a list", "  [1]"])
    def test_malformed_integer_list_rejected(self, tmp_path, capsys, literal):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = answer(fixture, capsys, "rows.0.source_lines", literal)
        assert rc == 1, literal

    def test_empty_integer_list_accepted(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "rows.0.source_lines", "[]")[0] == 0

    def test_sha256_kind_exact_form(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        base = "packets.0.blinded_defects.0"
        assert answer(fixture, capsys, f"{base}.machine_visibility", "machine_detected")[0] == 0
        assert answer(fixture, capsys, f"{base}.machine_fingerprint", "AA" * 32)[0] == 1
        assert answer(fixture, capsys, f"{base}.machine_fingerprint", "aa" * 31)[0] == 1
        assert answer(fixture, capsys, f"{base}.machine_fingerprint", "aa" * 32)[0] == 0

    def test_rejection_leaves_question_active(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        rc, _out, _err = answer(fixture, capsys, "sheet.reviewer_is_independent_human", "maybe")
        assert rc == 1
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        payload = parse_stdout(out)
        assert payload["question_id"] == "sheet.reviewer_id"


# ---------- 13. correction invalidation ----------


class TestCorrectionInvalidation:
    def _confirmed_t7(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0
        digest = parse_stdout(out)["draft_sha256"]
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", digest], capsys)
        assert rc == 0, out
        return fixture, digest

    def test_correction_invalidates_declarations_and_confirmation(self, tmp_path, capsys):
        fixture, digest = self._confirmed_t7(tmp_path, capsys)
        assert answer(fixture, capsys, "verdicts.0.verdict", "reject_spec_change")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert state["final_confirmation"] is None
        assert state["draft_sha256"] is None
        assert "sheet.reviewer_is_independent_human" not in state["answers"]
        assert "sheet.not_packet_author_attestation" not in state["answers"]

    def test_same_value_reentry_invalidates_nothing(self, tmp_path, capsys):
        fixture, digest = self._confirmed_t7(tmp_path, capsys)
        assert answer(fixture, capsys, "verdicts.0.verdict", "approve_spec_change")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert state["final_confirmation"] is not None
        assert state["draft_sha256"] == digest

    def test_declaration_correction_preserves_judgments(self, tmp_path, capsys):
        fixture, digest = self._confirmed_t7(tmp_path, capsys)
        assert answer(fixture, capsys, "sheet.reviewer_is_independent_human", "false")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "verdicts.0.verdict" in state["answers"]
        assert state["draft_sha256"] is None
        assert state["final_confirmation"] is None

    def test_identity_correction_preserves_declarations(self, tmp_path, capsys):
        fixture, digest = self._confirmed_t7(tmp_path, capsys)
        # reviewer_id must still equal the challenge pseudonym at finish, but the
        # correction itself only clears draft/confirmation
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert state["final_confirmation"] is not None
        # same-value identity re-entry: nothing invalidated
        assert answer(fixture, capsys, "sheet.reviewer_id", "reviewer-hana")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert state["final_confirmation"] is not None

    def test_structural_edit_inactivates_dependents(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.verdict", "approve_spec_change")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.duration_seconds", "30")[0] == 0
        # structural correction to leave_blank inactivates the judgment answers
        assert answer(fixture, capsys, "verdicts.0.#row_action", "leave_blank")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "verdicts.0.verdict" not in state["answers"]
        assert "verdicts.0.verdict" in state["inactive_answers"]
        assert "verdicts.0.duration_seconds" in state["inactive_answers"]
        # flipping back does not silently reactivate them
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "verdicts.0.verdict" not in state["answers"]
        assert "verdicts.0.verdict" in state["inactive_answers"]


    def test_external_reference_inactivated_when_present_flips_false(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#external_reference_present", "true")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.external_reference", "https://example.invalid/ref")[0] == 0
        # correction to false inactivates the reference answer — never silently reused
        assert answer(fixture, capsys, "verdicts.0.#external_reference_present", "false")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "verdicts.0.external_reference" not in state["answers"]
        assert "verdicts.0.external_reference" in state["inactive_answers"]
        # flipping back to true does not silently reactivate it
        assert answer(fixture, capsys, "verdicts.0.#external_reference_present", "true")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "verdicts.0.external_reference" not in state["answers"]

    def test_defect_count_shrink_inactivates_higher_indexes(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "2")[0] == 0
        for defect_index in (0, 1):
            assert answer(fixture, capsys, f"packets.0.defect_reports.{defect_index}.defect_id", f"d{defect_index}")[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "1")[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "packets.0.defect_reports.0.defect_id" in state["answers"]
        assert "packets.0.defect_reports.1.defect_id" not in state["answers"]
        assert "packets.0.defect_reports.1.defect_id" in state["inactive_answers"]


# ---------- 14/15. resume / replay ----------


class TestResume:
    def test_resume_after_interruption_reloads_exact_state(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        before = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        assert rc == 0
        after = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert before["answers"] == after["answers"]
        payload = parse_stdout(out)
        assert "sheet.reviewer_id" in payload["answered_question_ids"]

    def test_start_refuses_to_overwrite_existing_state(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "never overwrites" in out or "already exists" in out

    def test_template_drift_refuses_resume(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        template = json.loads(fixture["template_path"].read_bytes().decode("utf-8"))
        template["preregistration"] = "docs/analysis/tampered.md"
        write_json(fixture["template_path"], template)
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        assert rc == 1
        assert "template digest drift" in out

    def test_input_digest_drift_refuses_resume(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        packet = json.loads(fixture["input_paths"][0].read_bytes().decode("utf-8"))
        packet["prompt"] = "tampered prompt"
        write_json(fixture["input_paths"][0], packet)
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        assert rc == 1
        assert "input artifact digest drift" in out

    def test_replay_into_different_session_refused(self, tmp_path, capsys):
        (tmp_path / "one").mkdir()
        (tmp_path / "two").mkdir()
        fixture = setup_session(tmp_path / "one", wiz.SCHEMA_T7)
        other = setup_session(tmp_path / "two", wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        # replay the state bytes into the second session (same template/inputs)
        (other["session_dir"] / "wizard-state.json").write_bytes((fixture["session_dir"] / "wizard-state.json").read_bytes())
        rc, out, _err = run_cli(["status"] + cli_base(other), capsys)
        assert rc == 1
        assert "challenge digest mismatch" in out or "intake session id mismatch" in out or "binding" in out

    def test_corrupt_state_never_repaired_or_deleted(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        state_path = fixture["session_dir"] / "wizard-state.json"
        original = state_path.read_bytes()
        state = json.loads(original.decode("utf-8"))
        state["status"] = "final_confirmed"  # cache tampering attempt
        write_i1_json(state_path, state)
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        # recomputation never trusts the cached status
        payload = parse_stdout(out)
        assert payload["status"] == "in_progress"
        assert state_path.read_bytes() != b""


# ---------- 16/17. prefill / spoilers ----------


class TestPrefillRejection:
    @pytest.mark.parametrize(
        "field,value",
        [
            ("reviewer_id", "reviewer-hana"),
            ("reviewer_is_independent_human", True),
            ("not_packet_author_attestation", True),
        ],
    )
    def test_t7_prefilled_sheet_fields_reject(self, tmp_path, capsys, field, value):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        template = json.loads(fixture["template_path"].read_bytes().decode("utf-8"))
        template[field] = value
        write_json(fixture["template_path"], template)
        self._rewire(fixture)
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "prefilled" in out or "pristine" in out

    def _rewire(self, fixture):
        """Recompute the challenge binding after template/input bytes change."""
        input_shas = [sha(path.read_bytes()) for path in fixture["input_paths"]]
        template_sha = sha(fixture["template_path"].read_bytes())
        binding = wiz.cohort_binding_digest(fixture["driver"], template_sha, input_shas)
        challenge = json.loads((fixture["session_dir"] / "challenge.json").read_bytes().decode("utf-8"))
        challenge["cohort_binding_sha256"] = binding
        write_i1_json(fixture["session_dir"] / "challenge.json", challenge)

    def test_t7_prefilled_row_verdict_rejects(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        template = json.loads(fixture["template_path"].read_bytes().decode("utf-8"))
        template["verdicts"][0]["verdict"] = "approve_spec_change"
        write_json(fixture["template_path"], template)
        self._rewire(fixture)
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "prefilled" in out

    def test_tracka_prefilled_completion_rejects(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        template = json.loads(fixture["template_path"].read_bytes().decode("utf-8"))
        template["completion_declaration"] = True
        write_json(fixture["template_path"], template)
        self._rewire(fixture)
        rc, out = start_session(fixture, capsys)
        assert rc == 1

    def test_starlette_prefilled_row_rejects(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        template = json.loads(fixture["template_path"].read_bytes().decode("utf-8"))
        template["rows"][0]["decision"] = "false_positive"
        write_json(fixture["template_path"], template)
        self._rewire(fixture)
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "prefilled" in out

    def test_unsupported_schema_fails_closed(self, tmp_path, capsys):
        template_path = tmp_path / "template.json"
        # a genuinely unknown schema — the werkzeug schema was the canary here before
        # the werkzeug driver landed and must not be reused as "unsupported"
        write_json(template_path, {"schema": "mumei-demo.nonexistent-unsupported-workflow/v0", "rows": []})
        input_path = tmp_path / "input.json"
        write_json(input_path, {"packet_id": "x"})
        rc, out, _err = run_cli(
            ["binding-digest", "--template", str(template_path), "--input-artifact", str(input_path)], capsys
        )
        assert rc == 1
        assert "unsupported template schema" in out


# ---------- 18/19. containment ----------


class TestContainment:
    def test_symlink_template_zero_read(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        victim = tmp_path / "victim.json"
        victim.write_bytes(b'{"schema": "attacker-controlled"}')
        link = tmp_path / "link-template.json"
        os.symlink(victim, link)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["template_path"]))] = str(link)
        before = victim.read_bytes()
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert victim.read_bytes() == before
        assert "symlink" in out

    def test_symlink_input_zero_read(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        victim = tmp_path / "victim-input.json"
        victim.write_bytes(fixture["input_paths"][0].read_bytes())
        link = tmp_path / "link-input.json"
        os.symlink(victim, link)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["input_paths"][0]))] = str(link)
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "symlink" in out

    def test_fifo_input_no_hang(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        fifo = tmp_path / "fifo-input.json"
        os.mkfifo(fifo)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["input_paths"][0]))] = str(fifo)
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "not a regular file" in out

    def test_symlinked_parent_of_state_write_refused(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        victim_dir = tmp_path / "victim-dir"
        victim_dir.mkdir()
        session_link = tmp_path / "session-link"
        # replace the real session dir with a symlinked parent path scenario:
        # state file itself a pre-planted symlink
        state_link = fixture["session_dir"] / "wizard-state.json"
        victim = tmp_path / "victim-state.json"
        victim.write_bytes(b"precious victim bytes")
        os.symlink(victim, state_link)
        before = victim.read_bytes()
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert victim.read_bytes() == before

    def test_draft_write_symlink_victim_untouched(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        victim = tmp_path / "victim-draft.json"
        victim_bytes = b"precious victim draft bytes"
        victim.write_bytes(victim_bytes)
        draft_path = fixture["session_dir"] / "wizard-draft-sheet.json"
        os.symlink(victim, draft_path)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        payload = json.loads(out)
        assert payload["status"] == "error"
        assert "draft_sha256" not in out
        assert victim.read_bytes() == victim_bytes

    def test_no_writes_outside_session_dir(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        input_digests_before = {str(p): sha(p.read_bytes()) for p in fixture["input_paths"]}
        template_digest_before = sha(fixture["template_path"].read_bytes())
        challenge_digest_before = sha((fixture["session_dir"] / "challenge.json").read_bytes())
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, _out, _err = finish_session(fixture, capsys)
        assert rc == 0
        for path in fixture["input_paths"]:
            assert sha(path.read_bytes()) == input_digests_before[str(path)]
        assert sha(fixture["template_path"].read_bytes()) == template_digest_before
        assert sha((fixture["session_dir"] / "challenge.json").read_bytes()) == challenge_digest_before
        # only the two wizard scratch files were added inside the session dir
        names = sorted(p.name for p in fixture["session_dir"].iterdir())
        assert names == ["challenge.json", "wizard-draft-sheet.json", "wizard-state.json"]

    def test_session_dir_symlink_refused(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        link = tmp_path / "session-symlink"
        os.symlink(fixture["session_dir"], link)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["session_dir"]))] = str(link)
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1


# ---------- 20. stdout sentinel non-leak ----------


class TestStdoutNonLeak:
    def test_answer_sentinel_never_in_any_output(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        sentinel = "SENTINEL-SECRET-RATIONALE-9f27c1"
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys, rationale=sentinel)
        captured_outputs = []
        for argv_extra in (["next"], ["status"]):
            rc, out, err = run_cli(argv_extra + cli_base(fixture), capsys)
            captured_outputs.append((out, err))
        rc, out, err = finish_session(fixture, capsys)
        assert rc == 0
        captured_outputs.append((out, err))
        digest = parse_stdout(out)["draft_sha256"]
        for argv_extra in (["review"], ["confirm", "--sheet-sha256", digest], ["handoff"]):
            rc, out, err = run_cli(argv_extra + cli_base(fixture), capsys)
            captured_outputs.append((out, err))
        # error output path: invalid literal for an answered question
        rc, out, err = answer(fixture, capsys, "verdicts.0.verdict", "not-an-enum")
        captured_outputs.append((out, err))
        for out, err in captured_outputs:
            assert sentinel not in out
            assert sentinel not in err

    def test_sentinel_not_in_run_stderr_prompts(self, tmp_path, capsys, monkeypatch):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        sentinel = "SENTINEL-SECRET-NOTES-71ac"
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "verdicts.0.#row_action", "answer_row")[0] == 0
        assert answer(fixture, capsys, "verdicts.0.rationale", sentinel)[0] == 0
        rc, out, err = run_cli(["run"] + cli_base(fixture), capsys, stdin_text="", monkeypatch=monkeypatch)
        assert sentinel not in err
        assert sentinel not in out


# ---------- 21. size cap ----------


class TestSizeCap:
    def test_oversized_sheet_fails_honestly(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        huge = "x" * (wiz.MAX_SHEET_BYTES + 100)
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        for index in range(2):
            assert answer(fixture, capsys, f"verdicts.{index}.#row_action", "answer_row")[0] == 0
            assert answer(fixture, capsys, f"verdicts.{index}.verdict", "approve_spec_change")[0] == 0
            assert answer(fixture, capsys, f"verdicts.{index}.duration_seconds", "1")[0] == 0
            assert answer(fixture, capsys, f"verdicts.{index}.rationale", huge)[0] == 0
            assert answer(fixture, capsys, f"verdicts.{index}.#external_reference_present", "false")[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_is_independent_human", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.not_packet_author_attestation", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "capturable range" in out
        assert "draft_sha256" not in out
        assert not (fixture["session_dir"] / "wizard-draft-sheet.json").exists()


# ---------- 22. scratch file modes ----------


class TestScratchModes:
    def test_state_and_draft_mode_0600(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        state_mode = stat.S_IMODE((fixture["session_dir"] / "wizard-state.json").stat().st_mode)
        assert state_mode == 0o600
        fill_t7_answers(fixture, capsys)
        rc, _out, _err = finish_session(fixture, capsys)
        assert rc == 0
        draft_mode = stat.S_IMODE((fixture["session_dir"] / "wizard-draft-sheet.json").stat().st_mode)
        assert draft_mode == 0o600
        assert stat.S_IMODE((fixture["session_dir"] / "wizard-state.json").stat().st_mode) == 0o600


# ---------- 23/24. confirm/handoff ----------


class TestConfirmHandoff:
    def test_confirm_requires_exact_digest_not_yes_no(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        digest = parse_stdout(out)["draft_sha256"]
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", "yes"], capsys)
        assert rc == 1
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", "00" * 32], capsys)
        assert rc == 1
        assert "does not exactly equal" in out
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", digest], capsys)
        assert rc == 0
        assert parse_stdout(out)["status"] == "final_confirmed"

    def test_handoff_only_after_final_confirmation(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = run_cli(["handoff"] + cli_base(fixture), capsys)
        assert rc == 1
        rc, out, _err = finish_session(fixture, capsys)
        digest = parse_stdout(out)["draft_sha256"]
        rc, out, _err = run_cli(["handoff"] + cli_base(fixture), capsys)
        assert rc == 1
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", digest], capsys)
        assert rc == 0
        rc, out, _err = run_cli(["handoff"] + cli_base(fixture), capsys)
        assert rc == 0
        payload = parse_stdout(out)
        assert payload["status"] == "handoff_instructions"
        assert payload["evidence_strength"] == "direct-human-terminal"
        assert "never proof of humanity" in payload["note"]
        assert len(payload["steps"]) == 6
        # handoff never executes anything: no I1 artifacts created
        names = sorted(p.name for p in fixture["session_dir"].iterdir())
        assert names == ["challenge.json", "wizard-draft-sheet.json", "wizard-state.json"]

    def test_draft_drift_invalidates_confirmation(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        digest = parse_stdout(out)["draft_sha256"]
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", digest], capsys)
        assert rc == 0
        # external edit of the draft bytes — never repaired, only reported
        draft_path = fixture["session_dir"] / "wizard-draft-sheet.json"
        draft_path.write_bytes(b"tampered draft bytes\n")
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        payload = parse_stdout(out)
        assert payload["confirmation_valid"] is False
        assert any("drift" in item for item in payload.get("inconsistencies", []))
        rc, out, _err = run_cli(["handoff"] + cli_base(fixture), capsys)
        assert rc == 1

    def test_review_reports_current_and_stale(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        fill_t7_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0
        rc, out, _err = run_cli(["review"] + cli_base(fixture), capsys)
        payload = parse_stdout(out)
        assert payload["current"] is True
        assert payload["draft_sha256"] == parse_stdout(out)["draft_sha256"]
        # any answer edit marks the draft stale (metadata cleared)
        assert answer(fixture, capsys, "verdicts.0.verdict", "reject_spec_change")[0] == 0
        rc, out, _err = run_cli(["review"] + cli_base(fixture), capsys)
        assert rc == 1  # no current draft — finish required again


# ---------- run loop / misc ----------


class TestRunLoop:
    def test_run_loop_eof_pauses_without_completion(self, tmp_path, capsys, monkeypatch):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        stdin_text = f"{PSEUDONYM}\n"
        rc, out, err = run_cli(["run"] + cli_base(fixture), capsys, stdin_text=stdin_text, monkeypatch=monkeypatch)
        assert rc == 0
        payload = parse_stdout(out)
        assert payload["status"] == "run_paused"
        assert payload["answers_recorded"] == 1
        # prompts went to stderr, stdout remained machine-readable
        assert "question" in err
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert state["answers"]["sheet.reviewer_id"]["value"] == PSEUDONYM

    def test_run_loop_rejects_and_reasks(self, tmp_path, capsys, monkeypatch):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        # first token invalid (whitespace boolean for reviewer id is valid string —
        # use an invalid reviewer then valid); reviewer_id is nonempty_string so
        # empty string is rejected, then valid answer accepted
        stdin_text = "\n" + PSEUDONYM + "\n"
        rc, out, err = run_cli(["run"] + cli_base(fixture), capsys, stdin_text=stdin_text, monkeypatch=monkeypatch)
        payload = parse_stdout(out)
        assert payload["answers_recorded"] == 1
        assert "input rejected" in err

    def test_binding_digest_command_no_write(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        argv = ["binding-digest", "--template", str(fixture["template_path"])]
        for path in fixture["input_paths"]:
            argv += ["--input-artifact", str(path)]
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 0
        payload = parse_stdout(out)
        assert payload["status"] == "binding_digest"
        assert payload["cohort_binding_sha256"] == fixture["binding"]
        # no wizard state written — this command never writes
        assert not (fixture["session_dir"] / "wizard-state.json").exists()

    def test_duplicate_input_digest_rejected(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        argv = [
            "binding-digest",
            "--template", str(fixture["template_path"]),
            "--input-artifact", str(fixture["input_paths"][0]),
            "--input-artifact", str(fixture["input_paths"][0]),
        ]
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "duplicate" in out

    def test_duplicate_input_digest_distinct_paths_rejected(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        clone = tmp_path / "clone-input.json"
        clone.write_bytes(fixture["input_paths"][0].read_bytes())
        argv = [
            "binding-digest",
            "--template", str(fixture["template_path"]),
            "--input-artifact", str(fixture["input_paths"][0]),
            "--input-artifact", str(clone),
        ]
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "duplicate input artifact digest" in out

    def test_input_coverage_mismatch_rejected(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        argv = ["binding-digest", "--template", str(fixture["template_path"]), "--input-artifact", str(fixture["input_paths"][0])]
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "coverage mismatch" in out

    def test_terminal_provenance_refuses_start(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        (fixture["session_dir"] / "provenance.json").write_bytes(b"malformed junk")
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "terminal provenance" in out

    def test_binding_mismatch_challenge_refused(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        challenge = json.loads((fixture["session_dir"] / "challenge.json").read_bytes().decode("utf-8"))
        challenge["cohort_binding_sha256"] = "00" * 32
        write_i1_json(fixture["session_dir"] / "challenge.json", challenge)
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "cohort binding" in out

    def test_wizard_state_exact_keys_and_boundary(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert set(state) == set(wiz.STATE_KEYS)
        assert state["boundary"] == wiz.WIZARD_BOUNDARY
        assert state["state_format"] == "mumei-demo-human-intake-wizard-state/v1"
        assert state["wizard_format_version"] == 1
        assert state["question_plan_version"] == "t7c2-single-v1"
        assert state["input_artifact_sha256s"] == sorted(state["input_artifact_sha256s"])
        assert state["prior_session_provenance_sha256"] is None

    def test_cohort_binding_preimage_exact_shape(self):
        driver = wiz.DRIVERS[wiz.SCHEMA_T7]
        obj = wiz.cohort_binding_object(driver, "aa" * 32, ["cc" * 32, "bb" * 32])
        assert list(sorted(obj.keys())) == sorted(obj.keys())
        assert set(obj) == {"binding_format", "input_artifact_sha256s", "review_stage", "sheet_kind", "template_sha256", "workflow"}
        assert obj["binding_format"] == "mumei-demo-human-intake-cohort-binding/v1"
        assert obj["input_artifact_sha256s"] == ["bb" * 32, "cc" * 32]
        assert obj["template_sha256"] == "aa" * 32
        digest = wiz.cohort_binding_digest(driver, "aa" * 32, ["cc" * 32, "bb" * 32])
        assert digest == wiz.cohort_binding_digest(driver, "aa" * 32, ["bb" * 32, "cc" * 32])

    def test_finish_before_all_answers_fails(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "unanswered" in out

    def test_machine_output_never_copied_into_judgment_fields(self, tmp_path, capsys):
        """Machine finding messages are display context only — generated sheets
        carry exactly the human-entered adjudication/rationale, never machine text."""
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_UNBLINDED)
        assert start_session(fixture, capsys)[0] == 0
        fill_tracka_unblinded_answers(fixture, capsys)
        rc, _out, _err = finish_session(fixture, capsys)
        assert rc == 0
        decoded = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        finding = decoded["packets"][0]["machine_findings"][0]
        assert finding["rationale"] == "synthetic adjudication rationale"
        assert finding["message"] not in finding["rationale"]
        assert finding["adjudication"] == "uncertain"


# ---------- 2b. exact sha256/size byte-fixture pins per driver ----------
# Pins are regression bindings over the deterministic synthetic fixtures with the
# injected fixed clock (no production CLI time override exists). Any byte drift
# in canonical generation fails these tests exactly.

BYTE_PINS = {
    wiz.SCHEMA_T7: ("9f77d2e674d841304b39ca616e9b27cefead366a1a3d9e72e3a4b3e478d114ea", 632),
    wiz.SCHEMA_TRACK_A_BLINDED: ("aeb5e0e2806b516b31bcc5d5f8c78a9ed3994d035a62a9f5a75f845f9a9c3bd8", 946),
    wiz.SCHEMA_TRACK_A_UNBLINDED: ("0048a1e386a3ed7d3aac4610c87962c114a533a2aa0fce60388ad417b01b104d", 1775),
    wiz.SCHEMA_STARLETTE: ("00f11464f4e8b0860d263cc0605504cf8bee7b04411e774b1c7ed05ef027f5df", 1821),
}

FILLERS = {}


class TestByteFixturePins:
    def _fill(self, fixture, capsys, schema):
        if schema == wiz.SCHEMA_T7:
            fill_t7_answers(fixture, capsys)
        elif schema == wiz.SCHEMA_TRACK_A_BLINDED:
            fill_tracka_blinded_answers(fixture, capsys)
        elif schema == wiz.SCHEMA_TRACK_A_UNBLINDED:
            fill_tracka_unblinded_answers(fixture, capsys)
        elif schema == wiz.SCHEMA_STARLETTE:
            fill_starlette_answers(fixture, capsys)

    @pytest.mark.parametrize("schema", list(BYTE_PINS))
    def test_exact_canonical_pin_per_driver(self, tmp_path, capsys, schema):
        fixture = setup_session(tmp_path, schema)
        assert start_session(fixture, capsys)[0] == 0
        self._fill(fixture, capsys, schema)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out
        expected_sha, expected_bytes = BYTE_PINS[schema]
        payload = parse_stdout(out)
        assert payload["draft_sha256"] == expected_sha
        assert payload["draft_byte_count"] == expected_bytes
        raw = (fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes()
        assert sha(raw) == expected_sha
        assert len(raw) == expected_bytes


# ---------- 18b. symlinked parent closure ----------


class TestSymlinkedParentClosure:
    def test_symlinked_parent_of_template_zero_read(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        real_dir = tmp_path / "real-parent"
        real_dir.mkdir()
        moved = real_dir / "template.json"
        moved.write_bytes(fixture["template_path"].read_bytes())
        link_dir = tmp_path / "link-parent"
        os.symlink(real_dir, link_dir)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["template_path"]))] = str(link_dir / "template.json")
        before = moved.read_bytes()
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "symlink" in out
        assert moved.read_bytes() == before

    def test_symlinked_parent_of_input_zero_read(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        real_dir = tmp_path / "real-in-parent"
        real_dir.mkdir()
        moved = real_dir / "input.json"
        moved.write_bytes(fixture["input_paths"][0].read_bytes())
        link_dir = tmp_path / "link-in-parent"
        os.symlink(real_dir, link_dir)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["input_paths"][0]))] = str(link_dir / "input.json")
        before = moved.read_bytes()
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "symlink" in out
        assert moved.read_bytes() == before

    def test_fifo_template_no_hang(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_T7)
        fifo = tmp_path / "fifo-template.json"
        os.mkfifo(fifo)
        argv = ["start"] + cli_base(fixture)
        argv[argv.index(str(fixture["template_path"]))] = str(fifo)
        rc, out, _err = run_cli(argv, capsys)
        assert rc == 1
        assert "not a regular file" in out


# ---------- 23b. no production time override ----------


class TestNoTimeOverride:
    def test_parser_has_no_now_or_time_options(self):
        parser = wiz.build_parser()
        for action in parser._actions:
            for option in action.option_strings:
                assert "now" not in option and "time" not in option
        # recursive check on subparsers
        for action in parser._actions:
            if hasattr(action, "choices") and action.choices:
                for sub in action.choices.values():
                    for sub_action in sub._actions:
                        for option in sub_action.option_strings:
                            assert "now" not in option and "time" not in option


# ---------- 24. defect-count resource containment ----------

import random  # noqa: E402
import time  # noqa: E402
import tracemalloc  # noqa: E402


def _value_entry(value):
    return {"kind": "value", "value": value}


def _blinded_answers_with_defects(count, answered_defects, packets_prefix="packets.0"):
    """In-memory answer mapping: scalar packet questions answered, count set,
    and the first `answered_defects` defects fully answered (all optional
    controls false)."""
    answers = {
        "sheet.reviewer_id": _value_entry("reviewer-hana"),
        f"{packets_prefix}.review_duration_seconds": _value_entry(300),
        f"{packets_prefix}.notes": _value_entry(""),
        f"{packets_prefix}.#defect_count": _value_entry(count),
    }
    for defect in range(answered_defects):
        base = f"{packets_prefix}.defect_reports.{defect}"
        answers[f"{base}.defect_id"] = _value_entry(f"d{defect}")
        answers[f"{base}.description"] = _value_entry("synthetic")
        answers[f"{base}.in_scope"] = _value_entry(True)
        answers[f"{base}.confidence"] = _value_entry("certain")
        answers[f"{base}.#has_function"] = _value_entry(False)
        answers[f"{base}.#has_line_start"] = _value_entry(False)
        answers[f"{base}.#has_line_end"] = _value_entry(False)
        answers[f"{base}.#has_severity"] = _value_entry(False)
    return answers


def _blinded_min_template(packet_count=1):
    return {
        "schema": wiz.SCHEMA_TRACK_A_BLINDED,
        "reviewer_id": "",
        "completion_declaration": False,
        "packets": [
            {"packet_id": f"p{i}", "review_duration_seconds": None, "defect_reports": [], "notes": ""}
            for i in range(packet_count)
        ],
        "boundary": "synthetic blinded boundary",
    }


class TestDefectCountResourceContainment:
    """#defect_count resource-exhaustion/session-bricking regression: the plan
    is never fully materialized at runtime, scans are constant-memory, and
    answer lookup is constant-time regardless of the declared count."""

    DRIVER = wiz.DRIVERS[wiz.SCHEMA_TRACK_A_BLINDED]

    def test_huge_count_nothing_answered_next_is_fast(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "300")[0] == 0
        assert answer(fixture, capsys, "packets.0.notes", "x")[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "200000")[0] == 0
        start = time.perf_counter()
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        elapsed = time.perf_counter() - start
        assert rc == 0
        payload = parse_stdout(out)
        assert payload["question_id"] == "packets.0.defect_reports.0.defect_id"
        assert elapsed < 5.0, f"next with count=200000 took {elapsed:.2f}s"

    def test_huge_count_deep_answer_lookup_is_fast(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "200000")[0] == 0
        start = time.perf_counter()
        rc, out, _err = answer(fixture, capsys, "packets.0.defect_reports.199999.defect_id", "deep-defect")
        elapsed = time.perf_counter() - start
        assert rc == 0, out
        assert elapsed < 5.0, f"deep answer lookup took {elapsed:.2f}s"
        # inactive membership still fails closed at depth
        rc, out, _err = answer(fixture, capsys, "packets.0.defect_reports.200000.defect_id", "nope")
        assert rc == 1
        assert "not active" in out

    def test_scan_memory_constant_for_huge_count(self):
        template = _blinded_min_template()
        answers = _blinded_answers_with_defects(200000, 0)
        tracemalloc.start()
        try:
            question = wiz._first_unanswered_lazy(self.DRIVER, template, None, answers)
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert question["question_id"] == "packets.0.defect_reports.0.defect_id"
        # 1.6M+ active questions, but the scan never materializes the plan:
        # peak stays a handful of KB, not hundreds of MB
        assert peak < 1_000_000, f"scan peak memory {peak} bytes"

    def test_scan_cost_proportional_to_answered_prefix_not_count(self):
        template = _blinded_min_template()
        answers = _blinded_answers_with_defects(200000, 3000)
        start = time.perf_counter()
        question = wiz._first_unanswered_lazy(self.DRIVER, template, None, answers)
        elapsed = time.perf_counter() - start
        assert question["question_id"] == "packets.0.defect_reports.3000.defect_id"
        assert elapsed < 5.0, f"scan over 3000-answered prefix took {elapsed:.2f}s"

    def test_worst_case_fully_answered_scan_bounded(self):
        # the absolute worst case — every defect of count=200000 fully answered,
        # so the scan must walk the whole contiguous prefix to reach the
        # completion declaration. memory stays constant; time stays well below
        # the cost of the state file such a session inherently carries.
        template = _blinded_min_template()
        answers = _blinded_answers_with_defects(200000, 200000)
        start = time.perf_counter()
        question = wiz._first_unanswered_lazy(self.DRIVER, template, None, answers)
        elapsed = time.perf_counter() - start
        assert question is not None
        assert question["question_id"] == "sheet.completion_declaration"
        assert elapsed < 5.0, f"worst-case full scan took {elapsed:.2f}s"

    def test_count_zero_completes_normally(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        for index in range(len(fixture["template"]["packets"])):
            assert answer(fixture, capsys, f"packets.{index}.review_duration_seconds", "300")[0] == 0
            assert answer(fixture, capsys, f"packets.{index}.notes", "x")[0] == 0
            assert answer(fixture, capsys, f"packets.{index}.#defect_count", "0")[0] == 0
        assert answer(fixture, capsys, "sheet.completion_declaration", "true")[0] == 0
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        assert rc == 0
        assert parse_stdout(out)["status"] == "ready_to_finish"
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0, out

    def test_correction_huge_to_small_inactivates_without_bricking(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "300")[0] == 0
        assert answer(fixture, capsys, "packets.0.notes", "x")[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "200000")[0] == 0
        assert answer(fixture, capsys, "packets.0.defect_reports.0.defect_id", "d0")[0] == 0
        assert answer(fixture, capsys, "packets.0.defect_reports.5.defect_id", "d5")[0] == 0
        start = time.perf_counter()
        rc, _out, _err = answer(fixture, capsys, "packets.0.#defect_count", "1")
        elapsed = time.perf_counter() - start
        assert rc == 0
        assert elapsed < 5.0, f"huge-to-small correction took {elapsed:.2f}s"
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        # defect 0 survives; defect 5 is inactive scratch, never silently reactivated
        assert "packets.0.defect_reports.0.defect_id" in state["answers"]
        assert "packets.0.defect_reports.5.defect_id" in state["inactive_answers"]
        assert "packets.0.defect_reports.5.defect_id" not in state["answers"]
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        assert parse_stdout(out)["question_id"] == "packets.0.defect_reports.0.description"

    def test_correction_small_to_huge_expands_without_bricking(self, tmp_path, capsys):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "300")[0] == 0
        assert answer(fixture, capsys, "packets.0.notes", "x")[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "1")[0] == 0
        start = time.perf_counter()
        rc, _out, _err = answer(fixture, capsys, "packets.0.#defect_count", "200000")
        elapsed = time.perf_counter() - start
        assert rc == 0
        assert elapsed < 5.0, f"small-to-huge correction took {elapsed:.2f}s"
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        assert parse_stdout(out)["question_id"] == "packets.0.defect_reports.0.defect_id"

    @pytest.mark.parametrize("literal", ["-1", "-200000", "1.5", "1e3", "2.0", "true", "0x10", ""])
    def test_invalid_count_lexicals_rejected(self, tmp_path, capsys, literal):
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = answer(fixture, capsys, "packets.0.#defect_count", literal)
        assert rc == 1
        state = json.loads((fixture["session_dir"] / "wizard-state.json").read_bytes().decode("utf-8"))
        assert "packets.0.#defect_count" not in state["answers"]

    def test_astronomical_count_does_not_expand_scan(self, tmp_path, capsys):
        # a huge but lexically valid integer is accepted as input semantics
        # require, yet nothing is materialized and the scan early-exits
        fixture = setup_session(tmp_path, wiz.SCHEMA_TRACK_A_BLINDED)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "sheet.reviewer_id", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "packets.0.review_duration_seconds", "300")[0] == 0
        assert answer(fixture, capsys, "packets.0.notes", "x")[0] == 0
        assert answer(fixture, capsys, "packets.0.#defect_count", "1000000000000")[0] == 0
        start = time.perf_counter()
        rc, out, _err = run_cli(["next"] + cli_base(fixture), capsys)
        elapsed = time.perf_counter() - start
        assert rc == 0
        assert parse_stdout(out)["question_id"] == "packets.0.defect_reports.0.defect_id"
        assert elapsed < 5.0

    def test_fast_scan_equivalence_oracle_randomized(self):
        """Randomized equivalence oracle: the analytic fast scan, the analytic
        membership constructor and the status qid iteration must agree exactly
        with the materialized exact plan across adversarial answer states."""
        rng = random.Random(20261213)
        driver = self.DRIVER
        confidence_values = ["certain", "uncertain"]
        for trial in range(40):
            packet_count = rng.choice([1, 1, 2, 3])
            count = rng.choice([0, 1, 2, 3, 5, 8])
            answers = {}
            # random scalar answers — sometimes missing, sometimes malformed
            if rng.random() < 0.8:
                answers["sheet.reviewer_id"] = _value_entry("r")
            for suffix, value in (("review_duration_seconds", 300), ("notes", ""), ("#defect_count", count)):
                roll = rng.random()
                if roll < 0.85:
                    answers[f"packets.0.{suffix}"] = _value_entry(value)
                elif roll < 0.95:
                    answers[f"packets.0.{suffix}"] = {"kind": "malformed", "value": value}
            # adversarial count values: negative / bool / float / string
            if rng.random() < 0.3:
                answers["packets.0.#defect_count"] = _value_entry(
                    rng.choice([-1, True, 1.5, "2", None])
                )
            effective_count = count if rng.random() < 0.9 else count
            for defect in range(effective_count):
                base = f"packets.0.defect_reports.{defect}"
                for field in ("defect_id", "description", "in_scope", "confidence"):
                    if rng.random() < 0.75:
                        value = rng.choice(confidence_values) if field == "confidence" else (
                            True if field == "in_scope" else f"{field}-{defect}"
                        )
                        answers[f"{base}.{field}"] = _value_entry(value)
                for opt in ("function", "line_start", "line_end", "severity"):
                    has_roll = rng.random()
                    if has_roll < 0.6:
                        has_value = rng.random() < 0.5
                        answers[f"{base}.#has_{opt}"] = _value_entry(has_value)
                        if has_value and rng.random() < 0.8:
                            answers[f"{base}.{opt}"] = _value_entry(7 if "line" in opt else f"{opt}-x")
                    elif has_roll < 0.7:
                        # control answered false but stale value present — the
                        # value question must not be active (never reactivated)
                        answers[f"{base}.#has_{opt}"] = _value_entry(False)
                        answers[f"{base}.{opt}"] = _value_entry(7 if "line" in opt else f"{opt}-x")
            if rng.random() < 0.7:
                answers["sheet.completion_declaration"] = _value_entry(True)

            template = _blinded_min_template(packet_count)
            # scatter scalar/defect answers across additional packets too
            for extra_index in range(1, packet_count):
                eprefix = f"packets.{extra_index}"
                if rng.random() < 0.7:
                    answers[f"{eprefix}.review_duration_seconds"] = _value_entry(300)
                    answers[f"{eprefix}.notes"] = _value_entry("")
                    extra_count = rng.choice([0, 1, 2])
                    answers[f"{eprefix}.#defect_count"] = _value_entry(extra_count)
                    for defect in range(extra_count):
                        ebase = f"{eprefix}.defect_reports.{defect}"
                        for field in ("defect_id", "description", "in_scope", "confidence"):
                            if rng.random() < 0.7:
                                answers[f"{ebase}.{field}"] = _value_entry("x" if field != "in_scope" else True)
                        for opt in ("function", "severity"):
                            if rng.random() < 0.6:
                                answers[f"{ebase}.#has_{opt}"] = _value_entry(False)
            oracle_plan = wiz.active_question_plan(driver, template, None, answers)
            oracle_first = wiz.first_unanswered_question(oracle_plan, answers)
            fast_first = wiz._first_unanswered_lazy(driver, template, None, answers)
            assert fast_first == oracle_first, f"trial {trial}: first-unanswered divergence"
            oracle_qids = [q["question_id"] for q in oracle_plan]
            assert list(wiz._blinded_iter_active_qids(template, answers)) == oracle_qids, (
                f"trial {trial}: status qid iteration divergence"
            )
            probes = list(oracle_qids[:: max(1, len(oracle_qids) // 7)]) + [
                "packets.0.defect_reports.0.defect_id",
                "packets.0.defect_reports.99.defect_id",
                "packets.0.defect_reports.-1.defect_id",
                "packets.0.defect_reports.01.defect_id",
                "packets.1.defect_reports.0.defect_id",
                "packets.0.defect_reports.0.#has_function",
                "packets.0.defect_reports.0.function",
                "packets.0.#defect_count",
                "sheet.reviewer_id",
                "sheet.completion_declaration",
                "sheet.nonexistent",
                "packets",
                "packets.x.defect_reports.0.defect_id",
                "packets.0.defect_reports.².defect_id",
                "packets.٠.defect_reports.0.defect_id",
                "packets.+0.defect_reports.0.defect_id",
                "packets.00.defect_reports.0.defect_id",
                "",
            ]
            for probe in probes:
                oracle_question = wiz._require_active_question(oracle_plan, probe)
                fast_question = wiz._find_active_question_lazy(driver, template, None, answers, probe)
                assert fast_question == oracle_question, f"trial {trial}: membership divergence for {probe!r}"

    def test_fast_scan_optional_expansion_exact(self):
        # optional value questions active exactly when the control is true —
        # pinned against the materialized oracle for every combination
        driver = self.DRIVER
        template = _blinded_min_template()
        for has_function, has_line_start in ((True, True), (True, False), (False, True), (False, False)):
            answers = _blinded_answers_with_defects(1, 0)
            base = "packets.0.defect_reports.0"
            answers[f"{base}.#has_function"] = _value_entry(has_function)
            answers[f"{base}.#has_line_start"] = _value_entry(has_line_start)
            oracle_plan = wiz.active_question_plan(driver, template, None, answers)
            assert list(wiz._blinded_iter_active_qids(template, answers)) == [
                q["question_id"] for q in oracle_plan
            ]
            for q in oracle_plan:
                fast = wiz._find_active_question_lazy(driver, template, None, answers, q["question_id"])
                assert fast == q


# ---------- werkzeug positive-control driver ----------


class TestWerkzeugDriver:
    """Werkzeug driver mirror coverage: identical mechanics to the starlette
    driver through the shared positive-control dispatch, target-specific
    schema/cohort/evidence literals only. Never proof that any verdict is true."""

    def _fixture(self, tmp_path):
        return setup_session(tmp_path, wiz.SCHEMA_WERKZEUG)

    def _finish(self, fixture, capsys):
        fill_werkzeug_answers(fixture, capsys)
        return finish_session(fixture, capsys)

    def test_driver_registration_exact(self):
        driver = wiz.DRIVERS[wiz.SCHEMA_WERKZEUG]
        assert driver["workflow"] == "werkzeug-positive-control"
        assert driver["sheet_kind"] == "positive-control-adjudication"
        assert driver["review_stage"] == "single-stage"
        assert driver["question_plan_version"] == "werkzeug-positive-control-v1"
        assert driver["driver_id"] == "werkzeug-positive-control-adjudication"
        assert driver["requires_evidence_root"] is True
        assert driver["requires_prior_session"] is False
        assert wiz.SCHEMA_WERKZEUG == "mumei-demo.werkzeug-positive-control-adjudication/v0"

    def test_golden_sequence_finish_confirm(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = self._finish(fixture, capsys)
        assert rc == 0
        payload = parse_stdout(out)
        assert payload["status"] == "draft_generated"
        assert payload["validation_scope"] == wiz.SCOPE_EVIDENCE_ROOT
        draft = fixture["session_dir"] / "wizard-draft-sheet.json"
        rc, out, _err = run_cli(["confirm"] + cli_base(fixture) + ["--sheet-sha256", payload["draft_sha256"]], capsys)
        assert rc == 0
        assert parse_stdout(out)["status"] == "final_confirmed"

    def test_sheet_structure_amendment_absent_and_immutable_carryover(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        rc, out, _err = self._finish(fixture, capsys)
        assert rc == 0
        raw = (fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes()
        assert raw == wiz.canonical_sheet_bytes(json.loads(raw.decode("utf-8")))
        sheet = json.loads(raw.decode("utf-8"))
        # OQ-1(b) pin: self-contained preregistration — amendment key never materializes
        assert "amendment" not in sheet
        assert sheet["schema"] == "mumei-demo.werkzeug-positive-control-adjudication/v0"
        assert sheet["cohort"] == werkzeug_adj.COHORT
        assert sheet["adjudicator"] == PSEUDONYM
        assert sheet["adjudicated_at_utc"] == FIXED_NOW
        assert sheet["conflict_of_interest"] is None
        assert sheet["independence_declarations"] == {
            "not_machine_output_producer": True,
            "not_target_selector": True,
            "not_audit_implementation_author": True,
        }
        assert sheet["rows"][0]["decision"] == "positive_control_true_positive"
        assert sheet["rows"][0]["rationale"] == "synthetic row rationale"
        assert sheet["rows"][0]["source_lines"] == [1, 2]
        assert sheet["rows"][1]["decision"] == "pending"
        # immutable binding fields carry the pristine template values exactly
        template = fixture["template"]
        for key in ("target_manifest_sha256", "triage_verdicts_sha256", "boundary", "schema", "cohort"):
            assert sheet[key] == template[key]
        for index, row in enumerate(template["rows"]):
            for key in ("row_id", "run_id", "finding_index", "fingerprint"):
                assert sheet["rows"][index][key] == row[key]

    def test_nonvacuity_answer_change_flips_digest(self, tmp_path, capsys):
        digests = []
        for label, rationale in (("one", "synthetic row rationale"), ("two", "a different human rationale")):
            base = tmp_path / label
            base.mkdir()
            fixture = setup_session(base, wiz.SCHEMA_WERKZEUG)
            assert start_session(fixture, capsys)[0] == 0
            rows = fixture["template"]["rows"]
            for index in range(len(rows)):
                use_decision = "positive_control_true_positive" if index == 0 else "pending"
                assert answer(fixture, capsys, f"rows.{index}.decision", use_decision)[0] == 0
                assert answer(fixture, capsys, f"rows.{index}.rationale", rationale if index == 0 else "")[0] == 0
                assert answer(fixture, capsys, f"rows.{index}.source_lines", "[1, 2]" if index == 0 else "[]")[0] == 0
            assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
            assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
            assert answer(fixture, capsys, "sheet.independence_declarations.not_machine_output_producer", "true")[0] == 0
            assert answer(fixture, capsys, "sheet.independence_declarations.not_target_selector", "true")[0] == 0
            assert answer(fixture, capsys, "sheet.independence_declarations.not_audit_implementation_author", "true")[0] == 0
            rc, out, _err = finish_session(fixture, capsys)
            assert rc == 0
            digests.append(parse_stdout(out)["draft_sha256"])
        assert digests[0] != digests[1]

    def test_requires_evidence_root_start_finish_confirm(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        argv = ["--session-dir", str(fixture["session_dir"]), "--template", str(fixture["template_path"])]
        for path in fixture["input_paths"]:
            argv += ["--input-artifact", str(path)]
        rc, out, _err = run_cli(["start"] + argv, capsys)
        assert rc == 1
        assert "werkzeug positive control requires --evidence-root" in out
        assert start_session(fixture, capsys)[0] == 0
        fill_werkzeug_answers(fixture, capsys)
        rc, out, _err = run_cli(["finish"] + argv, capsys)
        assert rc == 1
        assert "werkzeug positive control finish requires --evidence-root" in out
        rc, out, _err = self._finish(fixture, capsys)
        assert rc == 0
        digest = parse_stdout(out)["draft_sha256"]
        rc, out, _err = run_cli(["confirm"] + argv + ["--sheet-sha256", digest], capsys)
        assert rc == 1
        assert "werkzeug positive control confirm requires --evidence-root" in out

    def test_wrong_packet_input_schema_rejects_with_werkzeug_label(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        bad = tmp_path / "bad-input.json"
        write_json(bad, {"schema": "mumei-demo.starlette-positive-control-adjudication-packet/v0", "rows": []})
        argv = ["--session-dir", str(fixture["session_dir"]), "--template", str(fixture["template_path"]),
                "--input-artifact", str(bad), "--evidence-root", str(fixture["evidence_root"])]
        rc, out, _err = run_cli(["start"] + argv, capsys)
        assert rc == 1
        assert "input packet schema mismatch for werkzeug positive control" in out

    def test_two_packet_inputs_rejected(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        second = tmp_path / "second-packet.json"
        write_json(second, dict(fixture["inputs"][0], note="distinct bytes"))
        argv = cli_base(fixture) + ["--input-artifact", str(second)]
        rc, out, _err = run_cli(["start"] + argv, capsys)
        assert rc == 1
        assert "werkzeug driver requires exactly one adjudication packet input" in out

    def test_invented_decisions_never_accepted(self, tmp_path, capsys):
        """needs_more_context/uncertain/arbitrary strings are outside the fixed
        decision enum — the wizard cannot be driven into a decisive-looking or
        invented state through them."""
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        for invented in ("needs_more_context", "uncertain", "missing", "malformed", "true", "approved"):
            rc, out, _err = answer(fixture, capsys, "rows.0.decision", invented)
            assert rc == 1, invented
            assert "outside" in out or "enum" in out or "invalid" in out

    def test_all_pending_finish_never_decisive(self, tmp_path, capsys):
        """All-pending completion is honest non-decisive output: adjudicator,
        timestamp and declarations stay null, nothing is invented."""
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        rows = fixture["template"]["rows"]
        for index in range(len(rows)):
            assert answer(fixture, capsys, f"rows.{index}.decision", "pending")[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.rationale", "")[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.source_lines", "[]")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0
        sheet = json.loads((fixture["session_dir"] / "wizard-draft-sheet.json").read_bytes().decode("utf-8"))
        assert sheet["adjudicator"] is None
        assert sheet["adjudicated_at_utc"] is None
        assert sheet["independence_declarations"] == {
            "not_machine_output_producer": None,
            "not_target_selector": None,
            "not_audit_implementation_author": None,
        }
        assert all(row["decision"] == "pending" for row in sheet["rows"])

    def test_candidate_decision_on_noncandidate_row_fails(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        rows = fixture["template"]["rows"]
        noncandidate = 1  # synthetic fixture row 1 is candidate_match False
        assert answer(fixture, capsys, f"rows.{noncandidate}.decision", "positive_control_true_positive")[0] == 0
        assert answer(fixture, capsys, f"rows.{noncandidate}.rationale", "synthetic")[0] == 0
        assert answer(fixture, capsys, f"rows.{noncandidate}.source_lines", "[1]")[0] == 0
        other = 0
        assert answer(fixture, capsys, f"rows.{other}.decision", "pending")[0] == 0
        assert answer(fixture, capsys, f"rows.{other}.rationale", "")[0] == 0
        assert answer(fixture, capsys, f"rows.{other}.source_lines", "[]")[0] == 0
        assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
        assert answer(fixture, capsys, "sheet.independence_declarations.not_machine_output_producer", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.independence_declarations.not_target_selector", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.independence_declarations.not_audit_implementation_author", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "candidate" in out

    def test_prefilled_template_row_rejects_start(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        template = json.loads(fixture["template_path"].read_bytes().decode("utf-8"))
        template["rows"][0]["decision"] = "false_positive"
        write_json(fixture["template_path"], template)
        fixture["template"] = template
        rc, out = start_session(fixture, capsys)
        assert rc == 1
        assert "prefilled" in out

    def test_resume_across_status_and_idempotent_answer(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        assert answer(fixture, capsys, "rows.0.decision", "positive_control_true_positive")[0] == 0
        rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
        assert rc == 0
        # idempotent correction path: re-answering the same question succeeds
        assert answer(fixture, capsys, "rows.0.decision", "positive_control_true_positive")[0] == 0
        rows = fixture["template"]["rows"]
        for index in range(len(rows)):
            if index == 0:
                continue
            assert answer(fixture, capsys, f"rows.{index}.decision", "pending")[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.rationale", "")[0] == 0
            assert answer(fixture, capsys, f"rows.{index}.source_lines", "[]")[0] == 0
        assert answer(fixture, capsys, "rows.0.rationale", "synthetic row rationale")[0] == 0
        assert answer(fixture, capsys, "rows.0.source_lines", "[1, 2]")[0] == 0
        assert answer(fixture, capsys, "sheet.adjudicator", PSEUDONYM)[0] == 0
        assert answer(fixture, capsys, "sheet.#has_conflict_of_interest", "false")[0] == 0
        assert answer(fixture, capsys, "sheet.independence_declarations.not_machine_output_producer", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.independence_declarations.not_target_selector", "true")[0] == 0
        assert answer(fixture, capsys, "sheet.independence_declarations.not_audit_implementation_author", "true")[0] == 0
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0

    def test_strict_json_state_corruption_fails_closed(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        state_path = fixture["session_dir"] / "wizard-state.json"
        for corrupt in (b'{"a": NaN}', b'{"a": 1e999}', b'{"a": 1, "a": 2}'):
            state_path.write_bytes(corrupt)
            rc, out, _err = run_cli(["status"] + cli_base(fixture), capsys)
            assert rc == 1, corrupt

    def test_symlink_draft_write_refused_victim_unchanged(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        victim = tmp_path / "victim.json"
        victim.write_bytes(b"victim-bytes")
        draft = fixture["session_dir"] / "wizard-draft-sheet.json"
        os.symlink(victim, draft)
        fill_werkzeug_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert victim.read_bytes() == b"victim-bytes"
        assert draft.is_symlink()

    def test_evidence_tamper_fails_closed(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        fill_werkzeug_answers(fixture, capsys)
        target = fixture["evidence_root"] / "inputs" / "vulnerable" / "werkzeug" / "sansio" / "multipart.py"
        target.write_bytes(b"tampered\n")
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1

    def test_missing_evidence_artifact_fails_closed(self, tmp_path, capsys):
        fixture = self._fixture(tmp_path)
        assert start_session(fixture, capsys)[0] == 0
        fill_werkzeug_answers(fixture, capsys)
        (fixture["evidence_root"] / "triage_verdicts.json").unlink()
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 1
        assert "evidence root validation failed closed" in out

    def test_starlette_driver_unchanged_alongside(self, tmp_path, capsys):
        """Both drivers coexist: starlette golden flow still validates with its
        own evidence root after the werkzeug registration."""
        fixture = setup_session(tmp_path, wiz.SCHEMA_STARLETTE)
        assert start_session(fixture, capsys)[0] == 0
        fill_starlette_answers(fixture, capsys)
        rc, out, _err = finish_session(fixture, capsys)
        assert rc == 0
        assert parse_stdout(out)["validation_scope"] == wiz.SCOPE_EVIDENCE_ROOT
