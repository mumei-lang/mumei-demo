# Array parameter modeling in machine TV: cost/risk re-evaluation

Date: 2026-11-30 (analysis run 2026-11-29 JST). Re-evaluates the array-parameter coverage exclusion recorded in `docs/BENCHMARKS.md` ("Coverage-actionable remainder") now that the Wave 4 independent-semantics core is nearly complete upstream (mumei develop `ac906095`: ALU/logical/inc-dec/cmp/test forms, setcc flag consumption, immediate forms, and — critically — `movq` memory store-load roundtrip forms proved against independently written references).

## 1. Concrete shape of the three `unsupported_signature` cases

Extracted from the committed benchmark ports:

| case | signature | array use in body |
|---|---|---|
| `GO01-D04` `itemHandler` | `(parts: [i64], n: i64, sku: i64, has_sku: bool) -> i64`, requires `len(parts) == n && n >= 3` | **none — the array parameter is dead**: body is `if has_sku { sku } else { 0 }` |
| `PY01-D08` `subcategory` | `(parts: [i64], n: i64, label: i64) -> i64`, requires `len(parts) == n && n >= 1` | one constant-index read `parts[1]` |
| `PY02-D04` `parse_row` | `(row: [i64], n: i64) -> Parsed`, requires `len(row) == n && n >= 0` | one constant-index read `row[3]` |

All three are **read-only, constant-index or dead** uses. None has symbolic indexing, element writes, or iteration over the array. This is the cheapest possible subset of array-parameter modeling — a materially different cost profile from "array parameters" in general.

## 2. What the Wave 4 core completion changes

The original cost/risk assessment ("the input domain would become memory-shaped — the deepest change available to the validator") predates the independent-semantics program. Three upstream developments shrink the risk surface:

1. **Memory roundtrip forms are now proved**: `movq` store→load over red-zone frame slots — same-slot roundtrip, distinct-slot non-aliasing, last-write-wins overwrite ordering — each against an architectural reference written without any of the lifter's array machinery. The exact lemmas a caller-memory model depends on (separation, overwrite ordering) now have independent proof evidence rather than being trusted lifter internals.
2. **Frame memory is already inside the comparison profile**: the shared IR encoder models alloca/GEP/store/load over Z3 arrays with in-bounds definedness obligations, and accepted cases already exercise it. Array parameters do not introduce Z3 array theory to the validator — they extend where initial memory comes from.
3. The honestly recorded exclusions upstream mark exactly what array parameters would add: "addressing beyond simple `(%rsp)`-relative slots" and "incoming/outgoing argument memory conventions stay unproved". The gap is bounded and named, not open-ended.

## 3. Design options and false-acceptance risk

**Option A — dead-parameter subset only (`GO01-D04`)**: admit array parameters the body never reads. Requires proving the machine side never dereferences the pointer input. For straight-line bodies this is a taint check over lifted memory-read addresses. Cheapest slice but covers only 1 of 3 cases, and the non-dereference proof is itself a new validator-core obligation — the BENCHMARKS.md note that "even the cheapest subset still must prove the parameter is genuinely untouched" stands.

**Option B — read-only constant-index subset (all three cases)**: initial machine memory at the array region is symbolic input; the pointer parameter is bound to the source array's base with element stride 8; constant-index source reads `parts[k]` correspond to machine `select(mem, base + 8*k)`. Key risk analysis:

