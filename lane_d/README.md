# Lane D corpus and measurement protocol

This corpus is separate from `specimens/`, which contains planted defects.
Lane D uses six production standard-library or package-library functions:
two small numeric defects in profile and four boundary cases, across
TypeScript, Go and Python. It is a purposive pilot, not a representative sample.

## Selection and provenance (before running the tools)

- Include only a released or maintained open-source library with
  permissively licensed source and a public, non-security correctness fix.
  Use the ancestor immediately before the fix and the fix itself. Exclude
  planted defects, vulnerability reproduction, configuration-only fixes, and
  functions requiring an application, live service or private data.
- Include small signed-rounding and integer-overflow cases that can be
  projected to bounded integer contracts. Also include cases that depend on
  arbitrary precision and mutation, backing-array lifetime, regex/string
  semantics, and locale-dependent strings. Profile is a pre-run expectation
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
3. **Human editing.** For the two in-profile defects, author one shared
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

The signed-rounding projection restricts JavaScript Number inputs to integral
days in a conservative range; it ignores signed zero and floating-point
special values. The Div32 projection checks dispatch to the overflow outcome
on nonzero divisors, not native panic types, divide-by-zero, quotient or
remainder correctness. Neither is native translation validation.

For Div32, the early documentation described quotient overflow as undefined;
the measured regression is the behavioral change in the linked fix (and its
added upstream tests), not an assertion that the older documentation promised
a panic.
