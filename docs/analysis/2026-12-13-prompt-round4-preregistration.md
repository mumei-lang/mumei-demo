# Pre-registration: prompt round 4 — repeat the round-3 comparison

Round 4 asks whether the round-3 treatment meets the same generation-quality
target in a fresh measurement, with the same prompts and corpus but a different
verifier build. The pre-registration PR merge locks the protocol and authorizes
execution; it does not change the already-frozen harness pin. No round-4
probe or generation is authorized before that merge. The round-3 results and
round-2 target miss remain historical facts; no results are pooled or reclassified.

The [frozen v1 document](2026-12-13-prompt-round4-preregistration.frozen.json)
and [freeze receipt](2026-12-13-prompt-round4-preregistration.freeze-receipt.json)
pin harness commit `27e6cb1acb2defa95d2b1a93bc6461490c55e0cb` from main.

## Fixed inputs and execution

| Input | Pin |
| --- | --- |
| Population | All 71 cases from the round-3 harness; no sampling, replacements, or weighting |
| Harness case/source digest (SHA-256) | `a6454f5f430e8c0e4902038e9dc4c5c30e2a896e4144a8b1225e8dbec8415737` |
| Arm A — control | Round-2 prompt, runner prompt hash `2c7a4b1d1b47d493` |
| Arm B — treatment | Round-3 successful-result invariant separation prompt, runner prompt hash `ae9f64c97089b8f0` |
| Provider and model | OpenRouter, `https://openrouter.ai/api/v1`, `openai/gpt-6-luna` |
| Generation temperature | Numeric `0` in every request attempt; strict mode, no temperature fallback or redirect |
| Verifier | `mumei 0.7.4`, binary SHA-256 `c76e8d084c3c79c7451c8ceeafc85ebf1b20c866240d7ae59a9f2355790dd679` |
| Z3 | `4.14.1.0`, library SHA-256 `a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4` |

The verifier digest differs from round 3
(`42065c84ab23de407d2814aee1ec0499ef1e836c9f0e3ed45e72a74505143cd6`).
This is a re-measurement, not a byte-identical reproduction. No difference
between rounds is attributed to the verifier, prompt, or provider in isolation.
The treatment is unchanged, and there is no assumption of provider determinism.

- Run exactly **10 paired rounds** in order. Submit A first; the two arms of
  each pair may overlap in separate worktrees of the same frozen harness
  commit. Use four workers per arm, a 120-second per-verification timeout,
  and the existing single-run generation seed (0) in each arm. Do not extend,
  reorder, or discard rounds after results are visible.
- Before any network call, verify the merged pre-registration and check the
  exact clean harness commit from the frozen JSON, prompt hashes, case count
  and digest, verifier version and binary digest, and resolved Z3 version
  and digest. The strict JSON separately pins the recursive committed
  `proofs/` tree; the runner's case/source digest also covers the case inputs
  read from `specimens/`. These are distinct pins.
- The measurement runner must first run its own fresh OpenRouter preflight.
  Proceed only on HTTP 200 with conforming metadata, no dropped temperature,
  and pinned raw response bytes. The probe is separate from generation; if
  its compatibility logic drops temperature, its result cannot authorize
  generation even if the eventual response is HTTP 200. A missing key,
  transport error, final non-200 status (including 401), nonconforming probe,
  or pin mismatch is a blocker, not an observed benchmark result. Do not
  substitute an earlier successful probe. Pass the org OpenRouter key as
  `LLM_API_KEY` only; remove
  `OPENAI_API_KEY` from the process environment. Never record key material.
- An incomplete/unparseable artifact, nonzero runner exit, verifier startup
  failure, missing generation evidence, or provider failure (including
  rejection of required temperature) is operational. Retry the entire pair
  at most once; on the second failure mark it `not_measured`. Never combine
  bytes from failed and successful attempts. Malformed model content, weak
  contracts, verifier refutations, and solver timeouts remain measurement
  outcomes when the record is otherwise complete.
