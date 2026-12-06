# Multi-round two-arm prompt comparison — round 2 results (2026-12-06)

Measurement under the merged pre-registration
[2026-12-06-prompt-round2-preregistration.md](2026-12-06-prompt-round2-preregistration.md):
N = 5 interleaved ABABAB rounds, arm A = round-1 strengthened prompt
(content hash `e372d5f9471d9762`, control), arm B = arm A plus the two
pre-registered additions (content hash `2c7a4b1d1b47d493`). Same 71-case
corpus, harness commit `5dddd17b`, model `openai/gpt-6-luna` temperature 0,
arms concurrent within each round. Provider probe HTTP 200 before start
(daily key limit raised by the user); no void rounds, no retries needed —
all 10/10 artifacts produced.

## Primary results

| metric per round | arm A (control) | arm B (refined) |
| --- | --- | --- |
| raw false acceptance | [1, 3, 3, 2, 2] mean **2.2** | [2, 2, 0, 1, 2] mean **1.4** |
| both_right | [50, 47, 51, 46, 44] mean 47.6 | [49, 48, 51, 50, 50] mean 49.6 |

Round-paired fa differences (A − B): [−1, 1, 3, 1, 0], mean 0.8, bootstrap
percentile interval (10,000 resamples, seed 0, exactly as pre-registered):
**[−0.4, 2.0]** — includes 0.

Guardrail: mean both_right regression = 47.6 − 49.6 = **−2.0** — negative,
i.e. arm B *improved* both_right by 2 cases on average. Guardrail holds
with margin, in contrast to round 1's break (+2.6).

## Pre-registered reading-rule application

Rule 1 (fa reduction with interval excluding 0 AND guardrail held) — NOT
met: the interval includes 0.
Rule 2 (fa reduction with guardrail broken) — NOT met: guardrail holds.
**Rule 3 applies — no confirmed additional fa reduction, guardrail held**,
with one correction to the rule's gloss: the refinement did NOT remove
round 1's mechanism. Arm A (the round-1 prompt re-measured) reproduces the
round-1 fa level (mean 2.2 here vs 2.0 in the round-1 replication), and arm
B's mean 1.4 is numerically lower, just inside sampling variance at N = 5.
What the refinement DID achieve is exactly what it was designed for: the
compositional both_right regression is gone — arm B no longer trades
failure modes (regression −2.0 vs +2.6 in round 1).

Honest bottom line: the refined prompt is the first configuration in this
measurement series that holds the guardrail while preserving (numerically
improving, within variance) the round-1 fa level. But the pre-registered
evidentiary standard for an fa-reduction claim is not met — no such claim
is made. Exit target ≤ 1/71: arm B mean 1.4/71, rounds [2, 2, 0, 1, 2] —
**not met** as a mean, with 2 of 5 rounds at ≤ 1.

## Pre-registered secondary: antecedent-vacuity discriminator

Offline antecedent-vacuity mutation survival per round (report-only,
mechanistic evidence):

| round | arm A survived/killed | arm B survived/killed |
| --- | --- | --- |
| 1 | 2/18 | 3/13 |
| 2 | 4/17 | 2/9 |
| 3 | 2/8 | 2/12 |
| 4 | 5/15 | 3/10 |
| 5 | 2/12 | 4/9 |
| total | 15/70 | 14/53 |

No meaningful difference in vacuity-mutant survival between arms — the
anti-conditionalization guidance did not measurably reduce implication-form
vacuity in the generated contracts at this sample size. Kill-count totals
differ because mutant counts vary with each round's contract structure;
survival counts are the comparable rows. This is consistent with the primary
result: the refinement's effect concentrated on the compositional
discharge path (guardrail), not on antecedent structure.

## Artifact pins

Raw result artifacts vendored under `docs/analysis/evidence/multiround-round2/`:

| round1-armA | `3aa246285314a23e57b103796b013ca67b183aa0cad78bda1523493ec274acb3` |
| round1-armB | `beee643d5ee1e9f6c0680632fff145df5c46596610deeaa8ea6aa76296e1781c` |
| round2-armA | `2d96f729fe00eb1f8ca93c2ca6c4d0e792a1260c3b3cdbb6ec732f1499c4b924` |
| round2-armB | `741e1ef9801b3fb3a51fdae957945f3f8d2ec95d7393649da8df50868ce34a9c` |
| round3-armA | `8659cf67c74e3fe33bcbc852867d087c937f184d8ef428cbb5e3e8e135afc257` |
| round3-armB | `ee1d12d81e02c2d7332edb54cd46395a972f4356ab598359f0d264c1c0decde5` |
| round4-armA | `874e951ff9bc30d53aae8df1bb7eb7872510114e93503bce82f1b51b10d998cf` |
| round4-armB | `905b70f4dc1b1c32214a559de0e92819755a57d74588e755b0368431b4a716cc` |
| round5-armA | `8ca9fb67953f20bea93e0294010ffb6859df95e1ff03dc80f55e2332f93a6aa8` |
| round5-armB | `8e78a84ce7a9077a195d405be4bb599796a4d8b5106edaf558a27099d27aafdf` |

Configuration identity: harness `5dddd17b5624ffbc72df2d523c5e34f2150930fc`
both arms; arm A prompt bytes reverted to round-1 text in its worktree
(verified hash `e372d5f9471d9762` before measurement); arm B unmodified
post-merge prompt (`2c7a4b1d1b47d493`).
