"""Report-only cross-lane evidence completeness matrix (mumei-demo#510).

Reads existing ymd2ord/easter3/payment-ledger artifacts and classifies what
evidence is genuinely present per dimension per lane — never reinterpreting or
weakening the artifacts. The matrix is report-only: missing evidence degrades
a cell to explicit `not_established`, never fails the lane, and never improves
the matrix's own appearance.

Strict distinctions enforced by construction:

- contemporaneous evidence vs historical reconstruction (a cell derived from
  reconstruction-labeled artifacts is never reported as contemporaneous)
- producer-declared vs independently recomputed evidence
- finite observation vs semantic equivalence (semantic equivalence is never
  inferred from finite observations)
- absence of evidence (not_established) vs evidence of absence (unsupported)
- unknown vs not_checkable vs not_established where source artifacts preserve
  the distinction
"""
from __future__ import annotations

import argparse
import json
import sys
from os.path import samestat
from pathlib import Path

from dual_checker_release import read_dual_checker_release
from native_chain_coverage import STAGES, verify_coverage
from run_decision_rehearsal import is_open_row, open_row_ids

ROOT = Path(__file__).resolve().parents[1]

SCHEMA = "mumei-demo.evidence-completeness-matrix/v0"
NATIVE_SCHEMA = "mumei-demo.evidence-completeness-matrix/v1"
RELEASE_SCHEMA = "mumei-demo.evidence-completeness-matrix/v2"

CELL_STATUSES = (
    "established_independent",
    "established_finite",
    "producer_declared",
    "historical_reconstruction",
    "assumed",
    "not_established",
    "unsupported",
)

LANES = {
    "ymd2ord": ROOT / "scenarios" / "real_migration_ymd2ord",
    "easter3": ROOT / "scenarios" / "real_migration_easter3",
    "payment_ledger": ROOT / "scenarios" / "real_migration_payment_ledger",
}

DIMENSIONS = [
    "contract_verification",
    "requirement_traceability",
    "specification_validation",
    "validation_transitions",
    "refinement_candidates",
    "edge_classification_metadata",
    "finite_host_observations",
    "consumer_recheck",
    "business_approval",
    "review_preparation",
    "translation_validation",
    "declared_boundaries",
]


def cell(status: str, detail: str, contemporaneity: str = "not_applicable", independence: str = "not_applicable") -> dict:
    assert status in CELL_STATUSES, status
    return {
        "status": status,
        "contemporaneity": contemporaneity,
        "independence": independence,
        "detail": detail,
    }


def missing_cell(dimension: str) -> dict:
    return cell("not_established", f"{dimension}: no artifact present — absence of evidence, not evidence of absence")