- Preserve exact preflight metadata and response bytes where captured, all
  attempts (including failed attempts), the manifest, and offline analysis.
  In a dedicated digest-pin section of the report, pin each raw artifact by
  path, byte length, and SHA-256.
  On measured case rows require numeric `usage.request_temperature: 0`;
  this records the client request, not independent wire capture. Report
  `llm_response_id` and `llm_request_id` as observed or explicitly unobserved
  (`null`); absence does not imply provider non-emission or recover historical IDs.

## Fixed judgment

Raw false acceptance (FA) is the per-round number of cases with
`buggy.outcome == "proven"`, regardless of the fixed-side outcome.
`both_right` counts only `buggy.outcome == "refuted"` together with
`fixed.outcome == "proven"`. The guardrail is the mean A−B difference in
`both_right` counts (positive means B regressed).

1. If fewer than 10 pairs are measured, report `not_established`; provide
   observed counts without an inferential verdict. Do not restart the run
   to replace missing pairs once generation has begun.
2. For 10 pairs, mean B raw FA **≤ 1 case per 71** and mean `both_right`
   regression **≤ 2 cases** jointly meet the target. Above 2 cases of
   regression the outcome is **mixed**, even if raw FA improves. With the
   guard intact and mean B raw FA above 1, the target is not met. Compare
   integer totals before display rounding: B raw FA summed across 10 pairs
   must be ≤ 10, and the sum of the 10 paired A−B `both_right` differences
   must be ≤ 20. Equality passes both checks. Do not subtract two means
   rounded in floating point to decide a threshold tie.
3. Separately report paired A−B raw FA differences and their mean, with a
   95% percentile bootstrap interval (10,000 resamples, seed 0). A strictly
   positive interval supports reduction, a strictly negative interval
   supports increase, and otherwise a comparative effect is not established.
   This is separate from numerical target attainment; the report must
   show both, including if they point in different directions. Use the
   pinned analyzer's percentile method for this inferential reading only
   when all 10 pairs are measured.
4. Offline antecedent-vacuity survival (survived/killed/invalid) and incidence
   of `guarded_ensures_exclusion` with `consequence_is_positive_ok == true`
   are secondary descriptions only. Neither can change the decision.

This is a generation-quality benchmark on fixed inputs. It is not correctness,
defect truth, adequacy, semantic equivalence, or production acceptance evidence.
It neither replaces independent human evidence nor changes any approval state.

## Freeze and execution binding

