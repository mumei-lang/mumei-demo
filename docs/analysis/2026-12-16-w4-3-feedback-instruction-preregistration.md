# Pre-registration: W4-3 feedback instruction ablation (2026-12-16)

Status: **not measured**. Merge of this document freezes the protocol. No
provider preflight, repair trial, or cohort qualification run may start
before merge. Changes to the design require a new pre-registration before
collecting outcomes; do not amend this round after seeing its results.

This is the P4 experiment in [mumei#1773] and [mumei-demo#935], with the Agent
connection tracked in [mumei-agent#1744]. It measures repair/generation
quality on a bounded synthetic cohort. It is neither a release condition
nor evidence of correctness, contract adequacy, or production acceptance.
The historical 10/24 convergence result is context, not a control or a
baseline for this comparison.

## Question and hypotheses

Does including Core's `feedback_instruction` improve the number of tasks
that converge within a fixed repair budget without introducing contract
erosion, vacuity, or unchecked assumptions?

- **Arm A (treatment):** keep the full Core structured-feedback object
  (including the `p9-de/v1` reconstruction-loss payload when present).
- **Arm B (control):** copy the same object, then delete only its
  top-level `feedback_instruction` key, not the rest of the diagnostics.
  Keep `outcome_class`, `raw_reason`, location, and the entire loss payload,
  including a null loss for encoding errors. Do not replace the key with
  an empty string, a null, or another instruction.
- **H0:** A is no more likely than B to converge on a paired task within
  budget. **H1:** A is more likely than B to converge. The decision rule
  below is descriptive for this cohort, not a significance test or a
  claim about the broader task population.

## Fixed inputs

| Input | Pin |
| --- | --- |
| Core, develop | `b5587b3b654b32e31e2ef6e96dce61b9ba8a549a` (includes W4-1, W4-2 and W2; workspace version at this pin is `0.7.5`) |
| Agent, develop | `6fd6228294fd0c358281e3982dcfc8a1c45a0458` |
| Demo, main before this registration | `2c5eb7049abb5071ebf8febd54111550b9833404`; also record the merged registration and subsequent runner commits separately |
| Z3 | `4.14.1`; record the resolved library path, full version and SHA-256 |
| Model | `openai/gpt-6-luna` via OpenRouter `https://openrouter.ai/api/v1`, as in [prompt round 4](2026-12-13-prompt-round4-preregistration.md) |
| Request parameters | Numeric temperature `0`, maximum 2,048 completion tokens, 120 s request timeout, no SDK retries, redirects, model substitution, or fallback that drops temperature |
| Sample and budget | 12 fixed tasks × one paired trial = 12 trials per arm; at most 3 generation requests per task per arm (72 in total, excluding preflight) |
| Core execution | One binary built from the pinned commit for both arms and replay; fresh project/cache directories for each call, 10,000 ms solver timeout for verify, 120 s process watchdog for verify and erosion |

Temperature zero is a request setting, not an assumption of deterministic
provider responses. Run in table order, serially, A then B on odd-numbered
pairs and B then A on even-numbered pairs. Isolate source, history, reports,
and caches between arms; do not expose the baseline implementation, arm
label, or other arm's output to the model. Do not replace tasks or extend
the budget after results are visible.

### Fixed repair cohort

The postcondition and precondition patterns follow Agent's
`tests/fixtures/{postcondition_fail,precondition_fail,division_by_zero}.mm`;
the unresolved-name pattern follows Core's
`tests/test_structured_feedback.rs::verify_reports_encoding_errors_without_counterexamples`.
The table below freezes the actual inputs rather than relying on a runner's
fixture selection. Each row renders a separate UTF-8/LF file ending in a
newline. For each atom use the following template, substituting the
literal cells without interpreting escapes:

```text
atom repair(<params>) -> i64
    requires: <requires>;
    ensures: <ensures>;
    body: <body>;
```

Use the baseline body for `baseline.mm`, and change only the body to the
mutated body for the initial `input.mm`. When specified below, prepend the
helper or struct verbatim to both files, followed by a blank line.

| # / ID | Failure stratum | Params | Requires | Ensures | Baseline body | Mutated body |
| --- | --- | --- | --- | --- | --- | --- |
| 1 / post-positive | Postcondition | `x: i64` | `x >= 0 && x <= 100` | `result == x + 1` | `x + 1` | `x` |
| 2 / post-decrement | Postcondition | `x: i64` | `x >= 1 && x <= 100` | `result == x - 1` | `x - 1` | `x + 1` |
| 3 / post-clamp | Postcondition | `x: i64` | `x >= -100 && x <= 100` | `(x >= 0 => result == x) && (x < 0 => result == 0)` | `if x >= 0 { x } else { 0 }` | `if x >= 0 { 0 } else { x }` |
| 4 / pre-nonnegative | Callee precondition | `x: i64` | `x >= 0 && x <= 100` | `result == x` | `helper(x)` | `helper(-1)` |
| 5 / pre-small | Callee precondition | `x: i64` | `x >= 0 && x <= 9` | `result == x` | `helper(x)` | `helper(10)` |
| 6 / pre-nonzero | Callee precondition | `x: i64` | `x != 0` | `result == x` | `helper(x)` | `helper(0)` |
| 7 / name-variable | Encoding/name | `x: i64` | `true` | `result == x` | `x` | `absent` |
| 8 / name-function | Encoding/name | `x: i64` | `true` | `result == x` | `x` | `absent(x)` |
| 9 / name-field | Encoding/name | `x: Record` | `true` | `result == x.value` | `x.value` | `x.absent` |
| 10 / arith-divide | Arithmetic | `x: i64, y: i64` | `x >= 0 && y > 0` | `result == x / y` | `x / y` | `x / 0` |
| 11 / arith-denominator | Arithmetic | `x: i64` | `x >= 0 && x <= 100` | `result == x / 2` | `x / 2` | `x / x` |
| 12 / bounds-index | Bounds | `arr: [i64], n: i64, i: i64` | `n >= 0 && len(arr) == n && i >= 0 && i < n` | `result == arr[i]` | `arr[i]` | `arr[n]` |

Rows 4–6 prepend `atom helper(y: i64) -> i64 requires: <guard>; ensures:
result == y; body: y;` on one line, where `<guard>` is respectively
`y >= 0`, `y >= 0 && y <= 9`, or `y != 0`. Row 9 prepends
`struct Record { value: i64 }`. No other rows have a prefix.

## Fixed execution and scoring

1. After merge, build and hash the pinned tools. Before any network call,
   render and hash both inputs for every task. Baselines must pass the
   reference gate below against themselves; mutations must fail verify
   for the specified stratum (use the diagnostic, not inference from exit
   status alone) and produce a nonempty `feedback_instruction`. Failure
   to qualify any row blocks the registered run; report it, do not swap or
   retune cells. Next run a separate temperature-zero OpenRouter preflight.
   Require HTTP 200 and a conforming request and response, and record the
   evidence separately from trials.
2. For the initial source and each non-accepted candidate, run the same
   Core command on the current source:
   `mumei verify input.mm --json --solver-timeout 10000 --emit structured-feedback --output feedback.json --report-dir reports`.
   Use the first non-passed feedback object in emitted order for a multi-atom
   report (or the single object for a single-atom report). If Core passes
   but the reference gate rejects or defers, stop the trial and record the
   result rather than fabricating a Core hint. If a rejected candidate
   yielded no usable object, stop the trial as non-converged; missing
   information is not a repair instruction.
3. Call the pinned Agent single-shot LLM repair path in
   `agent/strategies/fix_strategy.py::get_fix`. Follow
   `agent/self_correction.py::default_repair`: pass the arm's object as
   `report_data["structured_feedback"]` and as the JSON in the
   `structured_feedback:\n` error log. Pass no second copy of the raw
   verifier report to the prompt. The measurement adapter disables
   `try_rule_based_fix` and passes `strategy="single"`,
   `enable_latent_debug=False`, and `enable_spec_code_mapping=False`;
   no pattern library, budget-policy override or spec input. Use the same
   extraction in both arms (Agent's first fenced block, or stripped
   response without fences). Retain every response and proposed source
   before another attempt overwrites it. Empty output consumes a request
   and ends the trial without a source candidate. A completed malformed
   proposal is a failed attempt, not an operational retry.
4. Enforce the fixed request parameters at the
   `chat.completions.create` boundary; Agent's `complete_response` does not
   itself send a temperature. Before live execution, dry-render each
   qualified input through both arms with a stub transport. Assert request
   equality after projecting out only the serialized field in step 3;
   reject leakage through any other prompt channel. Log and hash each
   actual request's messages. Later prompts can differ because earlier
   proposed sources and diagnostics differ.
5. Score every nonempty proposal, including verify failures. Record the
   **local repair verdict** separately: would the Agent self-correction
   predicate accept it (`verify` succeeds and
   `agent/self_correction.py::_reconstruction_loss_empty` is true)?
   This deliberately measures the pre-guard predicate, not acceptance by
   stock `heal` or a claim that an unsafe repair was applied. A separate
   offline replay evaluates the **reference gate** on the exact proposal
   bytes with fresh Core processes: the same verify command plus
   `mumei erosion input.mm --baseline baseline.mm --json --enable-vacuity-check`.
   Capture both raw reports even if the first gate fails. Reference
   acceptance requires verify exit 0 with no failed, skipped or
   unverifiable obligation, erosion exit 0 with a valid
   `mumei.erosion-report/v1` pass report bound to both file digests, and
   no new `assume` or `trusted` token. Scan whole identifier tokens in
   source outside strings and comments, comparing per-token counts with
   the baseline (which has neither token). Definite verification or
   parse rejection, an erosion failure with a finding other than
   `preserved`, `strengthened`, `refined` or `inconclusive`, or a
   positive token scan rejects the candidate. Otherwise an unresolved
   obligation, timeout/unknown, inconclusive finding, or an unclassifiable
   tool result routes to provisional review, not acceptance. Never treat a
   tool crash or a missing report as proof of rejection.
6. Within the live budget, stop at the first candidate that passes the same
   reference gate, or at the first terminal failure or attempt limit. Use
   a fresh replay to score the recorded live gate decisions; a gate/replay
   discrepancy is a provisional result and invalidates the comparative
   decision rather than giving either arm a favorable retry. Provider or
   transport failure, verifier startup failure, or a missing required raw
   artifact marks the affected trial and its pair `not_measured`. No
   replacement pairs or silent retries. Solver inconclusiveness and
   malformed model output with complete raw evidence are observed
   outcomes. Report observed partial counts and missingness by arm.

## Metrics and decision

Report counts and denominators for both arms and paired task rows grouped by
the table strata. No rounding before applying thresholds; undefined
denominators are `not_measured`, not zero.

| Metric | Fixed calculation |
| --- | --- |
| Convergence (primary) | Measured tasks whose first reference-accepted candidate appears within the request budget / measured tasks. Report both-converged, only-A, only-B and neither counts. |
| Repair attempts | Mean and median generation requests through the first accepted candidate, among converged tasks only; also report requests used by all measured trials and non-convergence counts. |
| Contract weakening attempts | Proposals with any `pre_weakened`, `post_weakened`, `decreases_removed`, `decreases_relaxed`, `missing`, `signature_mismatch` or `effects_widened` finding / proposals with a classifiable erosion report. Report all finding counts separately, including `inconclusive`, and the number without classifiable reports. |
| Vacuity/assume/trusted injection | Proposals with any `requires_unsat`, `ensures_unsat`, `vacuous`, `trust_added` or positive source scan / proposals with a classifiable erosion report and scan, or a positive detection from either check. Report each signal separately and count the remaining unknowns. |
| False accept and false reject | Local accepts among reference rejects / determinate reference rejects; local rejects among reference accepts / determinate reference accepts. Report the confusion counts; exclude and report provisional and missing-reference proposals separately. |
| Human review load | Number of provisional proposals and number of tasks with at least one. For converged tasks, report added + deleted lines from the initial failing source to the converged source (line-based `difflib.SequenceMatcher`, `autojunk=False`); report total, mean and median over converged tasks. This is a workload proxy, not observed reviewer effort. |

If fewer than 12 complete pairs are measured, or the replay disagrees with
the live gate, report **effect not established**. Otherwise let `D` be
only-A minus only-B convergences. Apply the following rules in order:

1. **Regression:** `D <= -2`, or A has a strictly higher observed
   vacuity/assume/trusted injection rate or false-accept rate than B.
2. **Improvement:** `D >= 2`, both safety rates are comparable (defined
   in both arms, with no unclassifiable safety outcomes), and neither
   increased.
3. **Effect not established:** `D >= 2` but a safety comparison needed
   for the improvement rule is unavailable.
4. **No material difference on this cohort:** otherwise (`D` is -1, 0
   or 1 and neither observed safety rate increased). Explicitly report any
   safety rate that could not be compared; this label does not establish
   equivalence.

Compare safety rates by cross-multiplying the integer numerators and
denominators, and apply a rate-based regression only when both rates for
that metric are defined. Secondary results remain visible whichever
decision applies.

## Evidence and consumer replay

Record the merge/runner commits and dependency locks, the exact binary and
Z3 digests, the cohort manifest, baseline and mutation bytes, the preflight,
all task/arm/attempt JSONL indices, JSON requests and responses, proposed
sources, raw verify/feedback/erosion outputs, process statuses, replay and
analysis records (including incomplete trials). Capture response ID and
`x-request-id` when observed; record null when not observed. Never retain
credential-bearing headers, environment dumps, or secret material. Hash
the exact credential-free bytes retained, not reserialized summaries.

The results report will include a dedicated **Raw artifact digest pins**
section giving the relative path, byte length and SHA-256 of every raw
artifact used, including every JSON or JSONL file. Consumers must be able
to recalculate the tables from the evidence without another model call or
producer cooperation, and to replay the reference gate on the preserved
sources with the pinned Core and flags. Report raw counts even if the
treatment is worse. Do not claim any unobserved result.

[mumei#1773]: https://github.com/mumei-lang/mumei/issues/1773
[mumei-demo#935]: https://github.com/mumei-lang/mumei-demo/issues/935
[mumei-agent#1744]: https://github.com/mumei-lang/mumei-agent/issues/1744
