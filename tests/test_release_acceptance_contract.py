"""Offline contract checks for the v0.7.4 readiness documentation."""

import ast
import json
import re
from pathlib import Path

import pytest

from scripts.evidence_edges import EDGE_CLASSES

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs/RELEASE_ACCEPTANCE_CONTRACT_v0.7.4.md"
EXPECTED_AGENT_TIERS = {
    "verified_defect_evidence",
    "llm_hypothesis",
    "spec_quality",
    "unsupported_extraction",
    "environment",
    "spec_refinement_candidate",
}


def section(heading):
    return CONTRACT.read_text().split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def identifiers(text):
    return set(re.findall(r"`([a-z_]+)`", text))


def test_release_scope_and_claim_decisions():
    text = CONTRACT.read_text()
    assert text.startswith("# v0.7.4 release evidence acceptance contract\n")
    assert not re.search(r"\bv?0\.8(?:\.\d+)?\b|\bv?1\.0(?:\.\d+)?\b", text, re.I)
    decisions = section("Acceptance decisions")
    assert set(re.findall(r"(?m)^\| `([a-z_]+)` \|", decisions)) == {
        "accept", "reject", "not_established",
    }


def test_governing_contract_paths_and_trust_report_vocabulary():
    links = set(re.findall(r"\]\(([^)]+)\)", CONTRACT.read_text()))
    assert {"EVIDENCE_EDGE_TAXONOMY.md", "CLOCK_AUTHENTICITY_POLICY.md"} <= links
    registry = json.loads((ROOT / "schemas/registry.json").read_text())
    trust_report = next(
        entry for entry in registry["entries"] if entry["id"] == "mumei-demo.evidence-trust-report/v1"
    )
    layout = ROOT / trust_report["layout_spec"]
    assert layout.relative_to(CONTRACT.parent).as_posix() in links
    assert {"ok", "edges_not_established"} <= (
        identifiers(layout.read_text()) & identifiers(section("Acceptance decisions"))
    )
    assert identifiers(section("Evidence classes and non-promotion")) == set(EDGE_CLASSES) - {
        "not_established",
    }
    for url in links:
        if not url.startswith("https://"):
            assert (CONTRACT.parent / url).is_file(), url


@pytest.mark.parametrize(("repo", "paths"), [
    ("mumei", ("docs/VERIFICATION_NATIVE.md", "docs/DESIGN_OBJECT_ACCEPTANCE.md")),
    ("mumei-agent", ("docs/AUDIT_CONTRACT.md", "agent/audit_tier_validation.py")),
])
def test_upstream_contract_paths_when_checkout_available(repo, paths):
    text = CONTRACT.read_text()
    for path in paths:
        assert f"](https://github.com/mumei-lang/{repo}/blob/develop/{path})" in text
    checkout = ROOT.parent / repo
    if not checkout.is_dir():
        pytest.skip(f"{repo} sibling checkout is not available offline")
    for path in paths:
        assert (checkout / path).is_file(), path


def test_audit_lanes_distinguish_tier_from_severity():
    body = section("Audit lanes")
    policies = re.findall(r"(?m)^\| `([a-z_]+)` \| ([^|]+?) \|$", body)
    assert len(policies) == len(EXPECTED_AGENT_TIERS)
    assert {tier for tier, _ in policies} == EXPECTED_AGENT_TIERS
    assert [tier for tier, policy in policies if policy == "Eligible for defect gating"] == [
        "verified_defect_evidence",
    ]
    assert all(
        policy == "Report only" for tier, policy in policies if tier != "verified_defect_evidence"
    )
    audit = " ".join(body.split())
    assert "An LLM-only finding must never enter the verified lane." in audit
    assert "SARIF `level` is not `mumei:evidence_tier`" in audit


def test_agent_tier_vocabulary_when_checkout_available():
    checkout = ROOT.parent / "mumei-agent"
    if not checkout.is_dir():
        pytest.skip("mumei-agent sibling checkout is not available offline")
    source = ast.parse((checkout / "agent/audit_findings.py").read_text())
    tiers = next(
        ast.literal_eval(node.value)
        for node in source.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "EVIDENCE_TIERS" for target in node.targets)
    )
    assert set(tiers) == EXPECTED_AGENT_TIERS


def test_independence_and_digest_pin_requirements():
    threats = " ".join(section("Threat model").split())
    assert "Producer-controlled computation alone cannot rule out wholesale history regeneration." in threats
    assert "demotes only the time-authenticity grade; it is not a verification failure." in threats
    pins = " ".join(section("Digest pins and consumer re-verification").split())
    assert "SHA-256 pins for the exact raw artifacts" in pins
    assert "patch_digest_input = git diff --binary --full-index <merge>^1 <merge>" in pins
    assert "SHA-256, byte count, and Git blob SHA" in pins
    assert "re-verify without producer cooperation" in pins
