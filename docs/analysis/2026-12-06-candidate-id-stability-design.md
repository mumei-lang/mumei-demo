# Candidate-ID stability design — migration golden path hardening item 2 (docs-first)

Status: design draft for orchestrator review. Implementation follows design
approval, per the prioritization decision (schema registry first — phase 1
merged in [#704](https://github.com/mumei-lang/mumei-demo/pull/704) —
candidate-ID stability second).

## Problem statement

Iteration-2 measurement rows are keyed by cohort row keys `(defect_id, run)`
— for example `PY06-D01/run2`. Across rounds the same key denotes the same
*position* in the corpus but **different candidate bytes**: generation is
re-run each round, so round-5's `PY06-D01/run2` candidate and round-6's are
unrelated byte strings (distinct candidate digests per round are already
tracked — round-5: 27 distinct of 31 adopted, round-6: 31 of 31). Three
stability defects follow:

1. **row-key overloading**: the row key simultaneously names (a) a corpus
   position — specimen defect × run index — and (b) implicitly, whatever
   candidate happened to occupy it in a given round. Round-over-round
   comparisons ("overlapping rows" in the round-4/5/6 copy-tier analyses)
   compare positions, never candidates — correct methodology, but nothing in
   the artifact format *states* this, and a naive consumer joining on row key
   alone silently compares different candidates as if they were the same one.
2. **no candidate identity**: candidates themselves have no stable identifier.
   The manifest records digests per round, but nothing names "the candidate
   bytes with digest X" as a first-class entity, so deduplication analysis
   (27 distinct of 31) is recomputable but not referenceable — one cannot
   write "rows A and B carried the same candidate" in a machine-checkable way
   across rounds.
3. **run-index semantic drift**: the round-6 corpus extension redefined what
   runs 4/5 *are* (new surface-variant specimens) while runs 1–3 kept their
   specimen bytes. A row key's specimen referent is therefore stable for
   runs 1–3 across the extension but the run-axis meaning changed cardinality
   (3-run mental model in rounds 1–5 vs 5-run in round-6). This was handled
   correctly in round-6 by construction (verbatim byte preservation), but
   again nothing machine-readable states the invariant.

## Design proposal

### 1. Two-axis identity model (verbatim)

- **row key** `(defect_id, run)` — a corpus *position*, stable within a
  corpus version, never a candidate identity
- **candidate id** `cand-<sha256[:16]>` — the first 16 hex of the candidate
  artifact digest, a *content* identity, stable across rounds by construction
  (same bytes ⇒ same id, regardless of which row or round carries them)

Every measurement row, manifest entry, and copy-tier row gains a
`candidate_id` field alongside the existing row key. Round-over-round
analysis machinery then joins explicitly: position-wise comparison uses row
keys, content-wise comparison uses candidate ids, and confusing the two is
impossible because neither field is named like the other.

### 2. Candidate registry artifact

Per-round generation evidence already records candidate digests. The design
adds a cumulative `candidates/registry.json` (distinct from the schema
registry) mapping `candidate_id` to: digest, first-seen round, rounds
carried, rows carried. This makes deduplication a first-class measurement
fact: round-6's 31/31 distinct vs round-5's 27/31 becomes a registry diff,
not a recomputation.

### 3. Corpus versioning rule (verbatim)

- specimen bytes for a given `(defect_id, run)` are immutable within a corpus
  major version — the round-6 invariant, now stated as a rule
- corpus extension (new runs, new defects) is a minor version bump;
  redefining existing specimen bytes is forbidden — a new specimen is a new
  row key, never a mutation (supersession-not-rewrite applied to the corpus)
- the corpus version is recorded in every measurement manifest; comparisons
  across corpus versions must state both versions explicitly

### 4. Migration path

- round-1–6 artifacts are historical and frozen — never rewritten. Candidate
  ids for historical rounds are *derivable* (digests exist in the manifests)
  and the cumulative registry is back-populated mechanically from the frozen
  artifacts — derivation, never modification
- round-7+ machinery emits `candidate_id` fields natively
- copy-tier and overlapping-rows analysis machinery gains an explicit
  join-axis parameter (`position` / `content`), defaulting to position —
  the current correct methodology — with the axis recorded in output artifacts

## Acceptance criteria (verifiable)

- every round-7+ measurement row carries both row key and candidate id;
  registry lookup resolves the id to exactly one digest
- the round-5 duplicate-candidate rows are mechanically enumerable from the
  registry alone (validation: matches the known 27/31 distinct count)
- cross-round content-coincidence (same candidate bytes appearing in
  different rounds) is machine-checkable without re-hashing artifacts
- historical artifacts are byte-identical before and after migration (the
  registry is additive-only)

## Honest costs

- back-population derivation must be verified against the frozen manifests —
  mechanical but requires care with the round-3 packaging differences
- the two-axis model adds a field to every row artifact; consumer validators
  must tolerate the additive field (compatible addition per the schema
  registry versioning rules — no version bump required)
- candidate ids as truncated digests carry a collision risk bounded by the
  birthday bound over at most thousands of candidates — 16 hex chars (64
  bits) keeps this negligible, stated here verbatim rather than ignored

## Open questions for design review

1. consumer-pilot#185's hardening inventory phrasing was not available
   producer-side verbatim; this design is drafted from the measurement
   reproducibility motivation as transmitted. If the inventory item means
   something narrower (e.g. only the row-key/digest join), sections 2–3 may
   be scope-excess — review should confirm or trim.
2. whether the candidate registry lives in mumei-demo or in the evidence
   tree per round — recommendation: repo-level cumulative artifact, since
   cross-round identity is the point.
