# Spec-health noise regression: root-cause analysis of the 4 new encoding-gap rows

Date: 2026-11-30 (analysis run 2026-11-29 JST). Follow-up to the honest regression note in the [Wave 0/1 re-measurement](2026-11-29-wave01-quantitative-remeasurement.md): fixed-specimen spec-health noise rows increased 1 → 5, with 4 new `encoding-gap` / `spec_lowering_failed` rows.

**Verdict up front: this is not designed churn.** Both root causes are genuine clause-selection bugs in mumei-agent's extraction layer — one is a leftover of exactly the bug class #1437 fixed elsewhere. Minimal fixes exist and are specified below, but per task scope they are report-only here (both are mumei-agent-side; no mumei-demo-side absorption exists because emission is entirely agent-side).

## 1. The four rows and their mechanism

Extracted from the re-measured fixed-specimen audits (mumei-agent at `d659fb1b`):

| specimen | function | clause | mumei-core error |
|---|---|---|---|
| py-01-expense-tracker `store.py` | `open_count` | `result == len(self._connections)` | Type error: `len()` expects array or string |
| py-04-doc-vault `vault.py` | `_stage` | `result == path` | Verification error: Expected int |
| ts-02-url-shortener `links.ts` | `validateTarget` | `result == target` | Verification error: Expected int |
| ts-02-url-shortener `links.ts` | `validateAlias` | `result == alias` | Verification error: Expected int |

The pipeline shape: extraction (mumei-agent `agent/cross_validation_foreign.py`) infers identity-style ensures clauses from return expressions, then mumei-core's spec validation attempts lowering and honestly reports failure as an `encoding-gap`/`model_limitation` row. The 2026-11-28 vs 2026-11-29 delta is not mumei-core becoming stricter — it is extraction emitting clauses the lowering selection was supposed to suppress but doesn't.

## 2. Root cause A — case-mismatched string-type guard (3 of 4 rows)

`_ensures_for_return_expression` begins with the correct protective guard:

```python
if not return_expr or return_type == "string":
    return "true"
```

But `_mumei_return_type` canonicalizes string types to **`Str`** — the Mumei spelling, documented in three separate comments in the same file ("Mumei's string type is spelled ``Str``; lowercase ``string`` …"). The guard compares against lowercase `"string"` and **never fires**. Confirmed empirically against current develop (`d659fb1b`):

- `_infer_typescript_contracts(links.ts)` → `validateTarget` return_type `'Str'`, ensures `result == target` (should be `true`)
- `_infer_python_contracts(vault.py)` → `_stage` return_type `'Str'`, ensures `result == path` (should be `true`)

String equality is outside the encodable fragment, so these clauses can never lower — the failure is 100% predictable at extraction time, and the guard that exists to prevent emission is broken by case sensitivity. This is the same defect class as the lowercase-string residue #1437 fixed at other sites; this call site was missed.

**Why suppression loses nothing**: these clauses never participate in verification today (they fail lowering before any check), so suppressing them cannot reduce detection. For validate-and-return shapes (`result == target`) the clause is near-vacuous even in principle. Detection impact of the fix: zero by construction.

**Minimal fix (mumei-agent, report-only)**: in `_ensures_for_return_expression` compare case-insensitively or against the canonical spelling — e.g. `return_type in {"string", "Str"}` or normalizing once — plus the same audit of the second comparison `return_type != "string"` in the string-literal guard a few lines below. Both TS and python lanes are covered because both flow through this helper.

## 3. Root cause B — receiver-state attribute access passes the lowerability check (1 of 4 rows)

`open_count` is a method; its return expression is `len(self._connections)`. `_is_expression_lowerable` tokenizes with `re.findall(r"[A-Za-z_][A-Za-z0-9_]*", …)`, which splits `self._connections` at the dot into independent identifiers `self` and `_connections`. Neither hits a rejection rule:

- `self` is not in `allowed`, matches no `name_field` pattern, is not a call — so it falls through to the permissive default "assumed to be a global/external free variable";
- the dot itself is invisible to every pattern (the only dot-aware check, `[\]\}]\s*\.`, catches attribute access on indexing/aggregate results, not plain `self.`/`this.` access).

