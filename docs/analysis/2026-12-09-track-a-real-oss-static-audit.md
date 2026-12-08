# Track A Real-OSS Deterministic Static-Lane Audit Measurement (v0.7.5)

- **Date**: 2026-12-09
- **Preregistration**: `docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md`
- **Roadmap parent**: `mumei-lang/mumei#1713`
- **Lane**: Deterministic static lane only (`LLM_API_KEY` and `OPENAI_API_KEY` unset, zero LLM calls, target code never built or executed)
- **Toolchain pins**:
  - `mumei`: `d0b53e8962b94f8f660a8ac9be4ff349b62043e5`
  - `mumei-agent`: `e331b37081d1aea4a75c3d7b4715d6c3c6380ec5`

## 1. Corpus & Per-Repository Results

All 4 repositories were selected and approved prior to running Mumei, pinned to their latest signed (`verified: true`) default-branch commit SHAs, and audited strictly on production source files (excluding tests).

| Repository | Language | Pinned Commit SHA | Target Scope | Files | Status | Raw Violations | SARIF Results | C13 False Positives | C13 True Positives |
|---|---|---|---|---:|---|---:|---:|---:|---:|
| `hashicorp/go-retryablehttp` | Go | `7e8e6f42169e7dc20bf5af008698a6a06997b6e4` | `*.go` (excl. `*_test.go`) | 4 | `verified` | 1 | 1 | 1 | 0 |
| `urllib3/urllib3` | Python | `90afd7d87cb348c16094cc24493971324be928a0` | `src/urllib3/util/*.py` | 13 | `unverifiable` | 0 | 0 | 0 | 0 |
| `dtolnay/semver` | Rust | `280ebcb6edac3aa4cdc545dbff8a26c5ac4861fe` | `src/*.rs` | 8 | `verified` | 0 | 0 | 0 | 0 |
| `OpenZeppelin/openzeppelin-contracts` | Solidity | `22300bec6ae0c8d514f7728afb3fd3a0e381e668` | `contracts/utils/math/*.sol` | 3 | `refuted` | 82 | 84 | 82 | 0 |
| `OpenZeppelin/openzeppelin-contracts` | Solidity | `22300bec6ae0c8d514f7728afb3fd3a0e381e668` | `contracts/token/ERC20/ERC20.sol` | 1 | `verified` | 2 | 2 | 2 | 0 |
| **Total** | **4 languages** | — | **5 runs** | **29** | — | **85** | **87** | **85** | **0** |

*(Note: `openzeppelin_math.sarif.json` has 84 results = 82 verification violations + 1 cross-validation gap + 1 spec-health encoding gap.)*

## 2. C13 Taxonomy Totals

- `true_positive_verified`: **0**
- `true_positive_static_warning`: **0**
- `false_positive`: **85**
- `llm_hypothesis_unconfirmed`: **0** (deterministic static lane only; LLM disabled)
- `unsupported_or_inconclusive`: **1** (`urllib3_util` returned `verification_status: unverifiable`)
- `environment_or_budget_failure`: **0**

## 3. Root-Cause Breakdown & Actionable Findings

1. **Go / Python / Rust noise floor is near zero on real OSS** (1 FP across 25 production files):
   - `dtolnay/semver` (8 Rust files): **0 false positives**.
   - `urllib3/urllib3` `util/` (13 Python files): **0 false positives**, honestly reporting `unverifiable` where Python stdlib/EAFP patterns exceed the deterministic static fragment.
   - `hashicorp/go-retryablehttp` (4 Go files): **1 false positive** (`client.go:479` `shouldRetry, _ := baseRetryPolicy(resp, err)`), where line 478 explicitly documents `// don't propagate other errors` as intentional behavior.
2. **Solidity (`OpenZeppelin/openzeppelin-contracts`) produced 84/85 (98.8%) of all false positives**, concentrated in 3 concrete extractor/rule gaps in `mumei-agent`:
   - **`solidity_custom_error_if_revert_guard_not_recognized` (65/85 = 76.5%)**: `SafeCast.sol` guards every downcast with Solidity 0.8.4+ `if (value > type(...).max) revert SafeCastOverflowed...(...)`, which the Solidity extractor does not lift as a precondition (only `require(...)` is recognized).
   - **`solidity_unchecked_block_blanket_alarm` (17/85 = 20.0%)**: Blanket `verification-violation` on any arithmetic inside `unchecked { ... }` even when directly guarded by a preceding `if (...) revert ...` check (e.g. `ERC20._spendAllowance` line 313).
   - **`solidity_intentional_unchecked_wrapping_arithmetic` (2/85 = 2.4%)**: Intentional wrapping arithmetic in `Math.trySub` and `SignedMath.abs`.

## 4. Digest Pins

Every figure above is independently recomputable from the committed raw artifacts under `proofs/oss_audit_track_a_v075/`:

| Artifact | SHA-256 |
|---|---|
| `proofs/oss_audit_track_a_v075/corpus_manifest.json` | `436555035d5a38155a0f604f1e0172bb7bcfddd4212cdc4811b35f641dc9da5a` |
| `proofs/oss_audit_track_a_v075/triage_verdicts.json` | `a092c8a21dd7d339ed2d84c6fdb727f6780fd7ce440a166cf71a16936c3fdcad` |
| `proofs/oss_audit_track_a_v075/go_retryablehttp.audit.json` | `da8e60081dd30011ea1ebe6ece2178ebf8b4d2b0ace6e0d22489aedb5039a602` |
| `proofs/oss_audit_track_a_v075/go_retryablehttp.sarif.json` | `691b20b5fb76eaa8624dab03f1809ae95b9f9794a2e697fbd7f517e4f0947128` |
| `proofs/oss_audit_track_a_v075/urllib3_util.audit.json` | `acc1cdbf1830baaad391aff720b676c36959f60449755eaf6c7c8e085f5224ef` |
| `proofs/oss_audit_track_a_v075/urllib3_util.sarif.json` | `9b6d4e2578953601c6c35fef8fec43fd3377eb328120cef94d075245523472a6` |
| `proofs/oss_audit_track_a_v075/semver_src.audit.json` | `afbf65d19400bbe9e165ab0f5b476be9f201ca4a5e10e85ba90c28c95484cfd3` |
| `proofs/oss_audit_track_a_v075/semver_src.sarif.json` | `9b6d4e2578953601c6c35fef8fec43fd3377eb328120cef94d075245523472a6` |
| `proofs/oss_audit_track_a_v075/openzeppelin_math.audit.json` | `a59edc5b03403c7cb0ebf691e58b6b7b017ab8a1951e7f979b6c8fbb434fd562` |
| `proofs/oss_audit_track_a_v075/openzeppelin_math.sarif.json` | `ed797e9eedd4bad8a0436446e29e57eb124c9c57f35ff683ab5ddb5200c6b996` |
| `proofs/oss_audit_track_a_v075/openzeppelin_erc20.audit.json` | `04f17f2012e29c685bc36ee45abe2bcc08527ec4ff1fbf953e2c2d7001ee45ec` |
| `proofs/oss_audit_track_a_v075/openzeppelin_erc20.sarif.json` | `f0edf371a08e43a40bc6d56dcf3983ac69a4574a29258ed1f2ed56f834816b46` |
