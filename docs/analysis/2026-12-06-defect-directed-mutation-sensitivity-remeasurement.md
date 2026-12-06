# Defect-directed mutation sensitivity — re-measurement (2026-12-06)

Cohort denominators updated 2026-12-06 following the prompt round 2 canonical artifact regeneration (sha256 c6c4cc80361a…): the superseding re-measurement was re-run against the new pinned bytes and this doc's denominators follow it, per its live-record designation; historical numbers remain in git history, never rewritten retroactively.

Supersedes the cohort-coverage numbers of
[2026-12-04-defect-directed-mutation-sensitivity.md](2026-12-04-defect-directed-mutation-sensitivity.md),
which remains verbatim as the record of the original measurement against the
2026-11-30 pinned benchmark outcomes. Supersession, never rewrite: the
original doc is unchanged.

Re-measured a second time against the strengthened-prompt benchmark epoch
(see
[2026-12-06-prompt-strengthening-round.md](2026-12-06-prompt-strengthening-round.md)):
the outcome-label distribution moved again (both_right 54 → 51,
false_positive 11 → 12, inconclusive 2 → 4 in the digest-pinned artifact),
so cohort denominators moved with it. Same operators, caps, timeout and
selection rule — coverage moves only because the outcomes move.

The first re-measurement was forced by the fail-closed digest pin
(`test_artifact_digest_pinned`): the llm-contract benchmark outcomes were
re-measured on 2026-12-06 (verifier 0.7.3, see
[2026-12-06-llm-contract-arm-remeasurement.md](2026-12-06-llm-contract-arm-remeasurement.md)),
so the mutation-sensitivity artifact was re-measured against the new
digest-pinned outcomes with the same pre-registered operators, limits and
30s timeout. Report-only; never semantic equivalence, correctness or a CI
verdict on the benchmark.

## Cohort coverage of the re-measured artifact

- false_acceptance complete (2/2)
- both_right 10/49
- false_positive 5/14
- inconclusive 6/6

Sampling is by sorted id where incomplete — the artifact's
`coverage_note` fields carry the same statement; incomplete coverage is
explicit, not hidden. Mutation kill/survival counts and bucket separation
live in the artifact `proofs/mutation-survival/defect-directed-sensitivity.json`;
this doc deliberately restates only the coverage denominators the pin test
enforces, so the two can never silently diverge again.

## What changed versus the original measurement

The cohort denominators themselves moved because the benchmark outcomes
moved: the 2026-11-30 outcomes had different per-case outcome labels than
the 2026-12-06 re-measurement (fewer false-acceptance rows, more
inconclusive rows in run 2; see the benchmark re-measurement analysis).
The operators, per-case mutant cap (24), timeout and selection rule are
unchanged — confirmed by the artifact's pinned `limits` and `operators`
blocks, which the digest-pin machinery does not cover and this doc therefore
states explicitly.