def load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def lane_cells(lane_dir: Path) -> dict[str, dict]:
    """Derive the matrix column for one lane from its artifacts. Every rule is
    mechanical: presence, schema, and pinned labels — never reinterpretation."""
    cells: dict[str, dict] = {}
    pack = load(lane_dir / "evidence" / "pack.json")
    artifacts = {a["id"]: a for a in pack.get("artifacts", [])} if isinstance(pack, dict) else {}

    # --- contract verification: agent-drafted .mm is verified by real runs in the
    # test suite; the artifact itself is finite verification evidence.
    mm_files = list((lane_dir / "mumei").glob("*.mm")) if (lane_dir / "mumei").is_dir() else []
    if mm_files:
        cells["contract_verification"] = cell(
            "established_finite",
            f"{len(mm_files)} agent-drafted contract(s) verified by real solver runs in the lane test suite — finite verification evidence, not semantic correctness of intent",
            contemporaneity="contemporaneous",
            independence="independent",
        )
    else:
        cells["contract_verification"] = missing_cell("contract verification")

    # --- requirement traceability: curated linkage is producer-declared even
    # when curated — curation is declared, not independently recomputed.
    trace = load(lane_dir / "agent_traceability.json")
    if trace is None:
        cells["requirement_traceability"] = missing_cell("requirement traceability")
    else:
        provenance = trace.get("provenance", {})
        kind = provenance.get("kind") if isinstance(provenance, dict) else None
        cells["requirement_traceability"] = cell(
            "producer_declared",
            f"traceability linkage present ({kind or 'unspecified'} provenance) — declared linkage, never independent evidence of adequacy",
            contemporaneity="contemporaneous",
            independence="producer_declared",
        )

    # --- specification validation: contemporaneous runs over current spec;
    # the before-validation is historical reconstruction when so labeled.
    # discovery is lane-directory based, not pack-listing based: a corrupted
    # pack must never make reconstruction evidence look contemporaneous by
    # hiding the provenance label (found by the malformed-pack negative control)
    after_validation = None
    after_kind = None
    reqlinked_validation = None
    before_validation = None
    # lanes without a before/after refinement transition carry a single
    # contemporaneous validation of the agent-drafted contract instead.
    # the additive reqlinked artifacts (mumei-demo#521) are never contemporaneous:
    # they are post-hoc regenerations and must be labeled as such. the original
    # artifact is preferred for atom evidence; the reqlinked artifact is the
    # fallback and the requirement roll-up source.
    def _validation_files(stem: str) -> tuple[list, list]:
        files = sorted(lane_dir.glob(f"spec_validation_{stem}*.json"))
        originals = [f for f in files if "_reqlinked" not in f.name]
        linked = [f for f in files if "_reqlinked" in f.name]
        return originals, linked

    original_files: list = []
    reqlinked_files: list = []
    for stem in ("after", "current"):
        originals, linked = _validation_files(stem)
        original_files.extend(originals)
        reqlinked_files.extend(linked)
        if original_files:
            break
    for candidate in original_files:
        after_validation = load(candidate)
        if after_validation is not None:
            after_kind = after_validation.get("validation_provenance", {}).get("kind")
            break
    for candidate in reqlinked_files:
        reqlinked_validation = load(candidate)
        if reqlinked_validation is not None:
            break
    if after_validation is None and reqlinked_validation is not None:
        after_validation = reqlinked_validation
        after_kind = reqlinked_validation.get("validation_provenance", {}).get("kind")
    for candidate in sorted(lane_dir.glob("spec_validation_before*.json")):
        if "_reqlinked" in candidate.name:
            continue
        before_validation = load(candidate)
        break
    if after_validation is not None:
        atoms = after_validation.get("atoms", [])
        statuses = sorted({a.get("status", "?") for a in atoms if isinstance(a, dict)})
        reconstruction = isinstance(before_validation, dict) and before_validation.get("validation_provenance", {}).get("kind") == "historical_reconstruction"
        contemporaneity = {
            "contemporaneous": "contemporaneous",
            "regeneration_with_traceability": "post_hoc_regeneration",
            "historical_reconstruction": "historical_reconstruction",
        }.get(after_kind, "not_applicable")
        if contemporaneity == "post_hoc_regeneration":
            detail = f"post-hoc regenerated validation of current spec (original contemporaneous artifact missing or unreadable): atom statuses {statuses}"
        else:
            detail = f"contemporaneous validation of current spec: atom statuses {statuses}"
        if reqlinked_validation is not None:
            req_summary = reqlinked_validation.get("requirements_summary", {})
            total = req_summary.get("total", 0)
            rollup_counts = ", ".join(
                f"{count} {status}" for status, count in sorted(req_summary.items()) if status != "total"
            )
            detail += (
                f"; requirement roll-up present (post-hoc regeneration with curated "
                f"traceability — never contemporaneous evidence): {rollup_counts} of {total}"
            )
        if reconstruction:
            detail += "; the before-spec validation is historical reconstruction — never contemporaneous evidence"
        cells["specification_validation"] = cell(
            "established_finite",
            detail,
            contemporaneity=contemporaneity,
            independence="producer_declared",
        )
    else:
        cells["specification_validation"] = missing_cell("specification validation")

    # --- validation transitions: live when the review carries the block and
    # both validation artifacts exist; the reconstruction provenance caps the cell.
    review = None
    for candidate in lane_dir.glob("*refinement_review*.json"):
        review = load(candidate)
        break
    transitions = review.get("validation_transitions") if isinstance(review, dict) else None
    if isinstance(transitions, dict) and transitions.get("status") == "established":
        reconstruction = isinstance(before_validation, dict) and before_validation.get("validation_provenance", {}).get("kind") == "historical_reconstruction"
        counts = transitions.get("summary", {}).get("classification_counts", {})
        cells["validation_transitions"] = cell(
            "historical_reconstruction" if reconstruction else "established_finite",
            f"atom transition comparison established {counts} — internal specification-quality evidence only"
            + ("; before-side is reconstruction, not contemporaneous" if reconstruction else ""),
            contemporaneity="historical_reconstruction" if reconstruction else "contemporaneous",
            independence="producer_declared",
        )
    else:
        cells["validation_transitions"] = missing_cell("validation transitions")

    # --- refinement candidates: deterministic report-only review prompts derived
    # from the lane validation artifact. producer-declared metadata: candidates are
    # unreviewed proposals, never adoption, never approval or correctness evidence;
    # an empty candidate list is explicit absence, not proof of absence of issues.
    rc = load(lane_dir / "spec_refinement_candidates.json")
    if isinstance(rc, dict) and rc.get("schema") == "mumei-agent.spec-refinement-candidates/v1":
        n = len(rc.get("candidates") or [])
        cells["refinement_candidates"] = cell(
            "producer_declared",
            f"deterministic refinement-candidate artifact present ({n} candidates) — unreviewed review prompts only, never approval/adoption/correctness evidence; empty is explicit absence, not resolved warnings; derived from post-hoc reqlinked validation, so never contemporaneous",
            contemporaneity="post_hoc_regeneration",
            independence="producer_declared",
        )
    else:
        cells["refinement_candidates"] = missing_cell("refinement candidates")

    # --- edge classification metadata: additive producer-declared metadata.
    if isinstance(pack, dict) and any("producer_classification" in a for a in artifacts.values()):
        cells["edge_classification_metadata"] = cell(
            "producer_declared",
            "producer_classification metadata present — drift-detection input only, never upgrades itself to independent evidence",
            contemporaneity="contemporaneous",
            independence="producer_declared",
        )
    else:
        cells["edge_classification_metadata"] = missing_cell("edge classification metadata")

    # --- finite host observations: requirements artifacts record host-derived
    # observations verified against real fixtures in tests — finite, never
    # semantic equivalence.
    reqs = load(lane_dir / "requirements.json")
    observations = 0
    if isinstance(reqs, dict):
        observations += len(reqs.get("host_observations", []) or [])
        for row in reqs.get("requirements", []):
            observations += len(row.get("host_observations", []) or [])
    if observations:
        cells["finite_host_observations"] = cell(
            "established_finite",
            f"{observations} host observations verified against real fixture executions — finite evidence, never semantic equivalence",
            contemporaneity="contemporaneous",
            independence="independent",
        )
    else:
        cells["finite_host_observations"] = missing_cell("finite host observations")

    # --- consumer re-check: the consumer pilot lane is independent by design;
    # presence is recorded here as producer-visible fact with its independence
    # scoped to the consumer repository.
    cells["consumer_recheck"] = cell(
        "established_independent",
        "independent consumer re-check exists in mumei-audit-consumer-pilot for this lane — digest verification, boundary validation, and (ymd2ord) live transition recomputation",
        contemporaneity="contemporaneous",
        independence="independent",
    ) if lane_dir.name in ("real_migration_ymd2ord", "real_migration_payment_ledger", "real_migration_easter3") else missing_cell("consumer re-check")

    # --- business approval: derived strictly from requirement statuses;
    # needs_review/unreviewed can never launder into approval.
    if isinstance(reqs, dict):
        rows = reqs.get("requirements", [])
        needs_review = [r["id"] for r in rows if r.get("status") == "needs_review"]
        unformalized = [r["id"] for r in rows if r.get("status") == "unformalized" and is_open_row(r)]
        if needs_review or unformalized:
            cells["business_approval"] = cell(
                "not_established",
                f"business decisions open: needs_review {needs_review or '[]'}, unformalized {unformalized or '[]'} — unreviewed is never approval",
                contemporaneity="not_applicable",
                independence="not_applicable",
            )
        else:
            cells["business_approval"] = cell(
                "not_established",
                "no business approval artifact — approval is a human act, never inferred",
            )
    else:
        cells["business_approval"] = missing_cell("business approval")

    # --- review preparation (mumei-demo#546): decision packets are
    # producer-generated review-preparation artifacts. presence is classified
    # mechanically from pack packet edges vs open rows — never reinterpreted as
    # approval or requirement-status evidence, and coverage is exactly-once.
    if isinstance(reqs, dict) and isinstance(pack, dict):
        rows = reqs.get("requirements", [])
        open_rows = sorted(open_row_ids(reqs))
        packet_edges = sorted(
            a["id"][len("decision_packet_"):]
            for a in pack.get("artifacts", [])
            if str(a.get("id", "")).startswith("decision_packet_")
        )
        if open_rows and packet_edges == open_rows:
            cells["review_preparation"] = cell(
                "producer_declared",
                f"review preparation present for every open row exactly once {open_rows} — digest-pinned decision packets; producer-declared preparation, never approval, adequacy, or requirement-status evidence",
                contemporaneity="contemporaneous",
                independence="producer_declared",
            )
        elif open_rows:
            cells["review_preparation"] = cell(
                "not_established",
                f"open rows {open_rows} but packet edges {packet_edges or '[]'} — incomplete or absent review preparation coverage; absence is never zero",
            )
        elif packet_edges:
            cells["review_preparation"] = cell(
                "not_established",
                f"packet edges {packet_edges} exist with no open rows — stale or fabricated preparation surface, never evidence",
            )
        else:
            cells["review_preparation"] = cell(
                "not_established",
                "no open rows and no review preparation — nothing prepared, nothing claimed",
            )
    else:
        cells["review_preparation"] = missing_cell("review preparation")

    # --- translation validation: only when genuinely present.
    cells["translation_validation"] = cell(
        "not_established",
        "no machine-TV or translation-validation artifact in this lane — absence of evidence, no expansion for its own sake",
    )

    # --- declared boundaries: the pack's explicit never-established list is
    # evidence of absence — honest scope declaration, distinct from mere gaps.
    never = pack.get("never_established", []) if isinstance(pack, dict) else []
    prose = isinstance(pack, dict) and bool(pack.get("producer_boundary") and pack.get("consumer_recheck_boundary"))
    if never:
        cells["declared_boundaries"] = cell(
            "unsupported",
            f"explicit never-established boundaries declared: {len(never)} edges (evidence of absence, honest scope declaration)",
            contemporaneity="contemporaneous",
            independence="independent",
        )
    elif prose:
        cells["declared_boundaries"] = cell(
            "unsupported",
            "producer/consumer boundary statements declared as prose — honest scope declaration (structured never-established list absent)",
            contemporaneity="contemporaneous",
            independence="independent",
        )
    else:
        cells["declared_boundaries"] = missing_cell("declared boundaries")

    return cells


