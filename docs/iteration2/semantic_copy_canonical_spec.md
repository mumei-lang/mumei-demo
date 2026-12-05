# Semantic-copy measurement canonical spec (round-6)

Canonical producer spec for the 3-tier semantic-copy measurement machinery
(#696). Digest-pinned for consumer compatibility-profile adaptation per the
consumer-producer divergence reconciliation (consumer-pilot#217 line). Every
item below is verbatim machinery behavior — where the consumer validator
diverged, the producer judgment (intentional design vs defect) is recorded
per item.

## 1. Tier vocabulary (exact strings, closed set)

```
byte-identical
whitespace-normalized
alpha-renamed-semantic-copy
other
```

Mutually exclusive, evaluated in the order above. First match wins. Every
measurement row receives exactly one tier — no null, no unclassified.

**Producer judgment: intentional design.** Any consumer-side vocabulary
deviation is a consumer adaptation target, never a producer defect.

## 2. Comparison target semantics — the core divergence

The 3-tier machinery compares **candidate ensures against the baseline case
ensures** (the input reference ensures the generation pipeline handed to the
model — copy means reproducing the input unchanged). It never compares
against the exemplar.

Exemplar-copy measurement is a **separate measurement** (M5 machinery,
`measure_iteration2_copy_tiers.py`, round-5 #688): candidate reuses exemplar
identifiers `nwritten`/`srclen`/`bufsize` or exemplar arithmetic shape where
the specimen's own reference lacks them. The two measurements answer
different questions:

- semantic-copy tiers: did the candidate copy **the input it was given**?
  (the copy regime M4 measures, now alpha-renaming robust)
- M5 exemplar-shaped: did the candidate copy **the foreign exemplar**?
  (the R2 intervention's substitution channel)

Both are needed and neither subsumes the other — a candidate can be
baseline-copying without exemplar reuse, exemplar-shaped without baseline
copying, both, or neither.

**Producer judgment: intentional design, and yes — both measurements are
required.** A consumer profile conflating them into one comparison target
misreads the spec.

## 3. Whitespace semantics

`whitespace-normalized` collapsing: all whitespace runs removed entirely
(`re.sub(r"\s+", "", text)`) before comparison. Not collapsed-to-single-space
— removed. Byte-identical inputs never reach this tier (ordering).

**Producer judgment: intentional design.** Removal (not folding) is the
canonical form because the spec language is whitespace-insensitive inside
expressions; folding would leave spurious differences at token boundaries.

## 4. Keyword treatment

Exactly this closed keyword set is never canonicalized:

```
and or not implies true false forall exists if then else let in
```

Everything else matching `[A-Za-z_][A-Za-z0-9_]*` is an identifier and is
canonicalized — including `result`, specimen variable names, and member
access components. Keywords are never canonicalized because they are logical
structure: `and` versus `or` is a semantic difference, not a rename.

**Producer judgment: intentional design.** The keyword set is the minimum
logical vocabulary of the spec expression language.

## 5. Symbol tokenization

Token pattern: `[A-Za-z_][A-Za-z0-9_]* | \d+ | [^A-Za-z0-9_\s]+ | \s+`.
Punctuation and operators pass through byte-verbatim in canonical form —
they are structural, never renamed. Member access `result.total` tokenizes
as three tokens (`result`, `.`, `total`); both identifiers canonicalize
independently. Numeric literals pass through byte-verbatim: `0` versus `1`
is a semantic difference, never a rename.

**Producer judgment: intentional design.**

## 6. Canonicalization order

Identifiers are assigned canonical names `v0, v1, ...` in order of first
occurrence scanning left to right. Both compared texts canonicalize
independently; byte-equality of canonical forms is the alpha-renamed-semantic-copy
test. Inconsistent renaming fails the test by construction — a candidate
renaming one baseline identifier to two different names produces a different
canonical shape.

**Producer judgment: intentional design.**

## 7. Input closure

Inputs are exactly: candidate ensures bytes, baseline case ensures bytes.
Never outcomes, never executor artifacts, never reference-fixed digests —
the measurement is outcome-independent by construction. The comparison
target (baseline case ensures) is the vendored benchmark row's ensures for
the same (id, run) — verbatim bytes.

**Producer judgment: intentional design.**

## 8. Coverage state

Every measured row produces exactly one tier assignment; rows missing either
input fail closed (KeyError), never default to `other`. Coverage is total
over the measurement row set — 75 rows in round-6.

**Producer judgment: intentional design.**

## Schema

`mumei-demo.iteration2-semantic-copy-measurement/v0` — rows carry
`{id, run, tier}` exactly; counts keyed by the exact tier vocabulary.
