# Evidence edge taxonomy

`scripts/build_trust_report.py` · vocabulary: `scripts/evidence_edges.py` · report schema: `mumei-demo.evidence-trust-report/v1`

## Why a taxonomy

Cryptographic integrity and semantic correctness are different things, and
the chain-evidence chain contains both. When a consumer recomputes a digest
and it matches, what is established is that *the bits are exactly what the
producer committed to* — nothing about what those bits mean. When a proof
certificate verifies, what is established is a semantic claim about program
behavior — but only a consumer who understands which edge is which can avoid
reading one as the other. The chain-evidence verifier already answers "did
every link check pass?" as a boolean. The trust report answers the question
a consumer actually needs: **what kind of evidence stands behind each edge,
and what is not established at all?**

## Edge classes

| class | meaning | consumer may rely on it because |
|---|---|---|
| `content_identity` | cryptographic identity independently recomputed | the consumer re-derived the bits itself |
| `semantic_equality` | mathematical proof of semantic equality | the proof discharges the edge (nothing in the current slice reaches this for cross-artifact edges) |
| `translation_validation` | machine-TV object ↔ IR correspondence | the TV evidence kind itself; the verdict is computed by the producer's verifier and digest-bound by the consumer check |
| `finite_observation` | finite execution or observation evidence (replays, bench pins, audit-pack structure, TSA/sigsum witnessing) | the observation was finite and is honestly bounded as such |
| `producer_declared` | the producer's own assertion, not independently recomputable | nothing — a passing structural check does not upgrade the class |
| `assumed_correspondence` | correspondence assumed by construction (joins by function name, artifact map) | nothing — it is an assumption, never a proof |
| `unsupported` | claim class unsupported in this slice | nothing |
| `not_established` | no link exists | nothing |

## Rules the report enforces

1. **Pass never upgrades an edge.** `verify_verdict` passes its structural
   check in every healthy pack — and stays `producer_declared`, because the
   descriptor is unsigned in this slice. `audit_candidate` passes — and stays
   `assumed_correspondence`, because audit findings join host functions by
   name, not by semantic equivalence. The report's `independent` flag is
   false for both, and they appear in `established_but_not_independent`.
2. **Classification is pinned consumer-side.** Edge classes live in
   `scripts/evidence_edges.py`, drift-checked against the verifier's actual
   link names and the fixed `links_not_established` list. A producer cannot
   reclassify its own evidence by editing artifacts; a verifier that grows
   a new link without a taxonomy update fails closed with taxonomy drift
   (exit 2 — distinct from verification failure).
3. **Gaps are fail-closed by default.** Every entry in
   `edges_not_established` carries `disposition: fail_closed`. The consumer
   may explicitly opt in to producer-declared gaps with
   `--accept-producer-declared`; the opt-in is recorded in the report as
   `consumer_opt_in` per edge, so downstream readers see exactly what was
   accepted on trust. Assumed-correspondence and not-established gaps never
   become opt-in through that flag.
4. **Additive, not replacing.** The boolean verdict (`ok`) is preserved
   verbatim from the verifier report. The trust view — `edges`,
   `edges_not_established`, `by_class` — sits alongside it.

## Reading a report

```
established [content_identity] artifact_digests: ...
established [translation_validation] machine_tv: ...
edges not established:
- [producer_declared] build_id_trusted_from_manifest_channel (fail_closed)
by class:
- content_identity: established=10 failed=0 not_established=0
```

A healthy pack shows `content_identity`, `translation_validation` and
`finite_observation` edges established; `producer_declared` and
`assumed_correspondence` edges may be *established* in the structural sense
but are never independent; everything in the not-established list stays
visible with its honest class.

## What this slice does not do

- No new proof grade. `semantic_equality` is in the vocabulary because the
  taxonomy is incomplete without it, not because any current edge reaches it.
- No mumei core schema change. If core-side schema support becomes necessary
  (e.g. core emitting per-edge classifications), that is a separate issue.
- No upgrade of the witnessing strength — TSA/sigsum edges are finite
  observations exactly as before; the taxonomy makes the limit visible, it
  does not change it.
