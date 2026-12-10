## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/solidity/sol-03-staking-rewards`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=47, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=47`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/solidity/sol-03-staking-rewards\n  src/StakeToken.sol: 0 violations, 10 gaps\n  src/StakingRewards.sol: 0 violations, 18 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 4 files, 0 files with issues, 4 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=47, model_limitations=0, errors=0\nevidence_tiers: spec_quality=47\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 11件（9グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 11件（9グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec stronger than implementation: transferFrom", "[spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `mint`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `setReceiveHook`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `47` — `spec_quality=47`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec stronger than implementation: transferFrom
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `mint`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `setReceiveHook`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec precondition assumed, not enforced, by `approve`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): onTokenReceived.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering onTokenReceived; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): onTokenReceived.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering onTokenReceived; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): move.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering move; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): move.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering move; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): notifyReceiver.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering notifyReceiver; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: spec ambiguity (missing_requirement): notifyReceiver.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering notifyReceiver; none was stated.
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: mint: unknown_type: unknown type annotation 'Nat' on param 'amount': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: setReceiveHook: unknown_type: unknown type annotation 'Bool' on param 'enabled': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: transfer: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: approve: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/StakeToken.sol: contradiction: transferFrom: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'Array<u8>' on param 'data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: deal: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
