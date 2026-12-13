"""T7 C2 scorer opt-in strict provenance binding integration tests (PR-2).

Default scorer behavior is unchanged except the additive honest
`provenance_binding` report field; strict mode requires every sheet to bind
against a sealed I1 session or no report is written at all.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import scripts.t7c2_blinded_packets as t7  # noqa: E402
import verify_scored_sheet_provenance as vsp  # noqa: E402

I1_SCRIPT = ROOT / "scripts/human_intake.py"
SCORER = ROOT / "scripts/t7c2_blinded_packets.py"

BOUNDARY = t7.PROVENANCE_BINDING_BOUNDARY


def i1(*args):
    return subprocess.run([sys.executable, str(I1_SCRIPT)] + [str(a) for a in args], capture_output=True)


def scorer(*args):
    return subprocess.run(
        [sys.executable, str(SCORER), "score"] + [str(a) for a in args], capture_output=True, text=True
    )


def _z3_backed_cohort():
    """Z3-shaped fixture cohort, replicated from the schema-registry test helper."""
    import dataclasses

    out = []
    for case in t7.DEFAULT_COHORT:
        relation = "weakening" if case.strength_relation == "vacuous" else case.strength_relation
        vacuous = case.strength_relation == "vacuous"
        out.append(
            dataclasses.replace(
                case,
                strength_relation=relation,
                z3_strength_report={
                    "solver_engine": "z3",
                    "z3_version": "5.4.1-test",
                    "comparison_schema": "mumei-agent.spec-strength/v1",
                    "relation": relation,
                    "weakening_detected": relation in ("weakening", "incomparable"),
                    "vacuity_detected": vacuous,
                    "before_requires_satisfiable": True,
                    "after_requires_satisfiable": not vacuous,
                    "contract_satisfiable": not vacuous,
                    "before_spec_sha256": hashlib.sha256(case.before_contract.encode()).hexdigest(),
                    "after_spec_sha256": hashlib.sha256(case.after_contract.encode()).hexdigest(),
                    "raw_report_sha256": hashlib.sha256((case.case_key + ":raw").encode()).hexdigest(),
                    "reasons": ["unit-test Z3-shaped fixture"],
                    "checks": {
                        "after_requires_satisfiable": not vacuous,
                        "after_contract_satisfiable": not vacuous,
                        "after_contract_realizable": not vacuous,
                        "before_requires_satisfiable": True,
                        "before_ensures_tautological": False,
                        "after_ensures_tautological": False,
                        "req_before_implies_after": False,
                        "req_after_implies_before": True,
                        "ens_after_implies_before_on_after_req": True,
                        "ens_before_implies_after_on_after_req": True,
                    },
                    "interpretation_ceiling": "unit-test fixture",
                },
            )
        )
    return tuple(out)


def valid_score_inputs():
    manifest, _packets, answer_key, _template = t7.build_blinded_bundle(
        cohort=_z3_backed_cohort(),
        rehearsal_only=False,
    )
    sheet = {
        "schema": t7.SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": entry["packet_id"],
                "verdict": entry["expected_verdict"],
                "duration_seconds": 20.0,
                "rationale": "Checked the contract transition.",
            }
            for entry in answer_key["entries"]
        ],
    }
    return manifest, answer_key, sheet


@pytest.fixture()
def score_setup(tmp_path):
    """Valid score inputs on disk: manifest, answer key, verdict sheet bytes."""
    manifest, answer_key, sheet = valid_score_inputs()
    manifest_path = tmp_path / "manifest.json"
    key_path = tmp_path / "answer_key.json"
    sheet_path = tmp_path / "sheet.json"
    manifest_path.write_bytes(t7._canonical_json_bytes(manifest))
    key_path.write_bytes(t7._canonical_json_bytes(answer_key))
    sheet_path.write_bytes(t7._canonical_json_bytes(sheet))
    return {
        "tmp": tmp_path,
        "manifest": manifest_path,
        "answer_key": key_path,
        "sheet": sheet_path,
        "sheet_bytes": sheet_path.read_bytes(),
    }


def seal_session(tmp_path, sheet_bytes: bytes, tag="session"):
    """Build a fully sealed I1 session whose terminal sheet bytes are exactly
    `sheet_bytes`, driven through the real I1 CLI."""
    sd = tmp_path / tag
    sd.mkdir()
    binding = hashlib.sha256(b"cohort-binding").hexdigest()
    r = i1("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", binding)
    assert r.returncode == 0, r.stderr
    sheet_input = tmp_path / f"{tag}-input.json"
    sheet_input.write_bytes(sheet_bytes)
    r = i1("capture", "--session-dir", sd, "--purpose", "judgment-answer",
           "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet_input)
    assert r.returncode == 0, r.stderr
    r = i1("materialize", "--session-dir", sd, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = tmp_path / f"{tag}-report.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    r = i1("record-validation", "--session-dir", sd, "--sheet", "draft-sheet.json",
           "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 0, r.stderr
    r = i1("present", "--session-dir", sd, "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("capture", "--session-dir", sd, "--purpose", "attestation",
           "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
           "--raw-file", sd / "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("seal", "--session-dir", sd, "--sheet", "draft-sheet.json",
           "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "2")
    assert r.returncode == 0, r.stderr
    return sd


def base_args(setup):
    return ["--manifest", setup["manifest"], "--answer-key", setup["answer_key"], "--verdicts", setup["sheet"]]


# ---------- default mode: unchanged behavior + honest additive field ----------

def test_default_mode_report_has_unbound_provenance_field(score_setup):
    result = scorer(*base_args(score_setup))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    binding = report["provenance_binding"]
    assert binding == {
        "mode": "unbound",
        "verdict_artifact_sha256s": [],
        "boundary": BOUNDARY,
    }


def test_default_mode_scoring_results_unchanged(score_setup):
    result = scorer(*base_args(score_setup))
    report = json.loads(result.stdout)
    assert report["t7_c2_status"] == "measured"
    assert report["problems"] == []
    assert report["reviewer_count"] == 1
    assert report["overall_agreement_rate"] == 1.0


def test_default_mode_only_additive_key_diff(score_setup):
    """The only diff vs the library-scored object is the strict-mode replacement;
    the library default itself carries the unbound field — byte uniform shape."""
    manifest = json.loads(score_setup["manifest"].read_text())
    answer_key = json.loads(score_setup["answer_key"].read_text())
    sheet = json.loads(score_setup["sheet"].read_text())
    report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert report["provenance_binding"]["mode"] == "unbound"
    cli_result = scorer(*base_args(score_setup))
    cli_report = json.loads(cli_result.stdout)
    assert set(cli_report) == set(report)


def test_library_report_keys_exact_including_additive_field():
    manifest, answer_key, sheet = valid_score_inputs()
    report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert "provenance_binding" in report
    assert set(report["provenance_binding"]) == {"mode", "verdict_artifact_sha256s", "boundary"}


# ---------- strict mode: bound ----------

def test_strict_bound_valid_sheet(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    binding = report["provenance_binding"]
    assert binding["mode"] == "strict"
    assert len(binding["verdict_artifact_sha256s"]) == 1
    assert all(len(d) == 64 for d in binding["verdict_artifact_sha256s"])
    assert binding["boundary"] == BOUNDARY
    # digest matches an independent verifier computation over the same bytes/session
    verdict = vsp.verify_sheet_provenance(sheet_bytes=score_setup["sheet_bytes"], session_dir=session)
    assert verdict["verdict"] == "bound"
    expected = hashlib.sha256(vsp.verdict_canonical_bytes(verdict)).hexdigest()
    assert binding["verdict_artifact_sha256s"][0] == expected


def test_strict_mode_scoring_results_identical_to_default(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    strict = json.loads(scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}").stdout)
    default = json.loads(scorer(*base_args(score_setup)).stdout)
    for key in strict:
        if key == "provenance_binding":
            continue
        assert strict[key] == default[key], f"scoring key {key} differs between strict and default"


def test_strict_mode_output_file_written(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    out = score_setup["tmp"] / "report.json"
    result = scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}")
    assert result.returncode == 0, result.stderr
    report = json.loads(out.read_bytes())
    assert report["provenance_binding"]["mode"] == "strict"


# ---------- strict mode: unbound fail-closed, no report ----------

def _assert_no_report(result, out=None):
    assert result.returncode != 0
    assert "provenance" in result.stderr.lower() or "unbound" in result.stderr.lower()
    parsed_stdout = result.stdout.strip()
    if parsed_stdout:
        pytest.fail(f"stdout must not carry a report in strict-failure mode, got: {parsed_stdout[:120]}")
    if out is not None:
        assert not out.exists()


def test_strict_sheet_bytes_mismatch(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    mutated = score_setup["sheet_bytes"] + b" "
    score_setup["sheet"].write_bytes(mutated)
    out = score_setup["tmp"] / "out-report.json"
    result = scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result, out)


def test_strict_sheet_missing_provenance_session(score_setup):
    missing = score_setup["tmp"] / "no-such-session"
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={missing}")
    _assert_no_report(result)


def test_strict_sheet_malformed_session_dir(score_setup):
    bogus = score_setup["tmp"] / "bogus-session"
    bogus.mkdir()
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={bogus}")
    _assert_no_report(result)


def _rewrite_json_file(path, mutate):
    obj = json.loads(path.read_text())
    mutate(obj)
    path.write_text(json.dumps(obj))


def test_strict_sheet_bytes_mismatch_same_length(score_setup):
    """Same length, different content: distinct sheet-bytes-mismatch vocabulary."""
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    mutated = bytearray(score_setup["sheet_bytes"])
    digit_positions = [i for i, b in enumerate(mutated) if b == ord("0")]
    assert digit_positions, "fixture sheet must contain a '0' digit to flip"
    mutated[digit_positions[len(digit_positions) // 2]] = ord("1")
    score_setup["sheet"].write_bytes(bytes(mutated))
    out = score_setup["tmp"] / "out-report.json"
    result = scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result, out)
    assert "sheet-bytes-mismatch" in result.stderr


def test_strict_sheet_byte_count_mismatch_vocabulary(score_setup):
    """Tampered declared byte count in provenance: distinct sheet-byte-count-mismatch vocabulary."""
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    prov_path = session / "provenance.json"
    provenance = json.loads(prov_path.read_text())
    provenance["canonical_sheet_byte_count"] = provenance["canonical_sheet_byte_count"] + 1
    prov_path.write_text(json.dumps(provenance))
    out = score_setup["tmp"] / "out-report.json"
    result = scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result, out)
    assert "sheet-byte-count-mismatch" in result.stderr


def _seal_session_two_entries(tmp_path, sheet_bytes, tag="session-two"):
    """Sealed session whose answer/validation provenance lists have two entries each."""
    sd = tmp_path / tag
    sd.mkdir()
    binding = hashlib.sha256(b"cohort-binding").hexdigest()
    r = i1("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", binding)
    assert r.returncode == 0, r.stderr
    sheet_input = tmp_path / f"{tag}-input.json"
    sheet_input.write_bytes(sheet_bytes)
    for _ in range(2):
        r = i1("capture", "--session-dir", sd, "--purpose", "judgment-answer",
               "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet_input)
        assert r.returncode == 0, r.stderr
    r = i1("materialize", "--session-dir", sd, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = tmp_path / f"{tag}-report.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    for _ in range(2):
        r = i1("record-validation", "--session-dir", sd, "--sheet", "draft-sheet.json",
               "--validator-name", "test-validator", "--validator-report", report)
        assert r.returncode == 0, r.stderr
    r = i1("present", "--session-dir", sd, "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("capture", "--session-dir", sd, "--purpose", "attestation",
           "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
           "--raw-file", sd / "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("seal", "--session-dir", sd, "--sheet", "draft-sheet.json",
           "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "3")
    assert r.returncode == 0, r.stderr
    return sd


def test_strict_chain_order_reversed_unbound(score_setup):
    session = _seal_session_two_entries(score_setup["tmp"], score_setup["sheet_bytes"])
    provenance = json.loads((session / "provenance.json").read_text())
    assert len(provenance["validation_artifact_sha256s"]) == 2
    provenance["validation_artifact_sha256s"].reverse()
    (session / "provenance.json").write_text(json.dumps(provenance))
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result)
    assert "chain-digest-mismatch" in result.stderr


def _copy_capture(session_dir, source_index, target_index):
    src = json.loads((session_dir / f"capture-{source_index:06d}.json").read_text())
    src["capture_index"] = target_index
    (session_dir / f"capture-{target_index:06d}.json").write_bytes(
        (json.dumps(src, indent=2, ensure_ascii=False) + "\n").encode()
    )


def test_strict_chain_extra_capture_unbound(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    _copy_capture(session, 1, 3)
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result)
    assert "chain-digest-mismatch" in result.stderr


def _attestation_capture_index(session_dir):
    for capture in sorted(session_dir.glob("capture-*.json")):
        if json.loads(capture.read_text())["purpose"] == "attestation":
            return capture
    raise AssertionError("no attestation capture found")


def test_strict_attestation_zero_unbound(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    _attestation_capture_index(session).unlink()
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result)


def test_strict_attestation_multiple_unbound(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    attestation = _attestation_capture_index(session)
    source_index = int(attestation.stem.split("-")[1])
    _copy_capture(session, source_index, 9)
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result)


def test_strict_chain_validation_list_mutated(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    provenance = json.loads((session / "provenance.json").read_text())
    # exact-order equality closure: a duplicated digest entry must break binding
    provenance["validation_artifact_sha256s"] = provenance["validation_artifact_sha256s"] + provenance["validation_artifact_sha256s"]
    (session / "provenance.json").write_text(json.dumps(provenance))
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result)


def test_strict_chain_capture_entry_missing(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    captures = sorted(session.glob("capture-*.json"))
    assert captures
    captures[0].unlink()
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    _assert_no_report(result)


def test_strict_extra_unbound_sheet_rejected(score_setup):
    """Two sheets, one bound one unbound: strict invocation must fail closed."""
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    second = score_setup["tmp"] / "sheet2.json"
    second.write_bytes(score_setup["sheet_bytes"])
    second_session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"] + b" ", tag="session2")
    args = ["--manifest", score_setup["manifest"], "--answer-key", score_setup["answer_key"],
            "--verdicts", score_setup["sheet"], second,
            "--sheet-provenance", f"{score_setup['sheet']}={session}",
            "--sheet-provenance", f"{second}={second_session}"]
    result = scorer(*args)
    _assert_no_report(result)


def test_strict_multi_sheet_both_bound(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    second = score_setup["tmp"] / "sheet2.json"
    second.write_bytes(score_setup["sheet_bytes"])
    session2 = seal_session(score_setup["tmp"], score_setup["sheet_bytes"], tag="session2")
    args = ["--manifest", score_setup["manifest"], "--answer-key", score_setup["answer_key"],
            "--verdicts", score_setup["sheet"], second,
            "--sheet-provenance", f"{score_setup['sheet']}={session}",
            "--sheet-provenance", f"{second}={session2}"]
    result = scorer(*args)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert len(report["provenance_binding"]["verdict_artifact_sha256s"]) == 2


# ---------- strict write-once output semantics ----------


def _bound_invocation(score_setup, out):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    return (
        [*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}"],
        session,
    )


def test_strict_differing_preexisting_output_rejected(score_setup):
    out = score_setup["tmp"] / "out-report.json"
    out.write_bytes(b"prior differing evidence")
    args, _session = _bound_invocation(score_setup, out)
    result = scorer(*args)
    assert result.returncode != 0
    assert result.stdout == ""
    assert "traceback" not in result.stderr.lower()
    assert out.read_bytes() == b"prior differing evidence"


def test_strict_byte_identical_preexisting_output_tolerated(score_setup):
    out = score_setup["tmp"] / "out-report.json"
    args, _session = _bound_invocation(score_setup, out)
    first = scorer(*args)
    assert first.returncode == 0, first.stderr
    identical_bytes = out.read_bytes()
    second = scorer(*args)
    assert second.returncode == 0, second.stderr
    assert out.read_bytes() == identical_bytes


def test_strict_output_symlink_victim_untouched(score_setup):
    victim = score_setup["tmp"] / "victim.json"
    victim.write_bytes(b"victim bytes")
    out = score_setup["tmp"] / "out-report.json"
    out.symlink_to(victim)
    args, _session = _bound_invocation(score_setup, out)
    result = scorer(*args)
    assert result.returncode != 0
    assert victim.read_bytes() == b"victim bytes"
    assert out.is_symlink()


def test_strict_no_partial_output_on_write_conflict(score_setup):
    out = score_setup["tmp"] / "out-report.json"
    out.write_bytes(b"prior differing evidence")
    sibling = score_setup["tmp"] / "sibling-keep.json"
    sibling.write_bytes(b"sibling")
    args, _session = _bound_invocation(score_setup, out)
    result = scorer(*args)
    assert result.returncode != 0
    assert out.read_bytes() == b"prior differing evidence"
    leftovers = [p for p in score_setup["tmp"].iterdir() if p.name.startswith("out-report") and p != out]
    assert leftovers == []
    assert sibling.read_bytes() == b"sibling"


def test_strict_unbound_never_writes_even_write_once_path(score_setup):
    """Unbound strict invocation must not create the output at all (verify-first)."""
    out = score_setup["tmp"] / "out-report.json"
    missing = score_setup["tmp"] / "no-session"
    result = scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={missing}")
    assert result.returncode != 0
    assert not out.exists()


def test_default_mode_output_replace_semantics_unchanged(score_setup):
    """Default mode keeps atomic-replace semantics: differing pre-existing output is replaced."""
    out = score_setup["tmp"] / "out-report.json"
    out.write_bytes(b"prior differing evidence")
    result = scorer(*base_args(score_setup), "--output", out)
    assert result.returncode == 0, result.stderr
    assert out.read_bytes() != b"prior differing evidence"
    report = json.loads(out.read_bytes())
    assert report["provenance_binding"]["mode"] == "unbound"


# ---------- strict invocation grammar ----------

def test_malformed_pair_rejected(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    result = scorer(*base_args(score_setup), "--sheet-provenance", "no-equals-sign")
    assert result.returncode != 0
    assert "malformed" in result.stderr.lower()


def test_duplicate_sheet_pair_rejected(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    result = scorer(
        *base_args(score_setup),
        "--sheet-provenance", f"{score_setup['sheet']}={session}",
        "--sheet-provenance", f"{score_setup['sheet']}={session}",
    )
    assert result.returncode != 0
    assert "duplicate" in result.stderr.lower()


def test_unpaired_sheet_in_strict_invocation_rejected(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    extra = score_setup["tmp"] / "extra-sheet.json"
    extra.write_bytes(score_setup["sheet_bytes"])
    args = ["--manifest", score_setup["manifest"], "--answer-key", score_setup["answer_key"],
            "--verdicts", score_setup["sheet"], extra,
            "--sheet-provenance", f"{score_setup['sheet']}={session}"]
    result = scorer(*args)
    assert result.returncode != 0
    assert "exactly one" in result.stderr.lower()


def test_pair_without_matching_sheet_rejected(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    result = scorer(
        "--manifest", score_setup["manifest"], "--answer-key", score_setup["answer_key"],
        "--verdicts", score_setup["sheet"],
        "--sheet-provenance", f"/some/other/path.json={session}",
    )
    assert result.returncode != 0


# ---------- strict JSON input boundary ----------

def test_sheet_with_duplicate_key_rejected(score_setup):
    raw = score_setup["sheet_bytes"].decode()
    score_setup["sheet"].write_text(raw[:-2] + ', "schema": "duplicate-injected"}')
    result = scorer(*base_args(score_setup))
    assert result.returncode != 0


def test_sheet_with_nan_literal_rejected(score_setup):
    score_setup["sheet"].write_text('{"schema": "x", "value": NaN}')
    result = scorer(*base_args(score_setup))
    assert result.returncode != 0


def test_sheet_with_overflow_numeric_rejected(score_setup):
    score_setup["sheet"].write_text('{"schema": "x", "value": 1e999}')
    result = scorer(*base_args(score_setup))
    assert result.returncode != 0


def test_large_finite_numeric_baseline_accepted():
    assert t7._loads_json_strict('{"x": 1e308}') == {"x": 1e308}
    assert t7._loads_json_strict('{"x": -1e308, "y": [0.5, 2.25]}') == {"x": -1e308, "y": [0.5, 2.25]}


def test_strict_json_rejects_nested_overflow():
    with pytest.raises(ValueError):
        t7._loads_json_strict('{"a": {"b": [1e999]}}')


# ---------- write containment ----------

def test_output_never_overwrites_input(score_setup):
    result = scorer(*base_args(score_setup), "--output", score_setup["sheet"])
    assert result.returncode != 0
    assert json.loads(score_setup["sheet"].read_text())["schema"] == t7.SCHEMA_VERDICT_SHEET


def test_output_path_symlink_not_followed(score_setup):
    victim = score_setup["tmp"] / "victim.json"
    victim.write_bytes(b'{"precious": true}')
    link = score_setup["tmp"] / "link.json"
    link.symlink_to(victim)
    original = victim.read_bytes()
    scorer(*base_args(score_setup), "--output", link)
    # fail-closed: bytes never pass through the symlink into the victim;
    # victim and link both stay untouched
    assert victim.read_bytes() == original
    assert link.is_symlink()


def test_strict_failure_leaves_no_partial_output(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    score_setup["sheet"].write_bytes(score_setup["sheet_bytes"] + b"x")
    out = score_setup["tmp"] / "partial-report.json"
    result = scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}")
    assert result.returncode != 0
    assert not out.exists()


def test_strict_failure_preserves_preexisting_sibling(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    score_setup["sheet"].write_bytes(score_setup["sheet_bytes"] + b"x")
    sibling = score_setup["tmp"] / "sibling.txt"
    sibling.write_bytes(b"sibling-content")
    out = score_setup["tmp"] / "report.json"
    scorer(*base_args(score_setup), "--output", out, "--sheet-provenance", f"{score_setup['sheet']}={session}")
    assert sibling.read_bytes() == b"sibling-content"


# ---------- nonvacuity ----------

def test_nonvacuous_binding_digest_changes_with_session(score_setup):
    """Two distinct sealed sessions yield distinct verdict artifact digests —
    the strict-mode digest is session-dependent, not a constant."""
    session_a = seal_session(score_setup["tmp"], score_setup["sheet_bytes"], tag="sessA")
    tmp_b = score_setup["tmp"] / "b"
    tmp_b.mkdir()
    session_b = seal_session(tmp_b, score_setup["sheet_bytes"], tag="sessB")
    verdict_a = vsp.verify_sheet_provenance(sheet_bytes=score_setup["sheet_bytes"], session_dir=session_a)
    verdict_b = vsp.verify_sheet_provenance(sheet_bytes=score_setup["sheet_bytes"], session_dir=session_b)
    assert verdict_a["verdict"] == verdict_b["verdict"] == "bound"
    digest_a = hashlib.sha256(vsp.verdict_canonical_bytes(verdict_a)).hexdigest()
    digest_b = hashlib.sha256(vsp.verdict_canonical_bytes(verdict_b)).hexdigest()
    assert digest_a != digest_b


def test_nonvacuous_mutation_control_valid_baseline_still_bound(score_setup):
    """Control: the unmutated valid setup must pass strict binding, proving the
    mutation tests above are nonvacuous rather than vacuously failing."""
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    verdict = vsp.verify_sheet_provenance(sheet_bytes=score_setup["sheet_bytes"], session_dir=session)
    assert verdict["verdict"] == "bound"
    assert verdict["failure_reason"] == ""


def test_no_auto_provisional_or_production_acceptance_language(score_setup):
    session = seal_session(score_setup["tmp"], score_setup["sheet_bytes"])
    result = scorer(*base_args(score_setup), "--sheet-provenance", f"{score_setup['sheet']}={session}")
    report = json.loads(result.stdout)
    boundary = report["provenance_binding"]["boundary"]
    assert "never proof of humanity" in boundary
    assert "production acceptance" in boundary
    assert "auto_provisional" not in json.dumps(report)
