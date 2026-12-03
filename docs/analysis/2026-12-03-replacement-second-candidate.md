# Replacement second migration candidate selection

Date: 2026-12-03
Parent roadmap: https://github.com/mumei-lang/mumei/issues/1651
Execution issue: https://github.com/mumei-lang/mumei-demo/issues/487
Negative-control input: `parse_wheel_filename` no-go, `docs/analysis/2026-12-03-parse-wheel-filename-candidate.md`.

## Decision

**Go: select `dateutil.easter.easter`, restricted to the method-3
(`EASTER_WESTERN`) arithmetic core, as the replacement second real
migration candidate.**

The narrowest honest subdomain is the month/day integer computation: two
pure integer atoms over `year in [1583, 4099]` with the method fixed to
WESTERN. Everything outside that core — the `datetime.date` object
construction, the other two methods, the `ValueError` rejection of
out-of-range methods — stays outside the slice and is recorded as
deliberate refinement or out-of-scope, never as ported behavior.

## Why this candidate, in evidence terms

The host source is pinned at `dateutil` commit
`a78cbd81d5d03b5f126eb36edb92bca78972c804` (the same revision the
first-candidate confirmation audit used), file `src/dateutil/easter.py`,
sha256 `45493f50cebe09265c9e9e5fc62c73b8ab44f009a644880ccbbc8a22de4d9ccb`.
The method-3 core is:

```python
g = y % 19
c = y // 100
h = (c - c//4 - (8*c + 13)//25 + 19*g + 15) % 30
i = h - (h//28)*(1 - (h//28)*(29//(h + 1))*((21 - g)//11))
j = (y + y//4 + i + 2 - c + c//4) % 7
p = i - j
d = 1 + (p + 27 + (p + 6)//40) % 31
m = 3 + (p + 26)//30
```

Executable-behavior inventory:

- **Pure integer arithmetic** — multiplication, addition, subtraction,
  floored division and floored modulo only. No strings, no regex, no
  objects until the final `datetime.date(...)` construction, no
  recursion, no I/O, no hidden state.
- **Boundary-dense** — golden-number, century and epact corrections with
  divisors 19/100/25/28/29/11/7/40/31/30; the `(p+6)//40` term flips the
  March/April boundary; leap-year correction `y//4`; the h-expression
  carries the `(h//28)` conditional structure through arithmetic rather
  than branches, which is exactly the kind of requirement a contract
  reviewer must not lose.
- **Documented validity domain** — the docstring states method 3 is
  valid in years 1583 to 4099; the host does not enforce this range,
  which is a clean caller-assumption vs host-enforcement example of the
  same shape as the first candidate's month/day discipline.

Requirement-extraction difficulty is low and honest: every clause of the
algorithm is an integer relation, the docstring documents the epact/golden
number naming, and independent references (the algorithm is the published
Meeus/Jones/Butcher family) exist for consumer re-check cross-validation.

## Division/modulo semantics — the evidence-honest center of this slice

Python `%` and `//` are floored; Mumei's integer division is truncated
(characterized in mumei division-semantics work). For **non-negative
operands the two coincide**, and this is why the year domain must be
restricted: for `year in [1583, 4099]` every operand of every `%`/`//`
in the core is non-negative — `h`'s inner expression is positive for
`c >= 15` (`c - c//4 - (8c+13)//25 + 19g + 15 >= 22` at `c=15` and grows),
`g in [0,18]`, `(21 - g) in [3,21]`, `p + 6 in [0, 62]` even counting the
`p` floor of -6. The slice therefore requires an explicit, testable
requirement that operands stay non-negative in-domain — and the
pre-1583 divergence is not a defect to fix but a documented domain
decision. This is the candidate's distinctive evidence value: the
first candidate (ymd2ord) exercised almost no division; this one is
division-saturated, so the floored/truncated equivalence boundary is
exercised directly instead of assumed.

## Comparison matrix