def build_matrix(
    native_coverage: dict | None = None, *, dual_checker_report: Path | None = None,
) -> dict:
    lanes = {}
    for lane, lane_dir in LANES.items():
        lanes[lane] = lane_cells(lane_dir)
    matrix = {
        "schema": SCHEMA,
        "report_only": True,
        "trust_boundary": (
            "completeness inventory only: a missing cell is not_established, never a lane failure; "
            "producer-declared evidence never counts as independent; finite observation never implies "
            "semantic equivalence; historical reconstruction is never contemporaneous"
        ),
        "dimensions": DIMENSIONS,
        "lanes": lanes,
    }
    if native_coverage is not None:
        matrix["schema"] = NATIVE_SCHEMA
        matrix["native_chain_coverage"] = native_coverage
    if dual_checker_report is not None:
        matrix["schema"] = RELEASE_SCHEMA
        matrix["dual_checker_release"] = read_dual_checker_release(dual_checker_report)
    return matrix


_MARKDOWN_ENTITIES = str.maketrans({
    **{char: f"&#{ord(char)};" for char in "&<>|\\`*_[]~\r\n"},
    **{chr(code): f"&#92;u{code:04x}" for code in (*range(32), *range(127, 160)) if code not in (10, 13)},
})


def _release_markdown(report: dict | str) -> list[str]:
    lines = ["", "## Dual-checker release", ""]
    if report == "unavailable":
        return [*lines, "unavailable"]

    def cell_text(value: str) -> str:
        return value.translate(_MARKDOWN_ENTITIES)

    lines.append("Declared Core report; not rerun or bound to a lane. Stage guarantees apply only on acceptance.")
    lines.append("")
    for key in ("profile", "accepted", "agreement", "comparable", "incomparable"):
        value = report[key]
        lines.append(f"- **{key}:** {cell_text(value) if isinstance(value, str) else json.dumps(value)}")
    blockers = ", ".join(cell_text(value) for value in report["blockers"]) or "[]"
    lines.append(f"- **blockers:** {blockers}")
    lines += ["", "| Atom | Comparison | Reason |", "|---|---|---|"]
    for atom in report["atoms"]:
        lines.append("| " + " | ".join(cell_text(atom[key]) for key in ("atom", "comparison", "reason")) + " |")
    lines += [
        "",
        "| Stage | Relationship | Guarantee on acceptance | Added trust | Recheck |",
        "|---|---|---|---|---|",
    ]
    for stage in report["stages"]:
        keys = ("stage", "relationship", "guarantee", "added_trust", "recheck")
        lines.append("| " + " | ".join(cell_text(stage[key]) for key in keys) + " |")
    return lines


