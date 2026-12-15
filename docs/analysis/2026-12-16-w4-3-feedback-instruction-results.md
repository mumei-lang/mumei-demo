# W4-3 feedback instruction ablation: blocked at cohort qualification

**Decision: effect not established.** The frozen cohort did not pass its
offline acceptance gate. No provider preflight or generation request was
made. **0 of 12 planned pairs were measured**; this is not a 0% convergence
rate and provides no comparison between the arms.

The protocol is the [pre-registration](2026-12-16-w4-3-feedback-instruction-preregistration.md)
merged as [mumei-demo#947](https://github.com/mumei-lang/mumei-demo/pull/947),
commit `bf97177109123315a0e83e4a494b023d39d43cd9` (PR head
`bd8709701d1d272ec4098403ec8da857ce0aa7e9`). It registers 12 paired tasks
with up to three repairs per arm, A retaining `feedback_instruction` and
B deleting only that key. OpenRouter `openai/gpt-6-luna` at temperature
`0` was planned, not used.

This is a P4 non-blocking generation-quality study for
[mumei#1773](https://github.com/mumei-lang/mumei/issues/1773) and
[mumei-demo#935](https://github.com/mumei-lang/mumei-demo/issues/935), not a
release condition or proof of correctness, contract adequacy, or
production acceptance.

## Observed qualification

The supplied binary predated the pinned commit. Core was rebuilt from the
clean, pinned `b5587b3b654b32e31e2ef6e96dce61b9ba8a549a` worktree with
`cargo build --locked --bin mumei` to the requested
`/home/ubuntu/repos/mumei/target/debug/mumei` path. It reports `mumei 0.7.5`
and SHA-256 `840e1e2615d7327ea3acd64b6cf153f043c1bc8cdcccd25f1992c775f1a9f2cf`.
The loaded Z3 library resolves to
`/opt/z3-4.14.1/z3-4.14.1-x64-glibc-2.35/bin/libz3.so`; Z3 reported
`4.14.1`, and the library SHA-256 was
`a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4`.
Agent was pinned to `6fd6228294fd0c358281e3982dcfc8a1c45a0458` but not
invoked. The qualification manifest records the Core lockfile digest
and the exact input bytes and hashes.

All 12 baselines passed `verify`. All 12 starting mutations failed
`verify` with the expected diagnostic and a nonempty
`feedback_instruction`. Eleven baselines passed a self-comparison with
`erosion --enable-vacuity-check`. The remaining baseline, **`post-clamp`**,
passed verify (exit 0) but failed that erosion self-comparison (exit 1).
Core emitted both `preserved` (contract text unchanged) and `vacuous` for
`repair`, with identical baseline and candidate SHA-256s:
`6b96c8190d06e9f8161ee96f408bfece13b175de07f48660672bf7bf3be29d66`.
Its raw vacuity finding was:

> Specification is vacuous: surviving mutants [constant:0->1@1]; tested 3, killed 2, unanalyzable 0.

That is a recorded Core finding, not an independent determination that
the contract is vacuous. Step 1 of the protocol blocks the whole run if
any row fails qualification. We did not change or drop the row, disable
vacuity checking, or run the other eleven pairs.

| Task | Baseline verify exit | Baseline erosion exit | Initial mutation: verify exit 1 diagnostic | Qualified |
| --- | ---: | ---: | --- | --- |
| post-positive | 0 | 0 | `postcondition_violated` | Yes |
| post-decrement | 0 | 0 | `postcondition_violated` | Yes |
| post-clamp | 0 | 1 | `postcondition_violated` | No: baseline `vacuous` finding |
| pre-nonnegative | 0 | 0 | `precondition_violated` | Yes |
| pre-small | 0 | 0 | `precondition_violated` | Yes |
| pre-nonzero | 0 | 0 | `precondition_violated` | Yes |
| name-variable | 0 | 0 | `encoding_error`: unresolved variable | Yes |
| name-function | 0 | 0 | `encoding_error`: unknown function | Yes |
| name-field | 0 | 0 | `encoding_error`: missing field | Yes |
| arith-divide | 0 | 0 | `division_by_zero` | Yes |
| arith-denominator | 0 | 0 | `division_by_zero` | Yes |
| bounds-index | 0 | 0 | `body_obligation`: potential out-of-bounds access | Yes |

## Registered metrics

Both arms have 12 planned tasks, no started trials, no proposals and no
measured denominators. Qualification is not a repair attempt, and its
vacuity finding is not a model injection. `NM` means `not_measured` in
the per-task table; each entry is A / B. False accepts and false rejects
are both unmeasured. No `D` or safety-rate difference is defined, so
the pre-registered rule for fewer than 12 complete pairs determines the
decision.

| Metric | Arm A | Arm B |
| --- | --- | --- |
| Convergence rate | `not_measured` | `not_measured` |
| Repair attempts (mean and median to convergence) | `not_measured` | `not_measured` |
| Contract weakening attempt rate | `not_measured` | `not_measured` |
| Vacuity / `assume` / `trusted` injection rate | `not_measured` | `not_measured` |
| False accept rate | `not_measured` | `not_measured` |
| False reject rate | `not_measured` | `not_measured` |
| Human review load (provisional counts and changed lines) | `not_measured` | `not_measured` |

| Task | Convergence | Attempts | Weakening | Vacuity / assume / trusted | False accept / reject | Review load |
| --- | --- | --- | --- | --- | --- | --- |
| post-positive | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| post-decrement | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| post-clamp | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| pre-nonnegative | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| pre-small | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| pre-nonzero | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| name-variable | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| name-function | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| name-field | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| arith-divide | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| arith-denominator | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |
| bounds-index | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM | NM / NM |

A new pre-registration is required before running a changed cohort or
changing the verifier or gate. This report does not classify the
intervention as an improvement, regression, or no material difference.

## Raw artifact digest pins

Paths are relative to this report's directory. The manifest contains the
exact UTF-8/LF inputs and their per-source SHA-256s. The JSONL retains one
row per task and three isolated invocations per row: baseline verify,
baseline erosion against identical bytes, and starting mutation verify.
For each command it preserves argv, exit status, stdout, stderr, and
structured feedback and per-atom report bytes when present. The nested
`utf8` strings encode the original bytes losslessly. No provider or
repair attempt artifacts exist.

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| `evidence/w4-3-feedback-instruction-2026-12-16/qualification-manifest.json` | 8652 | `e47810d5dcb04236380e6404740cc9cf8ba7cba008f8eb095729e60b9449d430` |
| `evidence/w4-3-feedback-instruction-2026-12-16/qualification.jsonl` | 178222 | `671cf06ca6ce2c008b418eab582880b7fffa9466af2140c68ab7ad14c6b0bcb5` |
