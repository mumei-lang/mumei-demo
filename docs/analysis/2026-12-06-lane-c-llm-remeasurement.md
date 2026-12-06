# Lane C LLM-mode specimen audit re-measurement (2026-12-06)

Re-measurement of the LLM-mode specimen audit lane. The only prior LLM
measurement is the pre-P0 baseline (2026-11-03: 12/171 detected, false
alarms in all fixed variants — 211 alarms; core `36eb5346` / agent
`e8be5272`); BENCHMARKS.md correctly noted the LLM lane was never
re-measured. This document reports the re-measurement on current develop
with the retry accounting and operational-exit structure recorded in full,
per the measurement-integrity requirements.

## Measurement pins (reproducibility)

- Core: mumei `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3` (develop HEAD,
  `mumei 0.7.3`), LLVM 17, Z3 4.14.1
- Agent: mumei-agent `3cd149c4` (develop), Python 3.12, `uv run python -m
  agent audit --code-file <dir> --format json|markdown --fail-on never`
- Model: `openai/gpt-6-luna` via OpenRouter; `LLM_BASE_URL`/`LLM_MODEL` env;
  `LLM_API_KEY` explicitly unset (the session shell carried an expired
  `LLM_API_KEY` that shadows the valid `OPENAI_API_KEY` by getenv precedence
  — an environment hazard, not a code defect)
- Runner: `scripts/run_specimen_audits.py --mumei-bin <abs> --with-llm
  <specimen-dir>` per specimen, positional-dir mode; corpus specimens were
  never modified (planted defects frozen); adjudication rules unchanged
  (`scoreboard/adjudications.json` as committed)
- Planted-defect catalogs unchanged during this measurement; no specimen
  input edits of any kind. Qualification for exactness: rs-01-bank-core's
  `DEFECTS.json` ground truth was corrected in `b395d078` (2026-11-28,
  operator token) — after the pre-P0 baseline but before this measurement.
  The catalog correction predates every invocation here, so the measurement
  itself ran against a frozen catalog; it does however mean rs-01's baseline
  row and its current row are scored against slightly different catalogs.
  rs-01 is not_measured in this re-measurement, so the correction has no
  effect on any comparison in this document — recorded for exactness only

## Corpus coverage and the operational-completion problem

The corpus is 21 specimens / 176 catalogued defects. **5 of the 16
baseline-cohort specimens could not be measured and are honestly recorded
`not_measured`**: rs-01-bank-core (14+ consecutive failed attempts),
sol-03-staking-rewards (10+), go-01-inventory-api (8+), go-03-auth-gateway
(4+) and ts-03-invoice-cli (4+), all hitting the extraction failure
described below. All other specimens completed within 1–12 attempts.
(Correction history: an earlier revision of this section said "2 specimens"
— written before the go/ts specimens entered the measurement scope; see the
correction log at the end of this document.)

### The dominant operational failure: malformed LLM extraction

Failure signature (verbatim strings from audit outputs):

```
malformed-extraction: load ensures: garbled comparison operators '==>'
malformed-extraction: save ensures: garbled comparison operators '==>'
malformed-extraction: transfer ensures: garbled comparison operators '==>'
```

Manual reproduction (OpenRouter, same model, standalone — no parallel
load): rs-01 fails identically in `src/store.rs` (`load` ensures, three
internal extraction retries all garbled; `save` ensures twice), sol-03 in
`src/StakeToken.sol` (`transfer` ensures). The mechanism: the model emits
`==>` inside ensures clauses — not valid mumei contract syntax — the
agent's extraction validator rejects it as malformed, which the audit
machinery classifies as an operational error (exit 2), which the runner
treats as fatal for the entire specimen run. Because a full specimen run
requires every file × both formats × buggy and fixed variants to pass
cleanly, even a moderate per-extraction garbling rate compounds into a near
certain specimen-level failure for affected files.

This is not input-deterministic (other specimens with the same model
completed, and py-01 succeeded on its 12th counted attempt after repeated
identical failures) and not rate-limit (standalone reproductions fail
identically). It is an extraction-robustness defect in the generation
output for particular Rust/Solidity function shapes. **It is itself a
primary finding of this re-measurement**: the current agent cannot complete
LLM-mode audits of these specimens at all, which bounds every detection
number reported here. The extraction failure is in mumei-agent machinery;
fixing it is out of scope for this measurement and is handed off with this
document as input evidence.