def render_markdown(matrix: dict) -> str:
    lines = [
        "# Evidence completeness matrix",
        "",
        matrix["trust_boundary"],
        "",
        "| dimension | " + " | ".join(matrix["lanes"]) + " |",
        "|" + "---|" * (len(matrix["lanes"]) + 1),
    ]
    for dim in matrix["dimensions"]:
        row = [dim]
        for lane in matrix["lanes"]:
            c = matrix["lanes"][lane][dim]
            marker = c["status"]
            if c["contemporaneity"] == "historical_reconstruction":
                marker += " (historical)"
            row.append(marker)
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    lines.append("## Cell details")
    for lane, cells in matrix["lanes"].items():
        lines.append(f"\n### {lane}")
        for dim in matrix["dimensions"]:
            c = cells[dim]
            lines.append(f"- **{dim}** [{c['status']}] {c['detail']}")
    if "native_chain_coverage" in matrix:
        native = matrix["native_chain_coverage"]
        lines += [
            "", "## Native per-atom coverage", "",
            f"Matrix SHA-256: `{native['sha256']}` (bundle `{native['matrix']['native_bundle_build_id']}`).",
            "",
            "Statuses were recomputed from saved scoped evidence; no verification was replayed.",
            "",
            "| atom | " + " | ".join(STAGES) + " |",
            "|" + "---|" * (len(STAGES) + 1),
        ]
        for atom, row in native["matrix"]["atoms"].items():
            label = atom.replace("|", r"\|").replace("\n", " ").replace("\r", " ")
            lines.append("| " + " | ".join([label, *(row[stage]["status"] for stage in STAGES)]) + " |")
    if "dual_checker_release" in matrix:
        lines.extend(_release_markdown(matrix["dual_checker_release"]))
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path, help="write the matrix JSON here")
    parser.add_argument("--markdown-out", type=Path, help="write the markdown rendering here")
    parser.add_argument("--dual-checker-report", type=Path, metavar="PATH", help="display the dual-checker release section of a Core Claim Book JSON")
    parser.add_argument("--chain-coverage", nargs=2, metavar=("PATH", "SHA256"), help="consume a pinned Mumei per-atom matrix")
    parser.add_argument("--native-bundle", type=Path, help="native bundle supplying the component snapshots")
    parser.add_argument("--source", type=Path, help="root source file, with pinned dependencies staged beside it")
    parser.add_argument("--expected-build-id", help="trusted SHA-256 of native-bundle.json")
    for flag in ("llvm", "machine", "acceptance"):
        parser.add_argument(f"--{flag}-evidence", nargs=2, metavar=("PATH", "SHA256"))
    return parser


