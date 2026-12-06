## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/solidity/sol-01-token-vault`
- verification_status: `unverifiable`
- finding_counts: `code=4, confirmed=0, spec=30, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/solidity/sol-01-token-vault\n  src/RewardVault.sol: 3 violations, 13 gaps\n  src/VaultToken.sol: 1 violation, 0 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 6 gaps\nSummary: 4 files, 2 files with issues, 3 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=30, model_limitations=0, errors=0\nevidence_tiers: spec_quality=30 verified_defect_evidence=4\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 18件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 18件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`"]
- `verification_violations`: ["src/RewardVault.sol: Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "src/RewardVault.sol: Solidity function `setWithdrawFeeBps` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "src/RewardVault.sol: Solidity function `_payFee` discards the success flag of a low-level value call at line 171"]

### 検出事項
- `verification_violations`
  - src/RewardVault.sol: Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - src/RewardVault.sol: Solidity function `setWithdrawFeeBps` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - src/RewardVault.sol: Solidity function `_payFee` discards the success flag of a low-level value call at line 171
  - src/VaultToken.sol: Solidity function `transferFrom` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
- `cross_validation_gaps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `claimRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setFeeRecipient`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setWithdrawFeeBps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `holderCount`
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesOf.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sharesOf; none was stated.
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesOf.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering sharesOf; none was stated.
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesFor.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sharesFor; none was stated.
- `spec_health_issues`
  - test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'Array<u8>' on param 'data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: deal: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: stopPrank: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: sign: unknown_type: unknown type annotation 'uint256' on param 'private_key': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: addr: unknown_type: unknown type annotation 'uint256' on param 'private_key': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: expectRevert: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
