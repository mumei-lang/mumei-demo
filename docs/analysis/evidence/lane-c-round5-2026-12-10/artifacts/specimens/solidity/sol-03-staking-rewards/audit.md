## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/solidity/sol-03-staking-rewards`
- verification_status: `refuted`
- finding_counts: `code=8, confirmed=0, spec=51, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=7, llm_hypothesis=1, spec_quality=51, spec_refinement_candidate=1`
- `refuted` の根拠: verified defect evidence `7` 件 / LLM hypothesis `1` 件
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/solidity/sol-03-staking-rewards\n  src/StakeToken.sol: 0 violations, 8 gaps\n  src/StakingRewards.sol: 8 violations, 18 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 4 files, 1 file with issues, 4 files with spec diagnostics\nfinding_counts: code=8, confirmed=0, spec=51, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=51 spec_refinement_candidate=1 verified_defect_evidence=7\nevidence_lanes: verified_defect_evidence=7 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=2, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 15件（12グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 15件（12グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec stronger than implementation: transferFrom", "[spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `mint`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `setReceiveHook`"]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `earned` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `earned` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `emergencyWithdraw` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `7`
  - `583937499414` Solidity function `earned` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
  - `84f724ef9387` Solidity function `earned` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - `190fe212ea72` Solidity function `emergencyWithdraw` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - `9bdd275e0120` Solidity function `claimFor` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - `edfef9c169ff` Solidity function `notifyRewardAmount` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - … 2 more
- **LLM hypothesis lane（report-only）**: `1`
  - `6ec5cb918bfd` Z3 Counter-example: reentrancy_trace=['externalCall: stakingToken.transfer(msg.sender, amount),', 'stateWrite: balances[msg.sender]'], guard=absent
- その他のreview-only evidence: `52` — `spec_quality=51, spec_refinement_candidate=1`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `earned` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `earned` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `emergencyWithdraw` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `claimFor` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `notifyRewardAmount` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `getReward` discards the boolean return of an ERC20-like token transfer at line 139
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/StakingRewards.sol: Solidity function `rewardPerToken` can divide or modulo by mutable state variable `totalSupply` without an enforced non-zero guard
  - [LLM hypothesis（未検証の仮説） · `llm_hypothesis`] src/StakingRewards.sol: Z3 Counter-example: reentrancy_trace=['externalCall: stakingToken.transfer(msg.sender, amount),', 'stateWrite: balances[msg.sender]'], guard=absent
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec stronger than implementation: transferFrom
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `mint`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `setReceiveHook`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `approve`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): move.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering move; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): move.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering move; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): notifyReceiver.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering notifyReceiver; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): notifyReceiver.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering notifyReceiver; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: spec precondition assumed, not enforced, by `rewardPerToken`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: spec precondition assumed, not enforced, by `stake`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: onTokenReceived: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: mint: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: setReceiveHook: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: transfer: unknown_type: unknown type annotation 'Address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: transferFrom: unknown_type: unknown type annotation 'Address' on param 'owner': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: contradiction: rewardPerToken: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: contradiction: stake: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: contradiction: withdraw: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: contradiction: emergencyWithdraw: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakingRewards.sol: contradiction: setPayoutAddress: unknown_type: unknown type annotation 'Address' on param 'payout_address': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
