# Lane C round 5: post-#1721 extraction-focused remeasurement (2026-12-10)

Result of the round pre-registered in
[2026-12-10-lane-c-round5-preregistration.md](2026-12-10-lane-c-round5-preregistration.md)
(merged in #829, with the factual mumei version-label amendment merged in #830 before the first specimen invocation). All 21 specimens were measured on their first attempt, and every audit report records LLM calls. No provider error or `no LLM calls recorded` attempt occurred. The round-1, round-2, void round-3 and round-4 records and the committed `specimens/*/audit/with-llm/` artifacts are not modified.

This was an extraction-focused remeasurement. Every detection number here is exploratory LLM-lane hypothesis evidence, not a verified result. Nothing here is evidence of correctness, semantic equivalence, defect absence, production acceptance, or general LLM behavior.

## Headline extraction result

- Primary endpoint: **0** unrecovered `garbled_comparison_operators` / `clause_not_extracted` rows, against the fixed round-4 baseline of **44**.
- Additive `canonical_implication_surface` / `clause_normalized` transformation rows: **0**.
- All extraction gaps of any kind: **0**.
- Partial files: **0**; partial files with `verification_status: "unverifiable"`: **0**, against round-4 values of **14** and **14**.

Under the pre-registered reading rule, 0 unrecovered gaps and 0 transformation rows mean that **no recurrence of the round-4 bottleneck was observed in this single run**. This is bounded evidence about this run and corpus. It is not proof that malformed-operator recurrence is impossible, not isolated causal proof of #1721, and not a detection-performance improvement claim.

## Pins

| input | pin |
|---|---|
| mumei-demo (scratch worktree) | `0fa2b4e4d93bf1d8a5f984e69f305e23dd0a7ee6` (#830 merge) |
| mumei-agent | `b07b553c15a84074b5dd133d2906139b833e3b7f` (execution-time `origin/develop`; contains #1721) |
| mumei | `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3`, `mumei 0.7.3`, debug build, binary sha256 `c8574dd39ffcc467f73fc7e5f964e27bf225c36174d9ed1c150a16b556e1f5ee` |
| model | `openai/gpt-6-luna`, endpoint host `openrouter.ai` |
| temperature | `0` (`run.json` → `protocol.llm_temperature`, `pins.llm_temperature`) |
| key | `LLM_API_KEY` set, `OPENAI_API_KEY` unset (recorded as booleans in `run.json`) |
| cache | schema v4; `MUMEI_SPEC_CACHE_DIR=` explicitly empty, so cache disabled |
| comparison inputs | baseline `412032fa^`, round 1 `412032fa`, round 4 `dfafcf3fbb736d58081aafc60963f59e5b5b0e92` (#792 merge); the git blob and sha256 of each coverage file read are listed in `summary.json` → `inputs` |

The preflight completion returned HTTP 200 at 2026-12-10T15:16:40.722444Z with `ok: true` and `compatibility_dropped: []`. The round then ran as a single driver invocation from 2026-12-10T15:32:02Z to 2026-12-10T15:57:29Z. It was not resumed or interrupted. The mumei-agent remote was not fetched or updated again after the pin was recorded.

## Completion, retry accounting, and void-rule scan

| measure | round 5 |
|---|---:|
| specimens measured | **21/21** |
| former round-1 `not_measured` measured | **5/5, each on attempt 1** |
| invocations | 21 |
| failed invocations | 0 |
| specimens at the retry cap | 0 |
| audit reports with LLM calls | **37/37** (2 to 9 calls each, 169 in total) |
| total runner invocation time | 5773.5 s (longest: sol-01-token-vault, 572.7 s) |

Each invocation's `attempts.jsonl`, stdout and stderr are vendored under `invocations/<specimen>/` and pinned below. All 21 stderr logs are empty. No invocation stdout/stderr contained an HTTP 4xx/5xx provider-error pattern. Artifact text was also reviewed: numeric status strings such as 403/500 occur only as audited application contract text, and `openrouter.ai` occurs only as endpoint metadata. A byte scan of all 164 evidence files for the exact provider key value found 0 matches. No request headers or key material were written.

## Extraction profile

- **Planted variants:** 21/21 directory status `full_success`.
- **Fixed variants:** 16/16 directory status `full_success` (5 specimens have no fixed variant).
- **File extraction status:** no `partial` or `failed` file in the 37 audit reports.
- **Primary gaps:** 0 `garbled_comparison_operators` / `clause_not_extracted` rows.
- **Transformation rows:** 0 `canonical_implication_surface` / `clause_normalized` rows. Consequently the reading-rule case is “no recurrence observed”, not “malformed generation was normalized”.

## Exploratory detection cohorts

Detection cohorts are exploratory only. They are not headline or acceptance endpoints. The post-round-4 mumei-agent lane includes many unrelated detector and reporting changes, so differences from round 4 cannot be attributed to the extraction fix, temperature, or model behavior.

| cohort | specimens / defects | comparison | round 5 |
|---|---:|---:|---:|
| R5/R4. round 5 vs round 4, symmetric | 21 / 176 | 43/176 (24.4%) | **57/176 (32.4%)** |
| B. round 5 vs baseline, symmetric | 16 / 171 | 12/171 (7.0%) | **57/171 (33.3%)** |
| C'. round 5 vs round 1, symmetric | 16 / 122 | 25/122 (20.5%) | **32/122 (26.2%)** |
| A. former `not_measured` vs baseline | 5 / 54 | 6/54 (11.1%) | **25/54 (46.3%)** |
| D. whole round-5 corpus | 21 / 176 | — | **57/176 (32.4%)** |

Detected defect IDs, round 5 against round 4: 9 specimens detect the same IDs and 12 differ; 16 IDs were gained and 2 lost. This is descriptive run-to-run/lane difference evidence, not an improvement claim.

| specimen | gained vs round 4 | lost vs round 4 |
|---|---|---|
| go-01-inventory-api | GO01-D08, GO01-D09 | GO01-D03 |
| go-02-logscan-cli | GO02-D04, GO02-D07 | — |
| py-01-expense-tracker | PY01-D07 | — |
| py-02-report-cli | PY02-D07 | — |
| py-04-doc-vault | PY04-D10 | — |
| rs-01-bank-core | RS01-D09 | — |
| rs-03-matrix-tool | RS03-D05 | — |
| sol-01-token-vault | SOL01-D03, SOL01-D06 | — |
| sol-02-auction | — | SOL02-D04 |
| sol-03-staking-rewards | SOL03-D01 | — |
| ts-01-task-board | TS01-D07 | — |
| ts-03-invoice-cli | TS03-D03, TS03-D04, TS03-D08 | — |

### Per-specimen raw counts

Fixed false alarms are raw and unadjudicated. Extraction columns are round-5 directory status/file-status counts.

| specimen | baseline | round 1 | round 4 | round 5 | round-5 extraction (planted) | round-5 extraction (fixed) | fixed false alarms (raw) | attempts | seconds |
|---|---|---|---|---|---|---|---|---:|---:|
| go-01-inventory-api | 2/11 | — | 5/11 | 6/11 | full_success (full 4) | full_success (full 4) | 35 | 1 | 523.6 |
| go-02-logscan-cli | 0/10 | 2/10 | 2/10 | 4/10 | full_success (full 1) | full_success (full 1) | 14 | 1 | 172.1 |
| go-03-auth-gateway | 0/11 | — | 4/11 | 4/11 | full_success (full 3) | full_success (full 3) | 17 | 1 | 368.7 |
| py-01-expense-tracker | 0/11 | 3/11 | 3/11 | 4/11 | full_success (full 4) | full_success (full 4) | 17 | 1 | 370.7 |
| py-02-report-cli | 1/9 | 2/9 | 2/9 | 3/9 | full_success (full 2) | full_success (full 2) | 11 | 1 | 269.5 |
| py-03-ledger-api | 0/10 | 1/10 | 1/10 | 1/10 | full_success (full 2) | full_success (full 2) | 22 | 1 | 322.9 |
| py-04-doc-vault | 0/11 | 3/11 | 2/11 | 3/11 | full_success (full 2) | full_success (full 2) | 25 | 1 | 312.7 |
| py-05-intutils | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | — | — | 1 | 33.7 |
| py-06-payment-posting | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | — | — | 1 | 52.8 |
| py-07-seq-posting | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | — | — | 1 | 36.4 |
| py-08-payout-split | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | — | — | 1 | 35.9 |
| rs-01-bank-core | 1/12 | — | 4/12 | 5/12 | full_success (full 3) | full_success (full 3) | 29 | 1 | 506.2 |
| rs-02-kv-server | 0/11 | 2/11 | 2/11 | 2/11 | full_success (full 1) | full_success (full 1) | 9 | 1 | 174.8 |
| rs-03-matrix-tool | 0/11 | 0/11 | 0/11 | 1/11 | full_success (full 1) | full_success (full 1) | 10 | 1 | 189.6 |
| sol-01-token-vault | 1/10 | 3/10 | 3/10 | 5/10 | full_success (full 4) | full_success (full 4) | 45 | 1 | 572.7 |
| sol-02-auction | 2/11 | 4/11 | 5/11 | 4/11 | full_success (full 3) | full_success (full 3) | 33 | 1 | 375.3 |
| sol-03-staking-rewards | 3/10 | — | 5/10 | 6/10 | full_success (full 4) | full_success (full 4) | 47 | 1 | 495.1 |
| ts-01-task-board | 1/12 | 2/12 | 1/12 | 2/12 | full_success (full 2) | full_success (full 2) | 34 | 1 | 358.7 |
| ts-02-url-shortener | 1/11 | 3/11 | 3/11 | 3/11 | full_success (full 2) | full_success (full 2) | 26 | 1 | 292.8 |
| ts-03-invoice-cli | 0/10 | — | 1/10 | 4/10 | full_success (full 2) | full_success (full 2) | 19 | 1 | 263.2 |
| ts-04-invoice-discount | — | 0/1 | 0/1 | 0/1 | full_success (full 1) | — | — | 1 | 46.1 |

### Fixed-variant false alarms (raw, unadjudicated)

| round | raw fixed false alarms |
|---|---:|
| round 4 | 423 |
| round 5 | 393 |

## Selection effect and causal attribution

No specimen is `not_measured` in round 5 or round 4, so the symmetric extraction and detection comparisons have no missing-specimen selection gap. The extraction comparison is still a single stochastic LLM run at a fixed request temperature. Temperature 0 is a fixed request parameter evidenced by runner configuration and preflight, not proof of deterministic provider behavior and not backed by retained provider wire bytes for every generation call.

The causal attribution boundary is material. The round-5 mumei-agent pin contains these post-round-4 `agent/` changes; the measured lane is the bundle of all of them, not #1721 in isolation:

<details><summary>Post-round-4 agent changes in the measured pin</summary>

- `bb633b10` Normalize evidence-backed implication surface operators (#1681)
- `d2dedf79` Fail closed on LLM provider errors (#1684)
- `edbb0fb6` Exclude type constructor subscripts from dynamic key rows (#1682)
- `de23ffef` Model exact mapping receiver aliases (#1687)
- `2a3692de` Join exact receiver writes across exception handlers (#1689)
- `73c11757` Model fresh receiver distinctness (#1691)
- `a6d1a791` Exclude exact sequence subclass self subscripts (#1693)
- `4c25e286` Exclude local generic class base parameterization (#1695)
- `24c4e401` Clarify non-zero precondition evidence wording (#1697)
- `855bac4c` Detect Solidity tx origin authorization guards (#1698)
- `877147fc` Detect dynamic shell command construction (#1700)
- `2860467d` Detect unescaped HTML text interpolation (#1703)
- `8f2b7966` Detect dynamic SQL construction evidence (#1701)
- `a3709b42` Detect weak cryptographic hash evidence (#1702)
- `837122a4` Detect swallowed parse and decode errors (#1705)
- `ab9d0b6f` Detect Solidity mutable state division without zero guards (#1706)
- `ac7ae8ef` Detect same-function resource lifecycle leaks (#1708)
- `5cc8dd59` Detect Go loop-deferred close accumulation (#1711)
- `cb686aa8` fix(prompts): enforce canonical => implication operator in spec extraction prompts (#1721)
- `a4d7838c` Label each audit finding with its evidence tier in human output (#1722)
- `2547984d` feat(spec): Z3ベースの仕様強度比較・弱化防止ガード（Slice A）を追加 (#1723)
- `f385163f` feat(spec): 仕様改訂決定レコードと opt-in auto_provisional ゲート（Slice B）を追加 (#1724)
- `4396fbd9` fix(audit): LLM レーンの汎用 `mumei verify failed` 通知を llm_hypothesis に分類 (#1725)
- `b60dbdd5` feat(spec): Slice A+B を接続する閉ループ仕様改訂ランナー（Slice D）を追加 (#1726)
- `566450a6` feat(cli): 閉ループ仕様改訂ランナーを露出する `refine-spec` CLI サブコマンド（Slice E）を追加 (#1727)
- `b07b553c` fix(solidity): カスタムエラー if-revert・型境界キャスト・キャスト後往復チェックを安全ガードとして認識 (#1728)

</details>

## Protocol deviations, corrections, and limitations

- **Pre-registration amendment before measurement.** #829 incorrectly inherited the label `mumei 0.3` for commit `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3`; #830 corrected only that label to `mumei 0.7.3` before the first specimen invocation. The commit pin, endpoints, procedure, baseline, runner and specimens did not change.
- **Cache-policy evidence is producer-generated.** `cache-policy.json` records booleans, commit/blob identifiers and schema version; it is not independent proof of process inheritance. It was regenerated once after the #830 amendment and before the first specimen invocation so its `mumei_demo_commit` matches the measurement checkout. The code-level conditions were checked against the pinned mumei-agent worktree.
- **Preflight is not per-call wire evidence.** The preflight returned HTTP 200 with no compatibility drops, but the round does not retain raw provider request/response wire bytes for each of the 169 generation calls.
- **Artifact redaction.** Invocation logs redact checkout-local paths. This is necessary for portability but means consumers cannot use those paths to reconstruct the exact local directory layout.
- **No incomplete measurement.** All 21 specimens completed, so the pre-registered incomplete-measurement caveat did not trigger.
- **Credential scan.** Exact-key byte scan found 0 matches. Authorization-like strings in artifacts were manually reviewed and are specimen domain/contract text, not credential headers.

## Digest pins

Evidence directory: `docs/analysis/evidence/lane-c-round5-2026-12-10/`.

| file | bytes | sha256 |
|---|---:|---|
| `MANIFEST.sha256` | 21419 | `994eb41265aa19064a382e38001b8b3709dce8e6da7dcdf1b816a97daf4908a9` |
| `summary.json` | 52173 | `ef41cf144ca5220d150b7ee7a811e1a23012d66e886ee627f7500b8d672367a0` |
| `run.json` | 2130 | `7a1d2318df22b4b79952e8784bb2d3d9b69cdd781e34b84e341d4f59191d887c` |
| `cache-policy.json` | 687 | `5cf88492a134f745011ebd07afe25fdaede226e200da694d2446004e8ea1d689` |
| `preflight/metadata.json` | 713 | `91541e320ad6a94234b4e9f72290b0fd0313bb5eba039649e45b97b859da40f6` |
| `preflight/response-body.bin` | 3751 | `aaad4aea8af4892066ad887a86fbf7af524f8b8cbd793d0809557d0203668ab1` |

Pre-registration (#829 merge), canonical patch digest:

- `patch_digest_input = git diff --binary --full-index 52b464bdc575b8af1f7a2075134e3cff44aa97fc^1 52b464bdc575b8af1f7a2075134e3cff44aa97fc`
- sha256 `8c06d2e1bc842b4eeb3a5badc45ef805a191a6dc0466275520427260e805667f`, 14872 bytes, git blob `4af498b8a1c8b41197b7b189d8da1d860e56dd47`

Version-label amendment (#830 merge), canonical patch digest:

- `patch_digest_input = git diff --binary --full-index 0fa2b4e4d93bf1d8a5f984e69f305e23dd0a7ee6^1 0fa2b4e4d93bf1d8a5f984e69f305e23dd0a7ee6`
- sha256 `0775f1062e3bd99b9aafdbcc2b2081a6d901bb694f486fce6818fac177c89c5d`, 1978 bytes, git blob `f3ff0523456c15a689d4d6f39b9f6c384c47205a`

Evidence and report (#831 merge), canonical patch digest, added after merge
because a PR can't contain its own merge digest:

- `patch_digest_input = git diff --binary --full-index f3669d3d97c9e96ce586f6568f349b5f3be6d63b^1 f3669d3d97c9e96ce586f6568f349b5f3be6d63b`
- sha256 `ce266f1909659e85e4b1e5044e800aad0b7e7603705b90e9b7dcba68080c4948`,
  4395917 bytes, git blob `bff4b4c70085a875a535f874ff848a2618e04fc5`

Every file in the round, as listed in `MANIFEST.sha256` (paths relative to the evidence directory). This covers preflight/cache-policy evidence, every `coverage.json` and `audit.json` the numbers derive from, and every invocation log:

| file | bytes | sha256 |
|---|---:|---|
| `artifacts/specimens/go/go-01-inventory-api/audit.json` | 124980 | `e4b412905e3abf99aa53334c989c10b7b8afbe62907b1bb842724ebbcc60ab8d` |
| `artifacts/specimens/go/go-01-inventory-api/audit.md` | 9781 | `8f96ec90f5d1a829f67e6f416c275b65d2a761f43ae4c960ca700448afc16542` |
| `artifacts/specimens/go/go-01-inventory-api/coverage.json` | 30708 | `7a2a15e7141604dd82518137f88e05a37680eff1ce8317c6bd0ede52b73fd7c8` |
| `artifacts/specimens/go/go-01-inventory-api/fixed/audit.json` | 130514 | `1fb9319a106880f279aec5cb9a09d4b3c73ef99b9dee6e789ec0a0d36bf764a7` |
| `artifacts/specimens/go/go-01-inventory-api/fixed/audit.md` | 8128 | `8db960d15325e3485153cc717e15b23d4b50565665b2a226a85110bb30e353cb` |
| `artifacts/specimens/go/go-02-logscan-cli/audit.json` | 49654 | `16a0a4a05d237eb010515e7857efc1e008584ac63fe6f084d8f683e86a02e372` |
| `artifacts/specimens/go/go-02-logscan-cli/audit.md` | 8825 | `61f5776ffdf24ecc8649c34995d475ba655d63544946d0d7154b899b1a134433` |
| `artifacts/specimens/go/go-02-logscan-cli/coverage.json` | 18019 | `1155ef3d9ff2335c714969d4077b131b1ea6dd048b9f6e9d0ff774b0a5277d80` |
| `artifacts/specimens/go/go-02-logscan-cli/fixed/audit.json` | 43530 | `21f8dab0e7315261d3f6151f43273e3303aa85b8918fe2ec8f91641b58703060` |
| `artifacts/specimens/go/go-02-logscan-cli/fixed/audit.md` | 5694 | `7ad15c5238dc924acafea8fe2382903377a90fbd233b7e85f922813f9c13f274` |
| `artifacts/specimens/go/go-03-auth-gateway/audit.json` | 90587 | `63c4b855ba754508465361c1f8afd92b06b8236e384c88c8cb8d25d0576cdf6c` |
| `artifacts/specimens/go/go-03-auth-gateway/audit.md` | 10794 | `7e3ba5253a5bd48d60ed295e1492b18599e245b64944f3f80e53b8f85c345e71` |
| `artifacts/specimens/go/go-03-auth-gateway/coverage.json` | 19759 | `6fa6a94f47361769774fba4e67d0faaa115d06529416b7d0ed7599938bdc7f4a` |
| `artifacts/specimens/go/go-03-auth-gateway/fixed/audit.json` | 86962 | `393382ace0d2ea2c6bde3e9eb6d7cf5189a0bd13ece0da9f5d892e872790deee` |
| `artifacts/specimens/go/go-03-auth-gateway/fixed/audit.md` | 8990 | `a29e0408d41c184098562994875348dc5fa1adc085046a63f63ab02a9d0803a6` |
| `artifacts/specimens/python/py-01-expense-tracker/audit.json` | 99815 | `a1a36e6ea99a075a56c6db85a1f8e344d3e4e3bb68117bc3c9bd3cd802858a3d` |
| `artifacts/specimens/python/py-01-expense-tracker/audit.md` | 10412 | `1704ec7aa7223518206462fe4167d68903a2b0ba4fc7f06813c2fad40f268909` |
| `artifacts/specimens/python/py-01-expense-tracker/coverage.json` | 17153 | `ad6b8ee4f84ba59b670414403afd1fbee655298ebd299151df8981ee063a4d8b` |
| `artifacts/specimens/python/py-01-expense-tracker/fixed/audit.json` | 100365 | `e59f4f08c9014441122787e5461c63c89288acef15f19f5b7627c3d42cd6340f` |
| `artifacts/specimens/python/py-01-expense-tracker/fixed/audit.md` | 7543 | `06dbdce90ab0bc01f3b0b310a14132aa162be08853430fe408dc97f0d5237d2f` |
| `artifacts/specimens/python/py-02-report-cli/audit.json` | 60215 | `0d18afb91fa9e3e5c1b7a035470c3ee3f098bd5f9d310ce5b42b750617fa5d62` |
| `artifacts/specimens/python/py-02-report-cli/audit.md` | 9170 | `2cc613346377f16cc73d475e57646c403b0b28f98992128277d0d1ca515683c5` |
| `artifacts/specimens/python/py-02-report-cli/coverage.json` | 12415 | `d0cfcac10db398c6d0d40e1ccce32d197df8ffcf668b687f22e82cc6cfe9402b` |
| `artifacts/specimens/python/py-02-report-cli/fixed/audit.json` | 60455 | `e897abb83440307df64f514d2ac6edb333d80ca700b48b904141e770aae28548` |
| `artifacts/specimens/python/py-02-report-cli/fixed/audit.md` | 6424 | `962d3a85d8578332bc228625f8c2f61b5347fa4aa18575703e6ac79e2ef2cf9d` |
| `artifacts/specimens/python/py-03-ledger-api/audit.json` | 104332 | `eda3321f63c628433d3f4fd1a5f48436c7cf9552fec60e4e5f1353061cc544d5` |
| `artifacts/specimens/python/py-03-ledger-api/audit.md` | 6228 | `cebdb87efa2b0570aad5d0e579309eb37b8bf679a664e74142bbbc6a79d84fa8` |
| `artifacts/specimens/python/py-03-ledger-api/coverage.json` | 22542 | `31192ffd70c8e067f0382640e8033464898ff0d97801adffc5ff348991faee9a` |
| `artifacts/specimens/python/py-03-ledger-api/fixed/audit.json` | 107015 | `051da91681a2527a4033cb420b9689a5ab63cb3695b5f6a529e4affec71cd955` |
| `artifacts/specimens/python/py-03-ledger-api/fixed/audit.md` | 7674 | `d503360f75fe239eb62f5c87d70128fe1c73b0f106c64a851814f3c9388fc670` |
| `artifacts/specimens/python/py-04-doc-vault/audit.json` | 91640 | `d3e93ec6478a2de3a1549fb9c464eb75621d741c9c202a3607ce537461ad9404` |
| `artifacts/specimens/python/py-04-doc-vault/audit.md` | 9998 | `bd2f86a9229ffbe9273c36ddb7bea5df995e8020c8b45cd3778006955c654404` |
| `artifacts/specimens/python/py-04-doc-vault/coverage.json` | 18816 | `619222abee9db0f8d8474c3c062e3945ad8378c217373c47a68fa8b524d76ea8` |
| `artifacts/specimens/python/py-04-doc-vault/fixed/audit.json` | 126918 | `e587afcd57dfc5e787009a414cadab564e093bf33b1d356dbc51dd39ddfbedfa` |
| `artifacts/specimens/python/py-04-doc-vault/fixed/audit.md` | 6115 | `32f38b0d4e364845aefc161623ac108187ea27c1aa6ff9818d8f241d336616f8` |
| `artifacts/specimens/python/py-05-intutils/audit.json` | 10776 | `fda4acc799ffe7ce90e8c03d6378cc888371016bb1e4f7b97e3aa1b240f128d1` |
| `artifacts/specimens/python/py-05-intutils/audit.md` | 1567 | `10dcbb8d1d1e62950b3aab18c4484d1ebd4f8f49d97d722024e53f59d737b9ae` |
| `artifacts/specimens/python/py-05-intutils/coverage.json` | 1496 | `0952a5258e92e88c8086bd2fc0333a8ef2247870539d107ef2329421818c0f55` |
| `artifacts/specimens/python/py-06-payment-posting/audit.json` | 10863 | `6c563c6bc80de64db56cd6057ee289b16061f6d172759afe06021b8158008fcb` |
| `artifacts/specimens/python/py-06-payment-posting/audit.md` | 1580 | `70d54cd9f13ba5ff6fb48bcc79f6687998f33d195707c00d1f8f334641cb12ed` |
| `artifacts/specimens/python/py-06-payment-posting/coverage.json` | 1505 | `4ac4921207a89b03670b9aaf21ffbdbfbfebc9166f36181d40838a330899fe61` |
| `artifacts/specimens/python/py-07-seq-posting/audit.json` | 16330 | `c4ee8c3bcb5e39b11c6f21aa2127e54b93bca6c0b54b0a1166f42d840ecb5b0c` |
| `artifacts/specimens/python/py-07-seq-posting/audit.md` | 1576 | `bd34180c594bed54f248cfdd4e14d79ad71db7a64ff5222749d4979af5d3559b` |
| `artifacts/specimens/python/py-07-seq-posting/coverage.json` | 2451 | `5b4f27d2ffe755d1e07a5ec0791cf05be8d00e6f56cd9d8a3b3e33ce4158f190` |
| `artifacts/specimens/python/py-08-payout-split/audit.json` | 10865 | `2493b60c2d07b9ce4f604fda7294aaaf172d5a9d634c7939f1ce1dc0055314a6` |
| `artifacts/specimens/python/py-08-payout-split/audit.md` | 1573 | `080ff9d7ee3840eec77f0de2220f0615388b0508d7b3fb0a1ee6705b5d620735` |
| `artifacts/specimens/python/py-08-payout-split/coverage.json` | 1503 | `6fbf5430b0ccf2912a5bcbfe875372100e4c648b82571992f61cdb610b0c4df8` |
| `artifacts/specimens/rust/rs-01-bank-core/audit.json` | 104843 | `1387ad8666e59401f645046c1f82bf39ffcc292d0c74b3bbe4a87b44d3f7d02b` |
| `artifacts/specimens/rust/rs-01-bank-core/audit.md` | 10973 | `be6d4ce178502d211c177dfb0c13089129ed6f6ed0f9403981111930504fb173` |
| `artifacts/specimens/rust/rs-01-bank-core/coverage.json` | 22526 | `8d53d37d9e4c09d6508db81e1ac5094163e7b4efa08b35e72d12dac103d28acb` |
| `artifacts/specimens/rust/rs-01-bank-core/fixed/audit.json` | 118433 | `4bf50e46fc0720754e1149acb8a1d6cc788dee379e52189b69cd4526172429d5` |
| `artifacts/specimens/rust/rs-01-bank-core/fixed/audit.md` | 7268 | `592d528d7dd6e50b89fa2055d23755fcc93d18c1694beac0285fb895e6855d1f` |
| `artifacts/specimens/rust/rs-02-kv-server/audit.json` | 51243 | `d8bec0a6dbaf6775ffea3c325eeef4ec5ec4eeee9cb565d3e4dd77b1ebcda26b` |
| `artifacts/specimens/rust/rs-02-kv-server/audit.md` | 7776 | `b989c9c584204518890d478cfc0adadbe46c14d4b37f900e84533576d142d8fe` |
| `artifacts/specimens/rust/rs-02-kv-server/coverage.json` | 14799 | `2e176cf8a436b8870c4152f6b40129b545cd2b254e325f086c5269ce7367fc5c` |
| `artifacts/specimens/rust/rs-02-kv-server/fixed/audit.json` | 50052 | `2b1f59ba0e04a0e6b921c4f0feec641a071524ee30a2abd557196bfa729a2d1d` |
| `artifacts/specimens/rust/rs-02-kv-server/fixed/audit.md` | 6294 | `0ce43bec77db41c06c56f413bbdc68afce8e4487068fb962154f5c7594912253` |
| `artifacts/specimens/rust/rs-03-matrix-tool/audit.json` | 49983 | `78a566ed6a58a5dc5477d9f2f2f0de3174f8f2ff56043e6b7f5ad97150d03cae` |
| `artifacts/specimens/rust/rs-03-matrix-tool/audit.md` | 6144 | `032db97de62364bbb4ea5c9ff4e8c05cf8466f577d5debe14b598731a33ad0c7` |
| `artifacts/specimens/rust/rs-03-matrix-tool/coverage.json` | 12789 | `0fa4b6f97583823fd00f508ed656621496086f8d8365fa4b1eb14e13a034dd15` |
| `artifacts/specimens/rust/rs-03-matrix-tool/fixed/audit.json` | 47750 | `6f82438c3168b4786836631c8eb6c780e4d1bdf2392950a67df98f51ee70e7e2` |
| `artifacts/specimens/rust/rs-03-matrix-tool/fixed/audit.md` | 6453 | `3cb26365a016b13dacf46f0d00f1586054ff408601472db2886ae954209bf46a` |
| `artifacts/specimens/solidity/sol-01-token-vault/audit.json` | 174588 | `1a396fd8fc6fb8d43a7dbf708d3d1b0b70e93fc08b0116658e84d6e7f9ad3e43` |
| `artifacts/specimens/solidity/sol-01-token-vault/audit.md` | 12432 | `0ab436ecbf4d215d1d58a423bc219a21bef0bac1ee3aebbc7f07b7791b48efdd` |
| `artifacts/specimens/solidity/sol-01-token-vault/coverage.json` | 43983 | `b8267cd5b59b7b60d423a37ab89c6295ae64eb0fecb31d84703563bf36e77ec3` |
| `artifacts/specimens/solidity/sol-01-token-vault/fixed/audit.json` | 185313 | `81f678af3cf26b1d18fe9a90cafe09b2d554c509c6f0a398bc08e1e2b5c7430c` |
| `artifacts/specimens/solidity/sol-01-token-vault/fixed/audit.md` | 9472 | `0ecde5d4fe690d5cf40e87949176d2f2228ce2f555082aa0d9717d9d934e07aa` |
| `artifacts/specimens/solidity/sol-02-auction/audit.json` | 153994 | `6f44280291deabf9e26f3edc0833a10e962712aa5a717a06315064fd41e0e1d2` |
| `artifacts/specimens/solidity/sol-02-auction/audit.md` | 13840 | `dbaaaa56093c9eca1da3553a0ea8cc670e4c54ce6f4b5063a549ab187b9161e0` |
| `artifacts/specimens/solidity/sol-02-auction/coverage.json` | 38304 | `d62fb78b74f989f12ccaf2cd5bed0d1653e7f4adf89c126cbbb72a16741765f9` |
| `artifacts/specimens/solidity/sol-02-auction/fixed/audit.json` | 142643 | `f2bef9a113e61563481b978f76f07d8690965c84e90d96944be05a5f07124636` |
| `artifacts/specimens/solidity/sol-02-auction/fixed/audit.md` | 7689 | `f998cfed827e82fe0ea3fed8637bdd8c64ad43f5c66e1c558d9e16e6fc609bf6` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/audit.json` | 191104 | `dfe227214fea26cee08a73dee224b5bec255209ef16f03dbbd25f8606a8b201a` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/audit.md` | 14306 | `09f9308646802433be40def9306c376085027d03d203b10fa08552bdd8cd8945` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/coverage.json` | 42412 | `b984443cc08b0844076436497a481300e85fe54da5d4cf82d318c152558464d1` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/fixed/audit.json` | 217129 | `6fac3e1ebb8c9a1e83df962a98326e443a3565e672609f07018b872d9588c29b` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/fixed/audit.md` | 9176 | `5eaf7599566636b76afbfdaf5c8802bc23ad5ebe161151bb7ad812f825c331c4` |
| `artifacts/specimens/typescript/ts-01-task-board/audit.json` | 109857 | `e2fb8de8c765979c4b81a8a92d850ecbc83159601494036277861e9cf2521fc4` |
| `artifacts/specimens/typescript/ts-01-task-board/audit.md` | 6974 | `bd3cae646155cc9b8a0b65ef08803579f14ba9e8a7458fa7a8ec7367cdf9bf8b` |
| `artifacts/specimens/typescript/ts-01-task-board/coverage.json` | 29495 | `ac805438c15fedb51ccfe5cd807f12ddab55afed5bbba379fff16f469b07d660` |
| `artifacts/specimens/typescript/ts-01-task-board/fixed/audit.json` | 104626 | `9e917c88a6961122c04afecf6c157607db852a3b0400af1a18674ff61ea3bc74` |
| `artifacts/specimens/typescript/ts-01-task-board/fixed/audit.md` | 8053 | `cda3617a850857cac7cc95fdbd3820347b80714ff78c6b2dd5bc3fbad2f79cdc` |
| `artifacts/specimens/typescript/ts-02-url-shortener/audit.json` | 93646 | `8d8da401d1cb0f96e6c4324cf167f4ada51f90948d2123dae191f620f3bc802b` |
| `artifacts/specimens/typescript/ts-02-url-shortener/audit.md` | 9102 | `8af38ba8d3ec8bde97b4c7a7cd02dfd28db99c2693ea6b7e4986ab02a6c4f3da` |
| `artifacts/specimens/typescript/ts-02-url-shortener/coverage.json` | 24510 | `1bc1a584d38234e32d3585f02ef2406b242ad461874e623827f8ab8c0618a233` |
| `artifacts/specimens/typescript/ts-02-url-shortener/fixed/audit.json` | 96962 | `93c849a38a95974520336018175567cc82252ac2f79156f98c09f2849654872d` |
| `artifacts/specimens/typescript/ts-02-url-shortener/fixed/audit.md` | 8402 | `ce1428cf89b96272f635f5b7de7d95b1d465f3762fca75aa28c8101e949c1401` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/audit.json` | 96998 | `63ff7b2a08851f0dae9c7fd9849ca9ba794b8e2f9640bc8973888af0fbbe743b` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/audit.md` | 9110 | `fcb7ad8d9e581e8495ab616e0dc45ae42b900713b677d42994d3844170522e74` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/coverage.json` | 22916 | `f9d77b1a0253bbe0fc611123d625edeaa7eab7f1e8e3bfde246d1799aacc8e6c` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/fixed/audit.json` | 69066 | `c306465d7b703e46fd8329968dea2cdd5668954edac2ef4562101de68bfeb924` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/fixed/audit.md` | 8553 | `80dde4dd7fbd9d03b00ef68ac2213f208d11c6115b4f9ae7eeedab28914c92e9` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/audit.json` | 15879 | `b333e835c3ddf5d6c2634b5bda7ec8291830774fec3de9748bb3b50e150008b2` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/audit.md` | 2586 | `da4b606f05517045933872bce97ae71b34be405c3bc57df8a30692b8c090da0c` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/coverage.json` | 2449 | `b8c6e2cfa3cfbbf008d55402d5c82e04cb7af104f1c87ea4eb1eb5a83393c992` |
| `cache-policy.json` | 687 | `5cf88492a134f745011ebd07afe25fdaede226e200da694d2446004e8ea1d689` |
| `invocations/specimens/go/go-01-inventory-api/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-01-inventory-api/attempt-01.stdout` | 150 | `26625c08afeb94359d8a092099b2539a432d3c1bcb2a70ad1a5778ee05e0301d` |
| `invocations/specimens/go/go-01-inventory-api/attempts.jsonl` | 390 | `5fe4d1e161bdfef1bf50bfbde45414878813a99d985ea9e1e7b1644057cc3d0b` |
| `invocations/specimens/go/go-02-logscan-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-02-logscan-cli/attempt-01.stdout` | 147 | `64dbd9addd74586932921b083689102fcbee6b69d562390717eb856756b160e6` |
| `invocations/specimens/go/go-02-logscan-cli/attempts.jsonl` | 388 | `cbc058937a3fca5afe7853c8390ae84f63b1f29aa6b1696e9ad000ac6afd0a40` |
| `invocations/specimens/go/go-03-auth-gateway/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-03-auth-gateway/attempt-01.stdout` | 148 | `5bb0475f659b4018879e864e3ccf22f8dc316e3829bd24a01929798a13a50504` |
| `invocations/specimens/go/go-03-auth-gateway/attempts.jsonl` | 389 | `5f065102c8f6dd90dcc48f7c2ec6932e19f6d2c533f84ffc5d4334d8a35d426d` |
| `invocations/specimens/python/py-01-expense-tracker/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-01-expense-tracker/attempt-01.stdout` | 151 | `83c20cc3e43219bbf8ecef66d4eb9ebaa3fab5d58115e9d6f3ef98fac88c45fe` |
| `invocations/specimens/python/py-01-expense-tracker/attempts.jsonl` | 396 | `5b78e4f63bd6e331687f6627c8821fae31195762434c3d1cd981ff36f139f796` |
| `invocations/specimens/python/py-02-report-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-02-report-cli/attempt-01.stdout` | 144 | `771086154ff4f633c9d072ee8fab062cbc097ff9ed22cf5a40a1c727c90e9620` |
| `invocations/specimens/python/py-02-report-cli/attempts.jsonl` | 391 | `5a11379c1db9fd50aa8cf65a9bb7972f57f4e664e6a10ea989fbd7b5dd2257eb` |
| `invocations/specimens/python/py-03-ledger-api/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-03-ledger-api/attempt-01.stdout` | 147 | `90bf72b3152a6b254effb850d5d9babc14c71d22a1d2c2605caec27b368b1589` |
| `invocations/specimens/python/py-03-ledger-api/attempts.jsonl` | 391 | `12b2bdf9c361c2166d3a560ef44baeb1b93b350561f927f05799669ba62114f1` |
| `invocations/specimens/python/py-04-doc-vault/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-04-doc-vault/attempt-01.stdout` | 144 | `1c8538b9ef3707102081a200a23b9cd1885ad7304c3cfb51d3e1e8137bbbc7bc` |
| `invocations/specimens/python/py-04-doc-vault/attempts.jsonl` | 390 | `f27aefeb3f8b5b2d56754d88ebdf0988774512f3d73c0d247e9a1950a1abfe7f` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stdout` | 99 | `b48e74bb92701f38a24dfc319bf297ea292ec8b8efb305618992bb367888ce25` |
| `invocations/specimens/python/py-05-intutils/attempts.jsonl` | 388 | `eed166932a8430f7c02d546c0cf9870710c2a2f827eecc5d3e86d22b2c072912` |
| `invocations/specimens/python/py-06-payment-posting/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-06-payment-posting/attempt-01.stdout` | 106 | `e6ed3ed635f94f64edc3ae411081a8cae916fb8fa564bf4efe321525404ac870` |
| `invocations/specimens/python/py-06-payment-posting/attempts.jsonl` | 395 | `46646ddf0b3d2a5171dd9ff0a8132e122cac3cc0dfdd87af1fc5440504f84029` |
| `invocations/specimens/python/py-07-seq-posting/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-07-seq-posting/attempt-01.stdout` | 102 | `578a4b997a06fd2e6f4121e9b50ea482710b2f963a55d96eacffd46d92c1435b` |
| `invocations/specimens/python/py-07-seq-posting/attempts.jsonl` | 391 | `c7a52d912632b9f3acc562568b3cf6e4dbb5b23717b647cb9ad4610f0a0319e0` |
| `invocations/specimens/python/py-08-payout-split/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-08-payout-split/attempt-01.stdout` | 103 | `6abe64b68789d34fdfe050682a7aa0a6814d4546f2f4f3883385ecfb04a85567` |
| `invocations/specimens/python/py-08-payout-split/attempts.jsonl` | 392 | `46a1e8c5ef9e7f1edf1c8ee7cdc1f57cb62fa5dd5406559b1f9af8771c493eab` |
| `invocations/specimens/rust/rs-01-bank-core/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-01-bank-core/attempt-01.stdout` | 146 | `06c9be0d3d3d80aaedd2b994520490999a00724dd53acce5b9db228685dc4218` |
| `invocations/specimens/rust/rs-01-bank-core/attempts.jsonl` | 388 | `3040baa92927279961a87c7e280519530a02d530c043a38bcaf44fef17c4c160` |
| `invocations/specimens/rust/rs-02-kv-server/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-02-kv-server/attempt-01.stdout` | 144 | `4c3e32f1f451f3b8b72a8d92636b0fdfbc31daebc94f6a0d2d5709c8501abd15` |
| `invocations/specimens/rust/rs-02-kv-server/attempts.jsonl` | 388 | `d97adda9f8d46ec318248bdc89f6934b4a03d034a2dec3010f27de56d2185727` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempt-01.stdout` | 147 | `c3b048159711dec06acca42abfe89f8d71dc5d192b54b478d2508445ea26d3f5` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempts.jsonl` | 390 | `4ef088ae925fa571e557b4f6f0f4a5f91040b2319fc292e2e527435ab185b5b5` |
| `invocations/specimens/solidity/sol-01-token-vault/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-01-token-vault/attempt-01.stdout` | 149 | `e49a0ae12824b7e2c7d5c4397b9c20b3bb5ee685948d61c2249d46bf94a81557` |
| `invocations/specimens/solidity/sol-01-token-vault/attempts.jsonl` | 395 | `1ece1e604359fff696aba238354dcb1209871a750258273f942d5d6f725ade71` |
| `invocations/specimens/solidity/sol-02-auction/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-02-auction/attempt-01.stdout` | 145 | `640c59aa137cf91a4f827e348b4cdc7c0d134c7c32593111c6f70c637cc6aeb6` |
| `invocations/specimens/solidity/sol-02-auction/attempts.jsonl` | 391 | `fb4947e281730fa8ebe0e31148e83715252ba2851d9d81d5e0385daf80131c44` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempt-01.stdout` | 153 | `1455e548143b2fdb6ef1e562d34b17f1f72114bd69b5f7cffb49c129f1b6138c` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempts.jsonl` | 399 | `1931684a11629f80a9a7a87f51ff17297766d3e61d5886eab4ffa9d023227e1b` |
| `invocations/specimens/typescript/ts-01-task-board/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-01-task-board/attempt-01.stdout` | 148 | `3d3ad11e3c4f805bf4f9355111704611c5464703576dad2b9bbd5569fefc83f8` |
| `invocations/specimens/typescript/ts-01-task-board/attempts.jsonl` | 395 | `9547719e185f8ce5e1d76f40d0c35f27e4094f745550a6244127ce1c14ed35b0` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempt-01.stdout` | 150 | `347072e6dafb81a462a0485937b627fe7398ce9c0fec937c70dcfef122295a48` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempts.jsonl` | 398 | `97109674c75b454a88a2c594f6f352b2e3f20ca286e1559b276335f280c9883d` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempt-01.stdout` | 148 | `80ea6283ba1e863c24c25ba15f26a049260e55620fff4e8d0fc6e29fbf376992` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempts.jsonl` | 396 | `d558e36358e84a786509829f03cf529a3d7761a141a20ae1a8d5bdf7d08bf7b9` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempt-01.stdout` | 107 | `f0b5b323373364eeb1bf403c8d4cee86128223a18d77ff53ad77ae66a8a58692` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempts.jsonl` | 400 | `8e51017fb0c8b39691f286e7c7971fe56b8a910dadbb914a29b7bba7d0a453c8` |
| `preflight/metadata.json` | 713 | `91541e320ad6a94234b4e9f72290b0fd0313bb5eba039649e45b97b859da40f6` |
| `preflight/response-body.bin` | 3751 | `aaad4aea8af4892066ad887a86fbf7af524f8b8cbd793d0809557d0203668ab1` |
| `run.json` | 2130 | `7a1d2318df22b4b79952e8784bb2d3d9b69cdd781e34b84e341d4f59191d887c` |
| `summary.json` | 52173 | `ef41cf144ca5220d150b7ee7a811e1a23012d66e886ee627f7500b8d672367a0` |
