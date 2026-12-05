# TS03-D09 vacuity convergence analysis — why all three runs proved both ports

Status: analysis only — no implementation, no corpus design (the corpus-expansion lane
belongs to the generation-machinery owner). Evidence class: candidate bytes and prompt
bytes quoted here are real generation artifacts from role G's workspace (producer pin
`f390ef8edc34aa982ebf5492b61465005f4376f5`); reference port text is a measurement input.
This document never claims correctness, adequacy, approval, resolution, detection, or
semantic-equivalence evidence.

## The outcome

All three runs of TS03-D09 (`applyDiscount`) classified vacuity-guarded: buggy proven +
fixed proven. The vacuity guard fired exactly as designed — the question this document
answers is *why the candidates converged to a spec shape that structurally cannot
distinguish the ports*.

## The defect and the reference contract

Fixed body: rejects out-of-range `percent` (`ok: false` when
`!(percent >= 0 && percent <= 100)`), otherwise computes `amount - amount * percent / 100`.
Buggy body: computes the same value **unconditionally** — the missing input validation is
the planted defect.

The reference port contract has `requires: amount >= 0` only. Crucially, the reference
ensures never *prohibits* accepting out-of-range input: it only demands `result.ok` when
percent is valid, plus exactness of the computed value under modulo/precision guards.
Accepting invalid input is simply never forbidden. That is why iteration-1 measured
`buggy_outcome: proven` on the reference spec — TS03-D09 is the false-acceptance training
specimen: the reference contract itself is too weak to catch the bug.

## Why the candidates converge: three independent structural forces

The three candidate runs (quoted from workspace bytes):

- run1 requires `amount >= 0 && percent >= 0 && percent <= 100 && (percent == 0 || amount <= 9223372036854775807 / percent)`
- run2 requires `(amount >= 0) && (percent >= 0) && (percent <= 100) && ((percent == 0) || (amount <= 9223372036854775807 / percent))`
- run3 requires `(amount >= 0 && percent >= 0 && percent <= 100 && (amount == 0 || percent <= 9223372036854775807 / amount))`

All three keep the percent bounds in requires, and all three put exactness
(`result.value == amount - amount * percent / 100`) in ensures — in-domain. Within the
requires domain the two bodies are *literally identical*, so every such candidate is
proven on both ports. The convergence has three independent causes:

### 1. The benchmark metadata requires already embeds the validation bounds

The case metadata given to the blind generator carries
`"requires": "amount >= 0 && percent >= 0 && percent <= 100"` — stricter than the port's
own requires (`amount >= 0`). The defect is therefore **requires-shielded at the input
layer**: the region where the bug is observable (out-of-range percent) is outside the
contract domain as presented to generation. Any candidate that preserves these requires
cannot even express observations about the defective region.

### 2. The strengthening principles forbid the only detecting move

The policy's strengthening principles (quoted verbatim from the prompt bytes):

> tighten underspecified outputs with exact-result equalities; conjoin boundary
> exclusions for overflow-adjacent arithmetic; require explicit failure conditions for
> degenerate inputs; never weaken any existing conjunct

Detecting this defect requires the out-of-range region to be *in-domain* with a negative
obligation (`!(percent in 0..100) => !result.ok` style). But the region is excluded by a
requires conjunct, and **"never weaken any existing conjunct" structurally prohibits
removing it**. The one motion that could expose the defect is the one motion the policy
forbids. This is not an LLM failure — it is a policy-level deadlock: under
`iteration2-generation-policy-v0-uniform-blind`, requires-shielded defects are
undetectable *in principle*, regardless of model quality or sampling count.

### 3. Requires-narrowing is the zero-risk blind direction, so sampling converges there

Under uniform blindness the generator cannot know which constraints the implementation
satisfies. Adding ensures obligations risks contradicting the unknown implementation;
narrowing requires can never contradict anything (it only shrinks the domain). The
overflow-guard conjuncts in all three runs (`amount <= i64::MAX / percent` variants) are
exactly the "boundary exclusions for overflow-adjacent arithmetic" principle applied —
the riskless strengthening the principles explicitly encourage. Meanwhile "require
explicit failure conditions for degenerate inputs" did not produce a negative obligation
for out-of-range percent, plausibly because out-of-range is not a "degenerate input"
(zero/empty) in the principle's evident sense, and because the metadata already presents
validity as a *precondition* — copying the presented shape is the path of least
resistance for a blind sampler. Per-run variance is nearly zero here: the principles
leave no productive direction to explore, so all runs collapse onto the same shape.

## Implications for false-acceptance resolution of training specimens

D1. **Requires-shielded defects are a distinct resolution class.** Strengthening-by-
construction, as currently principled, can only tighten in-domain obligations. A defect
whose observable behavior lives outside the requires domain is unreachable by this class
of move. The resolution of TS03-D09-like specimens is not "sample more" or "better model"
— it is a contract-design decision: validation belongs in ensures as a rejection
obligation, not in requires as a domain exclusion. That is a human/specification decision
lane, never something the blind generator can infer.

D2. **The "never weaken any existing conjunct" principle trades recall for safety.**
It is correct as a blind-safety default (weakening requires can contradict implementations
in the widened region — see the over-strengthening analysis for regression rows caused by
exactly that). But it has a cost that is now measured: requires-embedded validation makes
false acceptance unresolvable. Any future policy revision that permits requires
restructuring must pair it with a compensating rule — e.g. permit moving a validity
conjunct from requires into a rejection obligation in ensures as a *meaning-preserving
re-expression*, while continuing to forbid unconstrained weakening. Whether such a
re-expression rule can be machine-checked for blindness safety is an open design question,
not answered here.

D3. **Vacuity-guarded is the correct terminal state for this specimen under v0.**
The measurement chain behaved exactly as designed: the spec shapes generated are
satisfiable by both ports, the guard detects the non-discrimination, and the row does not
become false positive evidence. The design implication is that false-acceptance specimen
resolution should be tracked as a policy/corpus decision lane with human involvement,
not as a generation-quality gap.

D4. **What a detecting candidate would have to look like** (illustrative, never a
proposal to hand-write candidates): requires `amount >= 0` (matching the port),
ensures including `!(percent >= 0 && percent <= 100) => !result.ok`. This is a domain
*redesign*, reinforcing D1 — the detecting shape is unreachable by strengthening the
presented contract, only by restructuring it.

## Boundary

This analysis reads real generation artifacts but performs no measurement re-execution
and no verification. The claims above are structural (textual/logical comparison of
contract shapes and body text); where solver behavior is concerned they are hypotheses,
labeled as such in the companion over-strengthening analysis. Corpus expansion design is
explicitly out of scope (separate lane).
