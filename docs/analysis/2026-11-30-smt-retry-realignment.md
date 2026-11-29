# Realignment measurement: bounded smt tactic retry on Z3 unknown (#1562)

2026-11-30. Re-measurement after upstream mumei develop landed [#1562](https://github.com/mumei-lang/mumei/pull/1562) (bounded smt tactic retry on Z3 unknown, issue #1514 P1 solver improvement) — the binary at develop `024f2691` also carries [#1563](https://github.com/mumei-lang/mumei/pull/1563) (execution log), which is verdict-neutral. Same standard procedure as the prior realignments: build the develop release binary, run the machine-TV stability harness, refresh all specimen audits, compare outcomes excluding provenance metadata. mumei-agent unchanged at `e9cae9ae`.

## Result: zero verdict impact on every consumer surface

- **Machine-TV stability**: all **71 pinned cases match exactly**, both base and repeat runs — including the three cases with `inconclusive` machine-TV pins (PY02-D08, RS03-D03, TS02-D05). The retry did not flip any of them: those inconclusives are not Z3-unknown-shaped in a way the bounded retry resolves (honest negative — the retry is not a universal inconclusive eliminator).
- **Specimen audit lane**: full refresh of all 16 specimens. Every outcome field in the new scoreboard entry — corpus totals, findings, fixed-code alarms, by-language, by-category, adjudication — is **byte-identical** to the previous run after excluding provenance metadata. The only difference: `audit_seconds` 115.8 → 166.2 (+43%), the honest cost of retrying unknowns. Detection stays 37/171.
- **Baselines + arms**: rescored as part of the standard cascade; arms comparison unchanged in shape (mumei+LLM 12/171, LLM-only 105/171).

## Interpretation

The specimen corpus and machine-TV benchmark contain no case where a verdict hinged on an unresolved Z3 `unknown` within the retry's bound — verification *coverage* as measured by these lanes is unchanged. This does not mean the retry is useless: it targets the long tail of solver brittleness that these curated lanes do not exercise, and the +43% wall-time cost on the audit lane is the price paid for attempts that never succeeded here. Consumers planning CI budgets should note the cost asymmetry: on retry-irrelevant workloads the tax is pure overhead; upstream may want a knob if this proves uniform across larger corpora (observation only, not a request).

Witness note: the refresh also populated `.mumei/execution-log.jsonl` entries in the specimen workspaces (upstream #1563 active), confirming the producer side of the execution chain is live in real consumer lanes — the log plays no role in verdicts.
