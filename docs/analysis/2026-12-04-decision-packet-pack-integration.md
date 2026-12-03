# Decision-packet evidence-pack integration — design note (mumei-demo#546)

## What was integrated

`scripts/integrate_decision_packet_edges.py` enumerates every open-row
(`needs_review`/`unformalized`) decision packet exactly once in each
real-migration lane's `evidence/pack.json` as a digest-pinned artifact edge:
`decision_packet_<rowid>` → `sha256` of the committed machine-readable packet
bytes. Regeneration is deterministic and byte-identical on a clean tree;
`--check` fails when committed packs drift. Current coverage: easter3 1 edge,
ymd2ord 3 edges, payment-ledger 7 edges — matching the open rows exactly.

## Edge-class taxonomy decision (nontrivial, therefore documented)

The packet edges keep `edge_class: content_identity` rather than introducing a
new edge-class value. Reasons:

1. **That is what the edge honestly is.** The pack edge pins bytes. The
   semantic nature of those bytes — review preparation — is not a property of
   the digest edge but of the artifact, so it lives in a separate field.
2. **Consumer compatibility.** consumer-pilot re-checkers iterate pack
   artifacts and require `edge_class == "content_identity"` per artifact. A
   new edge-class value would fail closed consumer-side for no gain.

The review-preparation classification is instead carried by two explicit
fields on each packet edge:

- `evidence_role: "review_preparation"` — exact pinned vocabulary, anything
  stronger is status laundering;
- `not_evidence_for: ["approval", "adequacy", "correctness", "resolution",
  "requirement_status"]` — an exact pinned negation list; a weakened negation
  is structural failure.

Validation rejects any approval-shaped vocabulary (`approved`, `correctness`,
`resolution`, …) inside the edge classification surface — the machine-readable
status surface can never smuggle a decision that did not happen.

Markdown copies of packets are deliberately not separate evidence edges: the
machine-readable packet is the evidence, and no consumer need for digest-pinned
markdown has been established.

## Circular digest dependency — structural resolution (load-bearing)

The first integration run broke `tests/test_decision_packets.py` staleness
checks: packets digest-pinned `evidence/pack.json` as their
`finite_host_observations` reference, and once packet edges live inside
pack.json, the packet → manifest → packet digest cycle can never be
simultaneously satisfiable. Resolution: the pack manifest is removed from the
packet reference candidates in `generate_decision_packets.py`. This is
structural honesty, not coverage loss — the manifest never *was* host
observations; it is the manifest of the evidence edges, and consumers reach
the actual observations through the pack's pinned edges. Packets were
regenerated after the fix and `--check` is green for both generators.
consumer-pilot#84 compatibility is unaffected: its re-checker's required
reference labels are requirement/traceability/validation/documentation —
`finite_host_observations` was never mandatory.

## Content validation — a consistent digest is never enough

Parent review reproduction: mutating the easter3 R2 packet to
`state: "approved"` plus a decision key and mechanically re-aligning the edge
digest passed `validate_merged_pack` cleanly — an approval-shaped packet was
pinnable as review preparation. The integration now independently validates
packet bytes (never re-using the generator's validator, so a defect shared by
generator and integration cannot align): exact schema, state exactly
`pending_human_decision`, no decision-surface keys, no approval-shaped
vocabulary in the status surface. Malformed JSON or non-object packets fail
closed — unverifiable content never pins as review preparation.

## Requirement-status laundering protection

A vacuous first draft of the validation re-read `requirements.json` and
checked that open rows were still open — but the open-row set is *derived from
that same file*, so the check could never fire. The non-vacuous protection is
the digest pin: rewriting requirement statuses means editing
`requirements.json`, which must break the pack's `requirements_artifact`
digest edge. Validation verifies the pin against committed bytes; drift fails
closed as potential status laundering. Additionally, a row flipped closed
while its packet edge survives is detected as fabricated closed-row inclusion.

## What integration does not change

- Requirement rows: untouched. Integration never writes `requirements.json`.
- `business_approval` in the evidence completeness matrix: still
  `not_established` in every lane — pinned by test.
- The new `review_preparation` matrix dimension is `producer_declared` with
  `independence: producer_declared` — the packets are producer-generated
  preparation, honestly labeled, never independent evidence. A lane with open
  rows but missing coverage degrades to `not_established`; absence is never
  zero.
- consumer-pilot#84/#86 compatibility: edges are additive entries in the
  existing v0 pack schemas; per-artifact digests pin real bytes, which is
  exactly what the consumer re-checkers already validate. The vendored
  consumer snapshot will naturally be re-pinned when the consumer pilot next
  vendors — snapshot semantics are unchanged.

## Judgment calls (recommended choices adopted)

- **One edge per packet, not one edge for the directory**: the issue requires
  per-packet enumeration exactly once; per-row edges also make drift visible
  per packet in the digest graph.
- **Producer-classification cross-check**: the easter3 golden-path expectation
  lookup was extended so `decision_packet_`-prefixed ids are expected to claim
  exactly `content_identity` — an overclaiming packet edge (e.g.
  `semantic_equality`) is a `producer_overclaim` error. ymd2ord/payment-ledger
  golden-path scripts have no producer-metadata cross-check at all
  (pre-existing gap, out of scope — noted for follow-up).
- **`--check` validates the committed pack semantically**, not just the
  regenerated ideal: validating the merged pack would be vacuous for coverage
  since merging is mechanical.
