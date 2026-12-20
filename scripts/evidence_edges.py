"""Evidence edge taxonomy for mumei-demo chain-evidence verification.

Cryptographic integrity and semantic correspondence are different things.
A digest recomputation proves the *bits* are what the producer committed to;
it says nothing about whether those bits mean what the producer claims.
This module is the single machine-readable vocabulary that keeps consumers
from confusing the two — every link the verifier establishes is classified
by the strongest honest evidence kind it represents, and every link the
verifier explicitly does not establish is classified by the kind of evidence
that is missing.

Edge classes (vocabulary — do not rename casually; consumers pin them):

- ``content_identity``: the consumer independently recomputes cryptographic
  identity (digests, hash chains). Establishes the bits, not their meaning.
- ``semantic_equality``: a mathematical proof of semantic equality
  discharges the edge (e.g. a kernel-checked proof). Nothing in the current
  chain-evidence slice reaches this class for cross-artifact edges.
- ``translation_validation``: the edge is translation-validation evidence
  (machine-TV object ↔ IR correspondence). The verdict itself is computed
  by the producer's verifier; the consumer check binds it to exact artifact
  digests.
- ``finite_observation``: evidence from finite execution or observation —
  replays, bench pins, structural audit-pack verification, external
  witnessing (TSA/sigsum attest existence at a witnessed time, over finite
  observations).
- ``producer_declared``: the assertion is the producer's own; the consumer
  cannot independently recompute it (verdict descriptors, timestamps).
  A passing structural check does not upgrade the class.
- ``assumed_correspondence``: the correspondence is assumed by construction
  (joins by function name or artifact map), not proven. Must never be
  displayed as proof-equivalent.
- ``unsupported``: the claim class is unsupported in this slice.
- ``not_established``: no link exists at all.
"""
from __future__ import annotations

CONTENT_IDENTITY = "content_identity"
SEMANTIC_EQUALITY = "semantic_equality"
TRANSLATION_VALIDATION = "translation_validation"
FINITE_OBSERVATION = "finite_observation"
PRODUCER_DECLARED = "producer_declared"
ASSUMED_CORRESPONDENCE = "assumed_correspondence"
UNSUPPORTED = "unsupported"
NOT_ESTABLISHED = "not_established"

TRANSFORMATION_EDGE_SCHEMA = "mumei.transformation-edge/v1"
TRANSFORMATION_EDGE_BOUNDARY = (
    "transformation-edge projection metadata only: it reclassifies producer-disclosed edges "
    "without rerunning or upgrading verification, establishing semantic equivalence, validating "
    "all machine code, authenticating producers, or promoting certificates, acceptance or grades."
)


def project_finite_execution_edge(
    *, source: str, target: str, target_sha256: str, profile: str, input_domain: str,
    report_schema: str, excluded_behavior: list[str], assumptions: list[str],
    failure_mapping: dict, control_rejected: bool,
) -> dict:
    checked = failure_mapping["success_witness"] is not None and control_rejected
    return {
        "schema_version": TRANSFORMATION_EDGE_SCHEMA,
        "edge_id": f"finite_execution:{source}->{target}:{profile}",
        "from": {"node": source, "sha256": None, "identity": None},
        "to": {"node": target, "sha256": target_sha256, "identity": None},
        "relation_kind": "observation",
        "status": "checked" if checked else "unchecked",
        "bounded_profile": profile,
        "input_domain": input_domain,
        "evidence": None,
        "excluded_behavior": excluded_behavior,
        "failure_mapping": failure_mapping,
        "assumptions": assumptions,
        "backend": {
            "toolchain": "python",
            "compiler_version": None,
            "llvm_version": None,
            "z3_version": None,
            "target_triple": None,
        },
        "consumer_recheck": {
            "state": "unavailable",
            "procedure": None,
            "reason": "The report does not bind the runtime-loaded producer code.",
        },
        "projection": {
            "surface": "finite_execution",
            "surface_schema_version": report_schema,
            "legacy": {"status": "PASS" if checked else "REJECTED"},
        },
        "boundary": TRANSFORMATION_EDGE_BOUNDARY,
    }


