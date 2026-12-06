# Multi-round two-arm prompt comparison — measurement (2026-12-06)

Measurement of the pre-registered two-arm comparison
([pre-registration](2026-12-06-multiround-prompt-comparison-preregistration.md),
merged as mumei-demo#768). Scope: generation-quality evidence — never semantic
equivalence or correctness claims.

## Process deviation disclosure (honest, per directive)

The FIRST run started after the pre-registration was publicly fixed on its
remote branch but BEFORE the pre-registration PR merged — a deviation from
the directive "merge後に実測". The pre-registration content never changed
afterward, and the run followed every registered procedure exactly. Per the
orchestrator's ruling, the first run is recorded as **primary-with-deviation**
and the independent replication run below is the primary evidence for the
exit-target judgment. Implementation interpretation recorded: the
pre-registration's "worktree at the #743 merge commit" and "identical harness
version" clauses are in tension; the semantic anchor (harness identical except
prompt text) was prioritized — both arms ran the same commit (32992998) with
arm A's `CONTRACT_SYSTEM` text substituted for the baseline, verified by
prompt_hash (`109d8cebd20439df` arm A, `e372d5f9471d9762` arm B). No retries
were needed in either run; no round was reordered or discarded.

## Results — replication run (PRIMARY for the exit-target judgment)

N = 5 rounds per arm, interleaved A B A B …, arms concurrent within round:

| metric | arm A (baseline) | arm B (strengthened) |
| --- | --- | --- |
| raw false acceptance per round | [2, 4, 5, 4, 4] mean **3.8** | [1, 1, 3, 2, 3] mean **2.0** |
| evidence-surviving fa per round | [0, 0, 0, 0, 0] | [0, 0, 0, 1, 0] |
| both_right mean | 50.8 | 48.2 |

Primary metric: round-paired differences (A − B) [1, 3, 2, 2, 1], mean **1.8**,
bootstrap percentile interval (10,000 resamples, seed 0) **[1.2, 2.4]** —
excludes 0 in the direction of reduction.
Guardrail: both_right mean regression 50.8 − 48.2 = **2.6 > 2 — BROKEN**.

**Pre-registered reading: MIXED — "guardrail broken regardless of primary:
mixed outcome, both reported, never a success claim."** The strengthened
prompt reduces raw false acceptance beyond sampling variance at this design's
power, and in the same measurement weakens fixed-side provability beyond the
pre-registered tolerance — consistent with generation shifting toward
over-constraint. Both facts are the result; neither is a success claim.

## Results — first run (primary-with-deviation, corroborating only)

| metric | arm A | arm B |
| --- | --- | --- |
| raw false acceptance per round | [2, 4, 3, 4, 3] mean 3.2 | [2, 0, 2, 3, 2] mean 1.8 |
| evidence-surviving fa per round | [1, 0, 0, 0, 0] | [0, 0, 0, 0, 0] |
| both_right mean | 50.6 | 49.2 |

Paired differences [0, 4, 1, 1, 1], mean 1.4, interval **[0.4, 2.8]** — also
excludes 0 in the direction of reduction; guardrail regression 1.4 ≤ 2 held
in this run. The fa reduction corroborates the replication; the guardrail
differs between runs (1.4 vs 2.6), itself evidence that the both_right cost
sits near the tolerance boundary rather than clearly inside it.

## Artifact pins

Replication run (primary), vendored under `docs/analysis/evidence/multiround-replication/`:

| round1-armA | `6444353c8cf504c97fd88a1fb5d41243e11218ab601eb1adf87ae9ddf02b0cd5` |
| round1-armB | `0c06bbdb0fb7c158fb1e9465ea66327d9b0ad0a76b0f5f63b46f134e058663b1` |
| round2-armA | `178b22e5c095edc750e476cbc268a5a29f5fdbf135ebb87e602222074b44adbd` |
| round2-armB | `85e553e87bea487891ddeca7e73757dac06bb857bb24624827044d253f565c4c` |
| round3-armA | `b49492c15f06f1661a6f252a71079087b8599a05f5233106a068ebfbd53933a1` |
| round3-armB | `376d292c523b4ad7287ba35f8473f4016ca4e1d21e4caeec1c4397baf2b77568` |
| round4-armA | `792eec5f68031bdd5aa4a5e88047f8ece2495ae25a8d92563d1c4472ec8d7a9c` |
| round4-armB | `8b1846041b3c21c12cb1d6dd832e6b240abd293e4c804fc39e0d9eeb9359708d` |
| round5-armA | `3f1a83a75d4e894c53682e21359659b980feb9530e94dc1e6d06be11f1c002cd` |
| round5-armB | `8e2939f6a137275cf1e9990e702518044fa0c8ff72c982fda1315a3b2e7de099` |

First run (primary-with-deviation), vendored under `docs/analysis/evidence/multiround/`:

| round1-armA | `1b19f2b3fe6200f8ae691f6bb629164df93c9d54772ad99fd6e63a9b54d5a385` |
| round1-armB | `4726c871ebdecdc2fe7a8c7bcbb59817a86fa83b396187882584125b58f3bdb6` |
| round2-armA | `74fe08100f52069318348054ec80dead083f185842f8ba68a0fe81baf6d9db5d` |
| round2-armB | `72e1047f885403b5a39eab73e773804b7ea9829034fe6bdf803f7609403b0ae9` |
| round3-armA | `4693fecaa25cb451e8a6cf9719fba481b6f688d4af74c159e52f6207b1f495a3` |
| round3-armB | `07dbe8effb18e19b7cf69b84a89cf864fe441758c4469c7c20e9a5ad90d5a4d4` |
| round4-armA | `91ecc4ac3f3bbd05a1a2849a77beeddea51a7a9742cece33a8f2f9ac90f27b82` |
| round4-armB | `92a228022c2e5e0c490eff0908b3bc14f3f242015b0ea6da8cfb8fd9a475f62f` |
| round5-armA | `1fbcbe831aafde015b8c1f6dba3327f9770160df2bdc3dd51e95046557827461` |
| round5-armB | `3960ff2dc9cca62d19f8c35020d181b1d26599b019122ee568665d7adabbdd3e` |

## Honest limits

- N = 5 per arm as pre-registered; integer counts of 0–5 make the bootstrap
  interval coarse — the interval is the pre-registered statistic, reported
  as computed, not as proof of precision
- the both_right regression mechanism is not decomposed here (over-tight
  ensures vs boundary-case coverage); decomposition is follow-up work,
  not part of this pre-registered round
- evidence-surviving false acceptance is near zero in both arms — the
  domain-shrinking evidence lint rows cover nearly all raw false acceptance
  in both prompt epochs, so the secondary metric cannot separate the arms

## Trust boundary

Benchmark outcomes are generation-quality measurements under fixed prompt
configurations — not semantic equivalence, correctness, extraction fidelity,
or business adequacy. The exit-target interpretation (raw false acceptance
primary, evidence-surviving secondary) is recorded in the negative-domain
measurement doc and mumei#1651.
