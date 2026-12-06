"""Offline evaluation driver for the antecedent-exclusion lint.

Replays the deterministic lint over the pinned contract-benchmark artifacts
(initial run + replication, the same contract texts the antecedent-vacuity
mutation validation consumed) and emits one machine-readable artifact with
per-case verdicts, labels, and summary strata. No LLM, no measurement —
pure offline replay of vendored bytes.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import time
from pathlib import Path

import lint_ensures_antecedent_exclusion as lint_mod

CORPORA = {
    "initial": "docs/analysis/evidence/multiround/round*-arm*.json",
    "replication": "docs/analysis/evidence/multiround-replication/round*-arm*.json",
}


def evaluate_corpus(repo_root: Path) -> dict:
    artifacts = {}
    summary = {}
    input_pins = {}
    for corpus, pattern in CORPORA.items():
        for f in sorted(repo_root.glob(pattern)):
            raw = f.read_bytes()
            input_pins[str(f.relative_to(repo_root))] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
            }
            name = f"{corpus}/{f.name.removesuffix('.json')}"
            res = lint_mod.evaluate_artifact(f)
            artifacts[name] = res
            cases = res["cases"]
            fa = [c for c in cases if c["label"] == "false_acceptance"]
            br = [c for c in cases if c["label"] == "both_right"]
            summary[name] = {
                "cases": len(cases),
                "total_exclusion": sum(1 for c in cases if c["verdict"] == "total_exclusion"),
                "partial_exclusion": sum(1 for c in cases if c["verdict"] == "partial_exclusion"),
                "clean": sum(1 for c in cases if c["verdict"] == "clean"),
                "fa_total": len(fa),
                "fa_detected": sorted(c["case_id"] for c in fa if c["verdict"] in ("total_exclusion", "partial_exclusion")),
                "both_right_total": len(br),
                "both_right_fired": sorted(c["case_id"] for c in br if c["verdict"] in ("total_exclusion", "partial_exclusion")),
            }
    return {
        "schema": "mumei-demo/antecedent-exclusion-lint-evaluation@1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "boundary": "offline replay of pinned artifacts only — lint output is structural weakness evidence, never correctness/adequacy evidence; no LLM measurement performed",
        "lint_machinery": "scripts/lint_ensures_antecedent_exclusion.py",
        "input_pins": input_pins,
        "summary": summary,
        "artifacts": artifacts,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline replay evaluation of the antecedent-exclusion lint over pinned artifacts")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path, required=True)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    result = evaluate_corpus(args.repo)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({"out": str(args.out), "corpora": len(result["artifacts"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
