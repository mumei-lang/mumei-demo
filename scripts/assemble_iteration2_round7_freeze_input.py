#!/usr/bin/env python3
"""Round-7 freeze input assembly — honest verbatim assembly, never a re-measurement.

Repo-managed from creation (round-2 lesson: the round-2 assembly script was a /tmp
one-off persisted post-hoc under evidence/iteration2/round2/; this round-7 version follows the same committed-before-execution discipline).

Assembles the iteration-1-report-shaped freeze input for round 5:
- rows = exactly the 87 ROUND7_CORPUS_ROWS (per round-7 pre-registration #713 — base 75 + 12 extension runs 6/7 for confirmatory/auxiliary defects, power-first extension C1)
- baseline labels copied VERBATIM from the vendored 270-case round-7 benchmark bytes
  (never re-measured, never re-derived)
- overlapping rows are cross-checked byte-identically against the immutable
  round-1 measurement report labels — any divergence fails closed
- port pins re-hashed mechanically from the reference port tree (static repo
  content — file hashing only, no verifier execution)
- post_replacement outcomes are NOT carried: they are iteration-1 measurement
  outcomes, meaningless as round-7 freeze input. Explicitly marked absent.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDORED = REPO / "proofs" / "replacement_recheck" / "vendored"
ROUND1_REPORT = REPO / "proofs" / "replacement_recheck" / "measurement_report.json"
OUT = Path("/tmp/it2-r7-freeze-input/baseline_report_round7.json")

sys.path.insert(0, str(REPO / "scripts"))
import generate_iteration2_candidates as gen  # noqa: E402
import evidence_containment as ec  # noqa: E402


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    problems: list[str] = []
    corpus = [(cid, run) for cid, run in gen.ROUND7_CORPUS_ROWS]
    if len(corpus) != 87:
        problems.append(f"corpus row count {len(corpus)} != 87 — machinery/corpus divergence")

    benchmark = json.loads((VENDORED / "llm_contract_benchmark_round7_v3.json").read_text())
    derived = json.loads((VENDORED / "measurement_rows_derived_round7_v3.json").read_text())
    bench_rows = {(c["id"], c["run"]): c for c in benchmark["cases"]}
    meta_rows = {(r["id"], r["run"]): r for r in derived["rows"]}
    round1 = json.loads(ROUND1_REPORT.read_text())
    round1_rows = {(r["id"], r["run"]): r for r in round1["rows"]}

    rows = []
    ports: dict[str, dict] = {}
    for key in corpus:
        bench = bench_rows.get(key)
        meta = meta_rows.get(key)
        if bench is None:
            problems.append(f"{key}: no vendored benchmark case — verbatim copy impossible")
            continue
        if meta is None:
            problems.append(f"{key}: no vendored derived row — verbatim copy impossible")
            continue
        row = {
            "id": key[0],
            "run": key[1],
            "baseline_buggy_outcome_verbatim": bench["buggy_outcome"],
            "baseline_fixed_outcome_verbatim": bench["fixed_outcome"],
            "baseline_is_false_acceptance": bool(meta["is_false_acceptance"]),
            "baseline_is_correct_behavior": bool(meta["is_correct_behavior"]),
        }
        # cross-check immutable round-1 labels for overlapping rows
        r1 = round1_rows.get(key)
        if r1 is not None:
            for field in ("baseline_buggy_outcome_verbatim", "baseline_fixed_outcome_verbatim",
                          "baseline_is_false_acceptance", "baseline_is_correct_behavior"):
                if r1[field] != row[field]:
                    problems.append(f"{key}.{field}: vendored label diverges from immutable round-1 report — never overwrite history")
        # mechanical port pin hashing (static repo content)
        hits = sorted((REPO / "proofs").rglob(f"{key[0]}/fixed.mm"))
        if not hits:
            problems.append(f"{key}: reference port missing")
            continue
        port_dir = hits[0].parent
        buggy_sha = sha256_file(port_dir / "buggy.mm")
        fixed_sha = sha256_file(port_dir / "fixed.mm")
        ref_fixed = bench.get("reference_fixed_mm_sha256")
        if ref_fixed and ref_fixed != fixed_sha:
            problems.append(f"{key}: fixed port digest {fixed_sha} != pre-registered reference {ref_fixed}")
        ports[f"{key[0]}/run{key[1]}"] = {
            "buggy_mm_sha256": buggy_sha,
            "fixed_mm_sha256": fixed_sha,
            "port_path": str(port_dir.relative_to(REPO)),
        }
        rows.append(row)

    if len(ports) != len(corpus):
        problems.append(f"port pin count {len(ports)} != corpus {len(corpus)}")

    demo_commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()

    report = {
        "schema": "mumei-demo.replacement-implementation-recheck/v0",
        "assembly_provenance": {
            "kind": "freeze_input_assembly_not_a_measurement",
            "honest_recording": (
                "this artifact is an ASSEMBLED freeze input, never a re-measurement: baseline labels are copied "
                "verbatim from the vendored 270-case round-7 benchmark bytes (mumei-agent producer merge commit "
                "a9fc266d47bdf79bd914a637eca0dce6a8c0c6dd via mumei-demo#669); no verifier execution happened in "
                "this assembly. Overlapping rows are cross-checked byte-identical against the immutable round-1 "
                "measurement report. post_replacement outcomes are absent because iteration-1 measurement outcomes "
                "are not round-5 freeze inputs."
            ),
            "corpus_basis": "generate_iteration2_candidates.ROUND7_CORPUS_ROWS (87 rows per round-7 pre-registration #713; base 75 specimen bytes byte-identical to round-6 preserve round-over-round comparability; extension rows 6/7 are confirmatory/auxiliary-only asymmetric by design)",
            "216_case_note": (
                "the vendored benchmark is the 228-case corpus; baseline labels for the 41 iteration rows are "
                "verbatim slices of that homogeneous corpus — the iteration measurement scope remains the 32 "
                "corpus rows exactly, matching the generation candidate coverage"
            ),
        },
        "boundary": round1.get("boundary"),
        "never_established": round1.get("never_established"),
        "status_meaning": round1.get("status_meaning"),
        "classification_freeze": round1.get("classification_freeze"),
        "measurement_integrity": "pass" if not problems else "fail",
        "producer_commit_consumed": "a9fc266d47bdf79bd914a637eca0dce6a8c0c6dd",
        "rows": rows,
        "pins": {
            "mumei_binary": None,
            "mumei_demo_commit": demo_commit,
            "vendored_inputs": {
                "llm_contract_benchmark_round7_v3.json": {"sha256": hashlib.sha256((VENDORED / "llm_contract_benchmark_round7_v3.json").read_bytes()).hexdigest()},
                "measurement_rows_derived_round7_v3.json": {"sha256": hashlib.sha256((VENDORED / "measurement_rows_derived_round7_v3.json").read_bytes()).hexdigest()},
                "replacement_fixture.json": {"sha256": hashlib.sha256((VENDORED / "replacement_fixture.json").read_bytes()).hexdigest()},
            },
            "port_digest_basis": {
                "fixed_mm": "benchmark fixture pre-registered reference_fixed_mm_sha256 cross-check",
                "buggy_mm": "consumption-time pin only — not pre-registered in the upstream evidence chain",
            },
            "ports": ports,
        },
        "frozen_cohort_keys": None,
        "aggregation": None,
        "problems": problems,
    }
    # mumei_binary pin is recorded at freeze time by the executor identity, not by this assembly
    # Regenerable assembly/diagnostic output (not write-once evidence):
    # corpus-divergence failure artifacts must rewrite atomically, and the
    # embedded pins.mumei_demo_commit intentionally drifts across commits.
    # atomic_replace_bytes closes pre-planted symlink/nonregular targets and
    # symlinked parents before any byte is written; an active same-directory
    # racing attacker is out of scope (fixed /tmp scratch output).
    ec.atomic_replace_bytes(OUT, (json.dumps(report, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({
        "rows": len(rows), "ports": len(ports), "problems": problems,
        "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
        "out": str(OUT),
    }, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