EDGE_CLASSES = (
    CONTENT_IDENTITY,
    SEMANTIC_EQUALITY,
    TRANSLATION_VALIDATION,
    FINITE_OBSERVATION,
    PRODUCER_DECLARED,
    ASSUMED_CORRESPONDENCE,
    UNSUPPORTED,
    NOT_ESTABLISHED,
)

# Classes whose establishment the consumer can rely on without any opt-in:
# independently recomputed identity, proofs, translation validation and
# finite observation all carry their own evidence. Everything else caps
# what a passing check may be read as.
INDEPENDENTLY_ESTABLISHED_CLASSES = frozenset(
    {CONTENT_IDENTITY, SEMANTIC_EQUALITY, TRANSLATION_VALIDATION, FINITE_OBSERVATION}
)

# The strongest honest edge class each verifier link check establishes when
# it passes. Keys must exactly match the check names in
# verify_chain_evidence.main — drift is a taxonomy failure, fail-closed.
LINK_EDGE_CLASSES: dict[str, str] = {
    # Digest recomputation over artifacts, metadata, bundle members and
    # build identity: the consumer re-derives every bit independently.
    "artifact_digests": CONTENT_IDENTITY,
    "execution_chain": CONTENT_IDENTITY,
    "certificate_source": CONTENT_IDENTITY,
    "bundle_source": CONTENT_IDENTITY,
    "bundle_members": CONTENT_IDENTITY,
    "build_id": CONTENT_IDENTITY,
    "verify_inputs": CONTENT_IDENTITY,
    # The verify verdict is the producer verifier's own descriptor — unsigned
    # in this slice, structurally checked, bound only via digests and replay.
    "verify_verdict": PRODUCER_DECLARED,
    # Machine-TV acceptance descriptor, digest-bound to the exact object and
    # LLVM IR. The translation validation was performed by the producer's
    # verifier; the evidence kind is translation validation.
    "machine_tv": TRANSLATION_VALIDATION,
    # Audit pack structural verification is finite re-observation of the
    # pack structure; the audit content itself is finite analysis evidence.
    "audit_pack": FINITE_OBSERVATION,
    "audit_reference": CONTENT_IDENTITY,
    "audit_build_id": CONTENT_IDENTITY,
    # Audit findings join to host functions by name — the correspondence is
    # assumed by construction, never proven.
    "audit_candidate": ASSUMED_CORRESPONDENCE,
    # Bench reproducibility pins are finite re-observation over one retained
    # case; the bundle member digests are identity bindings.
    "bench_row": FINITE_OBSERVATION,
    "bench_bundle": CONTENT_IDENTITY,
    # Timestamps are producer-declared; an internal consistency check cannot
    # independently establish time.
    "time_consistency": PRODUCER_DECLARED,
    # Witness publication binding is digest identity; TSA/sigsum witnessing
    # is finite external observation of existence-at-time.
    "witness_record": CONTENT_IDENTITY,
    "witness_tsa": FINITE_OBSERVATION,
    "witness_sigsum": FINITE_OBSERVATION,
    "witness_external": FINITE_OBSERVATION,
}

# The honest classification of every link the verifier explicitly does not
# establish: the kind of evidence that is missing or only partially present.
# Keys must exactly match LINKS_NOT_ESTABLISHED in verify_chain_evidence.
NOT_ESTABLISHED_EDGE_CLASSES: dict[str, str] = {
    "execution_log_verdict_not_bound_to_certificate": NOT_ESTABLISHED,
    "external_and_bundle_certificate_hashes_differ_join_is_atom_content_hash": ASSUMED_CORRESPONDENCE,
    "build_id_trusted_from_manifest_channel": PRODUCER_DECLARED,
    "verify_result_descriptor_unsigned_bound_by_digests_and_replay": PRODUCER_DECLARED,
    "native_bundle_commands_not_in_execution_log": NOT_ESTABLISHED,
    "machine_tv_descriptor_unsigned_in_this_slice": PRODUCER_DECLARED,
    "bench_build_id_not_reproducible_checked_against_retained_bundle_only": FINITE_OBSERVATION,
    "bench_chain_covers_one_retained_case_not_the_full_corpus": FINITE_OBSERVATION,
    "bench_case_independent_of_chain_source_joined_by_artifact_map_only": ASSUMED_CORRESPONDENCE,
    "audit_findings_joined_by_function_name_not_host_semantic_equivalence": ASSUMED_CORRESPONDENCE,
    "witnessing_weak_ci_anchored_retention_and_force_push_limited": FINITE_OBSERVATION,
    "tsa_witness_time_only_no_fork_resistance": FINITE_OBSERVATION,
}

