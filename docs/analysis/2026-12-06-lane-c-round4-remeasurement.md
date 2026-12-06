# Lane C round 4: LLM-mode specimen audit at temperature 0 (2026-12-06)

Result of the round pre-registered in
[2026-12-06-lane-c-round4-preregistration.md](2026-12-06-lane-c-round4-preregistration.md)
(merged in #783). All 21 specimens were measured on their first attempt, and
every audit report records LLM calls. No provider error occurred. Round 4
replaces round 3, which was void
([void record](2026-12-06-lane-c-round3-void.md)); none of round 3's numbers
is used here. The round-1 and round-2 records, the round-3 void record and the
committed `specimens/*/audit/with-llm/` artifacts are not modified. Every
number here is an LLM-lane hypothesis count. None of it is a verified result,
and it is reported as v0.7.4 readiness evidence.

## Pins

| input | pin |
|---|---|
| mumei-demo (scratch worktree) | `abeeccb0c46b46d44e8569accb87493b3f6b926d` (#783 merge; contains the #779 LLM-call gate) |
| mumei-agent | `f971acceda5001676d0084606ad6fd69eb337786` (#1679 merge) |
| mumei | `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3`, `mumei 0.7.3`, debug build, binary sha256 `0c211bf4745ef4f0bdaa75cf9132caf51d6947fcc1c0ec5e154f1e1a92b473e6` |
| model | `openai/gpt-6-luna`, endpoint host `openrouter.ai` |
| temperature | `0` (`run.json` → `protocol.llm_temperature`, `pins.llm_temperature`) |
| key | `LLM_API_KEY` set, `OPENAI_API_KEY` unset (recorded as booleans in `run.json`) |
| runner | `scripts/run_specimen_audits.py --with-llm`, one specimen per invocation, driven by `scripts/lane_c_round.py` |
| comparison inputs | baseline `412032fa^`, round 1 `412032fa`, round 2 `d6667a20` (#765 merge); the git blob and sha256 of each coverage file read are listed in `summary.json` → `inputs` |

The preflight completion returned HTTP 200 at 2026-12-06T13:51:23Z. The round
then ran as a single driver invocation from 13:51:24Z to 14:12:03Z. It was not
resumed or interrupted.

## Completion and retry accounting

| | round 2 | round 4 |
|---|---|---|
| specimens measured | 21/21 | **21/21** |
| former `not_measured` measured | 5/5, each on attempt 1 | **5/5, each on attempt 1** |
| invocations | 21 | 21 |
| failed invocations | 0 | 0 |
| specimens at the retry cap | 0 | 0 |
| audit reports with LLM calls | 37/37 | **37/37** (2 to 9 calls each, 169 in total) |
| total runner time | 5024.4 s | 4734.7 s (longest: go-01, 447.9 s) |

Each invocation's `attempts.jsonl`, stdout and stderr are vendored under
`invocations/<specimen>/` and pinned below. All 21 stderr logs are empty.

**Operator void rule.** A stricter rule was posted on #783 before the first
invocation: a single provider error (HTTP 401/402/403/429/5xx) or a single
`no LLM calls recorded` attempt voids the whole round. The rule was needed
because the key is shared with a concurrent contract-benchmark round. Neither
condition occurred. The rule's comment was created at 13:51:18Z, and the
round started at 13:51:24Z.

## Extraction profile

- **Planted variant:** 14 specimens `full_success`, 7 `partial` (go-01,
  py-01, rs-01, sol-01, sol-03, ts-01, ts-03), 0 `failed`.
- **Fixed variant (16 specimens have one):** 10 `full_success`, 6 `partial`
  (go-03, rs-01, rs-03, sol-03, ts-02, ts-03), 0 `failed`.
- **Gaps:** 44 `spec_extraction_gaps`. Every one has kind
  `garbled_comparison_operators` and action `clause_not_extracted`, as in
  round 2 (41). No extraction gap was worked on in this round.
- **Verification status of the 14 partial files:** 14 `unverifiable`, 0
  `verified`.

The set of partial specimens differs from round 2 in both variants. For
example, go-01 is partial in the planted variant here but was partial in the
fixed variant in round 2. At temperature 0 the garbling is still stochastic.

## Results

### Per specimen

Detection is `detected/catalogued`. Baseline is the pre-P0 measurement
(post-adjudication). Fixed false alarms are raw: unreviewed findings on fixed
code count as false alarms by the runner's design.

| specimen | former not_measured | baseline | round 1 | round 2 | round 4 | round-4 extraction (planted) | gaps | round-4 extraction (fixed) | gaps | fixed false alarms (raw) | attempts | seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| go-01-inventory-api | yes | 2/11 | not_measured | 4/11 | 5/11 | partial (full 3, partial 1) | 2 | full_success (full 4) | 0 | 30 | 1 | 447.9 |
| go-02-logscan-cli |  | 0/10 | 2/10 | 2/10 | 2/10 | full_success (full 1) | 0 | full_success (full 1) | 0 | 14 | 1 | 134.3 |
| go-03-auth-gateway | yes | 0/11 | not_measured | 4/11 | 4/11 | full_success (full 3) | 0 | partial (full 2, partial 1) | 5 | 33 | 1 | 318.3 |
| py-01-expense-tracker |  | 0/11 | 3/11 | 3/11 | 3/11 | partial (full 3, partial 1) | 1 | full_success (full 4) | 0 | 20 | 1 | 318.3 |
| py-02-report-cli |  | 1/9 | 2/9 | 2/9 | 2/9 | full_success (full 2) | 0 | full_success (full 2) | 0 | 11 | 1 | 219.4 |
| py-03-ledger-api |  | 0/10 | 1/10 | 1/10 | 1/10 | full_success (full 2) | 0 | full_success (full 2) | 0 | 22 | 1 | 264.2 |
| py-04-doc-vault |  | 0/11 | 3/11 | 3/11 | 2/11 | full_success (full 2) | 0 | full_success (full 2) | 0 | 13 | 1 | 265.3 |
| py-05-intutils |  | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 24.9 |
| py-06-payment-posting |  | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 31.6 |
| py-07-seq-posting |  | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 30.3 |
| py-08-payout-split |  | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 26.1 |
| rs-01-bank-core | yes | 1/12 | not_measured | 4/12 | 4/12 | partial (full 2, partial 1) | 2 | partial (full 2, partial 1) | 5 | 36 | 1 | 389.8 |
| rs-02-kv-server |  | 0/11 | 2/11 | 2/11 | 2/11 | full_success (full 1) | 0 | full_success (full 1) | 0 | 8 | 1 | 139.0 |
| rs-03-matrix-tool |  | 0/11 | 0/11 | 0/11 | 0/11 | full_success (full 1) | 0 | partial (partial 1) | 6 | 21 | 1 | 149.9 |
| sol-01-token-vault |  | 1/10 | 3/10 | 3/10 | 3/10 | partial (full 3, partial 1) | 1 | full_success (full 4) | 0 | 42 | 1 | 425.6 |
| sol-02-auction |  | 2/11 | 4/11 | 4/11 | 5/11 | full_success (full 3) | 0 | full_success (full 3) | 0 | 24 | 1 | 337.1 |
| sol-03-staking-rewards | yes | 3/10 | not_measured | 5/10 | 5/10 | partial (full 3, partial 1) | 1 | partial (full 2, partial 2) | 6 | 55 | 1 | 419.8 |
| ts-01-task-board |  | 1/12 | 2/12 | 2/12 | 1/12 | partial (full 1, partial 1) | 6 | full_success (full 2) | 0 | 31 | 1 | 266.0 |
| ts-02-url-shortener |  | 1/11 | 3/11 | 3/11 | 3/11 | full_success (full 2) | 0 | partial (full 1, partial 1) | 4 | 33 | 1 | 253.5 |
| ts-03-invoice-cli | yes | 0/10 | not_measured | 3/10 | 1/10 | partial (full 1, partial 1) | 1 | partial (full 1, partial 1) | 4 | 30 | 1 | 229.7 |
| ts-04-invoice-discount |  | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 43.7 |

### Cohorts

| cohort | specimens / defects | baseline | round 1 | round 2 | round 4 |
|---|---|---|---|---|---|
| R. round 4 vs round 2, symmetric (primary) | 21 / 176 | — | — | 45/176 (25.6%) | **43/176 (24.4%)** |
| B. round 4 vs baseline, symmetric | 16 / 171 | 12/171 (7.0%) | — | 45/171 (26.3%) | **43/171 (25.1%)** |
| C'. round 4 vs round 1, symmetric | 16 / 122 | — | 25/122 (20.5%) | 25/122 (20.5%) | **24/122 (19.7%)** |
| A. former `not_measured` vs baseline | 5 / 54 | 6/54 (11.1%) | not measured | 20/54 (37.0%) | **19/54 (35.2%)** |
| D. whole round-4 corpus | 21 / 176 | — | — | — | 43/176 (24.4%) |

The round-2 column of B and A is read from the round-2 report. R and D cover
the same 21 specimens because both rounds measured all of them.

Function-flagged and missed defects:

| cohort | round 2 flagged / missed | round 4 flagged / missed |
|---|---|---|
| R | 102 / 29 | 98 / 35 |
| B | 100 / 26 | 97 / 31 |
| C' | 71 / 26 | 68 / 30 |
| A | 31 / 3 | 30 / 5 |

Detected defect IDs, round 4 against round 2 (cohort R): 16 specimens detect
the same IDs. Five differ:

| specimen | gained | lost |
|---|---|---|
| go-01-inventory-api | GO01-D03 | — |
| sol-02-auction | SOL02-D04 | — |
| py-04-doc-vault | — | PY04-D10 |
| ts-01-task-board | — | TS01-D07 |
| ts-03-invoice-cli | — | TS03-D03, TS03-D04 |

How to read the cohorts:

- **Cohort R** is the primary pre-registered comparison: 43/176 against
  45/176, with 2 IDs gained and 4 lost. This is one run per round. The
  difference combines temperature 0, the mumei-agent commits between
  `3aae5c05` and `f971acce` (#1671 to #1679, disclosed in the
  pre-registration), and run-to-run model variance. This round can't
  separate them and doesn't attribute the difference to temperature.
- **Run-to-run variance at temperature 0.** Round 2 repeated round 1's IDs
  exactly on the 11 specimens of the round-1 headline cohort. Round 4 does not repeat round 2's:
  5 of 21 specimens differ. Temperature 0 did not make the hosted model
  reproducible. ts-03 lost two defects; its planted file is partial in
  both rounds.
- **Cohort A:** the five former `not_measured` specimens detect 19/54 against
  6/54 at baseline. Their gain over baseline holds in a second run.

### Fixed-variant false alarms (raw, unadjudicated)

| cohort | round 2 (raw) | round 4 (raw) |
|---|---|---|
| R | 435 | 423 |
| B | 435 | 423 |
| C' | 262 | 239 |
| A | 173 | 184 |

These are not compared against the baseline's adjudicated 211 (B) or 91 (A).
Round 4's planted findings total 431: 46 defect evidence, 5 reviewed real,
3 reviewed false positive and 377 unreviewed.

## Selection effect

No specimen is `not_measured` in round 4 or round 2, so cohort R has no
selection gap, and the pre-registered measured-vs-unmeasured split is empty.
Two effects remain:

- **Round 3 was voided, not filtered.** Round 4 is a fresh full run, not a
  completion of round 3. No round-3 attempt was reused, including the five
  specimens that had LLM calls in every report.
- **Partial files.** Omitted clauses make those files `unverifiable`, which
  removes them from deterministic verification. Detection there relies on
  LLM findings alone. The partial set changes from run to run, so per-specimen
  differences can come from extraction rather than from findings.

## Deviations from the pre-registration

- **Adjudication.** As in rounds 1 and 2, the unchanged runner applies the
  committed `scoreboard/adjudications.json` and finding reviews, although the
  pre-registration says "none in this round; findings stay raw". No defect
  adjudication applied, so every detection count is unaffected. Eleven finding
  reviews matched. Eight are on planted findings (5 `real`, 3
  `false_positive`), which only reclassify findings. Three are on fixed
  findings (go-01, py-01 and sol-01, all `real`). The three fixed matches lower
  the fixed false-alarm total by 3, so the fully raw figure for cohort R is
  426. The vendored `audit.json` files keep every finding unscored.
- **Operator void rule.** The rule above is stricter than the
  pre-registration and was added before the run. It did not trigger.
- A byte scan of all 160 evidence files for the provider key value found no
  matches.

## Digest pins

Evidence directory: `docs/analysis/evidence/lane-c-round4-2026-12-06/`.

| file | bytes | sha256 |
|---|---|---|
| `MANIFEST.sha256` | 21136 | `558f97aee9623ab0b03f4a950c3688062ecd63d821ae0605a7842c890aa3fbda` |
| `summary.json` | 52401 | `a023b2283dd1b9ab18dc0f2ab70d9207090a8e8b7e0ca02f8dbf6ed0296433e1` |
| `run.json` | 2130 | `925c028d96156854db0718e233fa0132ae5a3c2aa215bbfeb6c4a2f0037621cd` |

Protocol (#783 merge), canonical patch digest:

- `patch_digest_input = git diff --binary --full-index abeeccb0c46b46d44e8569accb87493b3f6b926d^1 abeeccb0c46b46d44e8569accb87493b3f6b926d`
- sha256 `9832a3db5df8724c9882d17ac754d1ad44d19da5218df3d8f59e252df5264bd0`,
  9056 bytes, git blob `7f57e71f3233eaeb9da8769161e16fd0e3e4ba4d`

Evidence and report (#792 merge), canonical patch digest, added after merge
because a PR can't contain its own merge digest:

- `patch_digest_input = git diff --binary --full-index dfafcf3fbb736d58081aafc60963f59e5b5b0e92^1 dfafcf3fbb736d58081aafc60963f59e5b5b0e92`
- sha256 `4dc283a4b87470ebdce8183135f801e3d6b01bfa6c5b0f183c5b865e4b9c2f97`,
  4535228 bytes, git blob `5811536c1de85f391f01131c5fab33dfacbb9661`

Every file in the round, as listed in `MANIFEST.sha256` (paths relative to
the evidence directory). This covers every `coverage.json` and `audit.json`
the numbers derive from and every invocation log:

| file | bytes | sha256 |
|---|---|---|
| `artifacts/specimens/go/go-01-inventory-api/audit.json` | 134843 | `fd17f4fa1717a6d1bda3718299f4ea0861d323d095ca8da0f7f65e14b4307a1d` |
| `artifacts/specimens/go/go-01-inventory-api/audit.md` | 8658 | `0a402c86009cb5b3a16a8d3d00746167e49bb8b2c2fab2c49b02cb1915c8516c` |
| `artifacts/specimens/go/go-01-inventory-api/coverage.json` | 35970 | `cbb0660b44b38f49e9989eb709f54e2ff7a7daf7a2099b5e154af3d5b5b5edae` |
| `artifacts/specimens/go/go-01-inventory-api/fixed/audit.json` | 125817 | `92883c44a570df518c9d3cfdebe3c1390b31d07cd4a3eeddba2795ca5bf7806a` |
| `artifacts/specimens/go/go-01-inventory-api/fixed/audit.md` | 5597 | `f26fdd939c91fd3ec0d5fb0c5c8df06b11bd3288900e58b4a6fcd014bf6c80f3` |
| `artifacts/specimens/go/go-02-logscan-cli/audit.json` | 42745 | `5e8ce8369de6a8d50af25c6b760ee1b764161081566a899fb63e8e82eb891961` |
| `artifacts/specimens/go/go-02-logscan-cli/audit.md` | 6371 | `531b74c5523c055ad6987c16a58a1a1e6a976430978e18930f3712dc14cf8381` |
| `artifacts/specimens/go/go-02-logscan-cli/coverage.json` | 17175 | `bb1b1ce78f85918919518c3d1cce93765d198f9ebd0d72588348a03f680eef19` |
| `artifacts/specimens/go/go-02-logscan-cli/fixed/audit.json` | 44264 | `00a81d25e0786fad995c230628d68930f94f0564cdd94fdd38678c9953b3b528` |
| `artifacts/specimens/go/go-02-logscan-cli/fixed/audit.md` | 4706 | `2cf4b219b4e18479d33ceba3103125404f610f00a4b7f24f447e58849440a6a7` |
| `artifacts/specimens/go/go-03-auth-gateway/audit.json` | 87919 | `dba8537cd6fc0762b100037307fbe93f0df9921630a4e99a686fe788023a0752` |
| `artifacts/specimens/go/go-03-auth-gateway/audit.md` | 8177 | `5b3c861a1fe3517e6cd8648f6abcc2a4e6fd212d065fcd42b28a9b02be794217` |
| `artifacts/specimens/go/go-03-auth-gateway/coverage.json` | 25479 | `2616818a8a3c641ba59b71d7d6c2d7ee67a92b24247126c852f2d8b546e34487` |
| `artifacts/specimens/go/go-03-auth-gateway/fixed/audit.json` | 128677 | `54d6261c99b463e487483f97805165b80a520fd08fd2b049f45361f926d3862a` |
| `artifacts/specimens/go/go-03-auth-gateway/fixed/audit.md` | 4414 | `82c8f9c8ef969a73313cfd19ed6a8f85cbc40fc97fad14b262966a465ba7eeda` |
| `artifacts/specimens/python/py-01-expense-tracker/audit.json` | 101020 | `df7866ddf095c786167088005668ae272c136551a071eb4f4f8ae7daa53d8b43` |
| `artifacts/specimens/python/py-01-expense-tracker/audit.md` | 7363 | `e080319bfd15ad021f434a7761d8a96ea6f97e3362c13c5b3ccb50151f97d11e` |
| `artifacts/specimens/python/py-01-expense-tracker/coverage.json` | 18848 | `5f968216e1d57d4155c28930a40c8f3a6a74f938ab5da062da30bf92d0d695b3` |
| `artifacts/specimens/python/py-01-expense-tracker/fixed/audit.json` | 108823 | `9850c3ae0aa151168606e9788b5dc5336c61d19dce985e628d0cf94c67cf2621` |
| `artifacts/specimens/python/py-01-expense-tracker/fixed/audit.md` | 6030 | `8b3a9a2727f22a5f6e4080e86d4b4db2e016e88198c65708a8a1cca51e25311d` |
| `artifacts/specimens/python/py-02-report-cli/audit.json` | 56024 | `99c9756c7ddeb9b34c90905dbec3f7efe4affa5f059427aa040e0d1ced11f55b` |
| `artifacts/specimens/python/py-02-report-cli/audit.md` | 6331 | `25770794ec9c00a11e3889b27081e958a131febba0bc35e59fdc6a204dfd9155` |
| `artifacts/specimens/python/py-02-report-cli/coverage.json` | 12255 | `f29fa1c0cb001e37355da2669039cdde22f0cc92555b4d71cfe79d174f6a2270` |
| `artifacts/specimens/python/py-02-report-cli/fixed/audit.json` | 60777 | `093e0b8d88a99c21744cde40503a90a081ac65b777eb32d34628242843df7b29` |
| `artifacts/specimens/python/py-02-report-cli/fixed/audit.md` | 6573 | `4f5e3220247c3556002b71d37ef1e28e200d5e107683df9ffe516f406186cc9e` |
| `artifacts/specimens/python/py-03-ledger-api/audit.json` | 101357 | `6daf0eb1d22446339bcaa1b95c19f13a2ecfd0ce12bf69805fbe740106f2d167` |
| `artifacts/specimens/python/py-03-ledger-api/audit.md` | 6563 | `668ae4a70a237422d8a10b8585aaa17ddd69fb072d3abf9325aef38081ebd052` |
| `artifacts/specimens/python/py-03-ledger-api/coverage.json` | 21295 | `d6c59e35e4eee41739466f267ae9a9b48a2ea4a410abfbb95c3587d454e9ebb6` |
| `artifacts/specimens/python/py-03-ledger-api/fixed/audit.json` | 100223 | `13e626baec29a504b1c006f59d038d8d243f8400a5bb23a18cdb5ddc59440725` |
| `artifacts/specimens/python/py-03-ledger-api/fixed/audit.md` | 5471 | `9610e8493942ea3b4ea84bdb6cb6cae96f23bf6f5d3cd1e5782758cee93eb255` |
| `artifacts/specimens/python/py-04-doc-vault/audit.json` | 97802 | `29677053d94a54ca2c7bf9e3a4205951995482c6d51d22ca78dad478551722cc` |
| `artifacts/specimens/python/py-04-doc-vault/audit.md` | 6123 | `40bb407b2c94447e414edbc94dd103a4ba5dd67a498d54d445933769f6b65e13` |
| `artifacts/specimens/python/py-04-doc-vault/coverage.json` | 16696 | `c68b60c67cd5926062f59778a59c0e750a38cf1bf528328e6f1e7a7569f92289` |
| `artifacts/specimens/python/py-04-doc-vault/fixed/audit.json` | 101375 | `71ba551071ae033f4b5aa77cc78081b2dfcbe2d177d64fcd12e1ec1b3ba487a5` |
| `artifacts/specimens/python/py-04-doc-vault/fixed/audit.md` | 4418 | `6231ceef0524779e9f38064b19cb42ef7d9ede821a303a3b31d497629ceac6eb` |
| `artifacts/specimens/python/py-05-intutils/audit.json` | 11273 | `7ecaabb08ace1e26460e9bb75d6f1653529265487c747c18f80322667da1ba85` |
| `artifacts/specimens/python/py-05-intutils/audit.md` | 1502 | `19cce2f54f3c6f5934df971539627c3e6867ffd3b665f23125ccd3b7a48da892` |
| `artifacts/specimens/python/py-05-intutils/coverage.json` | 1496 | `e4cb72494bf66161803097146f6b657ca9c2f3182405a6ac714f5a80465d54a1` |
| `artifacts/specimens/python/py-06-payment-posting/audit.json` | 11392 | `bd5d6bc277fb62ebe9951da330605306d4d339c4f624245957db610776f884d7` |
| `artifacts/specimens/python/py-06-payment-posting/audit.md` | 1515 | `71ff6aee63b573ba793fe681f7dbab05a7dcc9aaf1f031d3dbd9fbd5a0bdf028` |
| `artifacts/specimens/python/py-06-payment-posting/coverage.json` | 1505 | `9eb227c3931f8a1c27a694ac4c601c7cefa313287e788cb5f86fe7e414e972c3` |
| `artifacts/specimens/python/py-07-seq-posting/audit.json` | 10833 | `73a38d720d88ebbb6e951e35285193ca23dcc302750ace009f2ee6fca81c83cb` |
| `artifacts/specimens/python/py-07-seq-posting/audit.md` | 1511 | `919e1e5c8c8e1b2b680576a050ea0519b30a247a10d77dbdaa2f0e855f78513a` |
| `artifacts/specimens/python/py-07-seq-posting/coverage.json` | 1506 | `955cdcb3e52c04b2e338436eb08d413b8cc9f13220b74af6046ce59dd5f05767` |
| `artifacts/specimens/python/py-08-payout-split/audit.json` | 10820 | `e6ce20f5055e40cc6223dabd0fce87e45eeef5fd6274cb12e78716b107902d26` |
| `artifacts/specimens/python/py-08-payout-split/audit.md` | 3439 | `dc806058f39b86775ca4d1f4df7ead5710ae04e0676218f10d3e7949c059fb78` |
| `artifacts/specimens/python/py-08-payout-split/coverage.json` | 1503 | `8dcce2b32c695c35717474137e3acf1b8128bba0f8a5d35d2e1d7604212dfc07` |
| `artifacts/specimens/rust/rs-01-bank-core/audit.json` | 105939 | `6ce93219a8e344031feb536adde66146f511a87bafebfc4af90c1816535ab12b` |
| `artifacts/specimens/rust/rs-01-bank-core/audit.md` | 8064 | `2071392683c3db3a94f32edc4e1fe122611887cb51cc14e11013bd6b76d9791d` |
| `artifacts/specimens/rust/rs-01-bank-core/coverage.json` | 23882 | `61aad52fa7658d3b89b3ddb26804fe0d992cd79b0593006cb01c00b74e4c7b7d` |
| `artifacts/specimens/rust/rs-01-bank-core/fixed/audit.json` | 132890 | `6743b1475ef789749067127c2adfa45b7e5c71463dbc691de21c29255312d7c5` |
| `artifacts/specimens/rust/rs-01-bank-core/fixed/audit.md` | 4140 | `7fd0e207ba9b7457a8fc6091cb79f6e39124c3ebdbf3024a75250be45ff4fa15` |
| `artifacts/specimens/rust/rs-02-kv-server/audit.json` | 56276 | `4070e83295a0aa3b81d0107880d772e8af6577ad5b0dd8baeb359f49f1a17381` |
| `artifacts/specimens/rust/rs-02-kv-server/audit.md` | 6693 | `fc631342048a61d8e98946be1b6e4b3736cc3e32aea6f60b3f73c4091a776b0b` |
| `artifacts/specimens/rust/rs-02-kv-server/coverage.json` | 15683 | `cd5084e6419f678bfec50f58fbfa5e530a0266dcc33b637c55afe7a75840f444` |
| `artifacts/specimens/rust/rs-02-kv-server/fixed/audit.json` | 49282 | `8de264d73bb974c53d967b956612e4b881b32a80bbd3894772d4f5855418dc5a` |
| `artifacts/specimens/rust/rs-02-kv-server/fixed/audit.md` | 5238 | `6c855a86736ca98d7136796b9a5f3fc44f8a4aa72526ba8614cfd98066adc939` |
| `artifacts/specimens/rust/rs-03-matrix-tool/audit.json` | 47730 | `f7e9577e67cd7ddbc11d78b30718de9fd54577b0a07c2b49fee36fbcc674e0d1` |
| `artifacts/specimens/rust/rs-03-matrix-tool/audit.md` | 2860 | `e61c6b923bbf4143621c6e5e330bcf616a34993bf978ffaa5100190c03504af0` |
| `artifacts/specimens/rust/rs-03-matrix-tool/coverage.json` | 15285 | `ad9257cdefea4930be483224b40d0440e2871a99f8a2a194ae5a38162a089d7e` |
| `artifacts/specimens/rust/rs-03-matrix-tool/fixed/audit.json` | 73826 | `961363aad0a83b82080d4d5f976f5d894633da84c4ccfbff3535082c90986b6d` |
| `artifacts/specimens/rust/rs-03-matrix-tool/fixed/audit.md` | 6267 | `bd47167fc9cd5dff87a5f69303d762195e30162bbd4416ae86052efdf6a54bb0` |
| `artifacts/specimens/solidity/sol-01-token-vault/audit.json` | 166303 | `36e01abd83a21a747a7364f8c36017356c1329c8482cbab05a869873610d8650` |
| `artifacts/specimens/solidity/sol-01-token-vault/audit.md` | 10149 | `e4e5a123e5122a7e62bd5f2540248414535c03c35e2e935884c685ad3cc81bc1` |
| `artifacts/specimens/solidity/sol-01-token-vault/coverage.json` | 42316 | `aaed5c8ed34be20ee52753dbe98179b91871df8404d4dec177ea8bbac7a90c51` |
| `artifacts/specimens/solidity/sol-01-token-vault/fixed/audit.json` | 177703 | `361af301a200b4fcd693c7e6b930c143a22b20da0f730171a66009417442b4f1` |
| `artifacts/specimens/solidity/sol-01-token-vault/fixed/audit.md` | 6914 | `4a3f64e626e4805b565af0ce3dfdad25b410fefeef8138e96f45b49c7d744745` |
| `artifacts/specimens/solidity/sol-02-auction/audit.json` | 156824 | `2e9276c26f928a36cd0cef7def134cd71a321544d7b2e52d1a381deaca83be52` |
| `artifacts/specimens/solidity/sol-02-auction/audit.md` | 11350 | `bb9734aeca70d892d6986e347cc07f5c17f8c0601a822d2f2e518029f382b1f5` |
| `artifacts/specimens/solidity/sol-02-auction/coverage.json` | 37593 | `63b100c01d8918bc8fc0e5c6998b2d3d917a2602a9dad8bad5cd18b01aa88e3e` |
| `artifacts/specimens/solidity/sol-02-auction/fixed/audit.json` | 126181 | `82a250e9507d4188922cad94f0e3088dfc41eceeebc5892e26f2857a80f483bf` |
| `artifacts/specimens/solidity/sol-02-auction/fixed/audit.md` | 6243 | `d93e11f33d5b6306e858864df9b28df026d01bef78a2887dcd5236a931351683` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/audit.json` | 226957 | `de2359f21ae0637f3e49185d8ff6c34512b8b39a029344b1eca2eda5eaeb6b7d` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/audit.md` | 11805 | `0a270608fc3d4953bd04a63eb6e0a4160aa33f8dc050905395456eb77b9e57b8` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/coverage.json` | 51560 | `46297cc68532de5f426073d736f8ac8bafbb568261e8b5b409a32c95ae2d247e` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/fixed/audit.json` | 255825 | `a24831fab2b28fd8879a061aae86286db51d89adbdfe4b152f4d6f842d1840ea` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/fixed/audit.md` | 8299 | `5677683e21c209b127d399b9ec7bb81d7f17f20ff6fd9524e6dd1237e2a26435` |
| `artifacts/specimens/typescript/ts-01-task-board/audit.json` | 141472 | `51ff35bc8fb455de0c3f3865a1afcb231c4893bc7f7a24f556bd39952afdba78` |
| `artifacts/specimens/typescript/ts-01-task-board/audit.md` | 7443 | `65058462533eec6ee963e8b7b67e8f5ed7a0237c628afe6c8bb775d597be1df2` |
| `artifacts/specimens/typescript/ts-01-task-board/coverage.json` | 38637 | `35ef9f3a5d25623f54580977fbd24e0d11f72a4f9e96f79e60d911ed0bc01ab3` |
| `artifacts/specimens/typescript/ts-01-task-board/fixed/audit.json` | 103983 | `d48628dc7b98d51f544b5634b203fc056eec0bb3b307f1919e93a1cb6be6ea42` |
| `artifacts/specimens/typescript/ts-01-task-board/fixed/audit.md` | 6788 | `44650bc67f5ae77ad60bd6b57eda6fb7931945d2e6931dd40d81c4bd53d27443` |
| `artifacts/specimens/typescript/ts-02-url-shortener/audit.json` | 110075 | `3282288b881737edce737c381946cab7a9cd4f737185fa0da96575aadbfcae95` |
| `artifacts/specimens/typescript/ts-02-url-shortener/audit.md` | 6954 | `2aca028648605463cbd92151016249e17a2b1e2bdb21b44379fe7f8383b1aa53` |
| `artifacts/specimens/typescript/ts-02-url-shortener/coverage.json` | 32604 | `59f868b8ef31fccd848cb496da11a9db84ab00f5b7ce69b83dd0ce3ba815a30c` |
| `artifacts/specimens/typescript/ts-02-url-shortener/fixed/audit.json` | 107654 | `8d14ec02ee61677d0ef0e27ca4175c07ab61cb126f9c0e92c4b1e21852790e0e` |
| `artifacts/specimens/typescript/ts-02-url-shortener/fixed/audit.md` | 5144 | `2683d33425321cb9e8fdf7dd41bf4080fe2084e7910605babcb2248291a1f424` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/audit.json` | 90188 | `0fd8f7b400743a13d1630826a754324911e9959881ac41c2e15173235687f866` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/audit.md` | 5901 | `7ed10d9b3cb1c1b5ae54a58876fce2186ba7f502827ce6bcc5e22662aec993a1` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/coverage.json` | 28608 | `341deba7029ed4bde1226c12fb754c4d8efbfb01c81bf6e355019c8ed58fcd68` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/fixed/audit.json` | 96830 | `4130fdc7e37aa681344d1d1c8e2ff8e180c522d9f19180498913b909ea6526bb` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/fixed/audit.md` | 6848 | `faca13798eb2691c6839fdd164388f0e0bd71b8e905fc745bd4573b9ef27ec07` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/audit.json` | 12966 | `dd1eadf1b6e41eb781f6789b703e99f769b4e4f1ad808d4a99727b88bc55d617` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/audit.md` | 2950 | `22e37fc70eb52270dd568bfcd134205dacca5673bdc01f476ef79aba00065244` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/coverage.json` | 2191 | `e467c126e5dd68ec2b91c4c405c2b620368a795c3b5451dc21c9d65db22ccc2a` |
| `invocations/specimens/go/go-01-inventory-api/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-01-inventory-api/attempt-01.stdout` | 150 | `d38322b140c4f41beaa194c72975a173adddffd6f241063556909d4fef0b8105` |
| `invocations/specimens/go/go-01-inventory-api/attempts.jsonl` | 390 | `26a266abad1d5b35e108b5978c4707d100a3e80287a3541140ea6f10c03bbd3c` |
| `invocations/specimens/go/go-02-logscan-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-02-logscan-cli/attempt-01.stdout` | 147 | `e8444e4f50e4295a3faca2e0d2ddc7c7a6c98407bc743aa5e238bc91dd46431a` |
| `invocations/specimens/go/go-02-logscan-cli/attempts.jsonl` | 388 | `1c4fbf1a088adfea7a2116c6a1fb45d02d7c3beb83103ca19cd830bf4cccf8c7` |
| `invocations/specimens/go/go-03-auth-gateway/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-03-auth-gateway/attempt-01.stdout` | 148 | `ee5e325765fce2e2657edd487ed9f98b79321dd84e6c79bfe982661f32ab10b1` |
| `invocations/specimens/go/go-03-auth-gateway/attempts.jsonl` | 389 | `4444dc2494d631aada411a099e83a2092b9f1dc8a85e62a926c1c1cba2a79bae` |
| `invocations/specimens/python/py-01-expense-tracker/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-01-expense-tracker/attempt-01.stdout` | 151 | `09a9c89224894bfc57baaea65052e37cdbf5a90d156e16aca599985e59210c76` |
| `invocations/specimens/python/py-01-expense-tracker/attempts.jsonl` | 396 | `e9e773a7d7c638a935519bef4f7002ce516ec61de4ae8991c8ba5365e9228724` |
| `invocations/specimens/python/py-02-report-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-02-report-cli/attempt-01.stdout` | 144 | `6f09841e03c3da5d0355f359a7a88e14becf714273f523793f7c3aafc07c3739` |
| `invocations/specimens/python/py-02-report-cli/attempts.jsonl` | 391 | `c2619cb4a808c9323518fe82b95428d60fd5edb0978f874f28f876eac63579f4` |
| `invocations/specimens/python/py-03-ledger-api/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-03-ledger-api/attempt-01.stdout` | 147 | `3eff71a7cd32a110dd627d1d00d0cd45c773dedcaef28f698ae14f8116565d4f` |
| `invocations/specimens/python/py-03-ledger-api/attempts.jsonl` | 391 | `cac171d2213accbf9e280f33aef99461415f14ed5a4aa13ea5db9f1faf8dd400` |
| `invocations/specimens/python/py-04-doc-vault/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-04-doc-vault/attempt-01.stdout` | 145 | `608fc0a537e6b264d8cdf16b4c5040862a5414281c61d192c827023c1f032590` |
| `invocations/specimens/python/py-04-doc-vault/attempts.jsonl` | 390 | `0bc19abe4b09ba623411c308abb4297c38f9b8ccefff89358e556796e7ba4380` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stdout` | 99 | `b48e74bb92701f38a24dfc319bf297ea292ec8b8efb305618992bb367888ce25` |
| `invocations/specimens/python/py-05-intutils/attempts.jsonl` | 388 | `fa68e32623ff89ec563e3de47c29a7ba849338575ee345f5d47f7f761444e757` |
| `invocations/specimens/python/py-06-payment-posting/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-06-payment-posting/attempt-01.stdout` | 106 | `e6ed3ed635f94f64edc3ae411081a8cae916fb8fa564bf4efe321525404ac870` |
| `invocations/specimens/python/py-06-payment-posting/attempts.jsonl` | 395 | `6613ded08261fe2d38f3d57e35c734aed8248becde3fea6f315ce73298610d0a` |
| `invocations/specimens/python/py-07-seq-posting/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-07-seq-posting/attempt-01.stdout` | 102 | `8cf697936ea7f712738664fc2667da6a34f26b9b7d1b62f80f9a0411224bfe23` |
| `invocations/specimens/python/py-07-seq-posting/attempts.jsonl` | 391 | `8b2b1703df1cbcdcf6d57c4003849b725c46f3dce54da9e8bb06021f14642fbe` |
| `invocations/specimens/python/py-08-payout-split/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-08-payout-split/attempt-01.stdout` | 103 | `6abe64b68789d34fdfe050682a7aa0a6814d4546f2f4f3883385ecfb04a85567` |
| `invocations/specimens/python/py-08-payout-split/attempts.jsonl` | 392 | `9ce2f01fa3b23768c720fdbacb7309771b2cb017d9b6aeab7e1e87bed4ddc73f` |
| `invocations/specimens/rust/rs-01-bank-core/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-01-bank-core/attempt-01.stdout` | 146 | `0f1d07748b7abd6cb721c59fee8cf0a2c07f7f1d3674d1f24736a83127caf2dd` |
| `invocations/specimens/rust/rs-01-bank-core/attempts.jsonl` | 388 | `7701eab57e91dd72f1ce62a6038be752be8ae0d0a2b6efa5fa14c7d4fe11558a` |
| `invocations/specimens/rust/rs-02-kv-server/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-02-kv-server/attempt-01.stdout` | 144 | `8250f0a85faafbb0a570e09daf3d5fcfa8097ee8e1cfbf57d6169088696f0eb5` |
| `invocations/specimens/rust/rs-02-kv-server/attempts.jsonl` | 388 | `d6202f8cdda9e611310e14e1e6ef60997eef30ea7712630fb069cbfb113b1f9b` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempt-01.stdout` | 147 | `7586015d88500a6a154b0339d04fc05a4c578f23dff072f4a0e6ff3a188eaf02` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempts.jsonl` | 390 | `729ac72e506fde9e65f445077985349a8340a6d159322ad7d3b42539e73edbbf` |
| `invocations/specimens/solidity/sol-01-token-vault/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-01-token-vault/attempt-01.stdout` | 149 | `9bf7344e13e924e5b2d3ed8b60eb4c167d8df8227e4ce32b1cc558ebc3df5c2c` |
| `invocations/specimens/solidity/sol-01-token-vault/attempts.jsonl` | 395 | `0c8febedb16cd81889070c21f80598beb018644f02a6e1e744729057b37dabfd` |
| `invocations/specimens/solidity/sol-02-auction/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-02-auction/attempt-01.stdout` | 145 | `70e6bd94a611a132fc507230ffa307090569c90355a746d9a79b565cd0ae7d96` |
| `invocations/specimens/solidity/sol-02-auction/attempts.jsonl` | 391 | `2b13510e630dcb14e30c6e7a99f1b0486822371b835203874b806bc4704341db` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempt-01.stdout` | 153 | `633b2e81a3ad66841b24ba95d3f98d545dec197fede6bc9d83cf7b1bc01a0d59` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempts.jsonl` | 399 | `bcf8b1208f86ff3331adce1b2e38dd8338f703ac06c36bcd4f415b44d9f6b3aa` |
| `invocations/specimens/typescript/ts-01-task-board/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-01-task-board/attempt-01.stdout` | 148 | `33b5862b4f70dde0d83794fcd60950ee84fc352f0aa268a0ab3f51b26a61f612` |
| `invocations/specimens/typescript/ts-01-task-board/attempts.jsonl` | 395 | `8459f2c9a066200bd896aed9bda733b49835598d81346ab330fc7021d9c54733` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempt-01.stdout` | 150 | `6fc59cd15f7777de03405c4aaf243f4d61cb261fcb85ceb8d30f70fab03262b2` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempts.jsonl` | 398 | `c9519d422ce8b97bde3a8a4dd917d7de37fb92fa8ced6d8b9b8d798534b13a98` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempt-01.stdout` | 148 | `2f52629849b2dbe330270decba0a7e1046bb4cfe33515516ac94bae0fb0bbd6e` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempts.jsonl` | 396 | `d139d74d395e5534a4b36be9cea98e828047e926dedc4fde683834c73909f554` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempt-01.stdout` | 107 | `dfe7f209f58b1658af1670ca7ef0c711d75c27cbd9fa4d33a61cca4a718cc6d4` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempts.jsonl` | 400 | `cc0e9c45e928ab78520b1ad9f6b8667f9a4c91d75b8a1361e240e04265b939bf` |
| `run.json` | 2130 | `925c028d96156854db0718e233fa0132ae5a3c2aa215bbfeb6c4a2f0037621cd` |
| `summary.json` | 52401 | `a023b2283dd1b9ab18dc0f2ab70d9207090a8e8b7e0ca02f8dbf6ed0296433e1` |

## Reproducing the numbers

```
(cd docs/analysis/evidence/lane-c-round4-2026-12-06 && awk '{print $1"  "$3}' MANIFEST.sha256 | sha256sum -c --quiet)
python3 scripts/lane_c_round.py --summarize \
  --round-dir docs/analysis/evidence/lane-c-round4-2026-12-06 \
  --round-label round4 \
  --baseline-rev 412032fa^ --round1-rev 412032fa --round1-agent-prefix 3cd149c4 \
  --prior-round round2=d6667a20:docs/analysis/evidence/lane-c-round2-2026-12-06
```

Re-summarizing rewrites `summary.json` and `MANIFEST.sha256`. Compare the
result against the pins above.
