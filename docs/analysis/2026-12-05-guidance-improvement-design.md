# Round-2 generation guidance improvement — adoption decisions and rationale

Status: machinery design record. This document records which of the G1–G6 guidance
proposals from `2026-12-05-overstrengthening-analysis.md` were implemented in
`generate_iteration2_candidates.py`, which were deferred, and why. Nothing here is
correctness/adequacy/resolution evidence; the regression-rate effect of the revision is
an unverified hypothesis until round-2 measurement exists.

## Implemented

### Guidance text (prompt-level, all rows)

`STRENGTHENING_PRINCIPLES` is extended additively — every original clause is retained
verbatim and new clauses are appended:

- never drop or relax any requires conjunct; add guards, never remove (G1)
- never constrain inputs the reference requires excludes — out-of-contract regions are
  unspecified by design (G2, the dominant confirmed regression mechanism)
- output constraints field-wise, never whole-struct literal equality (G3, PY03-D03 run1 shape)
- prefer one-way implications over biconditionals on output flags (G4, SOL01-D07 run3 amplifier)
- no ternary conditional shapes; implication or if/else only (G3 shape, SOL03-D08 run2 correlation)
- exact-result equalities only for fields the reference ensures already constrains;
  range/inequality constraints otherwise (G5+G6, GO03-D06 run3 mechanism)

The requires-shielded deadlock documented in `2026-12-05-ts03-d09-vacuity-analysis.md`
is explicitly **not** touched: it is a contract-design/human decision lane, and no
machinery change is made in that direction. The new "never constrain excluded inputs"
clause is guidance about *invention*, not about requires restructuring — it narrows
what the generator may invent, never widens the domain.

### Schema validation strengthening (deterministic, conservative)

`validate_overstrengthening_guards(draft, metadata_requires)` is a per-row gate applied
after `adopt_draft`, rejecting three exact round-1 regression shapes:

1. `?` anywhere in ensures — ternary prohibition (conservative: `.mm` contracts have no
   legitimate ternary shape; any `?` is treated as a foreign surface shape)
2. whole-struct literal equality `== <UppercaseName> {` in ensures
3. requires normalized (whitespace/parenthesis-stripped) to exactly `true` while the
   sanitized metadata requires is non-trivial — the requires-drop regression shape

These guards are deliberately **syntactic and conservative, never logical**: they catch
the measured regression shapes and nothing more. They are blind-safe by construction —
the only comparison input is the sanitized metadata requires, which is a generation
input allowlist item, never outcome data. They are not a proof that a passing candidate
is non-over-strengthened; textual conjunct inclusion checking was evaluated and rejected
as false-positive-prone (parenthesization/reordering variants break naive textual
matching, and logical weakening is undecidable at this layer). Documented limitation,
accepted.

## Deferred / not adopted

- **G1 full logical enforcement** (machine-checking that no requires conjunct is
  weakened): not decidable syntactically; the `true`-drop guard covers the measured
  shape only. Full enforcement would need a contract-algebra solver lane — out of scope.
- **G6 as validation** (prefer ranges over equalities): guidance-only. A validation ban
  on invented equalities would reject legitimate strengthening (exactness on fields the
  reference does constrain is the primary strengthening primitive). Not enforceable
  without field-provenance analysis; left as guidance.
- **Anything touching the requires-shielded deadlock**: contract-design/human lane,
  machinery change prohibited by instruction.

## Digest and compatibility impact

- **Candidate output schema unchanged**: `mumei-demo.iteration2-candidate/v1`, exact key
  set unchanged — regression-tested.
- **Policy document bytes unchanged**: the strengthening principles are a generation
  input rendered into per-row prompts; they are not embedded in the policy document.
  `policy.json` sha256 is therefore **unchanged** by this revision (verified property of
  the construction, not measured here — the policy build inputs are untouched).
- **Prompt bytes change for every row**: per-row prompt digests in future round-2
  generation evidence will differ from round-1. This is expected and is exactly what
  round-2 pre-registration pins. Round-1 evidence is never retro-validated against the
  new guidance.
- **Mock generation unaffected**: `TemplateMockProvider` copies metadata contracts
  verbatim, which never hits the conservative guards; the 26-row mock completion test
  passes unchanged.
- **Provider rejection vocabulary extended**: rejections may now carry the
  `over-strengthening guard rejection` prefix. Consumers do not parse generation
  rejection strings (rows either exist in the manifest or the run is incomplete), so
  this is not a consumer-visible schema change.

## Regression-test coverage

- guidance text contains each new clause and retains each original clause
- prompt rendering carries the revised principles
- output schema/key-set unchanged
- each guard shape rejected (including parenthesized `true` normalization)
- pass-through cases: metadata-`true` requires, strengthened requires, field-wise
  ensures, plain relational shapes
- end-to-end fail-closed: ternary-provider and requires-drop-provider runs produce
  `incomplete`, guard-prefixed rejections, and no candidate manifest
- 26-row mock completion unaffected
