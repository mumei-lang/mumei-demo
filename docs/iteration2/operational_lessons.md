# Iteration-2 operational lessons — incident knowledge persistence

Permanent knowledge entries distilled from round-4/5 incidents. Each entry is
a rule going forward, never a narrative. Round report verbatim records remain
the canonical incident evidence; this document is the operational distillation.

## L1 — z3 runtime pinning: the soname trap

`LD_LIBRARY_PATH` must point at `/opt/z3-4.14.1/lib` — the **lib** directory.
Pointing at the bin directory silently falls back to system z3 4.8.12 with no
error. Verification rule: after every invocation, check the reported
`z3_version` in the executor output — never assume the pin took effect.
(round-4 incident, verbatim in the round-4 report)

## L2 — witness-root is the repository root

`--witness-root` must be the repo root `.` — the evaluator joins
`witness_root/proofs/replacement_recheck/baseline_defect_witnesses.json`.
Passing `proofs/replacement_recheck` doubles the path and every row's witness
retention becomes `not_established` with a null reason. The round-5 incident
fix: measurement now fails closed at preflight when the witness manifest is
unreadable (#692) — a reasonless non-retained verdict is internally
inconsistent and never ships.

## L3 — llm-misfire lanes are opt-in, never default

Live LLM lanes (golden path candidate generation) are strictly opt-in
machinery: they never run in default CI, never block merges, and their
evidence class is always declared (`producer_declared` pipeline vs synthetic
fixtures). The fail-open trap: a lane that silently no-ops when credentials
are missing produces green CI with zero evidence — every opt-in lane must
emit an explicit evidence artifact even when skipped. (round-4 lesson)

## L4 — invocation correctness is measurement integrity

A measurement executed with wrong invocation parameters is never "close
enough" — the round-5 witness-root incident invalidated one lane while
executor outcomes stayed byte-identical. The correct response is always:
re-measure with the correct pin, machine-verify the unaffected lanes are
byte-identical across both runs, record the supersession verbatim. Never
patch results by hand.

## L5 — artifact upload integrity

After every `upload_attachment`, re-download and compare sha256 before
reporting the digest. The digest chain is only as strong as its weakest
transfer. (standing procedure since round-3)

## L6 — frozen machinery must fail closed, never adapt

Round-N frozen scripts (freeze assembly, corpus pinning) must refuse on
corpus divergence rather than silently assemble a divergent input. Tests
assert the honest failure — they never mutate frozen machinery to fit a new
reality. New rounds get new machinery. (round-3/4/5/6 pattern)

## L7 — supersession-not-rewrite

Historical artifacts (reports, benchmarks, frozen inputs) are never edited.
Corrections ship as superseding amendments with the amendment record entry
verbatim, and the original bytes stay pinned. The round-5 report chain
(original → amend-1 → amend-2) is the canonical example.
