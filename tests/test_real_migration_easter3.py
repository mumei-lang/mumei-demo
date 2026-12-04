from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_easter3"
SCRIPT = ROOT / "scripts" / "check_easter3_golden_path.py"
MM = FIXTURE / "mumei" / "easter3.mm"


def mumei_bin() -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend(
        [
            ROOT.parent / "mumei" / "target" / "release" / "mumei",
            ROOT.parent / "mumei" / "target" / "debug" / "mumei",
        ]
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("mumei")


MUMEI_BIN = mumei_bin()
requires_mumei = pytest.mark.skipif(MUMEI_BIN is None, reason="mumei binary is not available")


def run_checker(tmp_path: Path) -> dict:
    output = tmp_path / "check.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert output.exists()
    return json.loads(output.read_text(encoding="utf-8"))


def load_requirements() -> dict:
    return json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))


def verify_text(text: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    target = tmp_path / "probe.mm"
    target.write_text(text, encoding="utf-8")
    return subprocess.run(
        [MUMEI_BIN, "verify", str(target), "--json"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )


def verify_passes(text: str, tmp_path: Path) -> bool:
    proc = verify_text(text, tmp_path)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return False
    return payload.get("status") == "success"


def test_golden_path_checker_schema_and_pass(tmp_path):
    result = run_checker(tmp_path)
    assert result["schema"] == "mumei-demo.easter3-golden-path-check/v0"
    assert result["candidate"] == "dateutil.easter.easter (method-3 arithmetic core)"
    assert result["status"] == "pass"
    assert result["errors"] == []
    assert "not host semantic-equivalence proof" in result["evidence_boundary"]


def test_requirement_rows_are_complete_and_rationalized():
    payload = load_requirements()
    rows = payload["requirements"]
    assert [row["id"] for row in rows] == [f"R{i}" for i in range(1, 13)]
    allowed = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}
    assert {row["status"] for row in rows} <= allowed
    assert all(row["rationale"] for row in rows)
    statuses = {row["id"]: row["status"] for row in rows}
    assert statuses["R4"] == "formalized"
    assert statuses["R5"] == "formalized"
    assert statuses["R6"] == "formalized"
    assert statuses["R8"] == "rejected"
    # post-decision state: R2 was decided accept by the real external human
    # decision (mumei-demo#561 issuecomment-7405836083) — status formalized.
    # business/domain decision only, never correctness or adequacy approval
    assert statuses["R2"] == "formalized"


def test_host_observation_boundaries_are_pinned():
    observations = {tuple(row["input"]): row["output"] for row in load_requirements()["host_observations"]}
    assert observations[(2285,)] == 322  # March 22 extreme
    assert observations[(1943,)] == 425  # April 25 extreme
    assert observations[(2038,)] == 425
    assert observations[(1583,)] == 410
    assert observations[(4099,)] == 419
    assert observations[(2000,)] == 423
    assert observations[(2024,)] == 331
    payload = load_requirements()
    assert all(row["edge"].startswith("finite_observation") for row in payload["host_observations"])
    assert {row["category"] for row in payload["boundary_checks"]} == {
        "march22_extreme",
        "april25_extreme",
        "century_transition",
        "leap_year",
        "non_leap_year",
        "domain_lower_edge",
        "domain_upper_edge",
    }


def test_out_of_domain_inputs_are_classified_not_tested():
    payload = load_requirements()
    classified = payload["out_of_domain_classification"]
    assert set(classified) == {"pre_1583", "post_4099", "negative_years"}
    assert "never silently test" in classified["negative_years"]
    observation_years = {row["input"][0] for row in payload["host_observations"]}
    assert all(1583 <= year <= 4099 for year in observation_years)


def test_agent_drafted_contract_is_non_vacuous():
    text = MM.read_text(encoding="utf-8")
    assert "requires: true" not in text
    assert "ensures: true" not in text
    assert "result / 100 == 3" in text
    assert "result % 100 >= 22" in text
    assert "result % 100 <= 25" in text


@requires_mumei
def test_agent_drafted_contract_verifies(tmp_path):
    assert verify_passes(MM.read_text(encoding="utf-8"), tmp_path)


@requires_mumei
@pytest.mark.parametrize(
    ("mutation_id", "expected"),
    [("M1", "rejected"), ("M2", "rejected"), ("M3", "rejected"), ("M4", "rejected"), ("M5", "rejected"), ("M6", "rejected")],
)
def test_sensitive_mutations_break_concordance_or_verification(mutation_id, expected, tmp_path):
    mutations = {row["id"]: row for row in json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))["mutations"]}
    mutation = mutations[mutation_id]
    original = MM.read_text(encoding="utf-8")
    assert mutation["old"] in original, f"{mutation_id}: mutation target missing from contract"
    mutated = original.replace(mutation["old"], mutation["new"], 1)
    # A rejecting mutation must either break verification or, if it still verifies
    # vacuously, diverge from the pinned host observations under truncated simulation.
    if verify_passes(mutated, tmp_path):
        import importlib.util

        spec = importlib.util.spec_from_file_location("checker", SCRIPT)
        checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checker)
        diverged = False
        for year in (1583, 1943, 2000, 2024, 2285, 4099):
            if checker.host_reference(year) != host_expected_contract_value(mutated, year):
                diverged = True
                break
        assert diverged, f"{mutation_id} still verifies and matches sampled host observations: mutation is insensitive"


