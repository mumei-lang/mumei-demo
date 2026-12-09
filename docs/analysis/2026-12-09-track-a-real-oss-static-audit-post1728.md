# Track A Real-OSS Static-Lane Re-Measurement (Post `mumei-agent#1728`)

- **Date**: 2026-12-09
- **Baseline**: `docs/analysis/2026-12-09-track-a-real-oss-static-audit.md` (`mumei-demo#804`)
- **Preregistration**: `docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md`
- **Fix evaluated**: `mumei-lang/mumei-agent#1728` (Solidity custom-error `if (...) revert`, casted `type(...).max|min` bounds, post-cast roundtrip revert check)
- **Lane**: Deterministic static lane only (`LLM_API_KEY` and `OPENAI_API_KEY` unset, zero LLM calls, target code never built or executed)
- **Toolchain pins**:
  - `mumei`: `d0b53e8962b94f8f660a8ac9be4ff349b62043e5`
  - `mumei-agent` (baseline): `e331b37081d1aea4a75c3d7b4715d6c3c6380ec5`
  - `mumei-agent` (post `#1728`): `b07b553c15a84074b5dd133d2906139b833e3b7f`

## 1. Before / After Delta on Identical 4-Repo Pinned Corpus (29 Files)

| Repository | Language | Files | Baseline Violations | Post-`#1728` Violations | Delta | Status |
|---|---|---:|---:|---:|---:|---|
| `hashicorp/go-retryablehttp` (`7e8e6f42...`) | Go | 4 | 1 | 1 | 0 | `verified` (byte-identical) |
| `urllib3/urllib3` (`90afd7d8...`) | Python | 13 | 0 | 0 | 0 | `unverifiable` (byte-identical) |
| `dtolnay/semver` (`280ebcb6...`) | Rust | 8 | 0 | 0 | 0 | `verified` (byte-identical) |
| `OpenZeppelin/openzeppelin-contracts` `utils/math/` (`22300bec...`) | Solidity | 3 | 82 | 17 | **-65** | `refuted` (`SafeCast.sol`: 65 → 0) |
| `OpenZeppelin/openzeppelin-contracts` `ERC20.sol` (`22300bec...`) | Solidity | 1 | 2 | 1 | **-1** | `verified` (`_spendAllowance`: 1 → 0) |
| **Total** | **4 languages** | **29** | **85** | **19** | **-66 (-77.6%)** | — |

## 2. Remaining 19 Findings (Honest Boundary Assessment)

- **16 `solidity_unchecked_global_or_math_invariant`**: medium-confidence review witnesses on `unchecked { ... }` arithmetic whose safety depends on a **non-local invariant** (e.g., `ERC20._update` relying on global storage invariant `sum(_balances) == _totalSupply`, or `Math.sol` mathematical identities). Suppressing these without a machine-checked invariant would be unsound, so retaining them as medium-confidence witnesses is the intended fail-closed behavior.
- **2 `solidity_intentional_unchecked_wrapping_arithmetic`**: `Math.trySub` and `SignedMath.abs` intentionally wrap inside `unchecked`.
- **1 `intentional_error_discard_documented_inline`**: `hashicorp/go-retryablehttp` `client.go:479` (`shouldRetry, _ := baseRetryPolicy(resp, err)`).

## 3. Digest Pins

| Artifact | SHA-256 |
|---|---|
| `proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json` | `0c5e42041ccac776ccf555c8134de5fd48a94b84da0e558a82a97db5f974ff1d` |
| `proofs/oss_audit_track_a_v075_post1728/triage_verdicts.json` | `1dac0ea2ef3aeb59f7334dea503e9dd9b97550ef20a55c79a3c3fd100b439b21` |
| `proofs/oss_audit_track_a_v075_post1728/go_retryablehttp.audit.json` | `da8e60081dd30011ea1ebe6ece2178ebf8b4d2b0ace6e0d22489aedb5039a602` |
| `proofs/oss_audit_track_a_v075_post1728/go_retryablehttp.sarif.json` | `691b20b5fb76eaa8624dab03f1809ae95b9f9794a2e697fbd7f517e4f0947128` |
| `proofs/oss_audit_track_a_v075_post1728/urllib3_util.audit.json` | `acc1cdbf1830baaad391aff720b676c36959f60449755eaf6c7c8e085f5224ef` |
| `proofs/oss_audit_track_a_v075_post1728/urllib3_util.sarif.json` | `9b6d4e2578953601c6c35fef8fec43fd3377eb328120cef94d075245523472a6` |
| `proofs/oss_audit_track_a_v075_post1728/semver_src.audit.json` | `afbf65d19400bbe9e165ab0f5b476be9f201ca4a5e10e85ba90c28c95484cfd3` |
| `proofs/oss_audit_track_a_v075_post1728/semver_src.sarif.json` | `9b6d4e2578953601c6c35fef8fec43fd3377eb328120cef94d075245523472a6` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_math.audit.json` | `f1121baccb5762b5d882f4e3c7a3c3423012aef71d85b9d3b7b2e3aac6e1290b` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_math.sarif.json` | `887c39710e450a8728f37c703a1ea0a17e37a30f7003086c40540bc209ff3354` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_erc20.audit.json` | `ea453e7491e46bea15a2dd5033fd09c0769ff8de46256937c32d0c6f1dd191b3` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_erc20.sarif.json` | `2a2625852f8dd2e571c77a10fb1281aa72afc24a9c43eb4c318b89dba3c0a826` |
