#!/usr/bin/env python3
"""Consumer trust report for a mumei-demo chain-evidence directory.

The chain-evidence verifier answers "did every link check pass?" — a boolean.
This report answers the question a consumer actually needs: *what kind of
evidence stands behind each edge, and what is not established at all?*

Design rules:

- The classification is not derived from the evidence; it is pinned in
  scripts/evidence_edges.py and drift-checked against the verifier itself.
  A producer cannot reclassify its own evidence by editing artifacts.
- A passing check never upgrades an edge: ``verify_verdict`` stays
  producer-declared when it passes, because the descriptor is unsigned in
  this slice. Pass means "the structural/binding check held", nothing more.
- ``unsupported``/``not_established`` edges are fail-closed by default:
  the report lists them with disposition ``fail_closed``. A consumer may
  explicitly opt in to producer-declared content with
  ``--accept-producer-declared`` — the opt-in is recorded in the report so
  downstream readers can see exactly what was accepted on trust.
- Nothing here replaces the boolean verdict: ``ok`` is preserved verbatim
  from the verifier report, and the trust view is additive.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import verify_chain_evidence  # noqa: E402
from scripts.evidence_edges import (  # noqa: E402
    ASSUMED_CORRESPONDENCE,
    REPLAY_EDGE_CLASSES,
    EDGE_CLASSES,
    INDEPENDENTLY_ESTABLISHED_CLASSES,
    LINK_EDGE_CLASSES,
    NOT_ESTABLISHED_EDGE_CLASSES,
    PRODUCER_DECLARED,
)

TRUST_REPORT_SCHEMA = "mumei-demo.evidence-trust-report/v1"


def classify_links(links: list[dict]) -> tuple[list[dict], list[str]]:
    """Attach edge classes to verifier link results.

    Any verifier link missing from the taxonomy — or any taxonomy entry the
    verifier no longer runs — is a drift failure: the report refuses to
    classify rather than silently dropping or inventing edges.
    """
    problems: list[str] = []
    names = [link["name"] for link in links]
    unclassified = sorted(set(names) - set(LINK_EDGE_CLASSES))
    stale = sorted(set(LINK_EDGE_CLASSES) - set(names) - {"witness_external"})
    # witness_external only runs in online mode; absence offline is not drift.
    if unclassified:
        problems.append(f"verifier links missing from the taxonomy: {', '.join(unclassified)}")
    if stale:
        problems.append(f"taxonomy entries the verifier did not run: {', '.join(stale)}")
    edges = [
        {
            "name": link["name"],
            "edge_class": LINK_EDGE_CLASSES.get(link["name"], "unsupported"),
            "established": bool(link["ok"]),
            "independent": LINK_EDGE_CLASSES.get(link["name"]) in INDEPENDENTLY_ESTABLISHED_CLASSES,
            "detail": link["detail"],
        }
        for link in links
    ]
    return edges, problems


def classify_not_established(
    links_not_established: list[str], *, accept_producer_declared: bool
) -> tuple[list[dict], list[str]]:
    problems: list[str] = []
    unknown = sorted(set(links_not_established) - set(NOT_ESTABLISHED_EDGE_CLASSES))
    stale = sorted(set(NOT_ESTABLISHED_EDGE_CLASSES) - set(links_not_established))
    if unknown:
        problems.append(f"not-established links missing from the taxonomy: {', '.join(unknown)}")
    if stale:
        problems.append(f"taxonomy entries absent from the verifier list: {', '.join(stale)}")
    edges = []
    for name in links_not_established:
        edge_class = NOT_ESTABLISHED_EDGE_CLASSES.get(name, "unsupported")
        opt_in = accept_producer_declared and edge_class == PRODUCER_DECLARED
        edges.append(
            {
                "name": name,
                "edge_class": edge_class,
                "disposition": "consumer_opt_in" if opt_in else "fail_closed",
            }
        )
    return edges, problems


def build_report(
    verification: dict, *, accept_producer_declared: bool = False
) -> dict:
    edges, edge_problems = classify_links(verification["links"])
    for item in verification.get("replay", []):
        edges.append(
            {
                "name": f"replay:{item['name']}",
                "edge_class": REPLAY_EDGE_CLASSES.get(item["name"], "unsupported"),
                "established": bool(item["ok"]),
                "independent": REPLAY_EDGE_CLASSES.get(item["name"])
                in INDEPENDENTLY_ESTABLISHED_CLASSES,
                "detail": item["detail"],
            }
        )
    gaps, gap_problems = classify_not_established(
        verification["links_not_established"],
        accept_producer_declared=accept_producer_declared,
    )
    taxonomy_problems = edge_problems + gap_problems

    by_class: dict[str, dict[str, int]] = {
        cls: {"established": 0, "failed": 0, "not_established": 0}
        for cls in EDGE_CLASSES
    }
    for edge in edges:
        by_class[edge["edge_class"]]["established" if edge["established"] else "failed"] += 1
    for gap in gaps:
        by_class[gap["edge_class"]]["not_established"] += 1

    relied_on_trust = [
        edge["name"]
        for edge in edges
        if edge["established"] and edge["edge_class"] in {PRODUCER_DECLARED, ASSUMED_CORRESPONDENCE}
    ]
    return {
        "schema_version": TRUST_REPORT_SCHEMA,
        "ok": verification["ok"],
        "taxonomy_problems": taxonomy_problems,
        "edges": edges,
        "edges_not_established": gaps,
        "by_class": by_class,
        "producer_declared_accepted": accept_producer_declared,
        "established_but_not_independent": relied_on_trust,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--online", action="store_true", help="include the external witness check")
    parser.add_argument("--mumei-bin", type=Path, default=None, help="replay verification with this mumei binary")
    parser.add_argument("--tsa-ca-bundle", type=Path, default=None)
    parser.add_argument("--sigsum-policy", type=Path, default=None)
    parser.add_argument(
        "--accept-producer-declared",
        action="store_true",
        help="explicit consumer opt-in: accept producer-declared gaps instead of fail-closed",
    )
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    verification = verify_chain_evidence.verify_evidence(
        args.directory,
        online=args.online,
        tsa_ca_bundle=args.tsa_ca_bundle,
        sigsum_policy=args.sigsum_policy,
        mumei_bin=args.mumei_bin,
    )
    report = build_report(verification, accept_producer_declared=args.accept_producer_declared)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for edge in report["edges"]:
            state = "established" if edge["established"] else "FAILED"
            print(f"{state} [{edge['edge_class']}] {edge['name']}: {edge['detail']}")
        print("edges not established:")
        for gap in report["edges_not_established"]:
            print(f"- [{gap['edge_class']}] {gap['name']} ({gap['disposition']})")
        print("by class:")
        for cls, counts in report["by_class"].items():
            if any(counts.values()):
                print(
                    f"- {cls}: established={counts['established']}"
                    f" failed={counts['failed']} not_established={counts['not_established']}"
                )
        if report["established_but_not_independent"]:
            print(
                "passing but not independently established: "
                + ", ".join(report["established_but_not_independent"])
            )
        print(f"overall verifier verdict: {'PASS' if report['ok'] else 'FAIL'}")
    # The exit code follows the verifier verdict plus taxonomy soundness;
    # not-established gaps are reported, not verdict-altering — they were
    # never part of the boolean verdict.
    if taxonomy_problems := report["taxonomy_problems"]:
        print("taxonomy drift: " + "; ".join(taxonomy_problems), file=sys.stderr)
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