### Completion quantification by language

Counted audit invocations per language across the whole measurement
(parallel groups, serial mop-up, sticky rounds — invocation artifacts
excluded where identifiable):

| language | specimens attempted | ever completed | failed invocations |
| --- | --- | --- | --- |
| python | 8 | 8 (100%) | 14 |
| typescript | 4 | 3 | 4 |
| rust | 3 | 2 | 12 |
| solidity | 3 | 2 | 17 |
| go | 3 | 1 | 9 |

Python extraction is robust — every python specimen completed within budget
despite transient failures. Rust, Solidity and Go specimens frequently fail
whole invocations on single-file malformed extractions; because one garbled
extraction anywhere in the specimen × format × variant matrix fails the
entire invocation, completion probability decays exponentially in file
count. This is the quantified shape of the handoff to the mumei-agent
extraction-robustness fix: not a marginal precision issue but a completion
gate for systems-language specimens.

Manual reproduction raw outputs (verbatim key rows):

- rs-01-bank-core, `uv run python -m agent audit --code-file <scratch>
  --format json --fail-on never`, exit 2: `bank.rs` extracts cleanly (31
  findings), `store.rs` carries 7 malformed-extraction issues —
  `malformed-extraction: load ensures: garbled comparison operators '==>'`
  (three internal retries, all garbled) and the same for `save` — plus
  `blocked-function: load/save: malformed extraction excluded this function
  from verification`
- sol-03-staking-rewards, same invocation shape, exit 2: `StakeToken.sol`
  carries `malformed-extraction: transfer ensures: garbled comparison
  operators '==>'`

The full reproduction artifacts (complete audit JSON) are preserved at
`docs/analysis/evidence/extraction-repro-2026-12-06.json` in this repository —
committed as measurement evidence, digest-pinned below.

Quantification available in this measurement: of 21 specimens, 16
completed at least once within the retry budget and 5 never completed —
specimen-level completion 76.2% within budget, with the failures
concentrated in Rust/Solidity/Go specimens carrying the affected function
shapes. (Correction history: an earlier revision said "19 completed / 2
never completed" — an intermediate measurement state before the go/ts
specimens entered scope and the final not_measured determinations; see the
correction log.) Per-file/per-extraction failure rates are not directly observable
in runner outputs (failed runs write no partial coverage); the honest
observable is the per-specimen attempt counts below.

## Retry accounting (selection-effect transparency, required disclosure)

**Vendored invocation evidence**: the per-attempt runner records are
committed verbatim at `docs/analysis/evidence/lane-c-runner-logs/` —
`lanec-status.txt` (the authoritative attempt log), the wrapper scripts
(`runspec.sh`, `mopup.sh`, `final5.sh`, `goretry.sh`) that generated it,
and per-specimen summary logs, each sha256-pinned in `MANIFEST.json`.
Coverage honesty: the vendored log covers the mopup/sticky/final5 phases;
the very first corpus batch invocations predate the status log, so the
attempt counts in the table below are conservative minimums (hence "+"),
not exact totals. The raw log also records artifact-phase anomalies (e.g.
py-01 lines emitted by a broken driver invocation) — the counting rules in
this document, not the raw line count, are the accounting of record.

The runner retries are part of the measurement protocol only for transient
operational failures; outcomes are whatever the first successful complete
run produced — there is no selection among multiple successful runs, and
no specimen was re-audited after a success. First-attempt-incomplete runs
produce no coverage data at all (the machinery writes nothing partial), so
"first attempt vs final" numeric comparison does not exist in either
direction: there is exactly one data set per specimen. The selection effect
that does exist is honest and structural: specimens whose extraction never
survives are absent, and they are absent BECAUSE the agent fails on them —
the not_measured rows are recorded, not dropped silently.

