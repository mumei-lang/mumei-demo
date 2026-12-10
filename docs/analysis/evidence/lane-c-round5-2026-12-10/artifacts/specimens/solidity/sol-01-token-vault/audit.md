## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/solidity/sol-01-token-vault`
- verification_status: `unverifiable`
- finding_counts: `code=7, confirmed=0, spec=40, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=7, llm_hypothesis=0, spec_quality=40`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/solidity/sol-01-token-vault\n  src/RewardVault.sol: 6 violations, 15 gaps\n  src/VaultToken.sol: 1 violation, 2 gaps\n  test/TestBase.sol: 0 violations, 1 gap\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 4 files, 2 files with issues, 4 files with spec diagnostics\nfinding_counts: code=7, confirmed=0, spec=40, model_limitations=0, errors=0\nevidence_tiers: spec_quality=40 verified_defect_evidence=7\nevidence_lanes: verified_defect_evidence=7 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=1, unverifiable=3\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 12件（9グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
5. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 12件（9グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `withdraw`"]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `setWithdrawFeeBps` authorizes with `tx.origin`; use `msg.sender` because `tx.origin` authentication is exploitable through intermediary contracts", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `_payFee` discards the success flag of a low-level value call at line 171"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `7`
  - `d381c153a045` Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - `906644f33a17` Solidity function `setWithdrawFeeBps` authorizes with `tx.origin`; use `msg.sender` because `tx.origin` authentication is exploitable through intermediary contracts
  - `e4bc4a58bed2` Solidity function `_payFee` discards the success flag of a low-level value call at line 171
  - `227455a6ad23` Solidity function `sharePrice` can divide or modulo by mutable state variable `totalShares` without an enforced non-zero guard
  - `080b9a108df0` Solidity function `withdraw` can divide or modulo by mutable state variable `totalShares` without an enforced non-zero guard
  - … 2 more
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `40` — `spec_quality=40`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `setFeeRecipient` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `setWithdrawFeeBps` authorizes with `tx.origin`; use `msg.sender` because `tx.origin` authentication is exploitable through intermediary contracts
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `_payFee` discards the success flag of a low-level value call at line 171
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `sharePrice` can divide or modulo by mutable state variable `totalShares` without an enforced non-zero guard
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `withdraw` can divide or modulo by mutable state variable `totalShares` without an enforced non-zero guard
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/RewardVault.sol: Solidity function `distributeRewards` can divide or modulo by mutable state variable `totalShares` without an enforced non-zero guard
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/VaultToken.sol: Solidity function `transferFrom` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `deposit`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `sharePrice`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `withdraw`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `distributeRewards`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `claimRewards`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `setFeeRecipient`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `setWithdrawFeeBps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `pause`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec precondition assumed, not enforced, by `holderCount`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: spec ambiguity (missing_requirement): sharesOf.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sharesOf; none was stated.
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: deposit: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: sharePrice: unknown_type: unknown type annotation 'Address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: withdraw: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: distributeRewards: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: claimRewards: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: setFeeRecipient: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: setWithdrawFeeBps: unknown_type: unknown type annotation 'Address' on param 'tx_origin': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/RewardVault.sol: contradiction: pause: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'bytes' on param 'data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: deal: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