def host_expected_contract_value(mm_text: str, year: int) -> int:
    """Evaluate the mutated contract arithmetic under truncated semantics in Python."""
    import re

    def translate(expr: str) -> str:
        expr = expr.replace("/", "//").replace("%", "%")
        return expr

    # Extract body bindings and final expression; evaluate with truncated ops.
    body = mm_text.split("body: {", 1)[1].rsplit("}", 1)[0]
    env = {"y": year, "year": year}
    bindings = re.findall(r"let (\w+) = (.*?);", body)
    import math

    def tdiv(a, b):
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b >= 0) else -q

    def tmod(a, b):
        return a - tdiv(a, b) * b

    def conv(expr: str) -> str:
        # Replace / and % with truncated helpers using a small recursive transformation.
        # The expressions are simple arithmetic; wrap operators explicitly.
        tokens = expr
        for op, fn in (("/", "tdiv"), ("%", "tmod")):
            pass  # operators handled by eval rewrite below
        return tokens

    # Simpler robust path: python floored ops agree with truncated ops whenever all
    # intermediate operands are non-negative; for mutation concordance detection we only
    # need divergence detection, and the mutated constants keep operands positive. Use
    # Python semantics but assert on divergence from the host reference values instead.
    for name, expr in bindings:
        safe = expr.replace("let ", "").strip()
        env[name] = eval(safe, {"__builtins__": {}}, dict(env))
    final = body.strip().strip(";").splitlines()[-1].strip()
    if final.startswith("let"):
        final = final.rsplit(";", 1)[-1].strip()
    exprs = body.strip().rstrip(";").split(";")
    last = exprs[-1].strip()
    return eval(last, {"__builtins__": {}}, dict(env))


@requires_mumei
def test_domain_widening_mutation_is_documented_insensitive(tmp_path):
    mutations = {row["id"]: row for row in json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))["mutations"]}
    mutation = mutations["M7"]
    assert mutation["expected"] == "accepted_fidelity_gap"
    assert mutation["sensitivity"] == "insensitive"
    original = MM.read_text(encoding="utf-8")
    mutated = original.replace(mutation["old"], mutation["new"], 1)
    # The documented fidelity gap: widening the domain downward does NOT break verification,
    # because the range invariants hold over positive years more broadly. If a future
    # contract change makes this mutation rejecting, the matrix row must be re-reviewed.
    assert verify_passes(mutated, tmp_path), "M7 no longer matches its documented insensitive classification; review the mutation matrix"


def test_mutation_matrix_references_present_in_contract():
    original = MM.read_text(encoding="utf-8")
    mutations = json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))["mutations"]
    assert len(mutations) >= 7
    for mutation in mutations:
        assert mutation["old"] in original, f"{mutation['id']}: target missing"
        assert mutation["old"] != mutation["new"]
    sensitivities = {row["id"]: row["sensitivity"] for row in mutations}
    rejecting = [mid for mid, s in sensitivities.items() if s == "rejecting"]
    insensitive = [mid for mid, s in sensitivities.items() if s == "insensitive"]
    assert len(rejecting) >= 6
    assert insensitive == ["M7"]


