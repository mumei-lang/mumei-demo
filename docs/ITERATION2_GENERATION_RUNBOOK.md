# Iteration-2 generation role runbook

Operational runbook for the generation role (G) of the iteration-2 replacement-contract
measurement chain. Written from two rounds of live execution experience (round-1
completed, round-2 fail-closed stop before any LLM call). Nothing here is measurement
evidence; this is operations documentation only.

## Role boundary — read first

- The generation role is **uniform-blind**. It must never read iteration-1 outcome
  artifacts (`proofs/replacement_recheck/measurement_report.json` and anything derived
  from it), prior-round measurement reports, cohort assignments, evaluation plans, or
  decision tables. The runner strips outcome fields mechanically — never bypass that
  stripping by reading the stripped data yourself.
- The generation role never implements the freeze machinery (role separation: G is
  eligible precisely because it is not the freeze implementer).
- Never hand-edit generated artifacts. Never retry, adjust, or cherry-pick rows to
  avoid a rejection — rejections are fail-closed records of normal operation.
- Never write a secret value to any output — report set/unset only.

## Exact invocation

```bash
# 1. fresh clone, exact pin checkout — never a moving branch
git clone <mumei-demo> work && cd work
git fetch origin <PINNED_COMMIT> && git checkout <PINNED_COMMIT>

# 2. verify the benchmark input digest matches the pre-registered pin BEFORE running
python3 -c "import hashlib; print(hashlib.sha256(open('proofs/replacement_recheck/vendored/llm_contract_benchmark.json','rb').read()).hexdigest())"

# 3. run — org-scoped OPENAI_API_KEY binding, numeric decode parameters are
#    hard-wired in the runner (seed 0, temperature 0)
LLM_API_KEY="$OPENAI_API_KEY" python3 scripts/generate_iteration2_candidates.py \
  --benchmark proofs/replacement_recheck/vendored/llm_contract_benchmark.json \
  --workspace /tmp/<workspace-name> \
  --openrouter-model <instructed-model> \
  --actor generation-role-G \
  --timestamp <current UTC RFC3339> \
  [--overwrite  # only when reusing a workspace after a pre-outcome incomplete run]
```

## Credential facts (measured, round-1/round-2)

- The **org-scoped** `OPENAI_API_KEY` works with the OpenRouter base URL; the personal
  key returned HTTP 401 uniformly. Bind the org secret; never echo it.
- Decode parameters must be JSON numbers: `temperature` as the string `"0"` was rejected
  with HTTP 400 by OpenRouter (fixed in machinery #609). If HTTP 400 recurs uniformly
  across all rows, suspect request-shape rejection — never inspect the response body;
  the runner correctly never inspects it either.
- HTTP 401 = authentication failure (credential problem); HTTP 400 = request-content
  rejection. Both are fail-closed stop conditions.

## Workspace layout (what a completed run produces)

```
<workspace>/
  inputs/benchmark.json        # byte-exact copy of the benchmark input — digest recomputable
  policy.json                  # generation policy document
  evidence.json                # generation evidence (access log, row artifact chain)
  freeze_handoff.json          # handoff to the freeze role
  candidates/manifest.json     # sha256/byte_count per candidate artifact
  candidates/<id>/run<N>.json  # adopted candidate contracts
  generation/prompts/<id>/run<N>.txt   # exact prompt bytes per row
  generation/drafts/<id>/run<N>.json   # raw draft bytes (only if secret-scan passed)
```

## Verification checklist after a completed run

1. `inputs/benchmark.json` is byte-exact against the benchmark input; access log
   references `artifact://inputs/benchmark.json` with matching digest.
2. `freeze_handoff.json`, `policy.json`, `evidence.json`, `candidates/manifest.json` exist.
3. Manifest entries cover exactly the instructed row set — count and keys.
4. Scan every workspace file for credential-shaped material; report presence/absence only.
5. Package the whole workspace as tar+gzip, record the tarball sha256, hand off via
   attachment — keep workspace and tarball in place until the freeze role confirms receipt.

## Failure rules — immediate stop, verbatim report

- Any `status` other than `completed`: stop immediately, report the rejection strings
  verbatim. One backoff retry is the maximum ever contemplated, and only when the
  failure is plausibly transient — HTTP 401/400 are deterministic, so retry with the
  same credential/request shape is pointless.
- Provider failures are recorded per-row as `provider failure — <category> — fail
  closed, response body never inspected`. The response body is never inspected, by
  machinery and by rule.
- Over-strengthening guard rejections (round-2+): `over-strengthening guard rejection`
  is the fail-closed machinery working as designed. Never retry, reword, or adjust a
  row to avoid a guard rejection — that would violate uniform blindness (the rejection
  distribution itself is evidence-relevant).
- **Pre-flight pin consistency is part of the job**: if the instructed row count cannot
  be produced by the machinery at the instructed pin (round-2 first attempt: 29 rows
  instructed, `CORPUS_ROWS` pinned at 26, no CLI rows override), stop BEFORE any LLM
  call and report — outcome-unobserved stops never violate blindness.

## Deployment notes (fail-closed behaviors that are not defects)

- Measurement executor (role M, downstream): candidate-dir must be the generation
  workspace ROOT — `artifact://` references are location-addressed against it
  (`artifact://policy.json` → `<workspace>/policy.json`). Witness-root must be the repo
  root. Both violations fail closed by design.
- A non-empty workspace refuses reuse without explicit `--overwrite`; rerunning after a
  pre-outcome incomplete run is blind-safe because no outcome was ever observed.