- **No array-theory quantifiers needed**: constant indices mean plain `select` terms, the same machinery frame memory already uses. This is the crucial cost insight — the general array-modeling problem (symbolic indexing, writes, length abstraction) does need heavy array reasoning, but this subset does not.
- **Equivalence needs no bounds reasoning**: machine TV compares machine code against the IR encoding on the *same* inputs — it does not re-verify the contract. Both sides must simply read the same logical cell. For these three cases even the definedness question is vacuous: every read is guarded (`parts[1]` only under `n >= 2`, `row[3]` only under `n >= 4`), so executed reads are in-bounds by the requires clause and no out-of-bounds memory semantics ever enters the comparison. The length abstraction that makes general array reasoning hard belongs to the source-verification lane, not the TV comparison.
- **Aliasing/separation is the one real false-acceptance risk**: the machine memory is one flat Z3 array; a callee-frame write must provably not overlap the input array region, or the comparison is unsound. Mitigations: (a) architecturally, caller memory cannot alias a callee frame that does not exist yet at call time — separation is a sound runtime fact, but it must be stated as an explicit modeling assumption in the evidence record, not silently baked in; (b) in these bodies the array region is write-free, so interference reduces to the proved frame-slot non-aliasing lemmas; (c) the independent-semantics harness is exactly the right place to prove the new memory forms (pointer-plus-constant-offset addressing) before admission, extending the existing roundtrip proof family — this converts the largest validator-core risk into the same evidence shape the Wave 4 program already produces.
- **Residual risk — implementation wiring, not semantics**: binding the correct machine register (SysV argument position shifts when a hidden `sret` pointer or aggregate results are present) is the kind of mistake that produces wrong verdicts either way; the existing positive/negative control discipline in the benchmark plus the exact-tuple stability pins merged in #374 catch systematic wiring errors on first run.

**Option C — general array modeling (symbolic indices, writes, arbitrary length)**: not needed by any benchmark case. Brings quantified array reasoning, write-frame reasoning, and the solver-load regression risk the original assessment feared. Remains correctly deferred.

## 4. Solver load estimate

The three bodies are small (one conditional, one memory read at most). Constant-index memory selects are quantifier-free array-theory terms of the same shape frame-memory cases already discharge within budget today. No nonlinear arithmetic appears in these bodies — the three existing inconclusive cases (`PY02-D08`, `RS03-D03`, `TS02-D05`) are multiplication/magic-division problems **orthogonal** to memory modeling, and nothing in this subset adds nonlinear reasoning. Expected solver cost: comparable to currently accepted frame-memory cases; regression risk to already-accepted cases is low because admission is signature-gated — non-array signatures never enter the new path.

## 5. Delta against the existing BENCHMARKS.md assessment

The existing analysis remains accurate in what it records; this re-evaluation updates three premises:

1. "Unbounded `len` forces array-theory reasoning that raises solver load" — true for general modeling but **not for the constant-index read-only subset that covers all three actual cases**; quantifier-free selects suffice because TV equivalence needs no bounds reasoning (section 3).
2. "An aliasing or region-separation mistake produces false acceptance at the verification core layer" — still true, but the mitigation path now exists: the independent-semantics program has the exact proof infrastructure (and precedent: frame-slot roundtrips) to pin the new memory forms before admission. The risk is unchanged in nature but now has a demonstrated reduction mechanism.
3. "Implementing it would likely accept all three" — confirmed by the body shapes; `GO01-D04` does not even need memory modeling of contents, only non-dereference.

Upstream context note: the mumei develop branch (`ac906095` and ancestors `#1526`-`#1534`) holds the independent-semantics work; the pinned consumer revision (`9a1ab6b4`, v0.7.1) predates it, so implementation would land upstream first and reach consumers through the normal pin-alignment process.

## 6. Conclusion and recommended minimal slice

**Recommend implementing Option B, sequenced behind independent-semantics proofs of the new memory forms.** Minimal slice design:

1. *Upstream first (mumei repo)*: extend the independent-semantics pilot to pointer-plus-constant-offset memory forms (the exact addressing shape `movq 8(%rdi), %rax` etc.) — same proof style as the merged frame-slot roundtrips.
2. *Validator core*: admit read-only array parameters whose uses are constant-index loads; model initial memory at the array region as symbolic input; state the separation assumption explicitly in the object-acceptance evidence record. Element writes, symbolic indexing and array results stay outside the profile with the same fail-closed `unsupported_signature` outcome.
3. *Evidence*: the benchmark's three cases become the acceptance tests — expected outcome fixed accepted +3 (coverage-reachable ratio 53/60 → 56/60, 93.3%), zero change on all other cases enforced by the exact-tuple stability pins (#374), which is precisely the regression-detection infrastructure this ordering benefits from.
4. *Sequencing*: do not start before the Wave 4 memory-form extension lands upstream; the pinning harness means any accidental verdict drift on the other 68 cases fails CI immediately.

Estimated coverage gain: +3 fixed acceptances (the full array-parameter remainder) for a bounded validator-core change with the largest semantic risk convertible into independently-proved evidence. The main cost is validator-core implementation care, not solver load.
