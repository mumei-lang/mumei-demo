# W7-2: Lane C / Track A remeasurement on current Core

[mumei-demo#937](https://github.com/mumei-lang/mumei-demo/issues/937) is a
**P4 non-blocking measurement**, not a release gate or a proof of correctness.
Track A's deterministic results match its last Dec 9 measurement. Lane C's
static mode ran on the Dec 10 corpus, but it is not a repeat of the live
Lane C score.

## Toolchain and inputs

| Pin | Value |
| --- | --- |
| Core `origin/develop` | `351230e353cd510580fb8492e63314b305897090` (v0.7.6 development line; the built CLI reports `mumei 0.7.5`) |
| Core debug binary SHA-256 | `e666e8aadabc50d1cf6daafbb7a054cb3adb23a975f8aed3207a3f3e2063bc30` (`/home/ubuntu/repos/mumei/target/debug/mumei`, built from the clean pin with `cargo build --locked --bin mumei`) |
| Agent `origin/develop` | `6fd6228294fd0c358281e3982dcfc8a1c45a0458` |
| Demo `origin/main` (report base) | `d11b6daf75a75c8dd0e908ad1f77d9bd4ec41fab` |
| Z3 | `4.14.1` from `LD_LIBRARY_PATH=/opt/z3-4.14.1/lib`; library SHA-256 `a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4` |
| Lane C execution checkout | `0fa2b4e4d93bf1d8a5f984e69f305e23dd0a7ee6`; `specimens` tree `6ebe36c3635beb11acf69a4aceaf9dd73a084ea2` (Dec 10 Round 5 corpus) |
| Lane C static runner | `scripts/run_specimen_audits.py` from that checkout; SHA-256 `e3b3f46188ded258a7b468308e100e9026079a129385febdc78e66a103c76013` |
| Track A corpus | `proofs/oss_audit_track_a_v075/corpus_manifest.json`, SHA-256 `436555035d5a38155a0f604f1e0172bb7bcfddd4212cdc4811b35f641dc9da5a`; same 29 paths as post-#1728 (manifest SHA-256 `0c5e42041ccac776ccf555c8134de5fd48a94b84da0e558a82a97db5f974ff1d`) |

Both replays used the pinned current Core and its standard library, disabled
LLM credentials and the spec cache, and did not execute the audited source
programs. The Lane C runner used its default 900-second per-audit timeout,
without `--with-llm`; the execution manifest records its argv. The Track A
runner took each listed production file from the corresponding pinned Git
commit and staged only those files in a per-run directory. It invoked Agent's
`python -m agent audit --code-file <directory> --language <language> --format
json --fail-on never --sarif-output <path>`. The Track A captures record each
source blob and SHA-256, argv, exit status, stdout, stderr, SARIF and subprocess
trace. Paths in retained outputs are local to the run.

## Lane C

The [Dec 10 Round 5 report](2026-12-10-lane-c-round5-remeasurement.md) used Core
`fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3` (0.7.3),
`scripts/lane_c_round.py`, and live OpenRouter `openai/gpt-6-luna`
at temperature 0. The round runner requires at least one LLM call in every
audit report. No provider calls were made in W7-2's local replay. The
historical evidence retains audit and scoring outputs, but not a complete
replay bundle of the generated `.mm` inputs for every verifier call. A static
run or a rescore of the historical JSON cannot supply a new live score.

| Round 5 metric | Dec 10 (live) | Current (same live protocol) |
| --- | ---: | --- |
| Specimen runs completed | 21/21 | `not_measured` |
| Full extraction (planted / fixed) | 21/21 / 16/16 | `not_measured` |
| Audits with LLM calls; total calls | 37/37; 169 | `not_measured` |
| Whole-corpus defects detected | 57/176 (32.4%) | `not_measured` |
| Fixed-variant raw false alarms | 393 | `not_measured` |

### Static-only replay on the same corpus

| Static-only metric | Current |
| --- | ---: |
| Completed specimens | 21/21 |
| Full extraction (planted / fixed) | 21/21 / 16/16 |
| Audits with LLM calls | 0/37 |
| Defects detected | 50/176 (28.4%) |
| Function flagged (but not counted as detected) | 17/176 |
| Missed | 109/176 |
| Fixed-variant raw false alarms | 1 |
| Planted directory statuses | 14 verified, 7 refuted |

The trace records 348 Core `verify` invocations (the runner requests both
JSON and Markdown audits) in addition to the version check. None of the 37
retained audit reports contains an `unproven_import` diagnostic. The
planted-versus-fixed scoring used the same corpus and defect catalog, but
the static extraction mode differs from Dec 10 and both tool revisions
changed. The difference between 50 static detections and the historical
57 live detections is **not** a measured Core regression or a measured
LLM effect. No change in parser strictness or import-proof behavior is
inferred from that comparison.

## Track A: exact production-file scopes

Previous results are the [original Dec 9 baseline](2026-12-09-track-a-real-oss-static-audit.md)
and the [post-#1728 Dec 9 rerun](2026-12-09-track-a-real-oss-static-audit-post1728.md),
both on Core `d0b53e8962b94f8f660a8ac9be4ff349b62043e5` (0.7.4).
The following cells are **raw audit violations / SARIF results**. SARIF
also includes secondary records, so these counts are not interchangeable.

| Scope | Files | Dec 9 original | Dec 9 post-#1728 | Current | Current status |
| --- | ---: | ---: | ---: | ---: | --- |
| `hashicorp/go-retryablehttp`, production Go | 4 | 1 / 1 | 1 / 1 | 1 / 1 | `verified` |
| `urllib3/urllib3`, `src/urllib3/util` | 13 | 0 / 0 | 0 / 0 | 0 / 0 | `unverifiable` |
| `dtolnay/semver`, `src` | 8 | 0 / 0 | 0 / 0 | 0 / 0 | `verified` |
| `OpenZeppelin/openzeppelin-contracts`, `contracts/utils/math` | 3 | 82 / 84 | 17 / 19 | 17 / 19 | `refuted` |
| `OpenZeppelin/openzeppelin-contracts`, `ERC20.sol` | 1 | 2 / 2 | 1 / 1 | 1 / 1 | `verified` |
| **Total** | **29** | **85 / 87** | **19 / 21** | **19 / 21** | 3 verified, 1 unverifiable, 1 refuted run |

**What explains the deltas.** To check whether current Core caused the
decrease, we repeated each run with the original Agent
(`e331b37081d1aea4a75c3d7b4715d6c3c6380ec5`) and the post-#1728 Agent
(`b07b553c15a84074b5dd133d2906139b833e3b7f`), keeping current Core and
the source bytes fixed. The first control reproduced **85 / 87**; the
second reproduced **19 / 21**. The current Agent matched the second control's
raw violation list and SARIF rule/message list. The difference relative to the
original baseline was 65 fewer `SafeCast.sol` findings and one fewer
`ERC20.sol` allowance-subtraction finding, with no added violations.
The two historical Agent pins differ in `agent/` only in
`agent/strategies/foreign_code_strategy_helpers.py`:
[mumei-agent#1728](https://github.com/mumei-lang/mumei-agent/pull/1728)
recognizes Solidity custom-error reverts, casted type bounds, and
post-cast round-trip checks as guards. The switched-Agent control reproduces
the entire count delta on the same Core; the results do not attribute a score
change to W1 parser changes, W1-6a import proofs, or W1-6d solver handling.
There is no observed delta relative to the post-#1728 baseline.

`urllib3` remains `unverifiable` in all three current-Core runs. Both
`connection.py` and `wait.py` retain coverage-limitation rows for
exception-driven control flow, and `connection.py` also has a
type-checking-only-import limitation. Zero violations there does not imply
verified behavior. Our controls compare reported scores and findings, not
byte identity of whole reports or equivalence of Core versions.

## Unmeasured components

- **Lane C live extraction, detection, fixed-variant alarms, and provider
  reliability:** `not_measured`; the deterministic run does not satisfy the
  historical provider-backed procedure. No live score delta or cause can be
  inferred from the static score.
- **Track A blinded human adjudication, independent defect accuracy, and
  reviewer load:** `not_measured`; no independent blinded verdict sheets
  were produced. [Distribution readiness](2026-12-11-track-a-adjudication-distribution-readiness.md)
  is not review. The historical producer C13 labels (85, then 19 labeled
  false positives; 0 labeled true positives) are not new human verdicts.
- **Track A optional LLM-assisted lane:** `not_measured`; outside the
  deterministic comparison.

## Raw artifact SHA-256 digest pins

All paths below are relative to
`docs/analysis/evidence/w7-2-lane-c-track-a-2026-12-16/`. The Lane C JSONL
stores each raw coverage and audit JSON as an embedded UTF-8 string; the
exec trace excerpt contains the exact recorded Core exec lines. The
Track A files each include the current run and both same-Core Agent controls.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `execution-manifest.json` | 1996 | `dee59137d160487dad3bc3cf8eef621671d902b51f9592ab6f6cfbe254136bc5` |
| `lane-c-core-execve.log` | 110133 | `a3614edd939952cde75d87d44040147b27fcc808a6de1818275d10440f1d795c` |
| `lane-c-runner.log` | 2826 | `f12ccbc5d80d14e27636196110662d464b25390ae220319d6764ac8735926a67` |
| `lane-c-static.jsonl` | 2080372 | `18883b16dba41186f06f90fd037189d2b2601b098e6317792d0f6eb824511d95` |
| `track-a-go_retryablehttp.json` | 250065 | `39b6f211fae5bafc0989877a26c07537d1c97845e41b54c7d9b058edfa9b7f96` |
| `track-a-openzeppelin_erc20.json` | 131235 | `d5ff94a537693ea34e56ea502a7b40dc6e94053eeb97d1788de87634a6c06638` |
| `track-a-openzeppelin_math.json` | 821621 | `406d041367f490387fa9b517325752d6ad9fe799acfa6c5596b42767ce5b71d7` |
| `track-a-semver_src.json` | 419945 | `79089d54e34f5e8ed53d8b0549340691a6f612a3f55658243b763f04f5ac48c3` |
| `track-a-urllib3_util.json` | 991941 | `ac737fea8de45f37d246e0bcac5925acf762fceac6289c0aed4701bd5eb34fe4` |
