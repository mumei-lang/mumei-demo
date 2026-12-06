## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/solidity/sol-03-staking-rewards`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=38, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/solidity/sol-03-staking-rewards\n  src/StakeToken.sol: 0 violations, 6 gaps\n  src/StakingRewards.sol: 0 violations, 16 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 4 files, 0 files with issues, 4 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=38, model_limitations=0, errors=0\nevidence_tiers: spec_quality=38\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 20件（13グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 20件（13グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/StakeToken.sol: spec ambiguity (missing_requirement): setReceiveHook.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering setReceiveHook; none was stated.", "src/StakeToken.sol: spec ambiguity (missing_requirement): setReceiveHook.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering setReceiveHook; none was stated.", "src/StakeToken.sol: spec ambiguity (missing_requirement): transferFrom.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering transferFrom; none was stated."]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `38`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - src/StakeToken.sol: spec ambiguity (missing_requirement): setReceiveHook.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering setReceiveHook; none was stated.
  - src/StakeToken.sol: spec ambiguity (missing_requirement): setReceiveHook.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering setReceiveHook; none was stated.
  - src/StakeToken.sol: spec ambiguity (missing_requirement): transferFrom.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering transferFrom; none was stated.
  - src/StakeToken.sol: spec ambiguity (missing_requirement): transferFrom.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering transferFrom; none was stated.
  - src/StakeToken.sol: spec ambiguity (missing_requirement): notifyReceiver.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering notifyReceiver; none was stated.
  - src/StakeToken.sol: spec ambiguity (missing_requirement): notifyReceiver.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering notifyReceiver; none was stated.
  - src/StakingRewards.sol: spec precondition assumed, not enforced, by `lastTimeRewardApplicable`
  - src/StakingRewards.sol: spec precondition assumed, not enforced, by `rewardPerToken`
  - src/StakingRewards.sol: spec precondition assumed, not enforced, by `stake`
  - src/StakingRewards.sol: spec precondition assumed, not enforced, by `emergencyWithdraw`
- `spec_health_issues`
  - src/StakeToken.sol: contradiction: onTokenReceived: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/StakingRewards.sol: contradiction: claimBonus: ensures_unsat: ensures clause 2 is inconsistent with requires (constraints: ["caller != 0 && amount > 0 && pool_id == voucher_pool_id && chain_id == voucher_chain_id && caller == voucher_user && amount == voucher_amount && current_operator != 0 && recovered_signer == current_operator && voucher_used == false && transfer_succeeded == true", "voucher_used == true"])
  - test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'Array<u8>' on param 'data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: deal: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: stopPrank: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: warp: unknown_type: unknown type annotation 'u256' on param 'timestamp': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
