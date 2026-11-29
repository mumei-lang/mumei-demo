# Verification lane pinning model: inventory and redesign proposal

Status: design proposal, not yet implemented. Triggered by the probe finding in [mumei-audit-consumer-pilot#20](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/20) that even a correct defect fix turns `verify-downloaded-evidence` red.

## 1. Accurate inventory — a correction first

The probe report's framing needs one correction before redesigning anything: **the count pinning is not in the generic artifact verification**. Reading the pilot workflow and the upstream verifier (`verify_audit_evidence_artifact.py`) precisely:

- The **generic verification step** — `python3 verify_audit_evidence_artifact.py evidence --require-hidden-companion` — is already structural. It verifies JSON well-formedness, required keys (`verification_status`, `finding_counts`, `migration_hints`, `trusted_atoms`), schema-role separation, SARIF version, baseline version/fingerprint-list shape, timing monotonicity, hidden companion files, execution-state vocabulary, boundary strings, optional certificate correspondence and independent Z3 re-verification. It never asserts finding counts or specific candidate identities.
- The count/content pinning lives in the **payment fixture smoke positive control**, a separate inline step that asserts `len(candidates) == 1`, `function_name == "split_cents"`, `execution_state == "blocked"`. That step is explicitly fenced with `BEGIN/END payment fixture smoke positive control` and carries the instruction: *when replacing the fixture with real source, delete this whole step as one block*.

In probe#20 step 2, what failed was the fixture smoke step — because the probe modified the fixture source. That is the smoke control working as designed: it is a canary for the template's fixed fixture, and the documented adoption path says to delete it. The earlier statement that "count-pinned verification is incompatible with the defect-fix lifecycle" is accurate only for consumers who keep the smoke step beyond its intended life; the shipped design already separates the two layers.

This correction matters because it changes the redesign target: the architecture does not need restructuring. What needs fixing is narrower and real.

## 2. Integrity-critical vs content-dependent classification

What the layers protect, honestly divided:

**Integrity-critical (must stay hard-fail):**

- Artifact completeness and regularity — a missing or empty required file means the evidence chain is broken (pilot#17 showed this firing correctly on incomplete artifacts).
- Schema and role separation — prevents evidence-kind conflation, the core adoption-contract guarantee.
- Companion hashes and hidden companion presence — tamper/evasion detection; this is the boundary [mumei-audit-consumer-pilot#10](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/10) proved holds.
- Boundary strings and state vocabulary — guards against semantic drift in what evidence claims.
- Certificate correspondence / Z3 re-verification when enabled — the only independently re-checked proof content.

**Content-dependent (must NOT hard-fail in real repositories):**

- Specific candidate counts, function names, execution states of particular functions — these are properties of the fixture, not of evidence integrity. Any real repository changes them continuously through ordinary development: fixing defects, adding code, adopting candidates.
- Finding counts — same reasoning; they are the audit *output*, not evidence *integrity*.

The smoke step is entirely in the second category and is correctly marked disposable. Nothing in the first category was weakened by the probe findings, and nothing in this proposal weakens it either.

## 3. The real gaps

**Gap 1 — failure signal ambiguity.** When the smoke step fails, the job output does not distinguish "you modified the fixture; delete the smoke step now" from genuine evidence-integrity failure. A consumer mid-adoption sees a red lane with an `AssertionError` and no guidance. Fix: the smoke step's assertions should emit an explicit decode message — for example wrapping assertions in a helper that prints "fixture smoke mismatch: if you intentionally changed the audited source, delete the BEGIN/END smoke step block; this failure does not indicate evidence integrity problems" before exiting nonzero. Zero redesign cost, large triage-value.

**Gap 2 — nothing replaces content-level assurance after the smoke step is deleted.** Once a consumer deletes the fixture step, verification is purely structural. Is that hollow? Partly no: structural verification plus tamper detection plus optional Z3 re-verification is real assurance about the evidence chain itself. But yes in one respect: no lane notices *surprising content drift* — an audit that suddenly reports zero candidates on a repository that had dozens, or findings silently disappearing after a pin upgrade, passes structural verification cleanly. That is the actual hollowing-out risk, and it is what count-pinning was crudely trying to cover.

**Gap 3 — no advisory drift lane exists.** The right shape for content assurance in real repositories is advisory, not gating: compare current counts/candidate sets against the previous run or a checked-in expectation and emit `::warning` annotations on drift, without failing. This mirrors the upload-tolerance design already adopted elsewhere in the action (warning lane rather than silent or hard failure).

## 4. Redesign proposal

1. **Keep the generic structural verifier as the only hard gate.** No changes to its fail semantics; it is already correct.
2. **Improve the smoke step's failure decode message** in the template workflow (Gap 1). One-step change, no upstream impact.
3. **Add an opt-in advisory drift lane** to the template: a step that records finding counts and candidate identities as a workflow output or committed expectation file, diffs against the previous state, and emits `::warning` on material drift (count deltas, disappeared candidates) without failing the job. Consumers who want content assurance opt in; the canonical template stays structural-only by default.
4. **Document the smoke-step deletion as a required adoption milestone**, not a footnote: it belongs in the migration checklist — "deleting the fixture smoke step is the moment your verification lane becomes yours," and until then the lane verifies the template's fixture, not your code.
5. **Do not** implement count pinning as a hard gate anywhere outside fixture smoke. The probe evidence shows it misfires on correct behavior.

Breaking-change assessment: none of this breaks existing consumers. Gap-1 and the advisory lane are additive; smoke deletion is already documented behavior. No migration period needed — but the advisory lane, when implemented, should ship as opt-in with its own input rather than changing default behavior.

## 5. Implementation spec sketch (for whoever picks this up)

- Template workflow: wrap the smoke assertions with the decode message (half-day).
- Advisory drift: new optional input on the composite action or a standalone template step reading `evidence/audit.json` `finding_counts` and `migration_execution.json` candidates, diffing against `.mumei-audit/content-expectations.json` when present, emitting warnings. Deliberately not part of the hard verifier.
- Upstream verifier: unchanged.