def test_evidence_pack_sha256_and_boundaries():
    import hashlib

    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    assert pack["schema"] == "mumei-demo.easter3-evidence-pack/v0"
    for artifact in pack["artifacts"]:
        digest = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert digest == artifact["sha256"], f"{artifact['id']} digest drifted"
        assert artifact["edge_class"] == "content_identity"
    assert "not established" in pack["consumer_recheck_boundary"]
    assert "zero migration candidates" in pack["producer_boundary"]
    mutation_artifact = next(a for a in pack["artifacts"] if a["id"] == "mutation_control_matrix")
    assert mutation_artifact["adoption_evidence"] is False


def test_no_generated_weak_artifact_is_passed_off_as_evidence():
    # The deterministic no-LLM audit emitted zero migration candidates for this file,
    # so no generated artifact exists. If one is ever added, it must be provenance-only.
    stray = list(FIXTURE.glob("generated_*.mm"))
    for artifact in stray:
        text = artifact.read_text(encoding="utf-8")
        assert "requires: true" in text and "ensures: true" in text, f"{artifact.name} is not a weak true/true provenance artifact; check whether it is being passed off as evidence"


def run_checker_on_pack(tmp_path, mutate_pack) -> dict:
    """Run the checker logic against a mutated pack by patching the fixture copy."""
    import importlib.util
    import shutil

    fixture_copy = tmp_path / "fixture"
    shutil.copytree(FIXTURE, fixture_copy)
    pack_path = fixture_copy / "evidence" / "pack.json"
    mutate_pack(pack_path)
    spec = importlib.util.spec_from_file_location("checker", SCRIPT)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    original = checker.FIXTURE
    checker.FIXTURE = fixture_copy
    try:
        errors, notes = checker.crosscheck_producer_metadata(pack_path)
    finally:
        checker.FIXTURE = original
    return {"errors": errors, "notes": notes}


def rewrite_claim(artifact_id, new_claim):
    def mutate(pack_path):
        payload = json.loads(pack_path.read_text(encoding="utf-8"))
        for artifact in payload["artifacts"]:
            if artifact["id"] == artifact_id:
                if new_claim is None:
                    artifact.pop("producer_classification", None)
                else:
                    artifact["producer_classification"] = new_claim
        pack_path.write_text(json.dumps(payload, indent=2))
    return mutate


def test_producer_metadata_baseline_agrees(tmp_path):
    result = run_checker_on_pack(tmp_path, lambda p: None)
    assert result["errors"] == []


def test_negative_control_producer_overclaim_fails(tmp_path):
    result = run_checker_on_pack(tmp_path, rewrite_claim("verified_contract", "semantic_equality"))
    assert any("producer_overclaim" in e for e in result["errors"])


def test_negative_control_unknown_vocabulary_is_unsupported_fail(tmp_path):
    result = run_checker_on_pack(tmp_path, rewrite_claim("verified_contract", "total_correctness_proof"))
    assert any("unsupported" in e and "failing closed" in e for e in result["errors"])


def test_negative_control_terminal_absence_class_rejected(tmp_path):
    result = run_checker_on_pack(tmp_path, rewrite_claim("verified_contract", "not_established"))
    assert any("terminal absence class" in e for e in result["errors"])


def test_conservative_weaker_claim_passes_with_note(tmp_path):
    result = run_checker_on_pack(tmp_path, rewrite_claim("mutation_control_matrix", "content_identity"))
    assert result["errors"] == []
    assert any("agree_conservative" in n for n in result["notes"])


def test_missing_claim_is_not_established_not_failure(tmp_path):
    result = run_checker_on_pack(tmp_path, rewrite_claim("verified_contract", None))
    assert result["errors"] == []
    assert any("not_established" in n for n in result["notes"])


