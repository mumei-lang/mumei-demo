# Real migration candidate selection for the first golden path

Date: 2026-12-03
Parent roadmap: https://github.com/mumei-lang/mumei/issues/1651
Execution issue: https://github.com/mumei-lang/mumei-demo/issues/471

## Decision

Select `dateutil.tz._tzfile._CalendarOffset._ymd2ord` as the first real-source migration candidate.

The selected candidate is small, but it is real production arithmetic rather than a synthetic fixture. It is a pure proleptic-Gregorian date calculation used by POSIX-style DST transition rules, has boundary-heavy integer behavior, and is close enough to the backend/business-logic vertical to exercise the intended golden path without first solving object graphs, Unicode/string parsing, mappings, exceptions, or structured return types. It also exposes the exact adoption gaps the roadmap needs to solve: missing host annotations, weak generated `true/true` contracts, hidden caller assumptions, and the difference between a verified `.mm` artifact and host semantic equivalence.

`packaging.utils.parse_wheel_filename` is the best second candidate. It has a much richer public specification and higher user-facing value, but its tuple/newtype/frozenset return structure and string/regex semantics make it a poor first completion target. It should follow once the first vertical slice has established requirement traceability, non-vacuous contract review, and honest evidence boundaries.

## Evidence inputs

This analysis uses:

- the pinned five-repository measurements in `docs/ADOPTION_EVIDENCE.md`;
- the migration review guidance in `templates/payment-ledger-starter/MIGRATION_REVIEW.md`;
- a deterministic no-LLM confirmation audit of `dateutil` commit `a78cbd81d5d03b5f126eb36edb92bca78972c804`, file `src/dateutil/tz/_tzfile.py` (`sha256: 110e22545b66375a8c15365f7a388cefd69a1d3a89322926d3fd52adfe52ba7c`), run locally with:
  - `mumei-agent` commit `ee3620bc8d53543012acd652b7f750596f30ac1a`
  - `mumei` commit `addc323d7ab5f6eecbd1754588945db96d2240c2`
  - `LLM_API_KEY=` and `OPENAI_API_KEY=` empty
  - `--fail-on never --auto-migrate --migration-execution-output`

The confirmation audit was a focused single-file rerun, not a replacement for the pinned five-repository measurement set. It generated four migration hints and three migration execution candidates because `_ymd2ord` appeared both as an unqualified duplicate hint and as `_CalendarOffset._ymd2ord`; the execution candidate selection records that the duplicate resolved to the same definition. All three execution candidates were `blocked`, with zero candidate-level operational errors.

For `_CalendarOffset._ymd2ord`, the generated evidence was:

```text
execution_state: blocked
review_required: true
evidence_blockers:
  - generated skeleton has weak true/true contracts
  - generated skeleton types do not faithfully represent host types:
    unannotated parameters [year, month, day]; unannotated return type
extracted requires: [true]
extracted ensures:  [true]
verification: success / contract_proved=true for the generated artifact
```

That verification success is important but weak evidence: the generated artifact says almost nothing about the host function. It must not be represented as migration approval, host semantic-equivalence proof, or contract-quality evidence.

## Candidate comparison

| Candidate | Real-world value | Tractability now | Main blockers | Selection outcome |
|---|---:|---:|---|---|
| `packaging.DependencyGroupResolver._resolve` | high | low | recursion, cache/state, object graph, `tuple[Requirement, ...]` | defer |
| `packaging._lookup_environment` | medium | low-medium | `Mapping`, union values, EAFP/`KeyError` semantics | defer; useful later for mapping boundary design |
| `packaging.parse_wheel_filename` | high | medium-low | structured tuple/newtype/frozenset return, regex/string parsing, exception taxonomy | second candidate |
| `requests.LookupDict.__getattr__` | low-medium | medium | generic type variable, attribute/dictionary semantics; too small to exercise specification discovery | reject for first golden path |
| `click.ProgressBar.format_progress_line` | medium | low-medium | formatter state, method dispatch, optional values, string interpolation | defer |
| `urllib3` candidates | n/a | n/a | no migration candidates in measured audit | excluded |
| `dateutil._find_trans` | high | low | datetime/timestamp state, bisect invariants, transition tables, fold semantics | defer |
| `dateutil.tzfile` local `get_abbr` | medium-high | low | nested closure/cache, byte-string slicing, malformed-input contract uncertain | defer; useful later for Adequacy review |
| `dateutil._CalendarOffset._ymd2ord` | medium-high | high | missing annotations, hidden precondition, weak generated contract | **select** |

The payment fixture remains useful as a controlled consumer CI template, but it is intentionally simple and contains a planted defect. It is not a substitute for a real-source migration candidate.

## Selected candidate: source behavior

At the pinned dateutil commit, `_CalendarOffset._ymd2ord` is:

```python
@classmethod
def _ymd2ord(cls, year, month, day):
    return (
        _post_epoch_days_before_year(year)
        + cls._DAYS_BEFORE_MONTH[month]
        + (month > 2 and calendar.isleap(year))
        + day
        - 1
    )
```