# The replay checks the verifier runs when given a mumei binary — finite
# re-observation of the verification pipeline on the exact artifacts, every
# one of them. Pinned here so the trust report classifies them from the same
# vocabulary instead of inventing a class at the reporting layer.
REPLAY_EDGE_CLASSES: dict[str, str] = {
    "strict_external_certificate": FINITE_OBSERVATION,
    "strict_bundle_certificate": FINITE_OBSERVATION,
    "native_bundle_verify": FINITE_OBSERVATION,
    "strict_audit_reference_certificate": FINITE_OBSERVATION,
    "bench_accept_object": FINITE_OBSERVATION,
}

# ---------------------------------------------------------------------------
# Migration evidence packs (mumei-demo#557)
#
# Two layers that must never be conflated:
#
# - the DIGEST layer: digest-pin and chain-pin edges the consumer recomputes
#   byte-exactly. Their class is content_identity — they establish which
#   bytes the evidence is about, never what those bytes mean.
# - the SEMANTIC layer: what kind of evidence stands behind the artifact
#   CONTENT. Requirements documents, decision packets, readiness verdicts
#   and traceability correspondences are producer-declared or assumed even
#   when their bytes are perfectly pinned. Classifying artifact content as
#   content_identity because it is digest-pinned is a semantic overclaim.
#
# Edge names are pinned here; the migration trust report fails closed on any
# artifact kind or edge it cannot classify from this vocabulary.

# Digest-layer edges, keyed by the report-inputs ref key they pin. Every one
# is content_identity: the report recomputes the digest of the referenced
# bytes and compares — bit identity, never meaning.
MIGRATION_REPORT_INPUT_EDGE_CLASS = CONTENT_IDENTITY

# Chain-pin edges between migration artifacts (digest-of-digest bindings).
# Keys are the canonical chain edge names; all are content_identity for the
# same reason — they bind bytes to bytes.
MIGRATION_CHAIN_EDGE_CLASSES: dict[str, str] = {
    "candidates_pin_validation": CONTENT_IDENTITY,
    "traceability_pin_requirements": CONTENT_IDENTITY,
    "validation_provenance_pin_original": CONTENT_IDENTITY,
    "pack_crosslink_readiness_report": CONTENT_IDENTITY,
    "pack_artifact_digest": CONTENT_IDENTITY,
}

# Semantic-layer classification of artifact content, keyed by artifact kind.
# Kinds are pinned deliberately: pack artifact ids are matched to kinds by
# the pinned patterns in MIGRATION_ARTIFACT_KIND_PATTERNS, and any artifact
# matching no pinned pattern fails closed as unclassified — never silently
# inherits a class.
#
# Class rationale:
# - readiness verdict, approval surfaces, requirement classification,
#   decision packet content, provenance records, fixture documentation and
#   refinement candidates are producer-declared: the producer asserts them;
#   no consumer recomputation establishes them; a passing structural or
#   digest check never upgrades them.
# - validation atom verdicts are producer-declared solver descriptors in
#   this slice — the consumer-side replay that would make them finite
#   re-observation is the consumer-pilot lane's evidence, not this pack's.
# - mutation controls and host observations are finite_observation: bounded
#   execution/input-output evidence, never correctness.
# - traceability correspondences are assumed_correspondence: which clause is
#   linked to which requirement is agent-curated; the correspondence is
#   assumed by construction, never proven.
MIGRATION_SEMANTIC_EDGE_CLASSES: dict[str, str] = {
    "readiness_verdict": PRODUCER_DECLARED,
    "approval_surfaces": PRODUCER_DECLARED,
    "requirement_classification": PRODUCER_DECLARED,
    "requirements_content": PRODUCER_DECLARED,
    "decision_packet_content": PRODUCER_DECLARED,
    "provenance_record": PRODUCER_DECLARED,
    "fixture_documentation": PRODUCER_DECLARED,
    "refinement_candidates_content": PRODUCER_DECLARED,
    "spec_quality_producer": PRODUCER_DECLARED,
    "validation_verdicts": PRODUCER_DECLARED,
    "verified_contract_verdict": PRODUCER_DECLARED,
    "mutation_control_observations": FINITE_OBSERVATION,
    "host_observations": FINITE_OBSERVATION,
    "vacuity_witness_observations": FINITE_OBSERVATION,
    "proof_certificate_verdict": PRODUCER_DECLARED,
    "formalization_candidate_content": PRODUCER_DECLARED,
    "refinement_review_record": PRODUCER_DECLARED,
    "traceability_correspondence": ASSUMED_CORRESPONDENCE,
}