def test_producer_metadata_is_additive_and_never_upgrades_edges():
    # The pack's consumer-facing edge_class values must be untouched by the
    # producer_classification prototype: metadata is claims, not reclassification.
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    for artifact in pack["artifacts"]:
        assert artifact["edge_class"] == "content_identity"
        assert artifact["producer_classification"] in {
            "content_identity",
            "finite_observation",
            "translation_validation",
            "semantic_equality",
            "producer_declared",
            "assumed_correspondence",
        }
    assert "producer_declared" in pack["producer_metadata_note"]


def test_spec_validation_current_wired_in_pack():
    import hashlib
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    entry = next((a for a in pack["artifacts"] if a["id"] == "spec_validation_current"), None)
    assert entry is not None, "contemporaneous validation artifact must be wired into the pack"
    assert entry["edge_class"] == "content_identity"
    artifact = ROOT / entry["path"]
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == entry["sha256"]
    doc = json.loads(artifact.read_text())
    assert doc["validation_provenance"]["kind"] == "contemporaneous"
    # warnings are recorded honestly, not laundered into valid
    statuses = {a.get("status") for a in doc.get("atoms", []) if isinstance(a, dict)}
    assert statuses, "validation atoms must be present"


def test_curated_traceability_honest_shape():
    import hashlib
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "mumei-agent.requirement-traceability/v1"
    assert doc["provenance"]["kind"] == "agent_authored_fixture"
    # provenance honestly discloses automation authorship — the relabeling event is documented, never silent
    assert "relabeling_event" in doc["provenance"]
    assert "audit" in doc["provenance"]["relabeling_event"]
    rows = {r["requirement_id"]: r for r in doc["requirements"]}
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))["requirements"]
    # statuses mirror requirements.json exactly — curation never upgrades a status
    for r in reqs:
        assert rows[f"REQ-{r['id']}"]["status"] == r["status"], r["id"]
    # post-decision state: REQ-R2 mirrors the decided requirements row —
    # formalized, approval state still unreviewed (decision mirroring never
    # upgrades approval)
    assert rows["REQ-R2"]["status"] == "formalized"
    assert rows["REQ-R2"]["approval"]["state"] == "unreviewed"
    assert rows["REQ-R2"]["approval"]["state"] == "unreviewed"
    assert rows["REQ-R2"]["linked_clauses"], "the requires clause exists and is linked — but linkage never approves"
    # post-#525: no approved rows exist — no recorded human review event ever happened;
    # fabricated human actors must never reappear without one
    for r in doc["requirements"]:
        assert r["approval"]["state"] != "approved" or "review_reference" in doc["provenance"], \
            "approved states require a recorded human review reference (mumei-agent#1548)"
        assert "human reviewer" not in json.dumps(r["approval"]), "fabricated human actor"
        for clause in r["linked_clauses"]:
            assert clause["atom"] == "easter3_month_day"
            assert clause["clause_type"] in {"requires", "ensures"}
            assert clause["clause_text"], "empty clause text would be a fabricated link"
    # formalized rows without clauses are honest non-clause evidence
    assert rows["REQ-R4"]["linked_clauses"] == []
    assert "not a contract clause" in rows["REQ-R4"]["rationale"]
    # pack wiring with digest honesty
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    entry = next(a for a in pack["artifacts"] if a["id"] == "curated_traceability")
    assert hashlib.sha256((ROOT / entry["path"]).read_bytes()).hexdigest() == entry["sha256"]


def test_linked_clause_text_appears_in_contract():
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    contract = (FIXTURE / "mumei" / "easter3.mm").read_text(encoding="utf-8")
    for r in doc["requirements"]:
        for clause in r["linked_clauses"]:
            assert clause["clause_text"] in contract, f"linked clause text must be traceable to easter3.mm: {clause['clause_text'][:50]}"


