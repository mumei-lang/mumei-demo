# go-03 `passwordMatches` cross-validation row: mechanism and classification

Date: 2026-11-29. Follow-up to the [spec-health noise regression analysis](2026-11-30-spec-health-noise-regression.md): after [mumei-agent#1443](https://github.com/mumei-lang/mumei-agent/pull/1443) eliminated all 4 encoding-gap noise rows, exactly one fixed-specimen alarm remained — the `go-03` cross-validation row `spec precondition assumed, not enforced, by passwordMatches`. This note establishes whether that row is a true positive (correct residual) or a fixable selection problem.

## 1. Reproduction facts

- The finding appears only in the **fixed** variant audit (`specimens/go/go-03-auth-gateway/audit/fixed/audit.json`, 1 finding total). The buggy variant audit has no `passwordMatches` row because the function does not exist there — `passwordMatches` is *introduced by the fix* (`fixed.patch`), extracting the inlined password comparison into a named helper:

  ```go
  func passwordMatches(account *user, password string) bool {
      return subtle.ConstantTimeCompare(hashPassword(password, account.Salt), account.PasswordHash) == 1
  }
  ```

- Extraction (`_infer_go_contracts`, mumei-agent develop `bb901969`) infers `requires: "account != nil"` for `passwordMatches` — the precondition is **machine-inferred from the body's own pointer dereferences** (`account.Salt`, `account.PasswordHash`), not written by any human.
- Cross-validation (`_has_unenforced_precondition`) then observes that the single-return body contains no `if`/`guard` statement covering `account`, and reports the precondition as "assumed, not enforced".

## 2. Why the existing exemption does not fire

`_go_nil_precondition_caller_guaranteed` suppresses exactly this finding class, but is deliberately scoped to one narrow pattern: private helpers whose nil-able argument is itself a parameter of an enclosing `*http.Request` handler that is only ever invoked by the HTTP framework. In go-03 the call sites pass **locals** — `account` (from a `users[input.User]` map lookup guarded by `if !known`) and `dummyAccount` (a constructed sentinel) — so the exemption correctly does not apply under its current design. Both actual call sites do pass non-nil values, but verifying that requires general dataflow analysis the exemption intentionally does not attempt.

## 3. Classification: design tension, not a true mismatch, not a selection bug

**Not a clause-selection bug.** Unlike the two bugs fixed in #1443 (case-mismatched type guard, receiver-state lowerability), every component here works as designed: inference, vacuity check, and exemption all behave exactly as specified.

**Not a true spec-versus-impl mismatch either.** A true mismatch exists when a *human-authored* contract states a precondition the implementation fails to enforce. Here the precondition is machine-inferred from the body's own dereference — flagging it as "assumed, not enforced" is circular: the inference *is* the assumption. In Go, a nil dereference panics immediately, so the dereference itself is the enforcement surface; there is no implementation deficiency a consumer could act on. The strongest evidence: the buggy variant produces no such row, while the correctly refactored fixed variant does — the warning is an artifact of the code becoming *better* structured, which is backwards for a triage signal.

**Correct classification: noise-by-construction from a design tension** between two individually correct mechanisms (inference-derived preconditions vs. vacuity-of-requires checking), currently unavoidable for single-expression Go helpers with pointer parameters.

## 4. Fix design (for parent decision; implementation not yet assigned)

The `spec_provenance` machinery from [mumei-agent#1441](https://github.com/mumei-lang/mumei-agent/pull/1441) provides the principled lever, though it currently covers only the Python extraction path:

1. Record provenance `inference` on Go extraction clauses the same way Python clauses are annotated.
2. In the unenforced-precondition check, skip (or downgrade to diagnostics) requires clauses whose provenance is `inference`, and reserve the finding for `docstring`/`annotation` provenance — where a human stated the precondition and the implementation genuinely contradicts it.
3. Expected effect: go-03 fixed-specimen row disappears; no detection impact (the row is a warning-grade triage entry, not part of any defect detection path); human-authored mismatches — the cases the check exists for — are preserved.

Risk assessment: low for inference-provenance suppression, because verification on an unenforced inferred precondition is vacuous anyway — no soundness is lost by not warning about it. The change is additive in the sense of #1442's compression philosophy: fewer non-actionable rows, identical actionable content.

Alternative considered and rejected: extending `_go_nil_precondition_caller_guaranteed` to dataflow-verify local arguments. Correctly validating guarded map lookups and sentinel construction is real dataflow analysis with meaningful false-exemption risk; the provenance route achieves the same consumer-visible outcome at much lower risk.

## 5. Evidence honesty note

Until the fix lands, the row should remain in baseline counts as **1 known design-tension noise row**, not as a positive control: it does not validate any detection capability (positive controls prove the audit can fire on real defects), and it does not indicate a defect in the fixed specimen. The 2026-11-28 baseline of "1 fixed-specimen alarm" is hereby reclassified as "1 documented noise row with an agreed fix design".

## Post-fix verification (2026-11-29, mumei-agent `f6beadee`)

The fix design in section 4 was implemented in [mumei-agent#1444](https://github.com/mumei-lang/mumei-agent/pull/1444) and propagated here. Measured outcome on the refreshed specimen corpus:

- The `passwordMatches` row is gone: `go-03` fixed audit now reports **0 findings** — fixed-specimen alarms across the entire 16-specimen corpus are **zero** for the first time (baseline was 1 since 2026-11-28).
- Detection is unchanged everywhere: corpus total 37/171 before and after. Zero-detection-impact confirmed empirically, matching the structural argument and the pre-merge evidence that no detected defect ever cited an unenforced-precondition row as evidence.
- Suppression is partial by design in buggy variants: 4 inference-adjacent rows remain in buggy-specimen audits (`reorderPoint`, `average_expense`, `make_share_token`, `sharePrice`) because their compound/complex requires do not derive all-inference provenance — conservative preservation, exactly as designed. 5 rows whose reviews became stale (`passwordMatches`, `daily_average`, `share_of_total`, `viewItem`, `Get`) were removed from `specimens/scoreboard/adjudications.json`; the refresh no longer emits stale-review warnings.
- Human-intent preservation verified by pin tests in mumei-agent#1444: docstring-stated preconditions still fire even for machine-extracted specs, and authored-spec validation is behaviorally unchanged.

This closes the fixed-specimen noise line of work: the corpus now has zero false alarms on fixed code with detection held constant, so any future nonzero false-alarm count is a genuine regression signal rather than baseline noise.