# Pack artifact id → semantic kind patterns. Exact ids and prefixes are both
# pinned explicitly; matching is deliberate, and anything unmatched fails
# closed. Prefix entries end with '*'.
MIGRATION_ARTIFACT_KIND_PATTERNS: dict[str, str] = {
    "readiness_report": "readiness_verdict",
    "requirements_artifact": "requirements_content",
    "mutation_control_matrix": "mutation_control_observations",
    "spec_validation_current": "validation_verdicts",
    "spec_validation_current_reqlinked": "validation_verdicts",
    "spec_validation_before_epoch_refinement": "validation_verdicts",
    "spec_validation_after_epoch_refinement": "validation_verdicts",
    "spec_validation_after_epoch_refinement_reqlinked": "validation_verdicts",
    "spec_validation_r7_adjacent_reqlinked": "validation_verdicts",
    "spec_validation_r10_bool_boundary_candidate": "validation_verdicts",
    "spec_refinement_candidates": "refinement_candidates_content",
    "curated_traceability": "traceability_correspondence",
    "agent_fixture_traceability": "traceability_correspondence",
    "verified_contract": "verified_contract_verdict",
    "fixture_documentation": "fixture_documentation",
    "epoch_ordinal_refinement_review": "refinement_review_record",
    "epoch_refinement_before_traceability": "traceability_correspondence",
    "agent_traceability_after_epoch_refinement": "traceability_correspondence",
    "template_split_cents_provenance": "provenance_record",
    "generated_weak_true_true_provenance": "provenance_record",
    "agent_spec_quality_producer": "spec_quality_producer",
    "proof_certificate": "proof_certificate_verdict",
    "r7_adjacent_contract": "verified_contract_verdict",
    "r7_formalization_candidate": "formalization_candidate_content",
    "r7_adjacent_proof_certificate": "proof_certificate_verdict",
    "r10_bool_boundary_contract": "verified_contract_verdict",
    "r10_formalization_candidate": "formalization_candidate_content",
    "r10_bool_boundary_proof_certificate": "proof_certificate_verdict",
    "vacuity_witnesses": "vacuity_witness_observations",
    "decision_packet_*": "decision_packet_content",
}