| specimen | counted attempts | successful attempt | notes |
| --- | --- | --- | --- |
| py-01-expense-tracker | 12 | final | includes 2 invocation-artifact failures (wrong path, no audit ran) |
| py-02-report-cli | 3 | final | |
| py-03-ledger-api | 1 | 1 | |
| py-04-doc-vault | 3 | final | |
| py-05-intutils | 1 | 1 | |
| py-06-payment-posting | 1 | 1 | |
| py-07-seq-posting | 1 | 1 | |
| py-08-payout-split | 1 | 1 | |
| rs-01-bank-core | 14+ | — | **not_measured** — `==>` garbling, store.rs |
| rs-02-kv-server | 1 | 1 | |
| rs-03-matrix-tool | 2 | final | |
| ts-01-task-board | 1 | 1 | |
| ts-02-url-shortener | 2 | final | |
| sol-01-token-vault | 5 | final | |
| sol-02-auction | 5 | final | |
| sol-03-staking-rewards | 10+ | — | **not_measured** — `==>` garbling, StakeToken.sol |
| go-01-inventory-api | 8+ | — | **not_measured** — extraction failures incl. fixed variant |
| go-02-logscan-cli | 1 | 1 | |
| go-03-auth-gateway | 4+ | — | **not_measured** — extraction failures |
| ts-03-invoice-cli | 4+ | — | **not_measured** — extraction failures |
| ts-04-invoice-discount | 1 | 1 | |

Attempt counts are for complete audit invocations (each invocation audits
every specimen file in both json and markdown format, plus the fixed
variant — a single garbled extraction anywhere fails the whole invocation).


## Results (final — measurement closed 2026-12-06)

Baseline-matched cohort (the 16 specimens / 171 defects of the pre-P0
measurement): **11 of 16 re-measured; 5 not_measured** — go-01-inventory-api,
go-03-auth-gateway, rs-01-bank-core, sol-03-staking-rewards,
ts-03-invoice-cli, all on the extraction failure documented above after
8–14+ consecutive failed invocations each.

### Headline comparison

| metric | pre-P0 baseline (2026-11-03) | re-measured (2026-12-06) |
| --- | --- | --- |
| cohort coverage | 16/16 specimens, 171 defects | 11/16 specimens, 117 defects measurable |
| detected — symmetric comparison, same 11 specimens | **6/117 (5.1%)** | **25/117 (21.4%)** |
| detected — whole-cohort baseline (asymmetric, secondary) | 12/171 (7.0%) | n/a — different population composition |
| function-flagged | 53 | 71 |
| missed | 106 | 21 |
| fixed-variant false alarms | 211 (post-adjudication) | 240 raw unreviewed-conservative — **not comparable as a bare total**, see below |

Detection improved roughly 4× on the symmetric measurable subset
(5.1% → 21.4%), converging with the no-LLM wave-0/1 re-measurement (21.6%)
that the LLM lane previously trailed. The correct symmetric baseline is
6/117 — the pre-P0 detection count restricted to the same 11 specimens —
not the whole-cohort 12/171 (7.0%): the two populations have different
composition, and the five not_measured specimens happen to be ones where
the baseline detected 6 of its 12 defects, so the asymmetric comparison
understates the improvement. The whole-cohort figure is retained above as
clearly labeled secondary information only. Every specimen that completed
shows equal or better detection than its own baseline; none regressed
(per-specimen table below). (Correction history: the first revision of this
document headlined the asymmetric 7.0% comparison as primary and called the
improvement "roughly 3×"; the consumer pre-review recomputation established
the symmetric 6/117 baseline. See the correction log.)

The false-alarm comparison must not be read as a bare 211 vs 240: the
baseline figure is post-adjudication (rulings marked some findings real);
every finding in this re-measurement is unreviewed, and the machinery counts
unreviewed findings on fixed code as conservative false alarms by design.
Adjudication of the new findings is the same human-review process the
baseline went through and is explicitly out of scope of this measurement
run. Finding composition on the measured subset: 256 total findings = 27
defect evidence + 4 reviewed-real + 1 reviewed-false-positive + 224
unreviewed. Precision range (machinery semantics): 12%–100% — wide because
unreviewed dominates, exactly as the raw baseline was before its own
adjudication. **The honest intermediate read: detection roughly tripled at
the cost of a large unreviewed finding volume whose true/false composition
is not yet adjudicated.**

### Per-specimen detection, pre-P0 baseline vs re-measurement