The following procedure produced the frozen document and receipt using the
existing strict v1 validator. After
[the strict-temperature harness PR](https://github.com/mumei-lang/mumei-demo/pull/904)
merged, the freeze ran from a **clean checkout of the pinned main commit**
containing its changes, with the Markdown draft and temporary input template
outside the checkout. The base is not an intermediate commit on this PR.

Generate the input template outside the repository. While drafting, leave
`PIN_ROUND4_ARMS` unset. For the freeze candidate, `export PIN_ROUND4_ARMS=1`
only after confirming the checked-out harness is the intended post-merge
version and verifying the pins in the table; that binds the harness file
containing the two prompts and arm selector in both arm records.

```bash
TEMPLATE="$HOME/prompt-round4-preregistration.template.json"
PYTHONPATH=scripts python3 - > "$TEMPLATE" <<'PY'
import os
from pathlib import Path

import contract_bench_preregistration as prereg

root = Path.cwd()
doc = prereg.build_template(
    "prompt-round4-repeat", root / "proofs", 10, ["A", "B"],
    "Ten ordered paired rounds; submit A before B; separate same-commit worktrees may overlap.",
    root,
)
doc["hypothesis"] = {
    "statement": (
        "Does the round-3 treatment meet the generation-quality target on re-measurement with "
        "the pinned different verifier build? Same 71 cases, harness case/source SHA-256 "
        "a6454f5f430e8c0e4902038e9dc4c5c30e2a896e4144a8b1225e8dbec8415737; "
        "strict numeric temperature 0 on every generation request."
    ),
    "primary_endpoint": (
        "Fewer than 10 measured pairs: not_established; no restart to replace missing pairs. "
        "For 10/10 pairs, target met iff summed B raw FA <= 10 (mean <= 1/71 as a rate) "
        "and summed paired A-minus-B both_right <= 20 (mean <= 2 cases). "
        "Compare integer totals, including ties, with both_right defined as buggy refuted and "
        "fixed proven. A broken guard on a complete run is mixed."
    ),
    "secondary_endpoints": [
        "Complete run only for inference: separate paired A-minus-B raw FA mean and 95% percentile "
        "bootstrap interval, 10000 resamples with seed 0. A wholly positive interval supports reduction, "
        "a wholly negative interval supports increase; otherwise effect not established.",
        "Offline antecedent-vacuity survived/killed/invalid and positive guarded-ensures incidence, descriptive only.",
    ],
}
doc["execution_rules"]["false_acceptance_definition"] = (
    'Count a case exactly when buggy.outcome == "proven", irrespective of fixed.outcome.'
)
for arm, prompt in zip(doc["arms"], ("round 2; 2c7a4b1d1b47d493", "round 3; ae9f64c97089b8f0"), strict=True):
    arm["intervention"]["description"] = prompt
    if os.environ.get("PIN_ROUND4_ARMS") == "1":
        path = "scripts/run_contract_bench.py"
        arm["intervention"]["artifact_relpath"] = path
        arm["intervention"]["artifact_sha256"] = prereg.sha256_bytes((root / path).read_bytes())
print(prereg.canonical_json(doc).decode(), end="")
PY
```

Freeze, check the frozen document, and check the unamended chain. The freeze
tool derives the commit, binary hash, and UTC timestamp, writes both artifacts
once, and validates the receipt when it is produced. Check these files and the
Markdown into the pre-registration PR together; the temporary template is not
evidence and is not committed.

```bash
PREFIX=docs/analysis/2026-12-13-prompt-round4-preregistration
python3 scripts/contract_bench_preregistration.py validate --input "$TEMPLATE" &&
python3 scripts/contract_bench_preregistration.py freeze \
  --input "$TEMPLATE" --output "$PREFIX.frozen.json" \
  --receipt-output "$PREFIX.freeze-receipt.json" \
  --mumei-version 'mumei 0.7.4' --z3-version 4.14.1.0 \
  --model openai/gpt-6-luna --endpoint https://openrouter.ai/api/v1 \
  --temperature 0 --verifier-binary "$MUMEI_BIN" &&
python3 scripts/contract_bench_preregistration.py verify-frozen --input "$PREFIX.frozen.json" &&
python3 scripts/contract_bench_preregistration.py verify-chain --input "$PREFIX.frozen.json"
```

After registration merges, use its actual merge commit as the execution binding
`evidence_commit` and the frozen commit as the separate harness checkout.
Before the first network call, rehash and verify the merged frozen JSON and
receipt against the pinned validator and record `execution_start_utc`. In the
results commit verify the committed binding with `verify-binding --binding
<binding> --input <frozen-json> --receipt <freeze-receipt>`. No amendments are
planned; any pre-execution correction requires an outcome-independent
amendment chain. A mismatch blocks execution; never rewrite frozen bytes.

From the exact clean harness checkout, after the pin checks and with the
credential injected as specified above:

```bash
test -n "${LLM_API_KEY:-}" &&
env -u OPENAI_API_KEY LLM_BASE_URL=https://openrouter.ai/api/v1 \
  python3 scripts/run_prompt_round3.py \
    --output-dir "$HOME/contract-bench-r4/measurement" \
    --mumei-bin "$MUMEI_BIN" --jobs 4 --timeout 120
```

Only after that command completes a measurement, analyze the captured bytes
with the same harness checkout and verifier. Require the manifest to match the
pre-execution input pins and declare `strict_generation_temperature: true`
before drawing any conclusion. The historical analyzer supplies evidence and
counts; use the fixed judgment above for the round-4 verdict, including exact
integer threshold checks and no inference from incomplete pairs.

```bash
python3 scripts/report_prompt_round3.py \
  --evidence-dir "$HOME/contract-bench-r4/measurement" \
  --output-dir "$HOME/contract-bench-r4/analysis" --mumei-bin "$MUMEI_BIN"
```

Publish the round-4 results, input pins and separately recomputed statistics in
`docs/analysis/YYYY-MM-DD-prompt-round4-results.md`. The reused runner and
analyzer retain their round-3 file and schema names; the round-4 report must
identify this registration and not mix its evidence with the historical run.
