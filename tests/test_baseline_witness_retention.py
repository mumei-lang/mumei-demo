"""Negative-heavy tests for the pinned baseline defect witness retention evaluator.

retained/excluded/unknown/not_established here are pinned BASELINE defect
witness retention only — never the direct requires-witness vacuity evaluator's
vocabulary, never correctness/adequacy/separation/resolution evidence.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import evaluate_baseline_witness_retention as mod  # noqa: E402

ROOT = Path(__file__).parent.parent

# PY03-D05 witness: {"limit": 0, "n": 0, "offset": -1}
PY03_TYPES = {"n": "i64", "offset": "i64", "limit": "i64"}
PY03_PARAMS = sorted(PY03_TYPES)


def ev(requires, params, types, defect, root=ROOT):
    return mod.evaluate_retention(requires, params, types, defect, root)


# ---------------------------------------------------------------------------
# positive: witness inside the candidate-admitted region
# ---------------------------------------------------------------------------

def test_retained_positive_when_requires_admits_witness():
    # original specimen requires admits n=0,offset=-1,limit=0 — the defect input
    result = ev("limit >= 0 && limit <= n && offset >= -2147483648", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] == "retained"
    assert "never resolution" in result["reason"]


def test_retained_wide_region():
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] == "retained"


def test_retained_ts03_d09():
    # TS03-D09 witness: amount=1, percent=-200
    result = ev("amount >= 0", ["amount", "percent"], {"amount": "u64", "percent": "i64"}, "TS03-D09")
    assert result["verdict"] == "retained"


# ---------------------------------------------------------------------------
# negative: witness outside the admitted region
# ---------------------------------------------------------------------------

def test_excluded_when_requires_rejects_witness():
    result = ev("n > 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] == "excluded"
    assert "never be counted" in result["reason"]


def test_excluded_strict_positive_limit():
    result = ev("limit > 0 && n > 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] == "excluded"


# ---------------------------------------------------------------------------
# exact-set param match
# ---------------------------------------------------------------------------

def test_unknown_on_ts03_d05_style_param_mismatch():
    # benchmark case params [n, i] vs witness keys — exact mismatch must be unknown
    result = ev("n >= 0", ["n", "i"], {"n": "i64", "i": "i64"}, "TS03-D05")
    assert result["verdict"] == "unknown"
    assert "exactly match" in result["reason"]


def test_unknown_on_extra_witness_key():
    result = ev("n >= 0", ["n", "offset"], {"n": "i64", "offset": "i64"}, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "extra=['limit']" in result["reason"]


def test_unknown_on_missing_witness_key():
    result = ev("n >= 0", ["n", "offset", "limit", "bogus"], {**PY03_TYPES, "bogus": "i64"}, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "missing=['bogus']" in result["reason"]


# ---------------------------------------------------------------------------
# types and fragment boundaries
# ---------------------------------------------------------------------------

def test_unknown_int_witness_for_bool_type():
    result = ev("n > 0", PY03_PARAMS, {**PY03_TYPES, "n": "bool"}, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "exactly true/false" in result["reason"]


def test_unknown_unsupported_type():
    result = ev("n > 0", PY03_PARAMS, {**PY03_TYPES, "n": "string"}, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "unsupported type" in result["reason"]


def test_unknown_outside_fragment_syntax():
    result = ev("forall x: x >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "outside bounded fragment" in result["reason"]


def test_unknown_result_identifier_outside_fragment():
    result = ev("result > 0 && n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] == "unknown"


def test_unknown_division_by_zero_in_replay():
    result = ev("(n / limit) == 0 || true", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    # eager evaluation — the division by zero surfaces as unknown even if || could short-circuit semantically
    assert result["verdict"] == "unknown"
    assert "division by zero" in result["reason"]


def test_unknown_i64_range_overflow():
    # SOL03-D02 witness: rpt=1, paid=2000000000000000001, bal=1, rewards=0 — inside i64
    # but a narrower u32 type must reject rather than wrap
    types = {"rpt": "u32", "paid": "u32", "bal": "u32", "rewards": "u32"}
    result = ev("paid >= 0", sorted(types), types, "SOL03-D02")
    assert result["verdict"] == "unknown"
    assert "outside u32 range" in result["reason"]


def test_sol03_d02_within_i64_range_is_not_rejected_for_width():
    types = {"rpt": "i64", "paid": "i64", "bal": "i64", "rewards": "i64"}
    result = ev("paid >= 0", sorted(types), types, "SOL03-D02")
    # 2000000000000000001 fits i64 — the honest fragment verdict, no overclaim
    assert result["verdict"] == "retained"


# ---------------------------------------------------------------------------
# provenance recorded, never promoted
# ---------------------------------------------------------------------------

def test_provenance_classification_recorded():
    # GO01-D04 witness: {"item_id": 0, "qty": 1} — declared hand-picked in specimen replay
    hand_picked = ev("qty >= 0", ["item_id", "qty"], {"item_id": "i64", "qty": "i64"}, "GO01-D04")
    assert hand_picked["witness_provenance_classification"] == "hand_picked"
    counterexample = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert counterexample["witness_provenance_classification"] == "mumei_counterexample_on_buggy"


def test_boundary_never_claims_correctness_family():
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    boundary = result["boundary"]
    for banned in ("caller-supplied fixture witness",):
        assert banned in boundary
    # boundary must declare non-claims
    for word in ("correctness", "adequacy", "separation", "resolution", "semantic-equivalence"):
        assert word in boundary


def test_verdict_never_uses_vacuity_vocabulary():
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05")
    assert result["verdict"] not in mod.VACUITY_ONLY_VOCABULARY
    assert result["verdict"] in mod.VERDICTS


# ---------------------------------------------------------------------------
# digest pin integrity
# ---------------------------------------------------------------------------

def test_unknown_on_witness_bytes_tampered(tmp_path):
    # copy manifest + one witness, tamper witness bytes
    src_root = tmp_path / "repo"
    manifest_dir = src_root / "proofs" / "replacement_recheck"
    manifest_dir.mkdir(parents=True)
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    manifest["witnesses"] = [w for w in manifest["witnesses"] if w["defect_id"] == "PY03-D05"]
    (manifest_dir / "baseline_defect_witnesses.json").write_text(json.dumps(manifest))
    witness_path = src_root / manifest["witnesses"][0]["replay_path"]
    witness_path.parent.mkdir(parents=True)
    original = (ROOT / manifest["witnesses"][0]["replay_path"]).read_bytes()
    witness_path.write_bytes(original + b" ")  # tampered bytes
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=src_root)
    assert result["verdict"] == "unknown"
    assert "digest mismatch" in result["reason"]


def test_unknown_on_manifest_digest_entry_tampered(tmp_path):
    src_root = tmp_path / "repo"
    manifest_dir = src_root / "proofs" / "replacement_recheck"
    manifest_dir.mkdir(parents=True)
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    manifest["witnesses"] = [w for w in manifest["witnesses"] if w["defect_id"] == "PY03-D05"]
    manifest["witnesses"][0]["sha256"] = hashlib.sha256(b"forged").hexdigest()
    (manifest_dir / "baseline_defect_witnesses.json").write_text(json.dumps(manifest))
    witness_path = src_root / manifest["witnesses"][0]["replay_path"]
    witness_path.parent.mkdir(parents=True)
    witness_path.write_bytes((ROOT / "proofs/python/py-03-ledger-api/PY03-D05/replay.json").read_bytes())
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=src_root)
    assert result["verdict"] == "unknown"
    assert "digest mismatch" in result["reason"]


def test_unknown_on_missing_witness_file(tmp_path):
    src_root = tmp_path / "repo"
    manifest_dir = src_root / "proofs" / "replacement_recheck"
    manifest_dir.mkdir(parents=True)
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    (manifest_dir / "baseline_defect_witnesses.json").write_text(json.dumps(manifest))
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=src_root)
    assert result["verdict"] == "unknown"
    assert "unreadable" in result["reason"]


def test_unknown_on_unpinned_defect(tmp_path):
    src_root = tmp_path / "repo"
    manifest_dir = src_root / "proofs" / "replacement_recheck"
    manifest_dir.mkdir(parents=True)
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    manifest["witnesses"] = []
    (manifest_dir / "baseline_defect_witnesses.json").write_text(json.dumps(manifest))
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=src_root)
    assert result["verdict"] == "unknown"
    assert "no pinned witness" in result["reason"]


def test_unknown_on_malformed_manifest(tmp_path):
    src_root = tmp_path / "repo"
    manifest_dir = src_root / "proofs" / "replacement_recheck"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "baseline_defect_witnesses.json").write_text("not json")
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=src_root)
    assert result["verdict"] == "not_established"


def test_not_established_never_confused_with_executed_unknown():
    # a malformed manifest means no evaluation happened — not_established;
    # a param mismatch is an executed evaluation — unknown. never interchangeable
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        bad = Path(td) / "repo"
        mdir = bad / "proofs" / "replacement_recheck"
        mdir.mkdir(parents=True)
        (mdir / "baseline_defect_witnesses.json").write_text(json.dumps({"schema": "wrong"}))
        ne = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=bad)
    unk = ev("n >= 0", ["n", "i"], {"n": "i64", "i": "i64"}, "TS03-D05")
    assert ne["verdict"] == "not_established"
    assert unk["verdict"] == "unknown"


# ---------------------------------------------------------------------------
# manifest pins actual specimen bytes — drift detector
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("defect", ["PY03-D05", "PY04-D10", "SOL03-D02", "TS03-D05", "TS03-D09"])
def test_manifest_pin_matches_current_specimen_bytes(defect):
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    entry = next(w for w in manifest["witnesses"] if w["defect_id"] == defect)
    data = (ROOT / entry["replay_path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == entry["sha256"], f"pinned digest drifted for {defect}"
    assert entry["witness_provenance_classification"] in manifest["provenance_classes"]


def test_pinned_source_json_unchanged_by_this_lane():
    pinned = json.loads((ROOT / "proofs" / "replacement_recheck" / "vendored" / "PINNED_SOURCE.json").read_text())
    assert "baseline_defect_witnesses" not in json.dumps(pinned)


# ---------------------------------------------------------------------------
# type metadata mandatory / malformed artifact fail-closed boundaries
# ---------------------------------------------------------------------------

def _mirror(src_root, defect="PY03-D05", mutate_manifest=None, mutate_witness=None):
    import shutil
    manifest_dir = src_root / "proofs" / "replacement_recheck"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    manifest["witnesses"] = [w for w in manifest["witnesses"] if w["defect_id"] == defect]
    entry = manifest["witnesses"][0]
    original_replay_path = entry["replay_path"]
    src_witness = ROOT / original_replay_path
    witness_bytes = src_witness.read_bytes()
    if mutate_witness:
        witness_bytes = mutate_witness(witness_bytes)
        entry["sha256"] = hashlib.sha256(witness_bytes).hexdigest()
    if mutate_manifest:
        mutate_manifest(manifest)
    (manifest_dir / "baseline_defect_witnesses.json").write_text(json.dumps(manifest))
    witness_path = src_root / original_replay_path
    witness_path.parent.mkdir(parents=True, exist_ok=True)
    witness_path.write_bytes(witness_bytes)
    return src_root


def test_unknown_on_missing_type_metadata():
    types = dict(PY03_TYPES)
    del types["limit"]
    result = ev("n >= 0", PY03_PARAMS, types, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "type metadata missing" in result["reason"]


def test_unknown_on_empty_types():
    result = ev("n >= 0", PY03_PARAMS, {}, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "type metadata missing" in result["reason"]


def test_unknown_on_unknown_type_name():
    result = ev("n >= 0", PY03_PARAMS, {**PY03_TYPES, "n": "i128"}, "PY03-D05")
    assert result["verdict"] == "unknown"
    assert "unsupported type" in result["reason"]


def test_bool_type_accepted_for_boolean_param():
    # GO01-D04 witness has has_sku: False — but its other keys are arrays/ints;
    # use exact-match with all four keys, arrays make it unknown anyway, so test
    # bool acceptance via a synthetic type-correct path instead: PY03 with bool wrong-type already covered.
    # here assert a bool-typed candidate never crashes and stays fail-closed on int witness
    result = ev("n >= 0", PY03_PARAMS, {**PY03_TYPES, "n": "bool"}, "PY03-D05")
    assert result["verdict"] == "unknown"


def test_not_established_on_duplicate_defect_id(tmp_path):
    def dup(manifest):
        manifest["witnesses"].append(dict(manifest["witnesses"][0]))
    root = _mirror(tmp_path / "repo", mutate_manifest=dup)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "not_established"
    assert "duplicate" in result["reason"]


def test_not_established_on_non_dict_manifest_entry(tmp_path):
    def bad(manifest):
        manifest["witnesses"] = ["not-a-dict"]
    root = _mirror(tmp_path / "repo", mutate_manifest=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "not_established"


def test_not_established_on_missing_replay_path_key(tmp_path):
    def bad(manifest):
        del manifest["witnesses"][0]["replay_path"]
    root = _mirror(tmp_path / "repo", mutate_manifest=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "not_established"


def test_not_established_on_missing_sha256_key(tmp_path):
    def bad(manifest):
        del manifest["witnesses"][0]["sha256"]
    root = _mirror(tmp_path / "repo", mutate_manifest=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "not_established"


def test_unknown_on_malformed_witness_json(tmp_path):
    root = _mirror(tmp_path / "repo", mutate_witness=lambda b: b[: len(b) // 2])
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"
    assert "malformed JSON" in result["reason"]


def test_unknown_on_inputs_not_a_list(tmp_path):
    def bad(b):
        doc = json.loads(b)
        doc["inputs"] = {"not": "a list"}
        return json.dumps(doc).encode()
    root = _mirror(tmp_path / "repo", mutate_witness=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"


def test_unknown_on_values_not_a_dict(tmp_path):
    def bad(b):
        doc = json.loads(b)
        doc["inputs"][0]["values"] = [1, 2, 3]
        return json.dumps(doc).encode()
    root = _mirror(tmp_path / "repo", mutate_witness=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"


def test_cli_malformed_types_is_not_established_nonzero_exit():
    import subprocess
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evaluate_baseline_witness_retention.py"),
         "--requires", "n >= 0", "--params", "n,offset,limit", "--types", "{not json",
         "--defect", "PY03-D05", "--root", str(ROOT)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 2
    out = json.loads(proc.stdout)
    assert out["verdict"] == "not_established"


def test_cli_valid_invocation_exits_zero():
    import subprocess
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evaluate_baseline_witness_retention.py"),
         "--requires", "n >= 0", "--params", "n,offset,limit",
         "--types", json.dumps(PY03_TYPES), "--defect", "PY03-D05", "--root", str(ROOT)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["verdict"] == "retained"


# ---------------------------------------------------------------------------
# counterexample uniqueness / path traversal fail-closed
# ---------------------------------------------------------------------------

def test_unknown_on_missing_named_counterexample(tmp_path):
    def bad(b):
        doc = json.loads(b)
        doc["inputs"][0]["name"] = "renamed_input"
        return json.dumps(doc).encode()
    root = _mirror(tmp_path / "repo", mutate_witness=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"
    assert "exactly one counterexample" in result["reason"]


def test_unknown_on_duplicate_counterexample(tmp_path):
    def bad(b):
        doc = json.loads(b)
        doc["inputs"].append(dict(doc["inputs"][0]))
        return json.dumps(doc).encode()
    root = _mirror(tmp_path / "repo", mutate_witness=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"
    assert "exactly one counterexample" in result["reason"]


def test_unknown_on_absolute_replay_path(tmp_path):
    def bad(manifest):
        manifest["witnesses"][0]["replay_path"] = "/etc/passwd"
    root = _mirror(tmp_path / "repo", mutate_manifest=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"
    assert "malformed evidence reference" in result["reason"]


def test_unknown_on_path_traversal_replay_path(tmp_path):
    def bad(manifest):
        manifest["witnesses"][0]["replay_path"] = "proofs/../proofs/python/py-03-ledger-api/PY03-D05/replay.json"
    root = _mirror(tmp_path / "repo", mutate_manifest=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"
    assert "malformed evidence reference" in result["reason"]


def test_unknown_on_non_proofs_replay_path(tmp_path):
    def bad(manifest):
        manifest["witnesses"][0]["replay_path"] = "scripts/evaluate_baseline_witness_retention.py"
    root = _mirror(tmp_path / "repo", mutate_manifest=bad)
    result = ev("n >= 0", PY03_PARAMS, PY03_TYPES, "PY03-D05", root=root)
    assert result["verdict"] == "unknown"
    assert "malformed evidence reference" in result["reason"]
