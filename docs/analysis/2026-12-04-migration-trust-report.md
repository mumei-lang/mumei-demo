# Migration evidence pack trust reporting (mumei-demo#557)

Additive, report-only trust view over the migration evidence packs
(easter3 / ymd2ord / payment-ledger). Nothing here replaces the readiness
validators or the consumer-pilot re-checks; the boolean verdicts stand.

## The two-layer discipline

The central design rule — a review constraint from the parent session — is
that digest identity and semantic evidence class are different layers:

- **digest layer** (`content_identity`): the report recomputes
  sha256 for every report-input pin, the candidates→validation,
  traceability→requirements and validation→original-validation chain pins,
  and every pack artifact digest. These edges establish WHICH bytes the
  evidence is about. Nothing more.
- **semantic layer**: what the artifact CONTENT can honestly mean.
  Requirements documents, readiness verdicts, approval surfaces,
  requirement classifications, decision packets, provenance records,
  validation verdicts and the spec-quality producer artifact are
  `producer_declared` — the producer asserts them, no consumer
  recomputation establishes them, and a passing structural or digest check
  never upgrades them. Traceability correspondences are
  `assumed_correspondence` — agent-curated joins, never proven. Mutation
  controls and host observations are
  `finite_observation` — bounded execution evidence, never correctness.
  Epoch refinement reviews are retrospective producer-generated review
  records (`producer_declared`), never finite observations, and
  pre-refinement traceability is `assumed_correspondence` — curated
  artifacts never promote to observed facts.

Classifying every artifact as `content_identity` because its bytes are
pinned would be a semantic overclaim: the pin establishes the bytes, not
their meaning. The report test suite pins this separation mechanically
(`test_digest_and_semantic_layers_are_distinct`).

## Machine-readable shape

`python3 scripts/build_migration_trust_report.py --json` emits
`mumei-demo.migration-trust-report/v0` with per-lane:

- `edges` — layer, edge class, established flag, independence flag;
- `edges_not_established` — the pinned vocabulary of links that are not
  established at all (host semantic equivalence, approval/human review,
  implementation correctness, business/production adequacy, requirements
  intent fidelity, decision adoption, consumer validation replay inside
  this pack) with fail-closed dispositions;
- `by_class` — per-class counters;
- `established_but_not_independent` — established edges whose class is
  producer-declared or assumed, so reliance on trust stays visible;
- `taxonomy_problems` — unclassified artifact kinds, report-input keys
  outside the canonical set, missing or unparseable artifacts. Drift fails
  closed (exit 2); it never silently passes.

## Drift and opt-in discipline

- taxonomy lives in `scripts/evidence_edges.py`, never in the evidence —
  editing artifacts cannot reclassify anything
  (`test_reclassification_attempt_is_impossible_from_evidence`);
- a new pack artifact kind matching no pinned pattern fails closed;
- a report-inputs key outside the canonical five fails closed;
- `--accept-producer-declared` is the only opt-in and is recorded in the
  report; without it every producer-declared gap stays fail-closed.

## What digest consistency cannot exclude

A fully internally consistent producer fabrication can pass the digest
layer: if the producer authors all artifacts dishonestly but consistently
and pins them correctly, every digest recomputes. `ok=True` is therefore
never evidence of producer honesty, semantic correctness, or adequacy —
it is evidence of internal consistency plus an honestly bounded taxonomy.
Independent consumer re-derivation (the consumer-pilot lanes) is the
machinery that constrains producer honesty; this report constrains drift
and overclaim, not truth.

## Boundaries

Cryptographic chain integrity and semantic chain correctness are different
things. This report never establishes approval, correctness, production or
business adequacy, intent fidelity, extraction fidelity, or host semantic
equivalence. Finite observations stay finite. It is not a CI gate, not a
readiness verdict, and not a consumer re-check — it is the machine-readable
answer to "what kind of evidence stands behind each edge?".