`_post_epoch_days_before_year(year)` returns the number of days between `1970-01-01` and `year-01-01` using proleptic Gregorian leap-year rules. The composed function therefore returns a zero-based epoch-day ordinal. Boundary examples observed from the host implementation:

| Input | Result |
|---|---:|
| `(1970, 1, 1)` | `0` |
| `(1970, 1, 2)` | `1` |
| `(1970, 2, 1)` | `31` |
| `(1970, 3, 1)` | `59` |
| `(1972, 2, 29)` | `789` |
| `(1972, 3, 1)` | `790` |
| `(1969, 12, 31)` | `-1` |

The constructor validates `1 <= m <= 12`, `1 <= w <= 5`, and `0 <= d <= 6`, but `_ymd2ord` itself is a private classmethod and does not validate `month` or `day`. The audit counterexample shape (`month=-1`) is therefore not automatically a host defect. It is a specification-discovery result: the implementation relies on caller/domain discipline that is currently implicit.

## Atomic requirement decomposition

The statuses below are the intended input to the first requirement-traceability artifact. They are review classifications, not approval of a silent contract change. `unformalized` means that the current generated contract has no clause expressing the requirement; it does not mean the requirement is impossible to formalize. R4-R8 are the primary formalization targets for the reviewed `.mm` slice.

| ID | Atomic requirement | Initial status | Evidence / review note |
|---|---|---|---|
| R1 | `year`, `month`, and `day` are integer-like values in the intended host domain | `assumed` | unannotated host signature; reviewer must supply or confirm the type mapping |
| R2 | `month` is in `1..12` | `needs_review` | constructor enforces month for normal construction, but the private classmethod does not; formalizing as `requires` is a modeling decision |
| R3 | `day` is a valid day in the given `year`/`month` | `needs_review` | not enforced locally; current callers pass `1` or a calculated valid day, but this is not yet evidence of a general contract |
| R4 | output is the zero-based epoch-day ordinal for valid Gregorian dates | `unformalized` | directly expressed by composition and boundary examples |
| R5 | leap years follow divisibility by 4, except century years unless divisible by 400 | `unformalized` | delegated to `calendar.isleap`; the `.mm` model needs an explicit equivalent or an explicitly modeled boundary |
| R6 | February 29 contributes only when `month > 2` in a leap year | `unformalized` | direct arithmetic branch semantics |
| R7 | adjacent valid dates differ by one epoch day | `unformalized` | strong non-vacuity property; must be tested across month/year/leap boundaries |
| R8 | the function is pure within the intended model: no I/O, mutation, clock dependence, or hidden state | `unformalized` | source inspection; `calendar.isleap` is deterministic |
| R9 | behavior for invalid month/day combinations is specified | `unformalized` | current Python behavior may index the constant tuple incorrectly or extrapolate invalid dates; do not silently strengthen |
| R10 | boolean inputs are excluded or intentionally accepted as integers | `unformalized` | Python `bool` is an `int` subclass; this is a host-language edge that a Mumei integer model may not represent |
| R11 | negative years and years outside `datetime` range are either supported epoch arithmetic or outside the contract | `needs_review` | arithmetic supports some negative/pre-epoch values, but host use is inside TZ rule years; range needs review |

## Specification-refinement opportunities

This candidate is valuable precisely because the first extracted contract is weak. The refinement loop should make the following decisions explicit:

1. **Caller-assumption formalization.** The current audit sees an index/bounds risk because `month` is unconstrained. Treating this as a defect would be premature; treating it as nothing would lose information. The correct output is a specification decision: either formalize `1 <= month <= 12` as a precondition, or document why the function accepts a wider domain.
2. **Adequacy review.** Mathematical verification can prove the arithmetic contract once the domain is fixed, but it cannot decide whether that domain is the business/domain-intended domain. Human review or source-of-truth documentation is required for day validity, year range, and private-method caller discipline.
3. **Non-vacuity.** A contract containing only `requires: true` and `ensures: true` is not acceptable for adoption. At minimum, the refined contract must include epoch boundary examples, leap-year behavior, monotonicity/adjacency, and explicit domain preconditions.
4. **Revision evidence.** If the adopted contract adds `month`/`day` constraints that the host function does not enforce locally, the diff must record that these are caller assumptions or modeling choices, not observed host enforcement.

## Blocker decomposition

### Agent extraction blockers

- Parameters and return type are unannotated, so the generated skeleton cannot faithfully represent host types.
- The generated skeleton is weak `true/true`; extraction did not recover the arithmetic meaning.
- The duplicate unqualified/qualified `_ymd2ord` hint shows that candidate identity and deduplication need explicit provenance before downstream automation can rely on function names alone.
- The audit supplies a counterexample-shaped input (`month=-1`), but distinguishing whether it is a host defect, an implicit caller assumption, or an out-of-contract input requires human/domain review. This distinction needs evidence-tiering and traceability support.

### Mumei language/type-mapping blockers

