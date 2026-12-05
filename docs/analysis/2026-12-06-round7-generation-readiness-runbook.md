# Round-7 generation readiness runbook

Date: 2026-12-06
Status: preparation runbook only; round-7 generation is not authorized or executed here

## Boundary

This runbook prepares the generation-role procedure for the unified split-lane round-7 design. It does not execute generation, inspect round-7 outcomes, inspect `evidence/iteration2/` outcome artifacts, or claim correctness, adequacy, approval, generation quality, semantic equivalence, copy intent, defect absence, resolution truth, productivity, or outcome quality.

## Authorized design facts

Orchestrator-supplied constraints for the future authorized execution:

- unified split lanes: protection lane retains R3-style copy protection; measurement lane uses naturalistic reversal guidance;
- 87 rows per lane, 174 row-generations total;
- one generation session may generate both lanes under unified blind rules: both lane outcomes remain unread until handoff;
- OpenRouter model: `openai/gpt-6-luna`;
- decode: seed 0, temperature 0;
- no retry of model refusals;
- generation input machinery is being prepared by session 43 and must be frozen before execution.

## Dependency status checklist

Public design/pre-registration text inspected for this revision: `docs/iteration2/round7_preregistration_draft.md` as merged in commit `0aea855b`. It fixes the unified lane structure and row counts but intentionally leaves machinery/corpus/freeze pins as `<PIN-TBD>` until the machinery merge/freeze handoff. Those pins remain stop conditions.

Do not start generation until every item is pinned in writing by the orchestrator or session 43 freeze handoff:

| dependency | required before execution | status at runbook creation |
|---|---|---|
| final pre-registration commit | exact commit SHA and timestamp before execution | commitment text is publicly merged as `docs/iteration2/round7_preregistration_draft.md`, but final commitment/pin ordering still requires the authorized issue/freeze evidence |
| corpus bytes/version | exact sha256, byte count, row count 87/lane | row count is fixed in the commitment text; exact bytes/version digest remains `<PIN-TBD>` |
| protection guidance | exact sha256/byte count and lane id | lane construct fixed in the commitment text; exact bytes/digest remains `<PIN-TBD>` |
| measurement guidance | exact sha256/byte count and lane id | lane construct fixed in the commitment text; exact bytes/digest remains `<PIN-TBD>` |
| policy | exact digest | not verified in this runbook |
| machinery revision | exact commit SHA | not verified in this runbook |
| executor/z3 pins | exact sha256/byte counts if generation machinery verifies them | not verified in this runbook |
| lane-aware manifest/refusal schema | exact schema/version and validation command | not verified in this runbook |
| interruption/resume rule | exact rule for infrastructure failure distinct from model refusal | not verified in this runbook |
| artifact upload/handoff format | exact filenames, digest index format, recipient | not verified in this runbook |

The absence of a verified dependency is a stop condition, not a minor gap.

## Volume and continuity assessment

174 row-generations is 2.32 times the round-6 75-row volume. Exact wall time and rate-limit behavior cannot be established in advance because model latency, refusal behavior, and OpenRouter limits are external. The runbook therefore requires checkpointed occurrence-time evidence after every row and forbids hiding interruptions.

Operational implications:

1. plan for a multi-minute to tens-of-minutes continuous execution window rather than a single short command;
2. preserve stdout/stderr logs without credential values;
3. checkpoint each row immediately after the single permitted model call;
4. do not reread prior lane outcomes as feedback while generating the other lane;
5. if infrastructure interruption occurs, stop and apply the pre-registered interruption rule exactly; never silently regenerate rows;
6. if rate limiting occurs, record the exact non-secret error class and stop unless the pre-registration explicitly permits a later resume;
7. session sleep/wake is acceptable only if the generation machinery resumability rule was pre-registered; otherwise abort and hand off partial evidence honestly.

## Blind lane-separation rules

Both lanes may be generated in this same session only because the blind boundary is unified across both lanes. The generation role must not use either lane's produced outcome to alter the other lane.

Required handling:

- separate output directories per lane;
- lane id embedded in every row artifact and manifest entry;
- guidance digest pinned per lane;
- no cross-lane reuse of drafts, candidates, refusal text, or error classes;
- no inspection of generated content for quality or measurement classification;
- no pooling or comparison of lane outcomes during generation;
- no reading of historical or current round outcome artifacts beyond the public design/pre-registration documents explicitly authorized as input.

## Execution procedure once authorized

1. create a fresh clone/worktree at the exact machinery revision;
2. verify corpus, both guidance documents, policy, executor/z3, and schema digests fail-closed before any model call;
3. record `execution_started_at` and the exact dependency digest index before generation;
4. bind `OPENAI_API_KEY` only through the execution environment; never print, persist, or include it in artifacts/logs;
5. run the frozen generation command for the protection lane with seed 0/temperature 0/model `openai/gpt-6-luna`/no refusal retry;
6. checkpoint protection-lane row artifacts incrementally;
7. run the same frozen procedure for the measurement lane with its own guidance digest and output namespace;
8. do not alter either lane based on the other lane's observed output;
9. build lane-aware manifest, refusal report, evidence JSON, digest index, and freeze handoff exactly as the frozen machinery specifies;
10. independently recompute artifact existence, sha256, and byte counts from generated bytes;
11. scan generated logs/artifacts for credential-shaped values and exact secret matches before upload;
12. upload artifacts and report exact URLs, sha256, byte counts, adopted/refused counts per lane, disjointness, union coverage, and interruption/friction events;
13. hand off to measurement/consumer roles without reading or interpreting outcome quality.

## Stop conditions

Stop before or during generation if any condition occurs:

- digest mismatch or missing pre-registered dependency;
- ambiguous lane id or unlabeled guidance;
- model/decode configuration mismatch;
- accidental exposure of outcome artifacts or generated content to the generation role beyond the machinery's necessary output writing;
- retry pressure, refusal-rate optimization, specimen substitution, or denominator imputation;
- credential-shaped output in logs/artifacts;
- rate-limit/infrastructure interruption without a pre-registered resume rule.

## Reporting boundary

Generation completion reports may state process facts: lane-local adopted/generation-refused counts, exact coverage accounting, artifact digests/bytes, dependency pins, friction/interruption events, and credential-scan results. They must not state or imply candidate correctness, generation quality, semantic equivalence, copy intent, defect absence, resolution truth, productivity, approval, or outcome quality.
