# Iteration-2 freeze plan generator machinery

Date: 2026-12-05. Lane: producer machinery (task 40).
Status: machinery only — **running the generator is not a freeze execution**.
No real iteration-2 measurement outcomes are generated, observed, or adjusted.

## What it does

`scripts/generate_iteration2_freeze_plan.py` builds a schema-valid
`mumei-demo.iteration2-evaluation-plan/v2` from a pinned iteration-1 artifact
(`mumei-demo.replacement-implementation-recheck/v0` exact schema pin, sha256
byte binding) plus a deterministic outcome-blind cohort selection rule.

- Baseline outcomes and booleans are extracted **verbatim** — never re-derived
  from outcome pairs. The real corpus FA semantics (baseline proved both buggy
  and fixed) are represented exactly.
- Cohort assignment is defect-id unit (runs never split). Defect ids carrying
  declared visible rows go to training first — visible rows are a declared
  binary-visibility input under the one-way knowledge flow boundary, not
  outcome-dependent tuning; the remaining defect ids round-robin in
  lexicographic order across confirmatory/held_out/auxiliary. Any empty cohort
  fails closed — no plan is emitted.
- Visible rows default to the conservative superset of iteration-1 FA rows.
  visible ⊆ training and held_out disjointness hold by construction and are
  pinned by tests.

## Corpus reality and measurability (67 operational-protocol constraint)

The real iteration-1 corpus has exactly ONE false-acceptance defect (TS03-D09,
3 runs, baseline=(proven,proven)); the other 9 distinct defects are
correct-behavior. Consequences the machinery must not hide:

- Declared visible rows (TS03-D09) are fixed into training. Confirmatory and
  held_out therefore contain ONLY correct-behavior defects:
  `false_acceptance_resolution` is **structurally unmeasurable** in those
  cohorts. What confirmatory/held_out can measure is regression /
  correct_behavior_retained only. Resolution generalization beyond the
  training cohort is NOT measurable with this corpus. The v2 plan schema is
  exact-keys, so this fact cannot be machine-encoded without a schema field —
  it is documented here and has been reported for a schema decision; it is
  never smuggled into existing fields.
- The selection rule references only declared visible rows (a legitimate
  binary-visibility input) and lexicographic defect-id ordering — it never
  references outcome labels (FA/correct) as selection inputs.
- **held_out is not "never inspected" knowledge.** The iteration-1 report is
  known machinery input, so held_out rows are epistemically visible. The
  honest meaning of held_out here is a PROCESS property: these rows were not
  used as inputs to candidate generation/evaluation design. It is never a
  claim of ignorance.
- **Role separation**: candidate generation and measurement execution must be
  separate sessions, the consumer re-check a further separate one. The freeze
  generator implementer must not also generate candidates. This lane produced
  generator machinery only — no real candidate generation happened or will
  happen here.

## Honest limitations

- **Held-out access honesty is producer-declared.** Nothing in the machinery
  can prove pre-evaluation artifacts never reference held-out keys — this
  remains a trust assumption stated in the plan's negative controls.
- **Candidate honesty is producer-declared.** Without `--candidate-manifest`
  the candidate bytes are an explicit synthetic dry-run placeholder; with it,
  the manifest digest/byte_count are pinned as declared, but the machinery
  never verifies candidate content semantics. (Amended by task 44: canonical
  manifest documents are additionally validated for schema/coverage/digest/
  byte_count consistency; see 2026-12-05-iteration2-candidate-binding-amendment.md.)
- **A real freeze requires a separate operational protocol**: candidate
  generation under the declared policy, measurement execution, report
  production, and independent consumer re-check are all outside this lane.
- Canonical constants (decision table semantics, boundary strings, vocabulary)
  are shared with the merged #590 validator by direct import — string-copy
  drift is excluded by construction.

## Not established

- Whether the defect-id round-robin distribution is the final cohort split for
  a real freeze — that decision belongs to the human/orchestrator freeze
  review, not to machinery.
- Binary identity pinning of any future measurement executor.

## Generation freeze handoff binding (task: freeze handoff lane)

The freeze generator no longer hardcodes `iteration2-generation-policy-v1`.
The generation runner emits a machine-readable `freeze_handoff.json` into its
workspace (`mumei-demo.iteration2-generation-freeze-handoff/v0`, exact keys
`{schema_version, manifest_digest, manifest_reference, byte_count,
policy_document{reference, sha256}, policy_id, provenance_class}`), covered by
the evidence workspace manifest — the handoff is emitted BEFORE the evidence
scan so no self-digest circularity exists.

`--generation-freeze-handoff` is the supported real-freeze input path. The
freeze generator re-validates fail-closed against raw workspace artifact bytes:

- manifest raw bytes sha256/byte_count vs the handoff pin (never canonical
  re-serialization — digest semantics pin the file bytes themselves)
- policy raw bytes sha256 vs `policy_document.sha256`; policy document schema
  valid per the generation policy validator; handoff `policy_id` exact-matches
  the validated policy document
- every manifest entry: artifact exists, digest/byte_count match raw bytes,
  candidate schema shape valid, candidate `policy_id` exact-matches the policy
  document, candidate provenance class exact-matches the handoff provenance
  class — synthetic rehearsal and producer_declared real artifacts never mix
- `artifact://` references resolve workspace-relative; traversal outside the
  workspace fails closed

The plan's `candidate_generation.policy_id` comes from the validated policy
document — never a hardcoded constant. Legacy `--candidate-manifest` input
remains for compatibility but is superseded by (and never mixed with) the
handoff path.

### Provenance semantics (review amendment)

`producer_declared` does NOT mean "real LLM": it is the trust class a producer
declares for candidates that actually passed through the uniform-blind
generation pipeline with policy binding — mock pipeline rehearsals included.
`synthetic` is reserved for hand-authored fixtures and dry-run placeholders
that never went through generation. The real/rehearsal evidence-class
separation is carried by the report synthetic boolean and the bundle boundary,
never by the candidate provenance class. This keeps executor coherence
intact while letting a generation→freeze→executor synthetic end-to-end
rehearsal proceed to a `pinned_binary` executor binding.

### Mechanical metadata rendering

LLM draft output is untrusted for CONTRACT FIELDS ONLY
(`atom/params/types/struct_defs/requires/ensures`). `schema_version`,
`policy_id` and `provenance` are mechanically rendered by the runner — an LLM
claiming `producer_declared` provenance or a foreign policy id has zero effect
on the adopted artifact. The provenance class is machine-decided from the
actual runner/adapter mode: mock generation is honestly `synthetic`, never
dressed up as real.

### Schema coherence amendment

`validate_iteration2_v2_schemas` previously required synthetic provenance to
carry a null `policy_document`. That rule predates generation machinery: a
synthetic rehearsal that honestly follows a uniform-blind policy SHOULD pin it
— binding is evidence, never impersonation, because the provenance class stays
honestly `synthetic`. The coherence rule now permits (shape-validated) policy
documents for synthetic provenance; `producer_declared` still requires them.
The executor coherence directions are unchanged: synthetic ⇔
synthetic_no_measurement, producer_declared ⇔ pinned_binary.

### Workspace hygiene

The runner rejects a non-empty workspace (stale prompt/draft/candidate
contamination risk) unless `overwrite=True`/`--overwrite` is explicitly passed,
in which case the workspace is cleaned first.
