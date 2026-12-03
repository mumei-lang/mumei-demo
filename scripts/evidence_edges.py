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