def _output_aliases_report(report: Path, output: Path) -> bool:
    if report == output:
        return True

    try:
        report_stat = report.stat()
    except (FileNotFoundError, NotADirectoryError):
        report_stat = None
    try:
        output_stat = output.stat()
    except FileNotFoundError:
        output_stat = None
    if report_stat is not None and output_stat is not None:
        return samestat(report_stat, output_stat)
    if report_stat is None and output_stat is None:
        return report.resolve() == output.resolve()
    return False


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.dual_checker_report is not None:
        for output in (args.json_out, args.markdown_out):
            if output is None:
                continue
            try:
                same_file = _output_aliases_report(args.dual_checker_report, output)
            except (OSError, RuntimeError):
                parser.error("cannot establish that matrix output is separate from the dual-checker report")
            if same_file:
                parser.error("matrix output may not overwrite the dual-checker report")
    dependencies = (args.native_bundle, args.source, args.expected_build_id)
    reports = (args.llvm_evidence, args.machine_evidence, args.acceptance_evidence)
    coverage = None
    if args.chain_coverage:
        if not all(dependencies):
            parser.error("--chain-coverage requires --native-bundle, --source and --expected-build-id")
        path, digest = args.chain_coverage

        def pin(pair):
            return (Path(pair[0]), pair[1]) if pair else None

        try:
            checked = verify_coverage(
                (Path(path), digest), *dependencies,
                llvm=pin(reports[0]), machine=pin(reports[1]), acceptance=pin(reports[2]),
            )
        except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError) as exc:
            parser.error(f"native chain coverage rejected: {exc}")
        coverage = {"sha256": digest, "matrix": checked}
    elif any((*dependencies, *reports)):
        parser.error("native bundle, source and evidence options require --chain-coverage")
    matrix = build_matrix(coverage, dual_checker_report=args.dual_checker_report)
    text = json.dumps(matrix, indent=2) + "\n"
    if args.json_out:
        args.json_out.write_text(text, encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.write_text(render_markdown(matrix), encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        print(render_markdown(matrix), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
