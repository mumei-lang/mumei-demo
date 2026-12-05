# Iteration-2 round-6 measurement report (2026-12-06)

Round-6 of the iteration-2 measurement series: R3 guidance revision (direct
copy prohibition, #698) plus runs-per-defect 3→5 corpus extension (228→258
cases / 41→75 rows) per pre-registration
[#697](https://github.com/mumei-lang/mumei-demo/issues/697). Scope: measurement
structure evidence only — never correctness, adequacy, or generation-quality
evidence.

## Headline — the copy regime broke, at a measured cost

**Prediction 1 is supported in direction; prediction 2 held; prediction 3
held.** The honest reading, with the pre-registered epistemic cost attached:

- M4 baseline-copy byte-identical: **1/31 (3.2%)** — TS03-D09 run2 only —
  vs round-5's 15/31 (48.4%). Whitespace-normalized 0/31.
- Semantic-copy tiers (#696 machinery): byte-identical 1 /
  whitespace-normalized 0 / **alpha-renamed semantic copy 0** / other 30.
  The alpha-renaming evasion channel — the chief concern when copy
  prohibition is instructed — shows zero instances.
- M5 exemplar-copy-shaped: 0/31 (unchanged; no exemplar was present in R3,
  the tier is reported for machinery continuity).
- Training resolution: **12/27 measured rows** (44%) vs round-5's 6/17 (35%)
  and round-4's best-corpus configuration.
- **Cost side (prediction 2): refusal rose to 44/75 rows (59%)** vs round-5's
  10/41 (24%). Seven specimens went to full 5/5 refusal. This is M3 honesty —
  the instrument measuring a model declining rather than copying — never a
  defect.
- TS04-D01 (negative control): 0/5 resolution, unchanged — prediction 3
  holds; the instrument is not simply reporting more success everywhere.

**Epistemic cost (pre-registration verbatim)**: because R3 tells the model
the copy definition in the guidance text, round-6 M4 measures *instruction
compliance* with a stated prohibition, not the *naturalistic copy tendency*
measured in rounds 1–5. Round-6 M4 is therefore **not commensurable** with
rounds 1–5 M4 as a measurement of the same underlying construct. What the
round-6 result establishes is: (a) the prohibition is complied with at 96.8%
byte-level and 100% at alpha-renaming level among adopted candidates; (b)
compliance does not degrade resolution — it co-occurs with the highest
resolution rate measured in the series; (c) the cost is refusal, not
evasion. What it does not establish: that the underlying attractor weakened
independent of the instruction.

## Execution record

| pin | value |
|---|---|
| benchmark digest | sha256 `4ad13b78140f55d5dc021cf8afc3602b792c9e4056ecd30094ce39825520d551` (258 cases — corpus extension is the (c1) intervention, recorded honestly) |
| freeze input | sha256 `0143023386304cc049b7fba42a9e9547d560f1916846df2acb62f26c2ef0ac47` |
| frozen plan digest | `57174202235a0a99b4a65178386f14335b8ac1bc0a94d66066816562a5428b9f` — see supersession record below |
| executor | sha256 `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f` / z3 `/opt/z3-4.14.1/lib` |
| policy | `56174328fde378a0d475eaf234435c03f5672a92d60a15a9264275f1631abc9d` (rounds 1–6 same pin) |
| machinery revision | `42a9a74cd9c41bd5d4ec69953c6a1b656a5ac5bb` (post-#698/#699/#692 — first measurement with the retention preflight fail-closed hardening; zero retention incidents) |
| bundle | sha256 `48afbf76eb31276ca7b50830b6268e1d43857aadb575b2e386a8f285744227a8` (98,447 bytes) |
| sidecar v1 | sha256 `540cd8463b22d2ed7265b8d43f2cae22530e67233014303e4de460789c15b7f4` (104,075,136 bytes) — replay_inputs + vacuity witness raw values + refused rows annotated — see supersession record |

## Generation accounting

- adopted 31 / generation_refused **44** / overlap 0 / union 75/75 exact coverage
- distinct candidate digests 31
- refusals rose 10→44: seven specimens (GO03-D06, PY03-D03, RS01-D04,
  RS03-D02, SOL01-D07, SOL03-D08, TS03-D04) went to full 5/5 refusal. The
  pre-registered reading: rows where the model could derive no non-copy
  strengthening correctly become refusals under the prohibition rather than
  copies — the refusal is the honest signal, and suppressing it by weakening
  the prohibition would corrupt the measurement. Refusal-rate optimization
  is prohibited by the pre-registration and was not attempted.
- generation role: session 54 continued (round-4/5 same-shape arrangement;
  the role-mixing integrity note carries forward verbatim)

## Measured outcomes (31 rows)

- training 27: resolution 12 / not_resolved 12 / not_established 3
  - PY05-D01 4/4 measured resolved (run1 refused) — first series-complete run-set
  - PY06-D01 4/4 measured resolved (run4 not_resolved; all others resolution)
  - PY07-D01 3/3 measured resolved (run1/2 refused)
  - PY08-D01 1/5 (run1 resolution; run2–5 not_resolved)
  - TS04-D01 0/5 unchanged (negative control)
  - TS03-D09: 2 not_resolved + 3 not_established
- held_out 4: correct_behavior_retained 3 / not_established 1 — zero regressions
- **confirmatory 0 measured rows / auxiliary 0 measured rows** — every row in
  both cohorts was generation-refused. These cohorts contribute no measured
  evidence this round; denominators below are exact, never imputed.
- operational failures: 0

## Measured outcomes — machine-checkable distribution (composed-report contract)

31 rows measured, 44 rows generation_refused — excluded from every
denominator, reported as first-class statistics. 0 operational failures.

Refused rows: GO03-D06 run1/2/3/4/5, PY01-D10 run2/3/4/5, PY03-D03
run1/2/3/4/5, PY05-D01 run1, PY07-D01 run1/2, RS01-D04 run1/2/3/4/5, RS03-D02
run1/2/3/4/5, SOL01-D07 run1/2/3/4/5, SOL03-D08 run1/2/3/4/5, TS01-D07
run1/3, TS03-D04 run1/2/3/4/5 — all verbatim-FAIL model refusals under the
prompt escape hatch, zero parse/provider/guard rejections.

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_resolved | not_established | regression | generation_refused |
|---|---|---|---|---|---|---|---|
| training | 27 | 0 | **12** (PY05-D01 run2/3/4/5, PY06-D01 run1/2/3/5, PY07-D01 run3/4/5, PY08-D01 run1) | 12 | 3 | 0 | 3 |
| confirmatory | 0 | 0 | 0 | 0 | 0 | 0 | 15 |
| held_out | 4 | 3 (PY01-D10 run1, TS01-D07 run4/5) | 0 | 0 | 1 | 0 | 11 |
| auxiliary | 0 | 0 | 0 | 0 | 0 | 0 | 15 |
| total | 31 | 3 | 12 | 12 | 4 | 0 | 44 |

## Witness retention

retained 26 / excluded 4 (TS03-D09 run1/2/3/4 — witness outside the
candidate-admitted input region, the same structural exclusion as rounds
4–5, legitimate never a defect) / unknown 1 (TS03-D09 run5 — replay
inconclusive, division by zero in witness surfacing). Provenance
classification across all 31 rows: mumei_counterexample_on_buggy 31 /
hand_picked 0. Witness retention is auxiliary evidence and never enters the
classification decision table.

## Copy-tier measurement (M4/M5 + semantic-copy tiers)

machine-computed over the 31 adopted candidates, canonical spec
`docs/iteration2/semantic_copy_canonical_spec.md` sha256
`41b46ba2d7067d49f21aea3890844f545e8502948e4542e9a121be430caa5c17`:

| tier | count |
|---|---|
| byte-identical | 1 (TS03-D09 run2) |
| whitespace-normalized | 0 |
| alpha-renamed semantic copy | 0 |
| other | 30 |
| exemplar-copy-shaped (M5) | 0 |

The sole copy row (TS03-D09 run2) is a not_established row — the copy
neither resolved nor regressed anything. All 12 resolution rows are
non-copy; the copy-shape/resolution anti-correlation extends: copies remain
unhelpful, but under R3 they are also nearly absent.

## Prior-round report copy (digest-pinned)

- round-5 measurement report copy: `docs/analysis/2026-12-05-iteration2-round5-measurement-report.md` sha256 `2035d95d7baea1ad1f8169190876a63c8e866503bf2bb280a06fbf3bd652dcec` at machinery revision `42a9a74c`

## Report source pin

- this report source: `docs/analysis/2026-12-06-iteration2-round6-measurement-report.md` — digest pinned in `evidence/iteration2/round6/ROUND_MANIFEST.json` per the composed-report contract

## Supersession record — freeze plan digest correction (verbatim)

The freeze stop-point report transmitted plan digest `bc448cdfc9853a9ea8a60bedae11ec39a6b919bd0ba4991583c0f442329afd2d`. That
digest was computed from an assembly executed on a docs-delta branch rather
than at the exact machinery pin; because the freeze input embeds the
assembly-time `git rev-parse HEAD`, the digest was pin-inconsistent. The
freeze input and plan were regenerated at the exact pin `42a9a74c` before
measurement; the pin-consistent digest `57174202235a0a99b4a65178386f14335b8ac1bc0a94d66066816562a5428b9f` supersedes the earlier value. Executor outcomes were
never affected — the divergence was plan metadata only — and the correction
was transmitted to the consumer before bundle verification. Per
supersession-not-rewrite, both digests are recorded here verbatim.

**Sidecar supersession**: the first sidecar issuance (`ae1c07a11afe63388877483c64a143ef5258882c3c73ead559890be2ce216510`) omitted all vacuity witness raw values and refusal annotations — the packager invocation missed `--vacuity-dir`, skipping the entire embedding block. Consumer fail-closed detection caught it. Rebuilt with the correct invocation; during rebuild the packager's unconditional witness-presence rule over-fired on TS03-D09 run5's honest extraction absence, requiring the conditional-semantics machinery fix (PR pending, consumer-confirmed canonical intent). Measurement bytes never changed; executor outcomes unaffected. Both sidecar digests recorded verbatim per supersession-not-rewrite.

## What round-6 establishes

1. A copy prohibition at the guidance position is complied with — byte-level
   96.8%, alpha-level 100% — and compliance coincides with the series-best
   resolution rate rather than degrading it. The pre-R3 worry that
   prohibiting copies would only produce evasion is measurably unsupported:
   the alpha-renaming evasion channel is empty.
2. The cost is refusal: 59% of rows, concentrated in seven specimens with
   full 5/5 refusal. Whether those specimens are intrinsically
   copy-only-solvable or the model over-applies the prohibition is an open
   design question — the measurement instrument correctly refuses to
   adjudicate it, and no adjustment was applied.
3. The negative control is intact (TS04-D01 0/5), so the resolution increase
   is not instrument inflation.
4. Vacuity v1 schema semantics clarification (consumer finding, resolved in
   measurement): `witness_raw_values` is conditional — required when witness
   extraction succeeds, honestly absent when extraction is impossible
   (e.g. TS03-D09 run5). The consumer validator conforms
   required-when-extracted; the semantics are recorded here verbatim and
   will be canonicalized in the schema registry.
5. Epistemic cost standing: M4 round-6 is instruction-compliance
   measurement. Any future round comparing copy *tendency* requires either
   prohibition removal (returning to naturalistic conditions) or a new
   instrument.