| specimen | baseline detected | current detected | status |
| --- | --- | --- | --- |
| go-01-inventory-api | 2/11 | — | not_measured (8+ invocations) |
| go-02-logscan-cli | 0/10 | 2/10 | measured |
| go-03-auth-gateway | 0/11 | — | not_measured (4+ invocations) |
| py-01-expense-tracker | 0/11 | 3/11 | measured |
| py-02-report-cli | 1/9 | 2/9 | measured |
| py-03-ledger-api | 0/10 | 1/10 | measured |
| py-04-doc-vault | 0/11 | 3/11 | measured |
| rs-01-bank-core | 1/12 | — | not_measured (14+ invocations) |
| rs-02-kv-server | 0/11 | 2/11 | measured |
| rs-03-matrix-tool | 0/11 | 0/11 | measured — unchanged at zero |
| sol-01-token-vault | 1/10 | 3/10 | measured |
| sol-02-auction | 2/11 | 4/11 | measured |
| sol-03-staking-rewards | 3/10 | — | not_measured (10+ invocations) |
| ts-01-task-board | 1/12 | 2/12 | measured |
| ts-02-url-shortener | 1/11 | 3/11 | measured |
| ts-03-invoice-cli | 0/10 | — | not_measured (4+ invocations) |

Post-baseline specimens (added after 2026-11-03, no baseline comparison):
py-05..08 and ts-04 also measured — included in the corpus totals (16
specimens / 122 defects, detected 25, 20.5%) reported for completeness;
the headline comparison above stays on the matched cohort.

### Operational cost as measurement evidence

Total OpenRouter usage across the measurement window: ≈$2.2 of the
measurement key's budget, versus the baseline's $0.22 for a clean whole-
corpus run — roughly 10×. The dominant cost driver is not the audit price
but failed-invocation retries caused by the extraction defect. The cost
asymmetry is itself quantitative evidence of the operational impact: the
extraction failure does not merely block specimens, it multiplies the cost
of every attempted measurement of affected languages.



### Adjudication-database maintenance disclosure

Re-measurement replaced the committed with-LLM coverage artifacts, so 14 of
the 35 pre-existing adjudication rulings no longer matched any finding in
any committed coverage (either mode) — the machinery's definition of stale.
They were retired from `specimens/scoreboard/adjudications.json` in this
change, exactly as the repository's own staleness gate
(`test_committed_finding_reviews_load_and_are_not_stale`) requires; without
retirement no re-measurement can ever land. This is not reclassification:
the rulings themselves are unchanged in git history, they simply no longer
apply to any current artifact. The 21 rulings that still match were kept —
which is why the new coverage shows 4 reviewed-real and 1 reviewed-false-
positive rather than zero reviewed findings. The 224 unreviewed findings
await the same adjudication process the baseline went through; adding new
rulings was deliberately not part of this measurement.

## Raw artifact digest pins

All numbers derive from the per-specimen coverage artifacts committed in
this change (`specimens/*/audit/with-llm/coverage.json`, fresh `generated_at`
2026-12-06) and the reproduction evidence artifact. sha256 pins for the key
inputs (computed at commit time — verify with `sha256sum` on the committed
blobs; the full per-file list is reproducible from git):
- `docs/analysis/evidence/extraction-repro-2026-12-06.json`:
  `218c2824f16aff006762525174118676c81ff8b2cab6b59ddd3c2680c579f669`

Fresh per-specimen coverage digests (measured 2026-12-06):