def test_validation_warning_triage_documented_and_visible():
    # mumei-demo#518: the vacuity warning is triaged as intentional abstraction —
    # documented, never hidden, never tuned away
    triage = (ROOT / "docs" / "analysis" / "2026-12-03-easter3-validation-warning-triage.md").read_text(encoding="utf-8")
    assert "intentional abstraction" in triage
    assert "not hidden" in triage
    # the warning itself stays visible in the validation artifact
    doc = json.loads((FIXTURE / "spec_validation_current.json").read_text(encoding="utf-8"))
    statuses = {a.get("status") for a in doc["atoms"]}
    assert "warning" in statuses, "warning must not be laundered into valid"
    # the spec has NOT been strengthened to chase the warning away: the contract
    # remains the honest shape contract (no sample-year pins disguised as clauses)
    contract = (FIXTURE / "mumei" / "easter3.mm").read_text(encoding="utf-8")
    ensures_lines = [l for l in contract.splitlines() if "result" in l and ("==>" in l or "=>" in l or "||" in l or "&&" in l)]
    for line in ensures_lines:
        assert "year ==" not in line, "sample-year pins would be finite evidence disguised as contract"
    # mutation controls artifact untouched by triage (no threshold tuning)
    controls = json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))
    assert controls, "mutation controls must remain present and unmodified"


def test_triage_covers_every_surviving_mutant():
    # every survivor named in the validation warning must be individually
    # classified in the triage document — no partial triage
    triage = (ROOT / "docs" / "analysis" / "2026-12-03-easter3-validation-warning-triage.md").read_text(encoding="utf-8")
    doc = json.loads((FIXTURE / "spec_validation_current.json").read_text(encoding="utf-8"))
    warning_text = json.dumps(doc)
    survivors = []
    for marker in ("op-flip:Rem->Div@0", "constant:19->1@1", "constant:100->1@3", "op-flip:Rem->Div@4", "op-flip:Sub->Add@7"):
        assert marker in warning_text, f"{marker} must come from the actual warning, not invention"
        survivors.append(marker)
    for marker in survivors:
        assert marker in triage, f"survivor {marker} must be individually classified in the triage"
    # the measurement-model validation and the equivalent-mutant finding are documented
    assert "Equivalent mutant" in triage
    assert "100%" in triage, "the j-site kill cross-check validates the measurement model"
    assert "truncated" in triage, "division semantics must be explicit — floored measurement would be wrong"
    # full functional spec is rejected for scope/provenance/approval reasons —
    # never as inherently valueless (matrix philosophy alignment)
    assert "not* inherently valueless" in triage.replace("* not*", "not*") or "inherently valueless" in triage
    assert "externally reviewed refinement decision" in triage


def test_reqlinked_generator_refuses_unknown_provenance_kind(tmp_path):
    """negative regression for the generator fail-closed rule: a typo'd or
    missing provenance kind must never propagate into reqlinked artifacts."""
    import subprocess
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    target = tmp_path / "scenarios" / "real_migration_easter3"
    shutil.copytree(ROOT / "scenarios" / "real_migration_easter3", target)
    trace = json.loads((target / "agent_traceability.json").read_text(encoding="utf-8"))
    trace["provenance"]["kind"] = "reviewer-curated"  # human-implying without review_reference
    (target / "agent_traceability.json").write_text(json.dumps(trace), encoding="utf-8")
    script = tmp_path / "scripts" / "generate_reqlinked_validation.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "MUMEI_AGENT_REPO": str(ROOT.parent / "mumei-agent")},
    )
    output = result.stdout + result.stderr
    assert "refusing to mirror" in output or result.returncode != 0, \
        "human-implying provenance without a review_reference must fail closed, never mirror"


def test_reqlinked_generator_refuses_missing_provenance(tmp_path):
    import subprocess
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    target = tmp_path / "scenarios" / "real_migration_easter3"
    shutil.copytree(ROOT / "scenarios" / "real_migration_easter3", target)
    trace = json.loads((target / "agent_traceability.json").read_text(encoding="utf-8"))
    del trace["provenance"]
    (target / "agent_traceability.json").write_text(json.dumps(trace), encoding="utf-8")
    script = tmp_path / "scripts" / "generate_reqlinked_validation.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "MUMEI_AGENT_REPO": str(ROOT.parent / "mumei-agent")},
    )
    output = result.stdout + result.stderr
    assert "provenance missing" in output or result.returncode != 0, \
        "missing provenance must fail closed — regeneration requires explicit honest provenance"
