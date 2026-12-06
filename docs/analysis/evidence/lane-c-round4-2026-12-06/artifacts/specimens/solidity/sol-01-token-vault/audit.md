## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/solidity/sol-01-token-vault`
- verification_status: `unverifiable`
- finding_counts: `code=4, confirmed=0, spec=38, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/solidity/sol-01-token-vault\n  src/RewardVault.sol: 3 violations, 12 gaps\n  src/VaultToken.sol: 1 violation, 6 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 4 files, 2 files with issues, 4 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=38, model_limitations=0, errors=0\nevidence_tiers: spec_quality=38 verified_defect_evidence=4\nevidence_lanes: verified_defect_evidence=4 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 15件（10グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
2. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
3. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 15件（10グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `claimRewards`"]
- `verification_violations`: ["src/RewardVault.sol: Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "src/RewardVault.sol: Solidity function `setWithdrawFeeBps` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "src/RewardVault.sol: Solidity function `_payFee` discards the success flag of a low-level value call at line 171"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `4`
  - `d381c153a045` Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - `fed9ae118ce2` Solidity function `setWithdrawFeeBps` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - `e4bc4a58bed2` Solidity function `_payFee` discards the success flag of a low-level value call at line 171
  - `87e45176ca35` Solidity function `transferFrom` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `38`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - src/RewardVault.sol: Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - src/RewardVault.sol: Solidity function `setWithdrawFeeBps` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - src/RewardVault.sol: Solidity function `_payFee` discards the success flag of a low-level value call at line 171
  - src/VaultToken.sol: Solidity function `transferFrom` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
- `cross_validation_gaps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `claimRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setWithdrawFeeBps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `holderCount`
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesOf.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sharesOf; none was stated.
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesOf.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering sharesOf; none was stated.
  - src/RewardVault.sol: spec ambiguity (missing_requirement): setFeeRecipient.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering setFeeRecipient; none was stated.
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesFor.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sharesFor; none was stated.
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesFor.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering sharesFor; none was stated.
- `spec_health_issues`
  - src/RewardVault.sol: contradiction: distributeRewards: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: setFeeRecipient: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: setWithdrawFeeBps: unknown_type: unknown type annotation 'address' on param 'tx_origin': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/VaultToken.sol: contradiction: mint: unknown_type: unknown type annotation 'Nat' on param 'amount': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/VaultToken.sol: contradiction: transfer: unknown_type: unknown type annotation 'Nat' on param 'amount': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/VaultToken.sol: contradiction: approve: unknown_type: unknown type annotation 'Nat' on param 'amount': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'Array<i64>' on param 'data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: deal: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