The clause then reaches mumei-core, where the unknown identifier becomes a free `i64` variable and `len(<i64>)` is a type error. Object-receiver state is fundamentally unrepresentable in the function-scoped atom contract vocabulary — this is again a statically predictable failure, not a lowering imperfection.

**Minimal fix (mumei-agent, report-only)**: in `_is_expression_lowerable`, reject expressions containing receiver-attribute access — e.g. a `\b(?:self|this)\s*\.` check, or more conservatively any `\w\s*\.\s*\w` attribute chain not in the known `param_field` vocabulary — before the free-variable fallback. The conservative form also catches attribute access on non-receiver objects (`config.timeout` etc.), which is equally unrepresentable.

## 4. Assessment against the "designed churn" hypothesis

The re-measurement note hypothesized extraction-shape churn from the unit-literal/string-type fixes producing more lowering-attempted clauses. The investigation refines this: the string fixes did change emission shape, but the rows are not the honest cost of newly-correct typing — they are clauses the pipeline **already intends to suppress** (root cause A's guard is right there in the code) plus one clause class that was always unrepresentable and slipped through a tokenization gap (root cause B). Both are selection bugs with minimal, detection-neutral fixes. After both fixes, expected fixed-specimen spec-health noise returns to the 2026-11-28 baseline of 1 cross-validation row only — the ideal-zero direction the re-measurement called for.

## 5. mumei-demo-side absorption assessment

None applicable. The emission pipeline (extraction → lowering → encoding-gap reporting) is entirely mumei-agent-side; mumei-demo consumes audit output read-only. Filtering rows in mumei-demo's measurement tooling would hide noise rather than fix it and is rejected on evidence-honesty grounds. The recommended follow-ups are two small mumei-agent PRs (or one combined): the case-mismatch guard fix and the receiver-attribute rejection, each with a pin test asserting `ensures: true` for the three specimen functions reproduced here. The specimen audit refresh then propagates through the normal pin-alignment process.

## 6. Verification artifacts

- Reproduction inputs: `specimens/python/py-01-expense-tracker/store.py`, `specimens/python/py-04-doc-vault/vault.py`, `specimens/typescript/ts-02-url-shortener/links.ts` at the pinned specimen revisions.
- Extraction probes run against mumei-agent develop `d659fb1b` (content of commit `8f49d82`): outputs quoted in section 2.
- Row counts reconcile with the re-measurement: 4 encoding-gap rows + 1 pre-existing cross-validation row = 5 fixed-specimen alarms.


## Post-fix verification (2026-11-29, mumei-agent `bb901969`)

After [mumei-agent#1443](https://github.com/mumei-lang/mumei-agent/pull/1443) merged, specimen audits were refreshed against develop `bb901969` as part of pin alignment. Measured outcome matches the prediction exactly:

- All 4 encoding-gap spec-health rows are gone (`ts-02` fixed audit: 0 spec-health rows, 0 findings; `py-01`/`py-04`: 0 spec-health rows).
- The sole remaining fixed-specimen alarm is the pre-existing cross-validation row in `go-03` (`spec precondition assumed, not enforced, by passwordMatches`) — the 2026-11-28 baseline of 1 row, as predicted in section 4.
- Planted-defect detection is unchanged or improved in every specimen: `py-01` improved 2/11 → 3/11 (the previously unlowering noise clause had been failing the whole spec lowering for that function, so verification never ran; with the clause correctly suppressed the remaining clauses verify and a real planted defect is now detected — an improvement exactly in the direction the structural argument allows), `py-04` 2/11 and `ts-02` 3/11 unchanged, all other specimens identical. `ts-02`'s secondary `function-flagged` signal dropped 1 → 0 because that flag was itself attached to the removed noise rows.
- Payment fixture audit at the new pin: findings semantically identical (same 2 planted-defect rows, 0 spec-health rows before and after) — no consumer-facing impact.
