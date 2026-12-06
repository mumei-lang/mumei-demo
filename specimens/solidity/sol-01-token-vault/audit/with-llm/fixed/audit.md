## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/solidity/sol-01-token-vault`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=55, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/solidity/sol-01-token-vault\n  src/RewardVault.sol: 0 violations, 21 gaps\n  src/VaultToken.sol: 0 violations, 4 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 8 gaps\nSummary: 4 files, 0 files with issues, 4 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=55, model_limitations=0, errors=0\nevidence_tiers: spec_quality=55\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 13件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 13件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`", "src/RewardVault.sol: spec precondition assumed, not enforced, by `withdraw`"]

### 検出事項
- `cross_validation_gaps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `withdraw`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `claimRewards`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setFeeRecipient`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `setWithdrawFeeBps`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `pause`
  - src/RewardVault.sol: spec precondition assumed, not enforced, by `holderCount`
  - src/RewardVault.sol: spec ambiguity (missing_requirement): previewDeposit.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering previewDeposit; none was stated.
- `spec_health_issues`
  - src/RewardVault.sol: contradiction: deposit: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: sharePrice: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: withdraw: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: distributeRewards: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: claimRewards: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: setFeeRecipient: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: setWithdrawFeeBps: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/RewardVault.sol: contradiction: pause: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/VaultToken.sol: contradiction: mint: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/VaultToken.sol: contradiction: transfer: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
