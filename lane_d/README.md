# Lane D corpus and measurement protocol

This corpus is separate from `specimens/`, which contains planted defects.
Lane D uses six production standard-library or package-library functions:
four defects in profile and two boundary cases, across
TypeScript, Go and Python. It is a purposive pilot, not a representative sample.

## Selection and provenance (before running the tools)

- Include only a released or maintained open-source library with
  permissively licensed source and a public, non-security correctness fix.
  Use the ancestor immediately before the fix and the fix itself. Exclude
  planted defects, vulnerability reproduction, configuration-only fixes, and
  functions requiring an application, live service or private data.
- Include defects whose changed behavior can be projected to bounded integer
  contracts, including numeric guards and locale-dependent table selection.
  Also include boundary cases that depend on backing-array lifetime and
  regex/string semantics. Profile is a pre-run expectation
  for the defect, not an observed extractor status or a claim about language
  support in general.
- [Manifest](manifest.json) pins source paths, revisions, fix links and SPDX
  identifiers. [License notices](licenses/) are copied from those repositories
  at their recorded fixed revisions. Each variant is an independently usable
  source excerpt, not a full package. The Go notices in the excerpts refer to
  [the redistributed Go license](licenses/go.txt).
- Isolation adaptations applied symmetrically: date-fns inlines the upstream
  constant `daysInWeek = 7`; Go excerpts use a standalone package name,
  Binomial takes an explicit receiver and resolves `Int` and the constant one
  via `math/big`, and Div32 uses a local error value in place of a private
  runtime link (the panic behavior, not its concrete error type, is in scope).
  Python dedent retains its regex definitions; formatweekday uses the same
  locale-sensitive tables via Python's standard-library `calendar` imports.

## Scoring (before running the tools)

1. **Detection.** Denominator: all six historical defects, including cases
   outside profile. Only a verifier-backed audit code finding in the selected
   file, naming the target function and explicitly describing the pinned
   defect mechanism, counts. The narrow, case-specific message patterns live
   in the manifest; generic refutations, warnings and unsupported/tool
   diagnostics do not count. The identical rule on the fixed excerpt counts
   false alarms about that defect. Other fixed code findings are reported
   separately, not adjudicated as false. Invalid or absent audit output is
   unscorable, not a clean result. Human-written modules never contribute to
   automatic detection.
2. **Automatic specification.** Attempt `audit` and `extract-spec` separately
   on all 12 variants. List target clauses exposed by audit provenance
  separately from forge atoms and clauses produced by `extract-spec`. Audit
  clause counts include placeholders; a separate count excludes empty or
  literal `true` clauses without asserting semantic coverage. A
   nonempty forge atom list is extraction success, not semantic coverage;
   count clauses verbatim, and report errors and out-of-profile cases even
   if another stage succeeds. No LLM is enabled or simulated.
3. **Human editing.** For each in-profile defect, author one shared
   contract per pair on explicitly scoped projections and check it on both
   variants. Count authored `requires`, `ensures` and invariants once per
   pair (one directive is one clause); a deliberately handwritten contract
   starts from scratch, so this is observed authoring, not a minimum-edit
   claim. Compare audit/forge output separately. Count neither code-porting
   edits nor human elapsed time. The out-of-profile cases have specific
   required semantics documented, but no authored contract and no measured
   edit count.
4. **Verification time.** Report monotonic wall-clock time by stage and per
   variant, with subprocess startup included. Audit includes internal
   verification when attempted. Direct verification uses fresh isolated
   directories; attempted manual proof time is separate from automatic
   module availability. Missing modules are not a timed success. One run
   is descriptive, not a latency distribution.

## Projection scope

These human-written projections model the changed behavior; they are not
native translation validation. Line numbers below refer to the frozen excerpts.

- **date-fns-days-to-weeks:** lines 27–30 in both versions divide by seven
  and round down (buggy) or toward zero (fixed). The projection restricts
  JavaScript Number inputs to integral days in a conservative range and drops
  signed zero and floating-point special values.
- **go-div32:** the added overflow branch in fixed lines 17–19 is represented
  by result `1`; taking the normal path is result `0`. The projection
  excludes divide-by-zero and drops the panic type, the low word, and
  quotient/remainder computation (fixed lines 20–22).
- **go-binomial:** the guard at line 13 gains `k < 0`; line 14 writes zero
  to the receiver. The projection returns the final receiver value, without
  modeling identity or mutation. Inputs bound `n` and `k` to keep `n-k`
  safe and include only `k <= 0` or `k > n`. If the guard is not taken in
  this domain, lines 17–19 leave `k` unchanged, line 44 sets the receiver to
  one, and lines 45–49 take zero iterations. Positive in-range coefficients
  and the arbitrary-precision recurrence are outside the projection.
- **cpython-calendar:** lines 9–12 choose a name table. The buggy projection
  compares width against 9; the fixed projection takes the maximum of the
  seven locale-specific full weekday lengths and compares width against that
  maximum. The result encodes full (`1`) vs abbreviated (`0`) names. The
  seven lengths are already-resolved Python character counts; locale lookup,
  the day index, and the unchanged slicing/centering at line 13 are omitted.
- **go-slices-clone — out of profile:** buggy lines 11–12 retain the original
  backing array through `s[:0:0]` for a non-nil empty source; fixed lines 11–17
  preserve nilness without retaining that allocation. Modeling only length
  or copied values would hide the defect. The observable distinction needs
  Go slice aliasing and backing-array lifetime, not just a capacity integer.
- **cpython-dedent — out of profile:** buggy lines 42–46 discard the margin
  when neither indent is a prefix of the other. Fixed lines 42–50 scan for
  the first differing tab/space and keep the shared prefix for the remaining
  lines. A length-only model loses that distinction; taking the common prefix
  as an input would omit the repaired operation. No projection here models
  the variable-length character scan, regex-defined inputs, and replacement.

For Div32, the early documentation described quotient overflow as undefined;
the measured regression is the behavioral change in the linked fix (and its
added upstream tests), not an assertion that the older documentation promised
a panic.

## Signature-anchored generation

With `--enable-llm-arm --llm-generate --anchor-signature`, the runner passes
the exact shared projection signature to `mumei-agent extract-spec --generate`
for both source variants of each in-profile case. Out-of-profile variants
still use unanchored generation. The existing transplant check is unchanged.

The additive `llm_arm.auto_mm.signature_anchored` section records the in-profile
case denominator, the hand-written buggy/fixed reference outcomes, and the
generation, signature match, transplantability, and post-transplant proof
outcomes separately for contracts extracted from each origin (buggy or fixed).
A signature match is unknown when no inspectable header or CLI mismatch report
is available. Each origin's classification is `discriminates` for buggy
refuted / fixed proven, `vacuous_or_weak` when both prove, `overstrict` when
fixed is refuted, and `inconclusive` otherwise. There is no combined score.

### Intent-origin generation

`--intent-origin` adds one signature-anchored generation per in-profile case
from its `intent.md`, whose pre-fix upstream documentation revision is pinned
by the manifest. The fresh extraction directory starts with only the intent
document, not the buggy or fixed source or corpus manifest. The hand-written
“Function to specify” glossary in each `intent.md` names only parameters and
result encoding. Generated contracts are transplanted onto both handwritten
projections and classified independently in the top-level `intent_origin`
result; these counts are separate from code-origin results and have no
combined score.

### Domain-restricted classification

The runner also records a secondary classification after intersecting each
transplanted contract's `requires` with the handwritten projection's `requires`.
This limits the additional proof to the projection's faithful input domain;
the existing unrestricted classification remains unchanged and its counts are
kept separate.
