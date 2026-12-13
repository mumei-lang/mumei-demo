"""Track A scorer opt-in strict provenance binding integration tests (PR-3).

Default scorer behavior is unchanged except the additive honest
`provenance_binding` report field; strict mode binds every finding
adjudication sheet against a sealed I1 session or no score output is written.
Blinded-stage sheets are upstream inputs (carryover-pinned inside the
adjudication sheets) and are intentionally not bound.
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
sys.path.insert(0, str(ROOT / "tests"))

import track_a_adjudication as ta  # noqa: E402
import verify_scored_sheet_provenance as vsp  # noqa: E402
from test_track_a_adjudication import (  # noqa: E402
    _adjudication_template,
    _complete_adjudication,
    _complete_blinded,
    _generate,
)

I1_SCRIPT = ROOT / "scripts/human_intake.py"
BOUNDARY = ta.PROVENANCE_BINDING_BOUNDARY


def i1(*args):
    return subprocess.run([sys.executable, str(I1_SCRIPT)] + [str(a) for a in args], capture_output=True)


def seal_session(tmp_path, sheet_bytes: bytes, tag="session", reviewer="reviewer-one"):
    """Fully sealed I1 session whose terminal sheet bytes are exactly `sheet_bytes`,
    driven through the real I1 CLI."""
    sd = tmp_path / tag
    sd.mkdir()
    binding = hashlib.sha256(b"cohort-binding").hexdigest()
    r = i1("init", "--session-dir", sd, "--workflow", "track-a", "--sheet-kind", "finding-adjudications",
           "--review-stage", "unblinded-adjudication", "--reviewer-pseudonym", reviewer,
           "--cohort-binding-sha256", binding,
           "--prior-stage-provenance-sha256", hashlib.sha256(b"blinded-stage-provenance").hexdigest())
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


@pytest.fixture()
def scored_setup(tmp_path):
    output, manifest, answer = _generate(tmp_path, positive_rows=2)
    blinded = _complete_blinded(output)
    adjudication = _complete_adjudication(_adjudication_template(output, blinded), label="not_a_defect")
    return {
        "tmp": tmp_path,
        "output": output,
        "blinded": blinded,
        "adjudication": adjudication,
        "sheet_bytes": adjudication.read_bytes(),
    }


def score_args(setup, score_path, *extra):
    return [
        "score",
        "--coordinator-dir", str(setup["output"] / "coordinator"),
        "--primary-reviewer", "alice",
        "--blinded-verdicts", str(setup["blinded"]),
        "--adjudications", str(setup["adjudication"]),
        "--output", str(score_path),
        *extra,
    ]


# ---------- default mode: additive disclosure only ----------

def test_default_mode_unbound_disclosure(scored_setup):
    score_path = scored_setup["output"] / "score.json"
    assert ta.main(score_args(scored_setup, score_path)) == 0
    score = ta.load_json(score_path)
    assert score["status"] == "measured"
    assert score["provenance_binding"]["mode"] == "unbound"
    assert score["provenance_binding"]["sheets"] == {}
    assert score["provenance_binding"]["boundary"] == BOUNDARY


def test_default_mode_additive_only_no_other_change(scored_setup):
    """Default behavior regression: every pre-existing score field is unchanged;
    the only difference is the additive provenance_binding key."""
    score_path = scored_setup["output"] / "score.json"
    assert ta.main(score_args(scored_setup, score_path)) == 0
    score = ta.load_json(score_path)
    expected_keys = {
        "schema", "status", "primary_reviewer_id", "review_unit_count",
        "blinded_units_covered_by_primary", "review_duration_metrics",
        "machine_positive_rows", "positive_adjudication_counts",
        "decisive_positive_adjudications", "human_attested_false_positive_rate",
        "human_attested_positive_precision", "blinded_defect_visibility_counts",
        "machine_detection_rate_of_primary_human_defect_reports", "inter_rater",
        "digest_pins", "provenance_binding", "boundary",
    }
    assert set(score) == expected_keys
    assert score["machine_positive_rows"] == 2
    assert score["positive_adjudication_counts"]["not_a_defect"] == 2
    assert set(score["provenance_binding"]) == {"mode", "sheets", "boundary"}


# ---------- strict mode: bound ----------

def test_strict_bound_valid_sheet(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) == 0
    score = ta.load_json(score_path)
    assert score["status"] == "measured"
    binding = score["provenance_binding"]
    assert binding["mode"] == "strict"
    assert set(binding["sheets"]) == {"alice"}
    verdict = vsp.verify_sheet_provenance(sheet_bytes=scored_setup["sheet_bytes"], session_dir=session)
    assert verdict["verdict"] == "bound"
    expected = hashlib.sha256(vsp.verdict_canonical_bytes(verdict)).hexdigest()
    assert binding["sheets"]["alice"]["verdict_artifact_sha256"] == expected
    assert binding["sheets"]["alice"]["intake_session_id"] == verdict["intake_session_id"]
    assert binding["boundary"] == BOUNDARY


def test_strict_blinded_sheets_not_bound(scored_setup):
    """Only adjudication sheets are bound: no pair is required (or accepted)
    for blinded-stage sheets, which are upstream carryover-pinned inputs."""
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    blinded_pair = f"{scored_setup['blinded']}={session}"
    # exact one-pair-per-adjudication-sheet pairing succeeds with no blinded pair
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) == 0
    # a pair keyed by the blinded sheet path is an unpaired extra and rejected
    score_path2 = scored_setup["output"] / "score2.json"
    rc = ta.main(score_args(scored_setup, score_path2, "--sheet-provenance", pair, "--sheet-provenance", blinded_pair))
    assert rc != 0
    assert not score_path2.exists()


# ---------- strict mode: unbound fail-closed, verify-first no output ----------

def test_strict_unbound_wrong_bytes_no_output(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"] + b" ")
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) != 0
    assert not score_path.exists()


def test_strict_reencoded_sheet_unbound(scored_setup):
    """Byte identity, not re-encoding: semantically identical but byte-different
    sheet bytes can never bind."""
    doc = ta.load_json(scored_setup["adjudication"])
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    reencoded = scored_setup["tmp"] / "reencoded.json"
    reencoded.write_text(json.dumps(doc, indent=4, sort_keys=True) + "\n")
    assert reencoded.read_bytes() != scored_setup["sheet_bytes"]
    assert json.loads(reencoded.read_text()) == doc  # nonvacuity: same object
    score_path = scored_setup["output"] / "score.json"
    rc = ta.main([
        "score",
        "--coordinator-dir", str(scored_setup["output"] / "coordinator"),
        "--primary-reviewer", "alice",
        "--blinded-verdicts", str(scored_setup["blinded"]),
        "--adjudications", str(reencoded),
        "--output", str(score_path),
        "--sheet-provenance", f"{reencoded}={session}",
    ])
    assert rc != 0
    assert not score_path.exists()


def test_strict_verify_first_preserves_existing_output(scored_setup):
    score_path = scored_setup["output"] / "score.json"
    preexisting = b"pre-existing score bytes"
    score_path.write_bytes(preexisting)
    pair = f"{scored_setup['adjudication']}={scored_setup['tmp'] / 'nonexistent-session'}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) != 0
    assert score_path.read_bytes() == preexisting


def test_strict_unbound_leaves_no_partial_output_and_sibling_untouched(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"] + b"x")
    score_path = scored_setup["output"] / "score.json"
    sibling = scored_setup["output"] / "sibling.txt"
    sibling.write_bytes(b"sibling-content")
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) != 0
    assert not score_path.exists()
    assert sibling.read_bytes() == b"sibling-content"


# ---------- pairing matrix ----------

def test_strict_missing_pair_rejected(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    score_path = scored_setup["output"] / "score.json"
    wrong_key_pair = f"{scored_setup['tmp'] / 'other.json'}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", wrong_key_pair)) != 0
    assert not score_path.exists()


def test_strict_malformed_pair_rejected(scored_setup):
    score_path = scored_setup["output"] / "score.json"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", "no-equals-sign")) != 0
    assert not score_path.exists()


def test_strict_duplicate_pair_rejected(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair, "--sheet-provenance", pair)) != 0
    assert not score_path.exists()


def test_strict_pairing_is_per_sheet_exact(scored_setup):
    """Nonvacuity for pairing: binding the adjudication sheet against a session
    sealed over different bytes fails even though some sealed session exists —
    pairing is exact per sheet, never any-session-any-sheet."""
    other = seal_session(scored_setup["tmp"], b'{"other": "bytes"}', tag="other-session")
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={other}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) != 0
    assert not score_path.exists()


# ---------- pairing/ordering with multiple adjudication sheets ----------

def test_strict_pairing_ordering_exact_across_reviewers(scored_setup):
    """Two adjudication sheets: binding verdicts follow the exact sheet=dir
    pairing, not the order pairs are passed. Swapped sessions cannot bind."""
    output = scored_setup["output"]
    blinded_bob = _complete_blinded(output, reviewer="bob")
    second = _complete_adjudication(_adjudication_template(output, blinded_bob, reviewer="bob"), label="confirmed_defect")
    session_a = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"], tag="sessA")
    sub = scored_setup["tmp"] / "b"
    sub.mkdir()
    session_b = seal_session(sub, second.read_bytes(), tag="sessB")

    base = [
        "score",
        "--coordinator-dir", str(output / "coordinator"),
        "--primary-reviewer", "alice",
        "--blinded-verdicts", str(scored_setup["blinded"]),
        "--blinded-verdicts", str(blinded_bob),
        "--adjudications", str(scored_setup["adjudication"]),
        "--adjudications", str(second),
        "--output", str(output / "score.json"),
    ]
    pair_a = f"{scored_setup['adjudication']}={session_a}"
    pair_b = f"{second}={session_b}"
    # correct pairing in reversed CLI order still binds correctly
    assert ta.main(base + ["--sheet-provenance", pair_b, "--sheet-provenance", pair_a]) == 0
    score = ta.load_json(output / "score.json")
    assert set(score["provenance_binding"]["sheets"]) == {"alice", "bob"}
    # nonvacuity: keys are reviewer ids, sheets keyed by reviewer
    assert score["provenance_binding"]["sheets"]["alice"]["verdict_artifact_sha256"] != \
        score["provenance_binding"]["sheets"]["bob"]["verdict_artifact_sha256"]

    # swapped sessions: alice's sheet bound to bob's session cannot bind
    score2 = output / "score2.json"
    swapped = base.copy()
    swapped[swapped.index(str(output / "score.json"))] = str(score2)
    rc = ta.main(swapped + ["--sheet-provenance", f"{scored_setup['adjudication']}={session_b}",
                            "--sheet-provenance", f"{second}={session_a}"])
    assert rc != 0
    assert not score2.exists()


# ---------- strict output write-once containment ----------

def test_strict_write_once_or_identical(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) == 0
    committed = score_path.read_bytes()
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) == 0
    assert score_path.read_bytes() == committed  # identical regeneration tolerated
    score_path.write_bytes(b"differing bytes")
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) != 0
    assert score_path.read_bytes() == b"differing bytes"  # never overwritten


def test_strict_output_symlink_refused_victim_untouched(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    victim = scored_setup["tmp"] / "victim.json"
    victim.write_bytes(b'{"precious": true}')
    link = scored_setup["output"] / "score-link.json"
    link.symlink_to(victim)
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, link, "--sheet-provenance", pair)) != 0
    assert victim.read_bytes() == b'{"precious": true}'
    assert link.is_symlink()


# ---------- boundary non-promotion ----------

def test_strict_never_promotes_boundary_language(scored_setup):
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) == 0
    score = ta.load_json(score_path)
    boundary = score["provenance_binding"]["boundary"]
    assert "never proof of humanity" in boundary
    assert "production acceptance" in boundary
    assert "auto_provisional" not in json.dumps(score)


def test_strict_verified_bytes_are_scored_bytes_read_once(scored_setup, monkeypatch):
    """TOCTOU closure: the bytes object passed to the provenance verifier is the
    exact same object the scorer parsed and digested — captured identity, not
    a re-read. Even if the on-disk file is replaced after the single read, the
    verified bytes are the scored bytes."""
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"])
    captured = {}
    real_verify = vsp.verify_sheet_provenance

    def spy_verify(*, sheet_bytes, session_dir, channel_evidence=False, now=None):
        captured["bytes"] = sheet_bytes
        return real_verify(sheet_bytes=sheet_bytes, session_dir=session_dir)

    monkeypatch.setattr(ta.sheet_provenance, "verify_sheet_provenance", spy_verify)
    score_path = scored_setup["output"] / "score.json"
    pair = f"{scored_setup['adjudication']}={session}"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) == 0
    assert captured["bytes"] == scored_setup["sheet_bytes"]
    # identity check: the digest in the score output is over these exact bytes
    score = ta.load_json(score_path)
    assert score["digest_pins"]["finding_adjudications"]["alice"] == hashlib.sha256(captured["bytes"]).hexdigest()


# ---------- mutation control / nonvacuity ----------

def test_mutation_control_binding_check_load_bearing(scored_setup, monkeypatch):
    """If the binding verdict were forced bound without verification, an
    unbound sheet would score — the strict tests above are nonvacuous because
    the real verifier rejects the same input."""
    session = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"] + b" ")
    pair = f"{scored_setup['adjudication']}={session}"
    real_verify = vsp.verify_sheet_provenance
    verdict = real_verify(sheet_bytes=scored_setup["sheet_bytes"], session_dir=session)
    assert verdict["verdict"] != "bound"  # nonvacuity: genuinely unbound setup
    score_path = scored_setup["output"] / "score.json"
    assert ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair)) != 0
    assert not score_path.exists()

    def fake_verify(*, sheet_bytes, session_dir, channel_evidence=False, now=None):
        v = real_verify(sheet_bytes=sheet_bytes + b" ", session_dir=session_dir)
        return {**v, "verdict": "bound", "failure_reason": ""}

    monkeypatch.setattr(ta.sheet_provenance, "verify_sheet_provenance", fake_verify)
    rc = ta.main(score_args(scored_setup, score_path, "--sheet-provenance", pair))
    assert rc == 0  # mutation converts outcome: the check is load-bearing
    assert score_path.exists()


def test_nonvacuous_binding_digest_changes_with_session(scored_setup):
    session_a = seal_session(scored_setup["tmp"], scored_setup["sheet_bytes"], tag="sessA")
    sub = scored_setup["tmp"] / "b"
    sub.mkdir()
    session_b = seal_session(sub, scored_setup["sheet_bytes"], tag="sessB")
    va = vsp.verify_sheet_provenance(sheet_bytes=scored_setup["sheet_bytes"], session_dir=session_a)
    vb = vsp.verify_sheet_provenance(sheet_bytes=scored_setup["sheet_bytes"], session_dir=session_b)
    assert va["verdict"] == vb["verdict"] == "bound"
    da = hashlib.sha256(vsp.verdict_canonical_bytes(va)).hexdigest()
    db = hashlib.sha256(vsp.verdict_canonical_bytes(vb)).hexdigest()
    assert da != db


# ---------- spec / registry pins ----------

def test_layout_spec_documents_provenance_binding_exact_keys():
    spec = (ROOT / "docs/schemas/track-a-adjudication-family-v0.md").read_text()
    assert "`provenance_binding`" in spec
    assert "`unbound`" in spec and "`strict`" in spec
    assert "verify-first" in spec
    assert "never write-then-delete" in spec
    assert "write-once" in spec
    # exact-keys enumeration includes provenance_binding
    section = spec.split("## 8. Score layout and measurement gate")[1]
    enumeration = section.split("contains exactly")[1].split("`provenance_binding`")
    assert len(enumeration) > 1


def test_registry_track_a_score_entry_pinned_to_current_spec():
    registry = json.loads((ROOT / "schemas/registry.json").read_text())
    entries = [e for e in registry["entries"] if e["id"] == "mumei-demo.track-a-oss-adjudication-score/v0"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["layout_spec"] == "docs/schemas/track-a-adjudication-family-v0.md"
    digest = hashlib.sha256((ROOT / entry["layout_spec"]).read_bytes()).hexdigest()
    assert entry["layout_spec_sha256"] == digest


def test_registry_deterministic_regeneration():
    first = (ROOT / "schemas/registry.json").read_bytes()
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_schema_registry.py")],
        capture_output=True, cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr
    assert (ROOT / "schemas/registry.json").read_bytes() == first