# Canonical artifact-id → path binding. A pack digest pins bytes but never
# says WHICH lane artifact those bytes are — the id/path binding is part of
# the taxonomy and drift fails closed. `{lane}` interpolates the lane name.
# Exact rules pin the full repo-relative path; lane-glob rules confine to the
# lane with a shape constraint (validation epoch names vary by lane design);
# the producer-script exception is the only kind allowed outside the lane,
# and it is pinned to scripts/*.py explicitly.
MIGRATION_ARTIFACT_PATH_RULES: dict[str, tuple[str, str]] = {
    "readiness_report": ("exact", "scenarios/{lane}/readiness_report.json"),
    "requirements_artifact": ("exact", "scenarios/{lane}/requirements.json"),
    "mutation_control_matrix": ("exact", "scenarios/{lane}/mutation_controls.json"),
    "spec_refinement_candidates": ("exact", "scenarios/{lane}/spec_refinement_candidates.json"),
    "curated_traceability": ("exact", "scenarios/{lane}/agent_traceability.json"),
    "agent_fixture_traceability": ("exact", "scenarios/{lane}/agent_traceability.json"),
    "epoch_refinement_before_traceability": ("exact", "scenarios/{lane}/agent_traceability_before_epoch_refinement.json"),
    "agent_traceability_after_epoch_refinement": ("exact", "scenarios/{lane}/agent_traceability_after_epoch_refinement.json"),
    "epoch_ordinal_refinement_review": ("exact", "scenarios/{lane}/epoch_ordinal_refinement_review.json"),
    "fixture_documentation": ("exact", "scenarios/{lane}/README.md"),
    "generated_weak_true_true_provenance": ("exact", "scenarios/{lane}/generated_weak_true_true.mm"),
    "template_split_cents_provenance": ("exact", "scenarios/{lane}/template_split_cents_provenance.mm"),
    "spec_validation_current": ("exact", "scenarios/{lane}/spec_validation_current.json"),
    "spec_validation_current_reqlinked": ("exact", "scenarios/{lane}/spec_validation_current_reqlinked.json"),
    "spec_validation_before_epoch_refinement": ("exact", "scenarios/{lane}/spec_validation_before_epoch_refinement.json"),
    "spec_validation_after_epoch_refinement": ("exact", "scenarios/{lane}/spec_validation_after_epoch_refinement.json"),
    "spec_validation_after_epoch_refinement_reqlinked": ("exact", "scenarios/{lane}/spec_validation_after_epoch_refinement_reqlinked.json"),
    "spec_validation_r7_adjacent_reqlinked": ("exact", "scenarios/{lane}/spec_validation_r7_adjacent_reqlinked.json"),
    "spec_validation_r10_bool_boundary_candidate": ("exact", "scenarios/{lane}/spec_validation_r10_bool_boundary_candidate.json"),
    "verified_contract": ("lane_glob", "mumei/*.mm"),
    "proof_certificate": ("lane_glob", "mumei/*.proof.json"),
    "r7_adjacent_contract": ("exact", "scenarios/{lane}/mumei/adjacent_date.mm"),
    "r7_formalization_candidate": ("exact", "scenarios/{lane}/r7_formalization_candidate.json"),
    "r7_adjacent_proof_certificate": ("exact", "scenarios/{lane}/mumei/adjacent_date.proof.json"),
    "r10_bool_boundary_contract": ("exact", "scenarios/{lane}/r10_candidate/bool_boundary.mm"),
    "r10_formalization_candidate": ("exact", "scenarios/{lane}/r10_formalization_candidate.json"),
    "r10_bool_boundary_proof_certificate": ("exact", "scenarios/{lane}/r10_candidate/bool_boundary.proof.json"),
    "vacuity_witnesses": ("exact", "scenarios/{lane}/vacuity_witnesses.json"),
    "agent_spec_quality_producer": ("producer_script_exception", "scripts/*.py"),
    "decision_packet_*": ("exact", "scenarios/{lane}/decision_packets/{suffix}.json"),
}

# Report input-ref key → pack artifact id(s) that must bind the same path.
# When both surfaces describe the same artifact, disagreement is a fail —
# a pin in one surface never silently diverges from the other.
MIGRATION_INPUT_PACK_BINDINGS: dict[str, tuple[str, ...]] = {
    "requirements": ("requirements_artifact",),
    "mutation_controls": ("mutation_control_matrix",),
    "refinement_candidates": ("spec_refinement_candidates",),
    "traceability": ("curated_traceability", "agent_fixture_traceability"),
    "validation_reqlinked": ("spec_validation_current_reqlinked", "spec_validation_after_epoch_refinement_reqlinked"),
}

# Links the migration evidence explicitly does not establish, with the kind
# of evidence missing. Pinned; the report emits them machine-readably and
# any drift (entries added/removed in the lane boundary texts is not the
# point — this list is the vocabulary) is deliberate.
MIGRATION_LINKS_NOT_ESTABLISHED: dict[str, str] = {
    "host_semantic_equivalence": NOT_ESTABLISHED,
    "approval_or_human_review": NOT_ESTABLISHED,
    "implementation_correctness": NOT_ESTABLISHED,
    "business_or_production_adequacy": NOT_ESTABLISHED,
    "requirements_intent_fidelity": NOT_ESTABLISHED,
    "extraction_fidelity": UNSUPPORTED,
    "decision_packet_human_adoption": NOT_ESTABLISHED,
    "natural_language_to_clause_correspondence": ASSUMED_CORRESPONDENCE,
    "validation_consumer_replay_in_this_pack": NOT_ESTABLISHED,
    "mutation_controls_finite_not_correctness": FINITE_OBSERVATION,
    "host_observations_finite_not_equivalence": FINITE_OBSERVATION,
}
