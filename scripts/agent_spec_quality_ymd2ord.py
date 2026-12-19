#!/usr/bin/env python3
"""Agent specification-quality evidence for the `_ymd2ord` golden path (mumei-demo#483).

Assembles the agent-side specification-quality artifacts — spec-validation,
deterministic mutation production, contract-fidelity — for the reviewed
`ymd2ord.mm` contract using the sibling mumei-agent checkout, as additive
evidence alongside the demo-local mutation matrix.

Evidence-boundary rules baked in:

- fail closed: when the sibling checkout or the mumei binary is unavailable,
  the artifact is written with status ``not_established`` and a reason —
  never omitted, never fabricated. The process still exits 0: this step is
  additive evidence, and the artifact itself carries the unavailability.
- generated evidence is never approval evidence: provenance is recorded as
  deterministic-generation, and the artifact states that human review of the
  contract happened outside this artifact.
- no host semantic-equivalence or business-adequacy claim: the fidelity
  artifact's own trust boundary is preserved verbatim.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
CONTRACT = FIXTURE / "mumei" / "ymd2ord.mm"
SCHEMA = "mumei-demo.ymd2ord-agent-spec-quality/v0"


def find_agent_checkout() -> Path | None:
    candidates = []
    if os.environ.get("MUMEI_AGENT_REPO"):
        candidates.append(Path(os.environ["MUMEI_AGENT_REPO"]))
    candidates.append(ROOT.parent / "mumei-agent")
    for candidate in candidates:
        if (candidate / "agent" / "spec_validation.py").is_file() and (candidate / "agent" / "mutation_producer.py").is_file():
            return candidate
    return None


def find_mumei() -> str | None:
    if os.environ.get("MUMEI_BIN") and Path(os.environ["MUMEI_BIN"]).is_file():
        return os.environ["MUMEI_BIN"]
    for suffix in ("release", "debug"):
        candidate = ROOT.parent / "mumei" / "target" / suffix / "mumei"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def not_established(reason: str) -> dict:
    return {
        "schema": SCHEMA,
        "status": "not_established",
        "reason": reason,
        "evidence_boundary": (
            "agent specification-quality evidence is unavailable in this environment; "
            "its absence must not be read as evidence for or against the contract"
        ),
    }


def assemble() -> dict:
    agent_repo = find_agent_checkout()
    if agent_repo is None:
        return not_established("sibling mumei-agent checkout unavailable")
    mumei_bin = find_mumei()
    if mumei_bin is None:
        return not_established("mumei verifier binary unavailable")

    sys.path.insert(0, str(agent_repo))
    try:
        from agent.mutation_producer import assemble_fidelity_inputs
    except ImportError:
        return not_established("mumei-agent fidelity modules not importable from the sibling checkout")

    # Reviewer-curated traceability fixture: hand-authored clause links with
    # explicit curated provenance. Its absence degrades honestly — fidelity
    # stays needs_review for missing traceability — and is never fabricated.
    traceability = None
    traceability_provenance = None
    traceability_scope = None
    traceability_path = FIXTURE / "agent_traceability.json"
    if traceability_path.is_file():
        try:
            candidate = json.loads(traceability_path.read_text(encoding="utf-8"))
            if candidate.get("schema") == "mumei-agent.requirement-traceability/v1":
                traceability_provenance = candidate.get("provenance")
                contract_text = CONTRACT.read_text(encoding="utf-8")
                contract_atoms = set(re.findall(r"^atom\s+([A-Za-z_][A-Za-z0-9_]*)", contract_text, flags=re.MULTILINE))
                scoped_requirements = []
                excluded_requirements = []
                for req in candidate.get("requirements", []):
                    links = req.get("linked_clauses", []) if isinstance(req.get("linked_clauses"), list) else []
                    linked_atoms = sorted({link.get("atom") for link in links if isinstance(link, dict) and isinstance(link.get("atom"), str)})
                    outside = [atom for atom in linked_atoms if atom not in contract_atoms]
                    if outside:
                        item = {"requirement_id": req.get("requirement_id"), "reason": "linked atoms outside validation input: " + ", ".join(outside)}
                        if req.get("requirement_id") == "REQ-R7":
                            item["covered_by"] = "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json"
                        elif req.get("requirement_id") == "REQ-R10":
                            item["covered_by"] = "scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json"
                        excluded_requirements.append(item)
                    else:
                        scoped_requirements.append(req)
                traceability = dict(candidate)
                traceability["requirements"] = scoped_requirements
                traceability_scope = {
                    "kind": "atom_subset_matching_validation_input",
                    "excluded_requirements": excluded_requirements,
                }
        except json.JSONDecodeError:
            traceability = None

    fidelity = assemble_fidelity_inputs(str(CONTRACT), mumei_bin=mumei_bin, traceability=traceability)
    mutations = fidelity.get("mutation_production", {})
    invalid = mutations.get("invalid_mutants", [])
    produced = fidelity.get("spec_validation_artifact", {})
    return {
        "schema": SCHEMA,
        "status": "established",
        "provenance": "deterministic-generation",
        "target": "scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm",
        "contract_fidelity": fidelity,
        "mutation_production": {
            "producer": mutations.get("producer"),
            "invalid_mutant_count": len(invalid),
        },
        "spec_validation_status": {
            atom["atom"]: atom["status"] for atom in produced.get("atoms", [])
        },
        "traceability_provenance": traceability_provenance,
        "traceability_scope": traceability_scope,
        "requirements_rollup": produced.get("requirements_summary"),
        "evidence_boundary": (
            "This artifact is deterministic-generation evidence about contract strength: internal "
            "coherence, vacuity, and mutation sensitivity of the reviewed .mm contract. It is NOT "
            "host semantic-equivalence evidence, NOT business-adequacy evidence, and NOT human "
            "approval — the contract's human review happened outside any generated artifact. "
            "Overlap with the demo-local mutation matrix: the matrix uses hand-picked semantic "
            "mutations (offset removal, month-table shift, leap-correction changes) chosen for the "
            "migration's known risk areas; the agent producer uses systematic operator "
            "substitutions. They measure overlapping but distinct sensitivity axes, so the matrix "
            "remains the golden-path acceptance control and this artifact is additive."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    # mumei verify writes side artifacts (cross_spec.json) into the process
    # cwd. Run the assembly inside a scratch directory so neither the repo
    # checkout nor the caller's cwd is polluted — the artifact output path
    # is resolved absolute before chdir.
    output_path = Path(args.output).resolve()
    import tempfile

    with tempfile.TemporaryDirectory() as scratch:
        os.chdir(scratch)
        artifact = assemble()
    Path(output_path).write_text(json.dumps(artifact, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"agent spec-quality: {artifact['status']}")
    return


if __name__ == "__main__":
    main()