| Candidate | Real-world value | Tractability now | Honest-port risk | Mutation-control usefulness | Consumer re-check feasibility | Outcome |
|---|---:|---:|---|---|---|---|
| `dateutil.easter.easter` (method-3 core) | medium-high | high | low: only the floored/truncated boundary, explicitly containable in-domain | high: divisor/operator/constant mutations all observable | high: independent published algorithm + host oracle for sampled years | **select** |
| `packaging._lookup_environment` arithmetic fragments | medium | low | high: `Mapping`, union values, EAFP/`KeyError` dominate; arithmetic fragments are trivial bookkeeping | low | low | reject — port would be mostly vacuous |
| `packaging.DependencyGroupResolver._resolve` | high | low | high: recursion, cache/state, object graph, tuple return | n/a | n/a | defer |
| `click.ProgressBar.format_progress_line` | medium | low | high: formatter state, method dispatch, string interpolation | n/a | n/a | reject — string/state dominated |
| `urllib3` `Retry` backoff arithmetic | low-medium | low | high: float arithmetic and object state; backoff values are floats by design | medium | medium | reject — float semantics unsupported |
| `dateutil._find_trans` | high | low | high: datetime/timestamp state, bisect invariants, fold semantics | n/a | n/a | defer |
| `dateutil.tzfile` `get_abbr` | medium-high | low | high: byte-string slicing, nested closure/cache | n/a | n/a | defer |
| `requests` corpus functions | low | low | n/a: no migration candidates in measured audit | n/a | n/a | excluded |

`packaging._lookup_environment` deserves the explicit rejection note: its
arithmetic content is small enough that a port would produce a verified
artifact attesting to almost nothing — exactly the vacuous-acceptance
shape the issue forbids.

## Host-enforcement vs caller-assumption split (initial, for the next slice)

- Host-enforced: `method` must be in `{1, 2, 3}` (`ValueError` otherwise)
  — outside the slice, since the slice fixes method to 3; recorded as a
  deliberate refinement of the host contract.
- Caller-assumed: year is an integer in the valid range; the host
  docstring documents 1583-4099 for method 3 but nothing enforces it.
  Formalizing `year in [1583, 4099]` as a `requires` clause is a modeling
  decision to be surfaced for review, same posture as the first
  candidate's R2/R3.
- Host-faithfulness note: `datetime.date(int(y), int(m), int(d))` applies
  `int()` coercion, an implicit rejection of non-integral inputs the
  slice does not model.

## Type fidelity risks

Small and enumerable: `datetime.date` object construction is out of
scope (the slice ends at the `(m, d)` integers); the method parameter is
fixed; negative/pre-1583 years are out of domain. The `m`/`d` outputs
are genuine integers in both languages — no placeholder type is needed,
unlike the `parse_wheel_filename` `-> i64` tell.

## Mutation-control usefulness

High. The constants 19/15/8/13/25/28/29/21/11/2/27/6/40/31/3/26/30 and
every `//`/`%` operator choice are individually observable: swapping any
divisor, flipping a sign, or off-by-one-ing a constant shifts the output
for a positive fraction of years in-domain, and the boundary behaviors
(March 22 / April 25 extremes, century transitions, `h=28/29` epact
edges) give targeted rather than random sensitivity. A mutation matrix
here is meaningful evidence, not theater.

## Consumer re-check feasibility

High: the algorithm is published in independent references (the Meeus
family, the Calendar FAQ cited in the host docstring itself), so a
consumer harness can implement the arithmetic independently rather than
re-deriving it from the producer artifact — the same
two-independent-implementations pattern the ymd2ord consumer re-check
used, with the added luxury that the reference is a published algorithm
rather than a reimplementation. Python host oracle checks on sampled
years remain a finite-observation supplement, honestly labeled.

## Go/no-go conclusion

**Go.** The honest subdomain is exactly as scoped above; the remaining
steps (requirement decomposition R-list, generated-artifact provenance,
mutation controls, consumer re-check) follow the first golden path's
pattern and are the next issue's work. No implementation is in this
slice, per the issue scope.

## What this slice deliberately did not do

- No `.mm` implementation, no requirement rows, no host observations.
- No claim that method-3 selection represents the whole host function;
  methods 1/2 and the `ValueError` path are explicitly out of scope.
- No acceptance-rate framing: the selection rests on representability
  and evidence quality, not on ease of verification.
