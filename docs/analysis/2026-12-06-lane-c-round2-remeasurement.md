# Lane C round 2: LLM-mode specimen audit with partial extraction (2026-12-06)

Result of the round pre-registered in
[2026-12-06-lane-c-round2-preregistration.md](2026-12-06-lane-c-round2-preregistration.md)
(merged in #755). All 21 specimens were measured on their first attempt,
including the five that round 1 recorded as `not_measured`. The round-1
record ([2026-12-06-lane-c-llm-remeasurement.md](2026-12-06-lane-c-llm-remeasurement.md))
and the committed `specimens/*/audit/with-llm/` artifacts are not modified.
Every number here is an LLM-lane hypothesis count. None of it is a verified
result, and it is reported as v0.7.4 readiness evidence.

## Pins

| input | pin |
|---|---|
| mumei-demo (scratch worktree) | `a57014edec7791ea7cb393cdeb7daeb23e4acaa8` (#755 merge) |
| mumei-agent | `3aae5c059e071ebd8c5683e19e7880d284524067` (contains #1660 `69a1a1f2`, #1662 `4f59d7b1`, #1670 `3fd3498e`) |
| mumei | `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3`, `mumei 0.7.3`, debug build |
| model | `openai/gpt-6-luna`, endpoint host `openrouter.ai` |
| key | `LLM_API_KEY` set, `OPENAI_API_KEY` unset (recorded as booleans in `run.json`) |
| runner | `scripts/run_specimen_audits.py --with-llm`, one specimen per invocation, driven by `scripts/lane_c_round.py` |
| baseline / round-1 inputs | `412032fa^` / `412032fa`; the git blob and sha256 of each coverage file read are listed in `summary.json` → `inputs` |

The round ran as a single driver invocation from 2026-12-06T08:58:04Z to
09:20:53Z. It was not resumed or interrupted.

## Completion and retry accounting

| | round 1 | round 2 |
|---|---|---|
| specimens measured | 16/21 | **21/21** |
| former `not_measured` measured | 0/5 (4+ to 14+ failed attempts each) | **5/5, each on attempt 1** |
| invocations | 81+ (sum of the round-1 per-specimen minimums) | 21 |
| failed invocations | 56 (round-1 per-language table) | 0 |
| specimens at the retry cap | 5 | 0 |

Round 2 used 21 attempts with 21 first-attempt successes. No attempt failed,
so no failure signature was recorded and no specimen came close to the
10-attempt cap. Total runner time was 5024.4 s and the longest invocation was
483.4 s (go-01). Each invocation's `attempts.jsonl`, stdout and stderr are
vendored under `invocations/<specimen>/` and pinned below.

## Extraction profile

The garbling that blocked round 1 still occurs, but it no longer fails the
invocation:

- **Planted variant:** 16 specimens `full_success`, 5 `partial` (go-03,
  py-02, rs-01, sol-01, ts-03), 0 `failed`.
- **Fixed variant (16 specimens have one):** 10 `full_success`, 6 `partial`
  (go-01, go-03, py-01, rs-03, ts-01, ts-03), 0 `failed`.
- **Gaps:** 41 `spec_extraction_gaps` (21 planted, 20 fixed). Every one has
  kind `garbled_comparison_operators` and action `clause_not_extracted`.
- **Verification status of the 12 partial files:** 11 `unverifiable`, 1
  `refuted`, 0 `verified`.

Four of the five former `not_measured` specimens are partial in at least one
variant. sol-03 extracted fully in both variants this time. Gaps also
appear in five specimens that round 1 measured (py-01, py-02, rs-03, sol-01,
ts-01). Under round-1 tooling each of those gaps would have failed the whole
invocation. That matches the round-1 retries on most of them (py-01 12,
sol-01 5, py-02 3 and rs-03 2 counted attempts; ts-01 succeeded at once). The
garbling is stochastic and not confined to the five specimens.

## Results

### Per specimen

Detection is `detected/catalogued`. Baseline is the pre-P0 measurement
(post-adjudication). Fixed false alarms are raw: unreviewed findings on fixed
code count as false alarms by the runner's design.

| specimen | former not_measured | baseline | round 1 | round 2 | round-2 extraction (planted) | gaps | round-2 extraction (fixed) | gaps | fixed false alarms (raw) | attempts | seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|
| go-01-inventory-api | yes | 2/11 | not_measured | 4/11 | full_success (full 4) | 0 | partial (full 3, partial 1) | 3 | 37 | 1 | 483.4 |
| go-02-logscan-cli |  | 0/10 | 2/10 | 2/10 | full_success (full 1) | 0 | full_success (full 1) | 0 | 14 | 1 | 140.3 |
| go-03-auth-gateway | yes | 0/11 | not_measured | 4/11 | partial (full 2, partial 1) | 2 | partial (full 2, partial 1) | 2 | 32 | 1 | 356.8 |
| py-01-expense-tracker |  | 0/11 | 3/11 | 3/11 | full_success (full 4) | 0 | partial (full 3, partial 1) | 2 | 23 | 1 | 331.0 |
| py-02-report-cli |  | 1/9 | 2/9 | 2/9 | partial (full 1, partial 1) | 2 | full_success (full 2) | 0 | 14 | 1 | 236.9 |
| py-03-ledger-api |  | 0/10 | 1/10 | 1/10 | full_success (full 2) | 0 | full_success (full 2) | 0 | 19 | 1 | 268.5 |
| py-04-doc-vault |  | 0/11 | 3/11 | 3/11 | full_success (full 2) | 0 | full_success (full 2) | 0 | 25 | 1 | 289.8 |
| py-05-intutils |  | — | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 32.4 |
| py-06-payment-posting |  | — | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 31.7 |
| py-07-seq-posting |  | — | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 33.4 |
| py-08-payout-split |  | — | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 30.0 |
| rs-01-bank-core | yes | 1/12 | not_measured | 4/12 | partial (full 2, partial 1) | 2 | full_success (full 3) | 0 | 24 | 1 | 440.9 |
| rs-02-kv-server |  | 0/11 | 2/11 | 2/11 | full_success (full 1) | 0 | full_success (full 1) | 0 | 11 | 1 | 152.7 |
| rs-03-matrix-tool |  | 0/11 | 0/11 | 0/11 | full_success (full 1) | 0 | partial (partial 1) | 2 | 18 | 1 | 167.1 |
| sol-01-token-vault |  | 1/10 | 3/10 | 3/10 | partial (full 3, partial 1) | 13 | full_success (full 4) | 0 | 39 | 1 | 463.0 |
| sol-02-auction |  | 2/11 | 4/11 | 4/11 | full_success (full 3) | 0 | full_success (full 3) | 0 | 23 | 1 | 330.0 |
| sol-03-staking-rewards | yes | 3/10 | not_measured | 5/10 | full_success (full 4) | 0 | full_success (full 4) | 0 | 52 | 1 | 431.3 |
| ts-01-task-board |  | 1/12 | 2/12 | 2/12 | full_success (full 2) | 0 | partial (full 1, partial 1) | 6 | 45 | 1 | 263.5 |
| ts-02-url-shortener |  | 1/11 | 3/11 | 3/11 | full_success (full 2) | 0 | full_success (full 2) | 0 | 31 | 1 | 248.1 |
| ts-03-invoice-cli | yes | 0/10 | not_measured | 3/10 | partial (full 1, partial 1) | 2 | partial (partial 2) | 5 | 28 | 1 | 259.6 |
| ts-04-invoice-discount |  | — | 0/1 | 0/1 | full_success (full 1) | 0 | — | — | — | 1 | 34.0 |

### Cohorts

| cohort | specimens / defects | baseline | round 1 | round 2 |
|---|---|---|---|---|
| A. former `not_measured` vs baseline | 5 / 54 | 6/54 (11.1%) | not measured | **20/54 (37.0%)** |
| B. round 2 vs baseline, symmetric (primary) | 16 / 171 | 12/171 (7.0%) | — | **45/171 (26.3%)** |
| C. round 2 vs round 1, symmetric, round-1 headline cohort | 11 / 117 | 6/117 (5.1%) | 25/117 (21.4%) | 25/117 (21.4%) |
| C'. as C plus the five single-defect specimens (`summary.json` cohort) | 16 / 122 | — | 25/122 | 25/122 |
| D. whole round-2 corpus, no comparison partner | 21 / 176 | — | — | 45/176 (25.6%) |

Function-flagged and missed defects in the same cohorts:

| cohort | baseline flagged / missed | round 1 flagged / missed | round 2 flagged / missed |
|---|---|---|---|
| A | 25 / 23 | — | 31 / 3 |
| B | 53 / 106 | — | 100 / 26 |
| C | 28 / 83 | 71 / 21 | 69 / 23 |

How to read the cohorts:

- **Cohort B** is the primary pre-registered comparison. Every baseline
  specimen is measured on both sides, so the round-1 selection gap is closed.
- **Cohort C:** the 11 specimens detect exactly the same defect IDs in round
  1 and round 2. That holds for each specimen individually, not only in
  total. Function-flagged counts move by a few in both directions (for
  example py-01 6 → 5, rs-03 4 → 5). Both rounds are single runs at the
  provider's default temperature, so one repeat doesn't establish stability.
  It does show that the tooling change didn't move detection on the
  specimens round 1 could already measure.
- **Cohort A:** the five former `not_measured` specimens detect 20 of 54
  (go-01 4/11, go-03 4/11, rs-01 4/12, sol-03 5/10, ts-03 3/10), against 6
  at baseline. None has a round-1 data point. The gain over baseline
  therefore mixes the mumei-agent changes between `e8be5272` and
  `3aae5c05` with run-to-run model variance, and this round can't split
  the two. In partial files the omitted clause is `true` and contributes
  nothing, while findings on the rest of the file still count.

### Fixed-variant false alarms (raw, unadjudicated)

| cohort | round 1 (raw) | round 2 (raw) |
|---|---|---|
| A | — | 173 |
| B | — | 435 |
| C | 240 | 262 |

These are not compared against the baseline's adjudicated 211 (B) or 91 (A).
Round 2's findings total 442: 46 defect evidence, 5 reviewed real, 2
reviewed false positive and 389 unreviewed. The unreviewed volume dominates
precision, as it did in round 1.

## Selection effect

No specimen is `not_measured`, so the pre-registered measured-vs-unmeasured
baseline split is empty. Three effects still shape the comparison:

- **Round 1's headline cohort excluded the higher-baseline specimens.** The
  five specimens round 1 lost detected 6/54 (11.1%) at baseline. The 11 it
  kept detected 6/117 (5.1%). In round 2 those groups detect 37.0% and
  21.4%. Round 1's 21.4% headline was therefore drawn from the harder part
  of the corpus, and the full-cohort figure (26.3%) is higher, not lower.
- **Survivor filtering in round 1 versus first attempts in round 2.** Round-1
  data sets were whichever attempt first survived extraction, after up to 11
  failed attempts. Round-2 data sets are all first attempts. No attempt was
  discarded or rerun in either round, but round 1's surviving runs were
  conditioned on clean extraction, and round 2's are not.
- **Partial files.** Omitted clauses make those files `unverifiable`, which
  removes them from deterministic verification. Detection there relies on
  LLM findings alone.

## Deviations from the pre-registration

- **Adjudication.** The pre-registration says "none in this round; findings
  stay raw". The unchanged runner applies the committed
  `scoreboard/adjudications.json` and finding reviews, the same way it did
  for round 1. In this round no defect adjudication applied, so every
  detection count is unaffected. Nine finding reviews matched: seven on
  planted findings (5 `real`, 2 `false_positive`, which only reclassify
  findings) and two on fixed findings (py-01 and sol-01, both `real`). The
  two fixed matches lower the fixed false-alarm total by 2, so the fully raw
  figure is 437 for cohort B. The vendored `audit.json` files keep every
  finding unscored, so a raw recount needs only the pinned bytes. Raised on
  #755 by Devin Review; this is the disclosure promised there.
- **Temperature.** The audit path has no temperature setting, so requests
  used the provider default, as the pre-registration disclosed in advance.
- **Driver gaps found after #755 merged** (fixed for future rounds in #763,
  not applied mid-round). None affected this round:
  - The round was never resumed, so no pins could mix.
  - It was never interrupted, so no in-flight attempt went unrecorded.
  - Specimens came from corpus discovery, not path arguments.
  - Both comparison revisions resolve; their blobs are in `summary.json`.
  - A byte scan of all 161 evidence files for the provider key value found
    no matches.

## Digest pins

Evidence directory: `docs/analysis/evidence/lane-c-round2-2026-12-06/`.

| file | bytes | sha256 |
|---|---|---|
| `MANIFEST.sha256` | 21133 | `d28d424eaf027fdb1f6f2aa868f182ded5e76b12b1e9c83b3ed4e122caebfb69` |
| `summary.json` | 37212 | `440f3d9f2efcb16c95e2752e04a9528a1c64d30e75d8d30b6c9bb96e30ac562f` |
| `run.json` | 1982 | `d2cdc2461e9a8a54974734ce87eb7fa6967dd755761841f5635b8b088ec9d8bc` |

Protocol (#755 merge), canonical patch digest:

- `patch_digest_input = git diff --binary --full-index a57014edec7791ea7cb393cdeb7daeb23e4acaa8^1 a57014edec7791ea7cb393cdeb7daeb23e4acaa8`
- sha256 `623058e22ade13e851069675207cf8b85bb2680d47eef7573945e52969fcd235`,
  56532 bytes, git blob `68e09efd7e1195a14915c703880f32b6d22365b9`

Evidence and report (#765 merge), canonical patch digest, added after merge
because a PR can't contain its own merge digest:

- `patch_digest_input = git diff --binary --full-index d6667a2081919719922fe70da21c9ff02fae5f88^1 d6667a2081919719922fe70da21c9ff02fae5f88`
- sha256 `1186e8df7ad94cd0fea7f0d2c2b5bf1fcbdccc92ac7bb1a9c5965734cbefafce`,
  4601158 bytes, git blob `adda1d08baf6b8c4512a15dd9c8c0c2d160dc0c3`

Every file in the round, as listed in `MANIFEST.sha256` (paths relative to
the evidence directory). This covers every `coverage.json` and `audit.json`
the numbers derive from and every invocation log:

| file | bytes | sha256 |
|---|---|---|
| `artifacts/specimens/go/go-01-inventory-api/audit.json` | 129149 | `1d41be0f99bf2e7b0ec760610cabe3cbfc7193db637e2022dee3982be3bff8ae` |
| `artifacts/specimens/go/go-01-inventory-api/audit.md` | 6928 | `13c88ec8fe047da382258c236a2910bacfc3ab69eb559c95cc1da02d1cf0c0f7` |
| `artifacts/specimens/go/go-01-inventory-api/coverage.json` | 31621 | `e1be63e0d44051a40f337038cb77abaa9b4cda71e6a055f77f8d7ddb630e4ae4` |
| `artifacts/specimens/go/go-01-inventory-api/fixed/audit.json` | 134373 | `11d537ecc6387e2a4eb9a072bbf4f7e271503ded101c41929060149d3aefcdb5` |
| `artifacts/specimens/go/go-01-inventory-api/fixed/audit.md` | 6239 | `09f18b9434a2a8841a65ae18728a219257c56868e2e06515e50c55861a105634` |
| `artifacts/specimens/go/go-02-logscan-cli/audit.json` | 41062 | `93e104b089cca13b06c4071914c49c4429ebe77db812c2299230e45ba30d428d` |
| `artifacts/specimens/go/go-02-logscan-cli/audit.md` | 5601 | `611ea0e37d237827da060d7ac39570373c6f4b757c2e1997d4b004e6160c3007` |
| `artifacts/specimens/go/go-02-logscan-cli/coverage.json` | 15597 | `fff70de77191e73cf864bd0e39e6b942be846aaaad19f8ebff2c5a193bbce0e8` |
| `artifacts/specimens/go/go-02-logscan-cli/fixed/audit.json` | 41753 | `42e0f3523ceddaae9f8be8e8bcda2a65e4ae481e1554331333f41df7ebb2cc79` |
| `artifacts/specimens/go/go-02-logscan-cli/fixed/audit.md` | 5115 | `9a2021d5e69e29e1c889c03ecc96813b4fd2f31a2e5be8e692c2906777d1b1cd` |
| `artifacts/specimens/go/go-03-auth-gateway/audit.json` | 83755 | `71b5d2123a4bc6bdf1f6897106c866a0d287fd8f11f6b4f630cc25c37d9b36f4` |
| `artifacts/specimens/go/go-03-auth-gateway/audit.md` | 6855 | `e6f6e6ce2f29d3c2988056074e680f8c6f5287d0b04200eb2e2bc46815cb6fcc` |
| `artifacts/specimens/go/go-03-auth-gateway/coverage.json` | 26505 | `e542784975c11df42321c48861591a82ee3cad3e2fcbd176921c4d647fa69a01` |
| `artifacts/specimens/go/go-03-auth-gateway/fixed/audit.json` | 128298 | `277e80d727af7047b6f1e8b25269ead033b41244a80dcb816bf877b48835e5ad` |
| `artifacts/specimens/go/go-03-auth-gateway/fixed/audit.md` | 6367 | `0659fe54fdbdcfb941461ed2a4b98d3ddc8dba1b40d77061729f7f506ca6c060` |
| `artifacts/specimens/python/py-01-expense-tracker/audit.json` | 115573 | `1c3ece99f38889f1e91f845372f8971c3b621ed9cb1f910fbc9b93198102fcd6` |
| `artifacts/specimens/python/py-01-expense-tracker/audit.md` | 6857 | `5d92632162d73dcdd4767549cce2c5820ecb94fcf42efa6e877032eead80aa60` |
| `artifacts/specimens/python/py-01-expense-tracker/coverage.json` | 22400 | `997972519843bb50e5e6448aa916390b343750727ed8b3be6fda9c6e75965367` |
| `artifacts/specimens/python/py-01-expense-tracker/fixed/audit.json` | 127694 | `d3ad5d13f0dd049d352f75d12dc5315650ecc1285cfca85a8e705898da2f1a00` |
| `artifacts/specimens/python/py-01-expense-tracker/fixed/audit.md` | 5957 | `30048735cf5ef340ae7ec320a1002a0d9086d5968e40a72bc5df02c2d348242c` |
| `artifacts/specimens/python/py-02-report-cli/audit.json` | 75859 | `416ef17102df2c81b8d1f45e9b7cb235313153758669eca45893029f0380299b` |
| `artifacts/specimens/python/py-02-report-cli/audit.md` | 5163 | `3bab32201cd3ba3336c402e472d5116c63b00edad9684bb20725336c7da51097` |
| `artifacts/specimens/python/py-02-report-cli/coverage.json` | 15714 | `170799b5d4c348ddf56c812fca11ff5f284d09c22525f71e53a8175e265571ac` |
| `artifacts/specimens/python/py-02-report-cli/fixed/audit.json` | 74341 | `3593da2ff111b720a8875a74dc1f9f2fa33ee1f3123eb3a68117b8e409f0434d` |
| `artifacts/specimens/python/py-02-report-cli/fixed/audit.md` | 4930 | `c8443548845eecc163e97950f7bda1ed4fb960f286831953217d542f5785b98a` |
| `artifacts/specimens/python/py-03-ledger-api/audit.json` | 112115 | `79bb6c99ba3e77c80b18d0a232f70945b253daf80cf6bbe72fae896405f3b17a` |
| `artifacts/specimens/python/py-03-ledger-api/audit.md` | 5042 | `fb7bb56fb33d5bba767eeb198a45a8c6155790c04f0c298dfd4cb34d42ae749e` |
| `artifacts/specimens/python/py-03-ledger-api/coverage.json` | 21355 | `4fd94121dde1af3f33cca6f5193705daba8d74cf0525ea95ee5ba120dee416a8` |
| `artifacts/specimens/python/py-03-ledger-api/fixed/audit.json` | 104381 | `ab5b37561697036630b78c4490b29ad701430e709eb26ca7b156512e46e113d8` |
| `artifacts/specimens/python/py-03-ledger-api/fixed/audit.md` | 5698 | `4f31d223eff9adc53221888719ba315b32aacea6bdc1a6a4532701de49d2b8ad` |
| `artifacts/specimens/python/py-04-doc-vault/audit.json` | 121320 | `9f9f03c161cb272dbaa278b8b28e22c35282deae4e3f940a9291fe0e60286410` |
| `artifacts/specimens/python/py-04-doc-vault/audit.md` | 6065 | `080b254400636e6c3d51f7dd35a40a0dd806ad39b5826abdc473b2d42498e90e` |
| `artifacts/specimens/python/py-04-doc-vault/coverage.json` | 23916 | `3fced34c3849644c82f5f8afa90308f57b414a26c909125ba99c8fa874932a5e` |
| `artifacts/specimens/python/py-04-doc-vault/fixed/audit.json` | 129305 | `15baf9d6edbdd80774322001bdbaec77a1ea4813a29543d9ff4d64e90009ce00` |
| `artifacts/specimens/python/py-04-doc-vault/fixed/audit.md` | 5862 | `8de837287b081040583dc5e414db95410e004c3962aba63408c203fa393c697c` |
| `artifacts/specimens/python/py-05-intutils/audit.json` | 11545 | `4c0e6f93e3575f04ea4bde099fbfb33fc79944fd08208083e147eff3097fbaf2` |
| `artifacts/specimens/python/py-05-intutils/audit.md` | 1383 | `1d3a958671554ca410486e206b5ec3921042e7ee6e905e4c2a0855752e747a28` |
| `artifacts/specimens/python/py-05-intutils/coverage.json` | 1496 | `6671c4f7f4d6facc63f7ab610845c6a83d1c7185ea9f234234bc4751cd11188c` |
| `artifacts/specimens/python/py-06-payment-posting/audit.json` | 10580 | `3756cb1d58a59baee2d5bb200154d3331df61c53b2d6642ed25fe30e5eef18f7` |
| `artifacts/specimens/python/py-06-payment-posting/audit.md` | 1396 | `16864841e67b3f137dcf1457a45bce6650a559eb62631261f68232f28a899664` |
| `artifacts/specimens/python/py-06-payment-posting/coverage.json` | 1505 | `cacb2acb866228d498172e04277f86f41c89308b7aa9c58b6090f13324264ea6` |
| `artifacts/specimens/python/py-07-seq-posting/audit.json` | 10595 | `1e0078f2d237cce58f495ea267327cd9148781a85ba798bebb25161a1e70cdf3` |
| `artifacts/specimens/python/py-07-seq-posting/audit.md` | 1920 | `5021801d0e416278a2a2b5c9dd039743863b686d91aa840265850c57bc877cc5` |
| `artifacts/specimens/python/py-07-seq-posting/coverage.json` | 1506 | `36636dd967c56de567f93d3b1373fa09fcac63840d387f4a99ef13b26883b6bb` |
| `artifacts/specimens/python/py-08-payout-split/audit.json` | 13166 | `81dc13f61c45717020a22f12c8540c398c67ed70513eba0eb6427be3bd789de1` |
| `artifacts/specimens/python/py-08-payout-split/audit.md` | 1389 | `8a93bdaf573479600994417f4863634a7c5206ded19d684aefbdcaaf28ec73aa` |
| `artifacts/specimens/python/py-08-payout-split/coverage.json` | 2637 | `fba74cefa72add69cfb5b03eeefffe659d5a8e32de61bf5651a8f4309e3dc8b2` |
| `artifacts/specimens/rust/rs-01-bank-core/audit.json` | 120090 | `de9ffeb3676f1acbd2b7d52499ad2e99be3165d0a34ba93fe4573bfe343c6f2a` |
| `artifacts/specimens/rust/rs-01-bank-core/audit.md` | 7484 | `3d7a46a44f27cf26cd5f5c95f982b63a34c6334e8849af646e5fa002b90dcdab` |
| `artifacts/specimens/rust/rs-01-bank-core/coverage.json` | 27442 | `4bc6d9ff200b0fbe28d9ca61400048e9a942a623a55611f49489cd3be4a1a140` |
| `artifacts/specimens/rust/rs-01-bank-core/fixed/audit.json` | 105489 | `bc2a91c19b06f62a8b158c552e720041cf06bc8be4d042b2c9e0d89e8a958a0c` |
| `artifacts/specimens/rust/rs-01-bank-core/fixed/audit.md` | 5530 | `a3b155c9f16959f99a39656ec004c81149a841e99d0a345fbbeb3b0541be07b2` |
| `artifacts/specimens/rust/rs-02-kv-server/audit.json` | 56587 | `fd5935fb43e9304be22882b4c9c9d92162f55665dc333f0b01d7307c0c095e8f` |
| `artifacts/specimens/rust/rs-02-kv-server/audit.md` | 6534 | `8f9a646c5d77b6fd60305acf2c4b5170cfd1aecf9ebadc99725c1e4b7035700d` |
| `artifacts/specimens/rust/rs-02-kv-server/coverage.json` | 17538 | `0f84a0b588bdaddde712b00b8e75929ffa74fbcbdc7e3a563646da30fe8fe5af` |
| `artifacts/specimens/rust/rs-02-kv-server/fixed/audit.json` | 55113 | `110dd69325b54adef5081060c0f2ce87dd2edf98d91d0bd2818fe60c8ef49b42` |
| `artifacts/specimens/rust/rs-02-kv-server/fixed/audit.md` | 3504 | `a22655ac007470bc05bebf681d181e6515ea850ad12a3cee38a5f06d4acd78b1` |
| `artifacts/specimens/rust/rs-03-matrix-tool/audit.json` | 44821 | `97f69932478e4d422fff03fb56e0b6e2cc606033ad38b8a79dc2a99001783f64` |
| `artifacts/specimens/rust/rs-03-matrix-tool/audit.md` | 4071 | `a6a40c489f1c464ac380f9c73ce1c9a2e53b82e48425a9416483077759350ae7` |
| `artifacts/specimens/rust/rs-03-matrix-tool/coverage.json` | 14332 | `33ae426a0b37f3633b1e3b312c0a79afeb7b42bc2485efcbb1538e9acab75948` |
| `artifacts/specimens/rust/rs-03-matrix-tool/fixed/audit.json` | 63754 | `59c8657c346cd8a1fbb4ac737c4e0dca0d4c7d3ab25e6d74e9adf7043353f912` |
| `artifacts/specimens/rust/rs-03-matrix-tool/fixed/audit.md` | 5747 | `42f3c09d50ca738a8b99ccb63b1d45d398b3fcf2d935eb20a32e918daafe81a0` |
| `artifacts/specimens/solidity/sol-01-token-vault/audit.json` | 215970 | `3eff641945c4484da56b782cbd864a1c084ccbabc268b79c9e59dff61b5c8ef2` |
| `artifacts/specimens/solidity/sol-01-token-vault/audit.md` | 7432 | `c565658bebf2a6a8bde3cd0e663cebe9de9706aa2f9028d627642ac9a6ac2285` |
| `artifacts/specimens/solidity/sol-01-token-vault/coverage.json` | 50266 | `2b18e56a06d3226b0a777e29a8e0dbccfe59f2981ea0a52c4e10d9af17f208c0` |
| `artifacts/specimens/solidity/sol-01-token-vault/fixed/audit.json` | 177430 | `6fef3738b208e0207a31bd471d709d8ae07ff3f792fa381ec9b30449d0b0f228` |
| `artifacts/specimens/solidity/sol-01-token-vault/fixed/audit.md` | 6552 | `acc3b7f491630bf4875f132c35c1810a9f99caa35b7294f132edd4253a6e69d8` |
| `artifacts/specimens/solidity/sol-02-auction/audit.json` | 135494 | `08462ccd5de307fbfa8c7b15c100d9faa65e2729e33cd5089ce78c991a87f25b` |
| `artifacts/specimens/solidity/sol-02-auction/audit.md` | 9404 | `7a2eab1b91976d9cb4cc8708ffe74f0ab57273f45c3d990d4f1ae3a3d0f8a376` |
| `artifacts/specimens/solidity/sol-02-auction/coverage.json` | 31743 | `0882f990a3f1f977a1116d632330833b257a453d8440c3f6cb3a7d1f7610eec8` |
| `artifacts/specimens/solidity/sol-02-auction/fixed/audit.json` | 125600 | `f247409e4145091b294084c8ba290adb9b6a7bdd361386e0b1d2f01bab0a0960` |
| `artifacts/specimens/solidity/sol-02-auction/fixed/audit.md` | 6379 | `1f05b04fc869ab499b4673473a42fd819cb8874a270001dbb8de6fdc9c8566a8` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/audit.json` | 235981 | `ec9a2758c42f5813446077fb219f83cbc7d877d86cbd8539ff0c900af32e25c6` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/audit.md` | 9022 | `6841b07c2e4bb0a552d14828430b6ad63fb75e98faeae601f2d58c03feaaaa41` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/coverage.json` | 51502 | `a2308b4a6e52b89328b95dea9c0adfa02a795792add7148049bea2730302ec59` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/fixed/audit.json` | 238578 | `0d8f1bb626a16963b4d9c38e758f32e388a930192fd380f3da45e495bae82070` |
| `artifacts/specimens/solidity/sol-03-staking-rewards/fixed/audit.md` | 6659 | `7c42bb0effc4dbfb99386782b9dc6a0d024f9e26703f84b792a296fafe625abc` |
| `artifacts/specimens/typescript/ts-01-task-board/audit.json` | 100110 | `700109a4a13ccb1273a91a1efce383761ee613106868bb2a99a0cd954b3831d7` |
| `artifacts/specimens/typescript/ts-01-task-board/audit.md` | 6097 | `4820e5949d5cb27527b990687abe282f19ea064c3dcbf32eed7d45f41f6357fe` |
| `artifacts/specimens/typescript/ts-01-task-board/coverage.json` | 34358 | `397a2317b090e4b3bcfbed1a96843c2ca2aa53f562722d87f5cb59022627025b` |
| `artifacts/specimens/typescript/ts-01-task-board/fixed/audit.json` | 141689 | `3f804fa818ffc0675ea288fc8db398698497b45de9a4f7700f9843facb28165b` |
| `artifacts/specimens/typescript/ts-01-task-board/fixed/audit.md` | 4282 | `e37ecaa6715ed06ff45154e82eb3c6e1f84d36de34788346f2447154471379cc` |
| `artifacts/specimens/typescript/ts-02-url-shortener/audit.json` | 90990 | `d60efb3d490768b32c2e7fcdb030713390765efc020e4dfb078a800b4f60b394` |
| `artifacts/specimens/typescript/ts-02-url-shortener/audit.md` | 5245 | `5cfb134ca703d2c1c529b50eca1cac8f184274b027d585f5618a9b8f4acfc8d2` |
| `artifacts/specimens/typescript/ts-02-url-shortener/coverage.json` | 27547 | `f839f2a36a87fb2a3db24dca5af37641fc6c3c5dc41d49a597f1d883c222389f` |
| `artifacts/specimens/typescript/ts-02-url-shortener/fixed/audit.json` | 100293 | `e786b0676715a3df44ecc103067c56d054084c5b1d11607127104272c55f92d5` |
| `artifacts/specimens/typescript/ts-02-url-shortener/fixed/audit.md` | 6071 | `9e4e83e4869f15cee70b088ff4d2748ecde2a0fae7c01b70cfc449e533e36488` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/audit.json` | 86502 | `a5e0c73a5997d9a35714af3a6d98b5f87cd42b77281bef10a3e05c975ce85a50` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/audit.md` | 5497 | `3defdcd1092bc0f3337d479dc07306773caabe00d2b4f8732de622610d44deb6` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/coverage.json` | 25068 | `6026b77f89a699018475101be21094e76e1790552208491b53b04f24229cca87` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/fixed/audit.json` | 89570 | `1441bca05aafae80f324daceadbdbe87157d8538db57219a7bee2cc88683a5ce` |
| `artifacts/specimens/typescript/ts-03-invoice-cli/fixed/audit.md` | 6512 | `ac24e7644e4dcf127c11bd17adfdbb7c5c9280de4cc6104e13c93914b0ac39c0` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/audit.json` | 15102 | `52de196417912347100900a0c887b0addb1c4b5ef195854ca5574e718d97d0c2` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/audit.md` | 2470 | `4f42eb60c563bfdc8b1d3d6b8b4f5e9bf8a664e883ddb1e988ad2821caadd3bb` |
| `artifacts/specimens/typescript/ts-04-invoice-discount/coverage.json` | 2449 | `86163f7a2f69a99534eeffbbbfb94dbce438ccec7e729f62eff3d149ab54368a` |
| `invocations/specimens/go/go-01-inventory-api/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-01-inventory-api/attempt-01.stdout` | 149 | `144075e123bec6ec3995ea6d980b1546296bf0abb3d32e20bb72acc1d204391c` |
| `invocations/specimens/go/go-01-inventory-api/attempts.jsonl` | 390 | `818d8732b72e5340ebcde545db431e081e9e43dd4e94d626acd8dd255d234374` |
| `invocations/specimens/go/go-02-logscan-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-02-logscan-cli/attempt-01.stdout` | 146 | `a6947fa429ff837f3323b11d43e67c095373f388ce48aec9389c6ca6cc4e874b` |
| `invocations/specimens/go/go-02-logscan-cli/attempts.jsonl` | 388 | `22b7fa0e6a1ce5189894acac0e5080516981776e99f3c6b48b21476299fccfd8` |
| `invocations/specimens/go/go-03-auth-gateway/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/go/go-03-auth-gateway/attempt-01.stdout` | 148 | `451b285de966537fd514f88373e09d7be67db152013504d313ca67aac974b65b` |
| `invocations/specimens/go/go-03-auth-gateway/attempts.jsonl` | 389 | `85a83f90ba536ef2e1793724d98885dbe75c2f02631116d26f44bd00726cd9ff` |
| `invocations/specimens/python/py-01-expense-tracker/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-01-expense-tracker/attempt-01.stdout` | 151 | `1db4a093ac7f98184dad756c05eb4984bb0ea28fcafd3380df80f767e67da7c7` |
| `invocations/specimens/python/py-01-expense-tracker/attempts.jsonl` | 396 | `2562af24256b61db08f28830babac953e0fdc0aeba6bf090b6d7f965e7553556` |
| `invocations/specimens/python/py-02-report-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-02-report-cli/attempt-01.stdout` | 145 | `16009683af35d73d1d3a1beaad0092057f29ba5e2f2cb75da62d86ff67e1faba` |
| `invocations/specimens/python/py-02-report-cli/attempts.jsonl` | 391 | `f32164ca9cfcc7c7db1465a3b1f3a79f809c2530dcb3d0f39a8311f1b2dd82b2` |
| `invocations/specimens/python/py-03-ledger-api/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-03-ledger-api/attempt-01.stdout` | 147 | `d2e73a11fce318de9542538d54b70d3f618dd9cea72f06c1df9eab8c3b18bde1` |
| `invocations/specimens/python/py-03-ledger-api/attempts.jsonl` | 391 | `7ab228d96889c08d08ba1a0d4aa05c1b3052ed1045e3f9ab9ec0752eae9da7aa` |
| `invocations/specimens/python/py-04-doc-vault/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-04-doc-vault/attempt-01.stdout` | 146 | `2a3d341da3915aafceb48fc5ec2de078e8093d4d555e0c36a066245ab11e9bc4` |
| `invocations/specimens/python/py-04-doc-vault/attempts.jsonl` | 390 | `56d6db14635fdce35cd8728468e3372a42a55e1331920bb30d50cd7d9ebe52ba` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stdout` | 99 | `b48e74bb92701f38a24dfc319bf297ea292ec8b8efb305618992bb367888ce25` |
| `invocations/specimens/python/py-05-intutils/attempts.jsonl` | 388 | `53c30f3617e2822b9802f92c9f2fcc1cf210f095d6755bfc7bd476503b153886` |
| `invocations/specimens/python/py-06-payment-posting/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-06-payment-posting/attempt-01.stdout` | 106 | `e6ed3ed635f94f64edc3ae411081a8cae916fb8fa564bf4efe321525404ac870` |
| `invocations/specimens/python/py-06-payment-posting/attempts.jsonl` | 395 | `43d9e156c6dc67e8125fb64128de163b12148bdb8f6d4eafdf774d28d3cbb1d9` |
| `invocations/specimens/python/py-07-seq-posting/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-07-seq-posting/attempt-01.stdout` | 102 | `8cf697936ea7f712738664fc2667da6a34f26b9b7d1b62f80f9a0411224bfe23` |
| `invocations/specimens/python/py-07-seq-posting/attempts.jsonl` | 391 | `d37cb5067505bfbcabab2b49b9217f70fc941bd280f62664491ca2ebc2036e93` |
| `invocations/specimens/python/py-08-payout-split/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-08-payout-split/attempt-01.stdout` | 103 | `26508fdbcd8bac24c638e6e028050cb477e2f091a73e38194b6ba0fe8ae09fd8` |
| `invocations/specimens/python/py-08-payout-split/attempts.jsonl` | 392 | `6fe2f6ed3c2b5edee42a1f884353a73ee6b69a65133921802ab590af2d18719e` |
| `invocations/specimens/rust/rs-01-bank-core/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-01-bank-core/attempt-01.stdout` | 146 | `bb051d87ae03c2f766035cda24bd16fb478d94bb67610f9c079c0c5188fd1916` |
| `invocations/specimens/rust/rs-01-bank-core/attempts.jsonl` | 388 | `68ba7be0bbdadeb1726b76475829ea29c8e128149fdaed91bb2f5de9de5c37f7` |
| `invocations/specimens/rust/rs-02-kv-server/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-02-kv-server/attempt-01.stdout` | 145 | `794a9afde69ab0be3e37fc6fb4cce71907facfd4011111f7f0ef6684bb664e79` |
| `invocations/specimens/rust/rs-02-kv-server/attempts.jsonl` | 388 | `f6139d24768ee66c00103520582484df0b1a97d946a6293ec2531b9a11e50a8f` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempt-01.stdout` | 147 | `421f721e0b7f203c166092893078a395e0582100e3b26871e3f8734094d218bc` |
| `invocations/specimens/rust/rs-03-matrix-tool/attempts.jsonl` | 390 | `f4f9b021851d0d44695e6326c0e026b8350c4fd558e4c85fd5c6d5609ce59902` |
| `invocations/specimens/solidity/sol-01-token-vault/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-01-token-vault/attempt-01.stdout` | 149 | `153c5cee7bab5e511002e9aa04d3c0a3844c16e1ca7e30cc3ba43bf871e62b3c` |
| `invocations/specimens/solidity/sol-01-token-vault/attempts.jsonl` | 395 | `07d09c139bdb9567aedcacb8585e3af4df08b8a49274b8c338ba756a30ee0a92` |
| `invocations/specimens/solidity/sol-02-auction/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-02-auction/attempt-01.stdout` | 145 | `fc42bf4dcc28ae5d945b1716f9a4183d9f277decf6cda312a89f7a5b0ff78569` |
| `invocations/specimens/solidity/sol-02-auction/attempts.jsonl` | 391 | `2d4b69e0b19b61ec9a3b2982792298479336d8fc53490e5f3d9de92eb2d08335` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempt-01.stdout` | 153 | `5b50c5c06420f43643153b3eade178a1dcbe605ac53cbab064cc349e5c832b89` |
| `invocations/specimens/solidity/sol-03-staking-rewards/attempts.jsonl` | 399 | `a0f7b2d038f2e380cab49d40db51f2584e438409d4d24891652700180cdec84e` |
| `invocations/specimens/typescript/ts-01-task-board/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-01-task-board/attempt-01.stdout` | 148 | `b47ed54be9be465726db36fbc4119e05e08255e05157ab27dd0abde00eef7a47` |
| `invocations/specimens/typescript/ts-01-task-board/attempts.jsonl` | 395 | `b4d8dfed58dfcbe744d0b52ed7782478c386bb1e731a5606050356ddf147c2a4` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempt-01.stdout` | 150 | `7eb767c83f155ceb8e705130fa03dbee43254be726f4f5b38d047bf1bd7cd10a` |
| `invocations/specimens/typescript/ts-02-url-shortener/attempts.jsonl` | 398 | `dda10ed7053ca02be5bd6ea34d3d231ed5686e58f7b000c1680961cd57b51cf1` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempt-01.stdout` | 148 | `04e88a4c7b9f9145e6ee6dd1bf225e7c0d367a7f3d36c04479f184fcb6b5c65f` |
| `invocations/specimens/typescript/ts-03-invoice-cli/attempts.jsonl` | 396 | `c520be7fa05987e214dcedcc0382b8de090fae66acfd44d3d46911526d474921` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempt-01.stdout` | 107 | `f0b5b323373364eeb1bf403c8d4cee86128223a18d77ff53ad77ae66a8a58692` |
| `invocations/specimens/typescript/ts-04-invoice-discount/attempts.jsonl` | 400 | `7b473932a1a21b84add745ec45bc0ca31387e8b2cad5e85d7e3961e6bfbbe903` |
| `run.json` | 1982 | `d2cdc2461e9a8a54974734ce87eb7fa6967dd755761841f5635b8b088ec9d8bc` |
| `summary.json` | 37212 | `440f3d9f2efcb16c95e2752e04a9528a1c64d30e75d8d30b6c9bb96e30ac562f` |

## Reproducing the numbers

```
(cd docs/analysis/evidence/lane-c-round2-2026-12-06 && awk '{print $1"  "$3}' MANIFEST.sha256 | sha256sum -c --quiet)
python3 scripts/lane_c_round.py --summarize --round-dir docs/analysis/evidence/lane-c-round2-2026-12-06 \
  --baseline-rev 412032fa^ --round1-rev 412032fa --round1-agent-prefix 3cd149c4
```

Re-summarizing rewrites `summary.json` and `MANIFEST.sha256`. Compare the
result against the pins above.
