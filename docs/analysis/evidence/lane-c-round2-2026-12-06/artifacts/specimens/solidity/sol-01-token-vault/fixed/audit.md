## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/solidity/sol-01-token-vault`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=31, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/solidity/sol-01-token-vault\n  src/RewardVault.sol: 0 violations, 17 gaps\n  src/VaultToken.sol: 0 violations, 3 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 4 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=31, model_limitations=0, errors=0\nevidence_tiers: spec_quality=31\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 17件（11グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 17件（11グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `previewDeposit`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`"]

### 検出事項
- `cross_validation_gaps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `previewDeposit`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `withdraw`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `claimRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setFeeRecipient`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setWithdrawFeeBps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `pause`
  - src/RewardVault.sol: spec ambiguity (missing_requirement): sharesOf.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sharesOf; none was stated.
- `spec_health_issues`
  - src/RewardVault.sol: contradiction: deposit: unknown_type: unknown type annotation 'Nat' on param 'deposit_amount': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: previewDeposit: unknown_type: unknown type annotation 'Nat' on param 'deposit_amount': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: totalAssets: unknown_type: unknown type annotation 'Nat' on param 'eth_balance': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: sharePrice: unknown_type: unknown type annotation 'Nat' on param 'backing_assets': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: withdraw: unknown_type: unknown type annotation 'Nat' on param 'requested_shares': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: distributeRewards: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: claimRewards: unknown_type: unknown type annotation 'Nat' on param 'pending_rewards': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: setFeeRecipient: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: setWithdrawFeeBps: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: pause: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
