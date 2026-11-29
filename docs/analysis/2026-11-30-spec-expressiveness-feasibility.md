# Feasibility: fold equality (PY02-D05) and a string model (PY01-D08 n ≥ 3)

Date: 2026-11-30. Base: `main` at `3d01a50`. Verifier: Mumei 0.7.1 (`ac90609`). This document is analysis
only. No contract, port or artifact changes.

Two open items from `2026-11-30-mutation-contract-strengthening.md` were attributed to missing spec-language
expressiveness:

- **PY02-D05:** "overtime *is the sum* …" needs an array-fold equality.
- **PY01-D08 for n ≥ 3:** needs a string-level model of `label.split(":", 1)`-style behaviour.

Both were probed directly against Mumei 0.7.1. **Neither needs a language change.** Both are expressible today.
What blocks them is the demo's port/replay infrastructure and the re-certification cost.

## 1. PY02-D05 — sum equality through a ghost prefix-sum array

**Postscript (2026-11-30, added during review):** this section is superseded. [mumei #1566](https://github.com/mumei-lang/mumei/pull/1566) (merged after this analysis was written) added native bounded `sum`/`count` spec builtins, and [mumei-demo #398](https://github.com/mumei-lang/mumei-demo/pull/398) already measured the strengthened `ensures: result == sum(k, 0, n, …)` contract on PY02-D05 — no ghost parameter, no signature change, and none of the infrastructure blockers below apply to that path. The ghost prefix-sum construction remains correct as a pre-#1566 technique but should not be adopted.

Mumei has no fold/sum operator in specs. Its documented relational alternative, an atom call in `ensures`,
gives each call a fresh symbol constrained only by the callee's `ensures`. A recursive sum helper therefore
does not give a usable equation. What does work is a **ghost prefix-sum parameter** described by a bounded
`forall` in `requires`:

```mumei
atom overtime_minutes(daily: [i64], n: i64, threshold: i64, acc: [i64]) -> i64
    requires: len(daily) == n && n >= 1 && len(acc) == n + 1 && acc[0] == 0 && forall(k, 0, n, (daily[k] > threshold => acc[k + 1] == acc[k] + daily[k] - threshold) && (daily[k] <= threshold => acc[k + 1] == acc[k]));
    ensures: result == acc[n];
    body: {
        let extra = 0;
        let i = 0;
        while i < n
        invariant: i >= 0 && i <= n && extra == acc[i]
        decreases: n - i
        {
            extra = extra + (if daily[i] > threshold { daily[i] - threshold } else { 0 });
            i = i + 1;
        };
        extra
    }
```

`acc` is uniquely determined by `daily` and `threshold`, so the `requires` is constructible (not vacuous).
`result == acc[n]` is exactly "the sum of minutes beyond the threshold over every day".

| probe | result |
|---|---|
| fixed body above | proven |
| buggy body: loop starts at `i = 1` (skipping the first day, as in the specimen), with invariant `i >= 1 && i <= n && extra == acc[i] - acc[1]` | refuted (`postcondition_violated` on `result == acc[n]`) |
| mutant `let extra = 0` → `1` (the PY02-D05 survivor) | refuted, i.e. **killed** |
| mutant `daily[i] - threshold` → `+ threshold` | refuted (killed) |
| mutant `daily[i] > threshold` → `>=` | proven, i.e. survives; this is the known true-equivalent mutant |

**Gotcha found.** Writing the step as `acc[k + 1] == acc[k] + (if daily[k] > threshold { … } else { 0 })`
inside `forall` panics the verifier: Z3 warns `'if' cannot be used in patterns`, then an internal
`!ast.is_null()` assertion fails. The two-implication form above avoids the panic. That panic is a mumei bug
worth filing separately: it should fail closed with a diagnostic, not panic.

**What blocks adoption here**

**Postscript (2026-11-30, added during review):** the `if`-inside-`forall` panic described above does **not** reproduce on current develop (`f3f4721`, post-[#1559](https://github.com/mumei-lang/mumei/pull/1559)/[#1566](https://github.com/mumei-lang/mumei/pull/1566)) — the same probe verifies with `success`. The panic appears to have been fixed incidentally; do not file upstream without first re-checking on the `ac90609` binary this analysis used, and if it is confirmed fixed, no issue is needed.

- **The signature changes** (`acc: [i64]`), so the port no longer matches the native signature one-to-one.
  - Every native replay driver input needs a derived `acc`.
  - The LLM-arm prompts and the fidelity gate's output-compare text must accept a ghost parameter.
  - The mutation generator would also mutate nothing in `acc`. That part is fine.
- **The `requires` now contains a `forall`.**
  - `port_fidelity.pin_requires` pins each array element, so pinning should still work. This is not verified.
  - The Lean dual-check path for `forall` in `requires` is not evaluated.
- **Full re-certification chain**, as for any case-hash change (see PR #379).

## 2. PY01-D08 — a `Str` model of `subcategory`

Mumei 0.7.1 decides `Str` natively on Z3 strings with `index_of`, `substr`, `len`, `contains` and the others
in `tests/test_str_builtins.mm`. The full requirement, "the part after the first `:`; a label without `:` is
returned unchanged", is directly expressible for **every** n:

```mumei
atom subcategory(label: Str) -> Str
    requires: true;
    ensures: (index_of(label, ":") < 0 => result == label) && (index_of(label, ":") >= 0 => result == substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1));
    body: {
        if index_of(label, ":") >= 0 { substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1) } else { label }
    }
```

| probe | result |
|---|---|
| fixed body above: the suffix after the first `:` (`'p1:p2:p3'` → `'p2:p3'`), and a label without `:` returned unchanged (`'B'` → `'B'`), matching the fixed specimen and the replay driver's oracle | proven |
| buggy body modelling `label.split(":")[1]`: the segment up to the next `:`, and `""` standing in for the `IndexError` | refuted, counterexample `label = "B"`; this exercises only the no-colon branch, but a separate variant that returns `label` there is still refuted on multi-colon input (`'p1:p2:p3'`: `'p2'` vs `'p2:p3'`) |
| mutant `+ 1` → `+ 2` | refuted (killed) |
| mutant `>= 0` → `> 0` | refuted (killed) |
| mutant `- 1` → `- 0` in the `substr` count | proven, i.e. survives; equivalent because `substr` clamps the count at the end of the string |

This removes the n ≥ 3 blind spot that the current `[i64]`-parts abstraction has. It would also make the
discarded `n >= 2` mistake from PR #379 impossible to state.

**What blocks adoption here**

- **The demo infrastructure is integer-only.**
  - `run_native_replay.PARAM_RE` and `port_fidelity.atom_params` accept only `[i64] | i64 | bool`.
  - `port_fidelity.mm_literal` has no string literal.
  - The witness parser converts only integers and bools.
  - The Python replay driver builds labels from integer parts.
  - Each of these needs `Str` support first. The new boundary-replay guard has the same restriction.
- **The buggy port needs a modelling decision.** Python raises `IndexError` for a label without `:`, and
  `Str` has no exception channel. Two options:
  - a `Parsed`-style struct result, which changes the result shape;
  - `requires` excluding the crash input, which hides the defect.
- **Lean dual check for `Str` contracts** was not evaluated. The mumei-lean translator handles some string
  forms, but this case has not been run through it.
- **Full re-certification chain**, as for any case-hash change.

## 3. Recommendation

| item | language feature needed | demo work needed | suggested order |
|---|---|---|---|
| PY02-D05 sum equality | none (ghost prefix array + `forall`) | ghost-parameter support in replay, prompts and the fidelity gate; full re-certification | 2 |
| PY01-D08 string model | none (`Str` builtins) | `Str` parameters and literals in `port_fidelity`, native replay, the witness parser and the boundary guard; a buggy-crash modelling decision; full re-certification | 3 |
| mumei: `if` inside `forall` panics | bug fix (fail closed) | none | 1 (file upstream) |

The four category-B gaps in `2026-11-30-cross-language-survivor-classification.md` need neither feature. They
are cheaper than either item here.

## 4. Limitations

- **The probes were run once.** They were not committed as fixtures, and they were checked with Z3 only.
- **Kill/survive results cover the handful of mutants listed, not the full mutation generator.**