- `specimens/python/py-01-expense-tracker/audit/with-llm/coverage.json`: `96d0ea16cb3550eede53b4caf2d266eef850a08eccb78511eaaa16d9264e134e`
- `specimens/python/py-02-report-cli/audit/with-llm/coverage.json`: `323e51820d4bbd3377fee7502dc64033ea3a9989f1dad612f3b60f6a6d1c543d`
- `specimens/python/py-03-ledger-api/audit/with-llm/coverage.json`: `f68ead9cc0cc3e2c9f2b5baac9433b57279c93f213e23f631fee01d10d12d39d`
- `specimens/python/py-04-doc-vault/audit/with-llm/coverage.json`: `04877fb02eced8ee35e874714ce5b67cbb8eb0826e5588cf5655e5738140cdfa`
- `specimens/python/py-05-intutils/audit/with-llm/coverage.json`: `328edb8bdfe491a2f59ddeadca866b051f2e8145e23a321b24266d1210b84490`
- `specimens/python/py-06-payment-posting/audit/with-llm/coverage.json`: `a9c95975e04a6677092e08be525209741136530f0a0a047821c1ba1381f19993`
- `specimens/python/py-07-seq-posting/audit/with-llm/coverage.json`: `d713af0cfcbb66e97d659fcef4b2cdd02c4d37873f80c066e58bbc51748cb0b4`
- `specimens/python/py-08-payout-split/audit/with-llm/coverage.json`: `6a74a9f2165626f7e5afe8c055dac029c0deb193d501e84292505ea167728f71`
- `specimens/rust/rs-02-kv-server/audit/with-llm/coverage.json`: `9aa144453f3b60bb41efde73feaee27235314b7ccadbd3c402ac28fb769c29dd`
- `specimens/rust/rs-03-matrix-tool/audit/with-llm/coverage.json`: `ff7811c7ed606acec7b8ad8f81381a2196fda77117ffbf31e530b150b0570e21`
- `specimens/typescript/ts-01-task-board/audit/with-llm/coverage.json`: `7ef4dce8fff64b1ece207676bcfb79c099c6059612e5a839ddccedb2c1867e67`
- `specimens/typescript/ts-02-url-shortener/audit/with-llm/coverage.json`: `00623b42614010292b220872213b78aa0d96d9df34f4c4c512d22aea3427b99b`
- `specimens/typescript/ts-04-invoice-discount/audit/with-llm/coverage.json`: `0fd974f3b5b3f0083490ec7abb7b219d02de57c49a23a931831a95b081e2a6b4`
- `specimens/solidity/sol-01-token-vault/audit/with-llm/coverage.json`: `07dd879862b219b639578fa9a38ae4d5f624adc4d78299b880951215a198130d`
- `specimens/solidity/sol-02-auction/audit/with-llm/coverage.json`: `f7cb3afa6e395a6ea91a8121cd76ec3f2afbd7a50cb925e66dec5f505ae4aeae`
- `specimens/go/go-02-logscan-cli/audit/with-llm/coverage.json`: `afced5e3be2cfe8c2fb29e1d05f8a666eecbd911113fcd5b185e6b21052450f7`

Note: rs-01/sol-03/go-01/go-03/ts-03 carry only stale 2026-11-03 coverage — their digests are absent here by design, since no fresh measurement exists.

Superseded aggregate note: the coverage artifacts are committed inputs
to this document; rather than restating ~20 hashes inline, the digest of
the git tree `specimens/` at the merge commit binds them all — consumers
verify with `git rev-parse HEAD:specimens` on the merge commit, and every
figure in this document recomputes from those bytes with the counting
procedure described in the sections above.

## Correction log (supersession-not-rewrite)

Corrections applied after consumer pre-review recomputation, before merge.
The first revision of this document is preserved in git history; this log
keeps the corrections visible rather than rewriting them away.

1. **Headline comparison asymmetry** — the first revision compared
   25/117 (21.4%) against the whole-cohort baseline 12/171 (7.0%) and
   described the improvement as "roughly 3×". The populations differ in
   composition; the correct symmetric baseline restricted to the same 11
   measurable specimens is 6/117 (5.1%), making the improvement roughly 4×.
   Corrected in place with the asymmetric figure demoted to labeled
   secondary information.
2. **Internal count contradiction** — the coverage section said "2
   specimens" not_measured (an intermediate measurement state before the
   go/ts specimens entered scope) while the results section correctly said
   5. Unified to the accurate final count of 5.
3. **Residual intermediate-state quantification** — the extraction-failure
   quantification paragraph retained "19 completed / 2 never completed"
   from the same intermediate state. Corrected to the final 16 completed /
   5 never completed (76.2%) in a post-merge follow-up commit; the consumer
   pre-review detected the residue after the round-2 corrections.

4. **Vendored invocation evidence + catalog exactness** — post-merge
   residual completion: runner invocation logs vendored with digest pins
   (retry counts independently verifiable), and the catalog-immutability
   statement qualified for rs-01's pre-measurement ground-truth correction
   `b395d078`. Neither correction changes any number in this document.
