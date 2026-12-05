# ROUND-2 EVIDENCE-CHAIN PROCEDURAL RECORD — persisted verbatim post-hoc.
# This is the exact script that assembled the round-2 freeze input
# (artifacts/baseline_iteration1.json in this round's bundle). Persisted for
# procedural reproducibility: the claim that the freeze input is a verbatim
# vendored-bytes assembly — never a re-measurement — is independently
# checkable against this script. Round-2-specific one-off, not reusable
# machinery; not part of the PINNED_SOURCE bundle file set; must never be
# re-executed to regenerate round-2 inputs — the committed artifact bytes
# govern. Hardcoded paths reflect the original /tmp execution context verbatim.
#!/usr/bin/env python3
"""Round-2 freeze input assembly — honest verbatim assembly, never a re-measurement.

Assembles the iteration-1-report-shaped freeze input for round 2:
- rows = exactly the 29 CORPUS_ROWS (26 loop-justified + 3 declared PY05-D01 extension)
- baseline labels copied VERBATIM from the vendored 216-case benchmark bytes
  (never re-measured, never re-derived)
- the 26 loop rows are cross-checked byte-identically against the immutable
  round-1 measurement report labels — any divergence fails closed
- port pins re-hashed mechanically from the reference port tree (static repo
  content — file hashing only, no verifier execution)
- post_replacement outcomes are NOT carried: they are iteration-1 measurement
  outcomes, meaningless as round-2 freeze input. Explicitly marked absent.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path("/home/ubuntu/repos/mumei-demo")
VENDORED = REPO / "proofs" / "replacement_recheck" / "vendored"
ROUND1_REPORT = REPO / "proofs" / "replacement_recheck" / "measurement_report.json"
OUT = Path("/tmp/it2-r2-freeze-input/baseline_report_round2.json")

sys.path.insert(0, str(REPO / "scripts"))
import generate_iteration2_candidates as gen  # noqa: E402


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    problems: list[str] = []
    corpus = [(cid, run) for cid, run in gen.CORPUS_ROWS]
    if len(corpus) != 29:
        problems.append(f"corpus row count {len(corpus)} != 29 — machinery/corpus divergence")

    benchmark = json.loads((VENDORED / "llm_contract_benchmark.json").read_text())
    derived = json.loads((VENDORED / "measurement_rows_derived.json").read_text())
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
                "verbatim from the vendored 216-case benchmark bytes (mumei-agent producer merge commit "
                "97ba62552706d95bd3c322c9e927a19359b8c65d via mumei-demo#630); no verifier execution happened in "
                "this assembly. The 26 loop rows are cross-checked byte-identical against the immutable round-1 "
                "measurement report. post_replacement outcomes are absent because iteration-1 measurement outcomes "
                "are not round-2 freeze inputs."
            ),
            "corpus_basis": "generate_iteration2_candidates.CORPUS_ROWS (29 rows: 26 loop-justified + 3 declared PY05-D01 corpus extension)",
            "216_case_note": (
                "the vendored benchmark is the 216-case corpus; baseline labels for the 29 iteration rows are "
                "verbatim slices of that homogeneous corpus — the iteration measurement scope remains the 29 "
                "corpus rows exactly, matching the generation candidate coverage"
            ),
        },
        "boundary": round1.get("boundary"),
        "never_established": round1.get("never_established"),
        "status_meaning": round1.get("status_meaning"),
        "classification_freeze": round1.get("classification_freeze"),
        "measurement_integrity": "pass" if not problems else "fail",
        "producer_commit_consumed": "97ba62552706d95bd3c322c9e927a19359b8c65d",
        "rows": rows,
        "pins": {
            "mumei_binary": None,
            "mumei_demo_commit": demo_commit,
            "vendored_inputs": {
                "llm_contract_benchmark.json": {"sha256": hashlib.sha256((VENDORED / "llm_contract_benchmark.json").read_bytes()).hexdigest()},
                "measurement_rows_derived.json": {"sha256": hashlib.sha256((VENDORED / "measurement_rows_derived.json").read_bytes()).hexdigest()},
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
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({
        "rows": len(rows), "ports": len(ports), "problems": problems,
        "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
        "out": str(OUT),
    }, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