- The immediate integer arithmetic is representable, but leap-year logic must be expressed precisely rather than approximated.
- Python's arbitrary-precision integers do not map automatically to bounded machine integers. Overflow/width semantics must either be outside the accepted profile or explicitly bounded.
- Python `bool` being an `int` subclass is not naturally represented in the target integer type and should remain outside the initial contract unless deliberately modeled.
- Tuple indexing on `_DAYS_BEFORE_MONTH` should not be reproduced as a memory-safety property; the meaningful contract is the valid-month domain.

### Contract-quality blockers

- `requires: true` / `ensures: true` must be rejected as adoption evidence.
- The correct contract needs both domain preconditions and behavioral postconditions. Examples alone are not enough; monotonicity and leap-year properties should be included.
- Contract weakening to make proof pass is prohibited. If a clause is omitted because the host domain is uncertain, it must be marked `unformalized` or `needs_review`, not silently dropped.

### Semantic-equivalence blockers

- Verifying the `.mm` artifact proves the artifact's contract, not the Python host implementation.
- A body port or manually written `.mm` reference implementation can be compared against host behavior only through a finite observation set unless a stronger translation-validation relation is implemented.
- Evidence must distinguish:
  - extracted contract correctness,
  - generated/reference `.mm` verification,
  - finite host/native replay observations,
  - assumed source-to-model correspondence,
  - unsupported host semantic equivalence.

### Runtime/native profile blockers

- The first golden path should not claim Machine-TV coverage for this migration. The initial target is source/specification verification plus evidence-pack production and consumer re-checking.
- A native `.mm` implementation can be built and translation-validated within the Mumei-native profile later, but the Python-host ↔ `.mm` edge remains separate and must not be collapsed into native object-code validation.

## Non-vacuity and mutation-control plan

The first implementation slice should include at least these positive and boundary observations:

- epoch boundary: `1970-01-01 -> 0`, `1969-12-31 -> -1`
- ordinary month rollover: `1970-02-01 -> 31`, `1970-03-01 -> 59`
- leap boundary: `1972-02-29 -> 789`, `1972-03-01 -> 790`
- non-leap year contrast around February/March
- century leap rules: 1900 not leap, 2000 leap
- adjacent-date difference of one across month and year boundaries

Mutation controls should detect at least:

- removing the final `- 1` day adjustment;
- indexing the month table with an off-by-one shift;
- adding leap-day correction unconditionally;
- using `month >= 2` instead of `month > 2` for the leap correction;
- implementing divisibility-by-4 without the century exceptions;
- treating the epoch as `1970-01-02` or otherwise shifting the base date;
- dropping the valid-month precondition while still claiming the same contract domain.

## Recommended implementation sequence

1. **Requirement traceability fixture.** Encode R1-R11 in the first requirement-traceability artifact. Every requirement must be `formalized`, `unformalized`, `rejected`, `assumed`, or `needs_review`; silent omission is failure.
2. **Human-reviewed contract slice.** Write a repository-owned `.mm` contract/reference implementation for the epoch-day calculation. Use explicit preconditions for the reviewed domain and non-vacuous postconditions/properties. Do not copy the generated weak skeleton.
3. **Finite host correspondence probe.** Compare host Python behavior and the `.mm` model on the boundary matrix above. Label this as finite observation evidence, not semantic equivalence proof.
4. **Evidence-pack integration.** Carry the generated weak artifact, the reviewed `.mm` diff, requirement statuses, verification result, host-correspondence observations, and explicit `not host semantic-equivalence proof` boundary into the consumer evidence pack.
5. **Consumer re-check.** The consumer verifies artifact integrity and reruns what can be independently rerun. Anything not independently established must appear as `assumed`, `unsupported`, or `not_established` rather than passively green.
6. **Second candidate preparation.** Use the same traceability schema on `packaging.parse_wheel_filename`, where structured returns and string parsing will exercise the next level of extraction/type fidelity.

## Acceptance criteria for the follow-up implementation issue

The implementation issue spawned from this analysis should be considered complete only when:

- `_CalendarOffset._ymd2ord` has a reviewed, non-vacuous `.mm` contract/reference slice;
- every atomic requirement R1-R11 is explicitly classified, with rationale for `needs_review`/`unformalized` items;
- the adopted contract records whether `month`/`day` constraints are caller assumptions, host enforcement, or deliberate refinement;
- generated weak `true/true` output is retained only as provenance and is not adopted as evidence of correctness;
- boundary and mutation controls pass, or any gap is documented as outside the accepted profile;
- the evidence pack states precisely which edges are verified, finite observations, assumed, unsupported, or not established;
- no artifact, README, report, or consumer output claims host semantic-equivalence proof.

## Explicit non-goals for the first slice

- fixing upstream dateutil or reporting the implicit precondition as an upstream defect;
- solving arbitrary Python type fidelity;
- modeling all of `_find_trans` or DST transition semantics;
- expanding Machine-TV array/memory support;
- treating finite behavioral observations as proof of semantic equivalence;
- turning the weak generated skeleton into an accepted artifact merely because it verifies.
