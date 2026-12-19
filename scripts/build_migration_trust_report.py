#!/usr/bin/env python3
"""Migration evidence pack trust report (mumei-demo#557).

The readiness validators answer "is the packaging internally consistent?" —
a boolean. This report answers the question a consumer actually needs:
*what kind of evidence stands behind each edge of the migration evidence
pack, and what is not established at all?*

Design rules — same discipline as build_trust_report.py, extended to the
migration evidence chain:

- Two layers are never conflated. Digest-pin and chain-pin edges are
  ``content_identity``: they establish WHICH bytes the evidence is about.
  Artifact content carries its own semantic edge class — requirements
  documents, readiness verdicts, decision packets and traceability
  correspondences stay producer-declared or assumed even when every digest
  matches. Classifying content as content_identity because it is pinned is
  a semantic overclaim.
- The classification is pinned in scripts/evidence_edges.py, never derived
  from the evidence. Any pack artifact kind the taxonomy does not classify
  deliberately fails closed — silent passing is drift.
- A passing check never upgrades an edge: the readiness verdict stays
  producer-declared even when the pack is byte-perfect.
- ``producer_declared``/``assumed_correspondence`` content never becomes
  accepted semantic evidence without an explicit consumer opt-in, and the
  opt-in is recorded in the report.
- Nothing here replaces the readiness validators or the consumer-pilot
  re-checks: this report is additive, and it never establishes approval,
  correctness, production or business adequacy, or host semantic
  equivalence. Cryptographic chain integrity and semantic chain correctness
  are different things.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import evidence_containment as ec
from run_decision_rehearsal import is_open_row

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evidence_edges import (  # noqa: E402
    ASSUMED_CORRESPONDENCE,
    EDGE_CLASSES,
    INDEPENDENTLY_ESTABLISHED_CLASSES,
    MIGRATION_ARTIFACT_KIND_PATTERNS,
    MIGRATION_ARTIFACT_PATH_RULES,
    MIGRATION_CHAIN_EDGE_CLASSES,
    MIGRATION_INPUT_PACK_BINDINGS,
    MIGRATION_LINKS_NOT_ESTABLISHED,
    MIGRATION_SEMANTIC_EDGE_CLASSES,
    PRODUCER_DECLARED,
)

TRUST_REPORT_SCHEMA = "mumei-demo.migration-trust-report/v0"

LANES = ("real_migration_easter3", "real_migration_ymd2ord", "real_migration_payment_ledger")

# The canonical report-inputs ref keys. Any key outside this set is
# unclassified drift — fail closed rather than silently inventing a class.
CANONICAL_INPUT_KEYS = {
    "mutation_controls",
    "refinement_candidates",
    "requirements",
    "traceability",
    "validation_reqlinked",
}

# Artifact-kind pinned chain edges: name -> (source artifact resolver,
# pinned digest locator). Kept simple and explicit; each resolver returns
# the lane-relative path of the artifact whose bytes the pin must match.


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _match_kind(artifact_id: str) -> str | None:
    """Match a pack artifact id to its pinned semantic kind. Exact entries
    first, then pinned prefix patterns ending in '*'. No match means the
    artifact kind is deliberately unclassified — the caller fails closed."""
    if artifact_id in MIGRATION_ARTIFACT_KIND_PATTERNS:
        return MIGRATION_ARTIFACT_KIND_PATTERNS[artifact_id]
    for pattern, kind in MIGRATION_ARTIFACT_KIND_PATTERNS.items():
        if pattern.endswith("*") and artifact_id.startswith(pattern[:-1]):
            return kind
    return None


def build_lane_report(root: Path, lane: str, *, accept_producer_declared: bool) -> dict:
    lane_dir = root / lane
    problems: list[str] = []
    digest_edges: list[dict] = []
    semantic_edges: list[dict] = []

    def digest_edge(name: str, established: bool, detail: str) -> None:
        digest_edges.append(
            {
                "name": name,
                "layer": "digest",
                "edge_class": "content_identity",
                "established": bool(established),
                "independent": True,
                "detail": detail,
            }
        )

    def semantic_edge(name: str, kind: str, present: bool, detail: str) -> None:
        edge_class = MIGRATION_SEMANTIC_EDGE_CLASSES.get(kind, "unsupported")
        semantic_edges.append(
            {
                "name": name,
                "layer": "semantic",
                "kind": kind,
                "edge_class": edge_class,
                # semantic edges carry presence, never establishment: the
                # artifact content exists — what it means stays capped by its
                # edge class. `established` is deliberately absent here.
                "present": bool(present),
                "independent": edge_class in INDEPENDENTLY_ESTABLISHED_CLASSES,
                "detail": detail,
            }
        )

    report_path = lane_dir / "readiness_report.json"
    report = None
    if report_path.is_file():
        try:
            report = _load_json(report_path)
        except (json.JSONDecodeError, UnicodeDecodeError):
            problems.append(f"{lane}: readiness report unparseable — digest edges cannot be recomputed")
    else:
        problems.append(f"{lane}: readiness report missing — the pack index artifact is absent")

    lane_root_real = (root.parent / "scenarios" / lane).resolve()

    def lane_confined(rel: str) -> Path | None:
        """Resolve a report/pin-declared relative path and confine it to the
        lane directory. String prefix checks are bypassable with `..` — only
        the resolved real path decides. Anything escaping the lane, absolute
        paths, and non-lane resolutions return None (fail closed)."""
        if not isinstance(rel, str) or not rel.startswith(f"scenarios/{lane}/"):
            return None
        resolved = (root.parent / rel).resolve()
        try:
            resolved.relative_to(lane_root_real)
        except ValueError:
            return None
        return resolved

    # --- digest layer: report inputs pins, recomputed byte-exactly
    input_refs: dict[str, dict] = {}
    if isinstance(report, dict):
        inputs = report.get("inputs")
        if not isinstance(inputs, dict):
            problems.append(f"{lane}: report inputs missing or not an object — pin edges absent, never vacuous")
        else:
            unknown_keys = sorted(set(inputs) - CANONICAL_INPUT_KEYS)
            if unknown_keys:
                problems.append(
                    f"{lane}: report inputs keys outside the canonical classified set: {unknown_keys} — unclassified drift fails closed"
                )
            # canonical keys are judged by well-formedness, never presence:
            # a malformed ref is a failed edge, never a vanished one
            for key in sorted(CANONICAL_INPUT_KEYS):
                ref = inputs.get(key)
                if not isinstance(ref, dict):
                    digest_edge(
                        f"report_input_pin:{key}",
                        False,
                        "canonical input ref absent or not an object — a missing or malformed pin is never an established edge",
                    )
                    continue
                target = ref.get("path")
                pinned = ref.get("sha256")
                if not isinstance(target, str) or not isinstance(pinned, str) or len(pinned) != 64:
                    digest_edge(f"report_input_pin:{key}", False, "pin ref malformed — path/sha256 must be explicit strings")
                    continue
                input_refs[key] = ref
                fpath = lane_confined(target)
                if fpath is None:
                    digest_edge(f"report_input_pin:{key}", False, f"pin path {target!r} escapes the lane after resolution — traversal and cross-lane pins fail closed")
                    continue
                if not fpath.is_file():
                    digest_edge(f"report_input_pin:{key}", False, "pin target missing")
                    continue
                actual = _sha256(fpath)
                digest_edge(
                    f"report_input_pin:{key}",
                    actual == pinned,
                    "digest recomputed byte-exactly" if actual == pinned else "digest mismatch — pinned bytes diverge",
                )

    repo_root_real = root.parent.resolve()

    def repo_confined(rel: str) -> Path | None:
        """Pack artifacts may legitimately pin repo-level producer scripts
        (e.g. additive evidence producers live in scripts/). They still never
        escape the repository: absolute paths and `..` traversal beyond the
        repo root fail closed."""
        if not isinstance(rel, str) or Path(rel).is_absolute():
            return None
        resolved = (root.parent / rel).resolve()
        try:
            resolved.relative_to(repo_root_real)
        except ValueError:
            return None
        return resolved

    def lane_file(rel: str) -> Path:
        return root.parent / rel

    # --- digest layer: chain pins between artifacts
    def chain_pin(name: str, pin_value, target_rel: str | None, what: str) -> None:
        if not isinstance(pin_value, str) or not target_rel:
            digest_edge(name, False, f"{what} pin missing or malformed — absence never reads as established")
            return
        fpath = lane_confined(target_rel)
        if fpath is None:
            digest_edge(name, False, f"{what} pin target {target_rel!r} escapes the lane after resolution — chain pins never point outside the lane")
            return
        if not fpath.is_file():
            digest_edge(name, False, f"{what} target missing")
            return
        actual = _sha256(fpath)
        digest_edge(
            name,
            actual == pin_value,
            f"{what} chain pin recomputed byte-exactly" if actual == pin_value else f"{what} chain pin mismatch",
        )

    # artifact paths resolve from the digest-pinned report inputs refs, never
    # from hardcoded filenames — lanes name their validation epochs differently
    def input_path(key: str) -> Path | None:
        ref = input_refs.get(key) or {}
        rel = ref.get("path")
        if isinstance(rel, str):
            return lane_confined(rel)
        return None

    # no hardcoded fallback: a malformed or missing canonical ref means the
    # artifact is unreachable and every dependent chain edge fails closed
    requirements_path = input_path("requirements")
    validation_path = input_path("validation_reqlinked")
    candidates_path = input_path("refinement_candidates")
    traceability_path = input_path("traceability")

    validation = candidates = traceability = requirements = None
    for var, path in (("requirements", requirements_path), ("validation", validation_path), ("candidates", candidates_path), ("traceability", traceability_path)):
        try:
            doc = _load_json(path) if path is not None and path.is_file() else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            doc = None
        if var == "requirements":
            requirements = doc
        elif var == "validation":
            validation = doc
        elif var == "candidates":
            candidates = doc
        else:
            traceability = doc

    if isinstance(candidates, dict):
        pin = (candidates.get("inputs") or {}).get("validation") or {}
        chain_pin(
            "chain:candidates_pin_validation",
            pin.get("sha256"),
            pin.get("path"),
            "candidates→validation",
        )
    else:
        digest_edge("chain:candidates_pin_validation", False, "refinement candidates unreadable — chain edge absent")

    if isinstance(traceability, dict):
        prov = traceability.get("provenance") or {}
        chain_pin(
            "chain:traceability_pin_requirements",
            prov.get("requirements_sha256"),
            prov.get("curated_source"),
            "traceability→requirements",
        )
    else:
        digest_edge("chain:traceability_pin_requirements", False, "traceability unreadable — chain edge absent")

    if isinstance(validation, dict):
        prov = validation.get("validation_provenance") or {}
        original = (prov.get("inputs") or {}).get("original_validation") or {}
        chain_pin(
            "chain:validation_provenance_pin_original",
            original.get("sha256"),
            original.get("path"),
            "validation→original-validation",
        )
    else:
        digest_edge("chain:validation_provenance_pin_original", False, "validation unreadable — chain edge absent")

    # --- digest + semantic layers: pack artifacts
    pack_path = lane_dir / "evidence" / "pack.json"
    pack = None
    if pack_path.is_file():
        try:
            pack = _load_json(pack_path)
        except (json.JSONDecodeError, UnicodeDecodeError):
            problems.append(f"{lane}: pack.json unparseable — pack edges fail closed")
    else:
        problems.append(f"{lane}: evidence/pack.json missing — pack edge layer absent")

    # input-ref ↔ pack-entry binding: when both surfaces describe the same
    # artifact they must agree on the path — silent divergence fails closed
    if isinstance(pack, dict) and isinstance(pack.get("artifacts"), list) and isinstance(report, dict):
        entries_by_id = {}
        for a in pack["artifacts"]:
            if isinstance(a, dict) and isinstance(a.get("id"), str):
                entries_by_id[a["id"]] = a
        for key, pack_ids in sorted(MIGRATION_INPUT_PACK_BINDINGS.items()):
            ref = input_refs.get(key)
            if not isinstance(ref, dict):
                continue
            ref_path = ref.get("path")
            hit = next((entries_by_id[pid] for pid in pack_ids if pid in entries_by_id), None)
            if hit is None:
                continue  # absence is already covered by the presence floor
            pack_path = hit.get("path")
            digest_edge(
                f"input_pack_binding:{key}",
                isinstance(ref_path, str) and ref_path == pack_path,
                "report input pin and pack artifact entry bind the same path" if ref_path == pack_path else
                f"input ref path {ref_path!r} diverges from pack entry path {pack_path!r} — the two pin surfaces never silently disagree",
            )

    # presence floor: deleting a pack entry must never make tampering
    # invisible. Core artifacts are required exactly-once; decision packets
    # are required exactly-once per on-disk packet file (the pinned lane
    # coverage rule — open-row counts vary per lane, the files are the
    # digest-pinned ground truth).
    if isinstance(pack, dict) and isinstance(pack.get("artifacts"), list):
        entries = [a for a in pack["artifacts"] if isinstance(a, dict) and isinstance(a.get("id"), str)]
        ids = [a["id"] for a in entries]
        counts = {}
        for i in ids:
            counts[i] = counts.get(i, 0) + 1
        CORE_REQUIRED = {
            "readiness_report", "requirements_artifact", "mutation_control_matrix",
            "spec_refinement_candidates", "fixture_documentation", "verified_contract",
        }
        for required in sorted(CORE_REQUIRED):
            n = counts.get(required, 0)
            if n == 0:
                digest_edge(f"pack_presence:{required}", False, "required core artifact absent from the pack — deletion never reads as a pass")
            elif n > 1:
                digest_edge(f"pack_presence:{required}", False, f"required core artifact duplicated {n} times — exactly-once presence enforced")
            else:
                digest_edge(f"pack_presence:{required}", True, "required core artifact present exactly once")
        traceability_ids = [i for i in ids if i in {"curated_traceability", "agent_fixture_traceability"}]
        digest_edge(
            "pack_presence:traceability",
            len(traceability_ids) == 1,
            "exactly one lane traceability artifact present" if len(traceability_ids) == 1 else
            f"traceability artifact count {len(traceability_ids)} — exactly-once presence enforced",
        )
        primary_validation_ids = set(MIGRATION_INPUT_PACK_BINDINGS["validation_reqlinked"])
        primary_reqlinked = [i for i in ids if i in primary_validation_ids]
        supplementary_reqlinked = [
            i for i in ids
            if i.endswith("_reqlinked") and i.startswith("spec_validation") and i not in primary_validation_ids
        ]
        required_supplementary = {"spec_validation_r7_adjacent_reqlinked"} if lane == "real_migration_ymd2ord" else set()
        validation_presence_ok = (
            len(primary_reqlinked) == 1
            and len(supplementary_reqlinked) == len(set(supplementary_reqlinked))
            and set(supplementary_reqlinked) == required_supplementary
        )
        digest_edge(
            "pack_presence:validation_reqlinked",
            validation_presence_ok,
            "exactly one primary reqlinked validation artifact present; disclosed scoped supplementary shards are explicit" if validation_presence_ok else
            f"primary count {len(primary_reqlinked)}, supplementary {supplementary_reqlinked} — exactly one primary plus the lane-required disclosed scoped supplementary shard set is enforced",
        )
        # packet coverage binds to the requirements open-row set, never to
        # on-disk files: deleting file+entry together must not erase the
        # expectation. requirements bytes are themselves digest-pinned through
        # the report input layer, so the derivation root is pinned evidence.
        open_rows: set[str] = set()
        all_row_ids: set[str] = set()
        if isinstance(requirements, dict) and isinstance(requirements.get("requirements"), list):
            for row in requirements["requirements"]:
                if isinstance(row, dict) and isinstance(row.get("id"), str):
                    all_row_ids.add(row["id"])
                    if is_open_row(row):
                        open_rows.add(row["id"])
        packets_dir = lane_dir / "decision_packets"
        on_disk = {p.stem for p in packets_dir.glob("*.json")} if packets_dir.is_dir() else set()
        pack_packet_rows = {i[len("decision_packet_"):] for i in ids if i.startswith("decision_packet_")}

        for row in sorted(open_rows):
            expected = f"decision_packet_{row}"
            n = counts.get(expected, 0)
            file_present = row in on_disk
            digest_edge(
                f"pack_presence:{expected}",
                n == 1 and file_present,
                "open-row decision packet present on disk and covered exactly once in the pack" if (n == 1 and file_present) else
                f"open row {row} packet coverage broken (pack entries: {n}, file present: {file_present}) — an open row never loses its packet silently",
            )
        # fabricated inclusion: packets for closed or nonexistent rows never pass
        for row in sorted((on_disk | pack_packet_rows) - open_rows):
            verdict = "closed row" if row in all_row_ids else "nonexistent row"
            present_where = []
            if row in on_disk:
                present_where.append("file")
            if row in pack_packet_rows:
                present_where.append("pack entry")
            digest_edge(
                f"pack_presence:decision_packet_{row}",
                False,
                f"decision packet for {verdict} {row} present ({' + '.join(present_where)}) — fabricated inclusion of closed or nonexistent rows fails closed",
            )

    seen_kinds: set[str] = set()
    if isinstance(pack, dict) and isinstance(pack.get("artifacts"), list):
        for artifact in pack["artifacts"]:
            if not isinstance(artifact, dict) or not isinstance(artifact.get("id"), str):
                problems.append(f"{lane}: pack artifact entry malformed — unclassified entries fail closed")
                digest_edge("pack_artifact_digest:<malformed-entry>", False, "pack artifact entry malformed — malformed entries are failed edges, never skipped")
                continue
            aid = artifact["id"]
            rel = artifact.get("path")
            fpath = repo_confined(rel) if isinstance(rel, str) else None
            pinned = artifact.get("sha256")
            if fpath is not None and fpath.is_file() and isinstance(pinned, str):
                actual = _sha256(fpath)
                edge_name = "pack_crosslink:readiness_report" if aid == "readiness_report" else f"pack_artifact_digest:{aid}"
                digest_edge(
                    edge_name,
                    actual == pinned,
                    "pack digest recomputed byte-exactly" if actual == pinned else "pack digest mismatch",
                )
            else:
                edge_name = "pack_crosslink:readiness_report" if aid == "readiness_report" else f"pack_artifact_digest:{aid}"
                digest_edge(edge_name, False, "pack artifact missing or digest unpinned")

            kind = _match_kind(aid)
            if kind is None:
                problems.append(
                    f"{lane}: pack artifact {aid!r} matches no pinned taxonomy pattern — unclassified artifact kinds fail closed, never silently pass"
                )
                continue

            # id↔path binding: the digest pins bytes, the taxonomy pins which
            # lane artifact those bytes must be. cross-lane or wrong-kind
            # substitution fails closed even with a machine-consistent digest.
            rule = None
            if aid in MIGRATION_ARTIFACT_PATH_RULES:
                rule = MIGRATION_ARTIFACT_PATH_RULES[aid]
            elif aid.startswith("decision_packet_"):
                rule = MIGRATION_ARTIFACT_PATH_RULES["decision_packet_*"]
            if rule is not None:
                mode, shape = rule
                suffix = aid[len("decision_packet_"):] if aid.startswith("decision_packet_") else ""
                expected = shape.replace("{lane}", lane).replace("{suffix}", suffix)
                binding_ok = False
                if isinstance(rel, str):
                    if mode == "exact":
                        binding_ok = rel == expected
                    elif mode == "lane_glob":
                        import fnmatch
                        lane_prefix = f"scenarios/{lane}/"
                        binding_ok = rel.startswith(lane_prefix) and fnmatch.fnmatch(rel[len(lane_prefix):], expected) and lane_confined(rel) is not None
                    elif mode == "producer_script_exception":
                        import fnmatch
                        # the only artifact kind allowed outside the lane —
                        # pinned to scripts/*.py, never evidence bytes
                        binding_ok = fnmatch.fnmatch(rel, expected) and repo_confined(rel) is not None
                digest_edge(
                    f"pack_binding:{aid}",
                    binding_ok,
                    f"artifact id binds its canonical path ({mode}: {expected})" if binding_ok else
                    f"artifact id {aid!r} path {rel!r} violates the pinned canonical binding ({mode}: {expected}) — wrong-lane or wrong-kind substitution never reads as a pass",
                )
            seen_kinds.add(kind)
            semantic_edge(
                f"pack_content:{aid}",
                kind,
                fpath is not None and fpath.is_file(),
                "artifact content present; the edge class caps what presence means — a matching digest never upgrades the semantic class",
            )

    # --- semantic layer: report-content edges that are not pack artifacts
    if isinstance(report, dict):
        semantic_edge(
            "report_content:approval_surfaces",
            "approval_surfaces",
            isinstance(report.get("approval"), (dict, str)) or any(
                isinstance(row, dict) and ("approval_state" in row or "approval" in row)
                for row in (report.get("requirements") or [])
            ),
            "approval surfaces are producer-declared unreviewed states — never evidence of human review",
        )
        semantic_edge(
            "report_content:requirement_classification",
            "requirement_classification",
            isinstance(report.get("requirements"), list) and bool(report.get("requirements")),
            "requirement classification rows mirror producer-declared statuses — the assignment itself is never consumer-established here",
        )
        semantic_edge(
            "report_content:readiness_verdict",
            "readiness_verdict",
            report.get("readiness") == "ready_for_human_review",
            "the readiness verdict is the producer's packaging claim — producer-declared even when internally consistent",
        )
    if isinstance(requirements, dict):
        semantic_edge(
            "requirements_content:host_observations",
            "host_observations",
            isinstance(requirements.get("host_observations"), list) and bool(requirements.get("host_observations")),
            "bounded input-output observations — finite evidence, never host semantic equivalence",
        )

    # --- links not established: pinned vocabulary, machine-readable
    gaps = []
    for name, edge_class in sorted(MIGRATION_LINKS_NOT_ESTABLISHED.items()):
        opt_in = accept_producer_declared and edge_class == PRODUCER_DECLARED
        gaps.append(
            {
                "name": name,
                "edge_class": edge_class,
                "disposition": "consumer_opt_in" if opt_in else "fail_closed",
            }
        )

    edges = digest_edges + semantic_edges
    by_class: dict[str, dict[str, int]] = {cls: {"established": 0, "failed": 0, "not_established": 0} for cls in EDGE_CLASSES}
    for edge in digest_edges:
        by_class[edge["edge_class"]]["established" if edge["established"] else "failed"] += 1
    for gap in gaps:
        by_class[gap["edge_class"]]["not_established"] += 1

    # registry enforcement: every emitted chain/pack edge must be a member of
    # the pinned registry — an unregistered edge name is taxonomy drift
    for e in digest_edges:
        if e["name"].startswith("chain:"):
            kind_key = e["name"][len("chain:"):]
            if kind_key not in MIGRATION_CHAIN_EDGE_CLASSES:
                problems.append(f"{lane}: chain edge {kind_key!r} outside the pinned registry — taxonomy drift fails closed")
        elif e["name"].startswith("pack_crosslink:"):
            if "pack_crosslink_" + e["name"][len("pack_crosslink:"):] not in MIGRATION_CHAIN_EDGE_CLASSES:
                problems.append(f"{lane}: pack crosslink {e['name']!r} outside the pinned registry — taxonomy drift fails closed")

    digest_failed = [e["name"] for e in digest_edges if not e["established"]]
    # semantic edges never count as established — presence only
    relied_on_trust = [
        e["name"]
        for e in semantic_edges
        if e["present"] and e["edge_class"] in {PRODUCER_DECLARED, ASSUMED_CORRESPONDENCE}
    ]
    return {
        "lane": lane,
        "ok": not digest_failed and not problems,
        "digest_edges_failed": digest_failed,
        "taxonomy_problems": problems,
        "edges": edges,
        "edges_not_established": gaps,
        "by_class": by_class,
        "present_but_not_independent": relied_on_trust,
    }


def build_report(root: Path, lanes: list[str], *, accept_producer_declared: bool = False) -> dict:
    lane_reports = [build_lane_report(root, lane, accept_producer_declared=accept_producer_declared) for lane in lanes]
    all_problems = [p for lr in lane_reports for p in lr["taxonomy_problems"]]
    return {
        "schema_version": TRUST_REPORT_SCHEMA,
        "report_only": True,
        "ok": all(lr["ok"] for lr in lane_reports) and not all_problems,
        "taxonomy_problems": all_problems,
        "lanes": {lr["lane"]: lr for lr in lane_reports},
        "producer_declared_accepted": accept_producer_declared,
        "trust_boundary": (
            "migration trust reporting is additive and report-only — it never replaces the readiness "
            "validators or the consumer-pilot re-checks, and it never establishes approval, correctness, "
            "production or business adequacy, or host semantic equivalence. Cryptographic chain integrity "
            "and semantic chain correctness are different things: digest edges establish which bytes the "
            "evidence is about; the semantic edge class caps what those bytes can mean. Finite observations "
            "stay finite; producer-declared verdicts stay producer-declared; assumed correspondences stay "
            "assumed without an explicit recorded consumer opt-in."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("scenarios"))
    parser.add_argument("--lane", action="append", default=None, help="restrict to one lane (repeatable)")
    parser.add_argument(
        "--accept-producer-declared",
        action="store_true",
        help="explicit consumer opt-in: accept producer-declared gaps instead of fail-closed — recorded in the report",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    lanes = args.lane or list(LANES)
    unknown = sorted(set(lanes) - set(LANES))
    if unknown:
        print(f"unknown lanes outside the classified migration set: {unknown}", file=sys.stderr)
        return 2
    report = build_report(args.root, lanes, accept_producer_declared=args.accept_producer_declared)
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        # User-supplied output path: the CLI contract intentionally allows
        # replacement, but a pre-planted symlink or non-regular existing
        # artifact is fail-closed, never followed or clobbered.
        ec.atomic_replace_bytes(args.output, text.encode("utf-8"))
    if args.json or args.output:
        if args.json:
            print(text, end="")
    else:
        for lane, lr in report["lanes"].items():
            print(f"lane {lane}:")
            for edge in lr["edges"]:
                # digest edges carry `established`; semantic edges carry
                # `present` instead — the two layers print distinctly and a
                # semantic presence never reads as an established edge
                if "established" in edge:
                    state = "established" if edge["established"] else "FAILED"
                    print(f"  {state} [{edge['edge_class']}] {edge['name']}")
                else:
                    state = "present" if edge.get("present") else "absent"
                    print(f"  {state} [{edge['edge_class']}] {edge['name']} (semantic presence — never an established edge)")
            print(f"  links not established: {len(lr['edges_not_established'])} (fail-closed unless opted in)")
    if report["taxonomy_problems"]:
        print("taxonomy drift: " + "; ".join(report["taxonomy_problems"][:5]), file=sys.stderr)
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
