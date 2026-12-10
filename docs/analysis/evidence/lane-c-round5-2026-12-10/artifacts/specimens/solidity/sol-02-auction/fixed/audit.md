## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/solidity/sol-02-auction`
- verification_status: `verified`
- finding_counts: `code=0, confirmed=0, spec=26, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=26`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/solidity/sol-02-auction\n  src/EnglishAuction.sol: 0 violations, 8 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 0 gaps\nSummary: 3 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=26, model_limitations=0, errors=0\nevidence_tiers: spec_quality=26\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=3, unverifiable=0\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件（4グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件（4グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `init`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `minNextBid`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `cancelBid`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `26` — `spec_quality=26`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `init`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `minNextBid`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `cancelBid`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `hasEnded`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `finalize`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `earlyBirdCount`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `fundBonus`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: spec precondition assumed, not enforced, by `drawEarlyBirdBonus`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: contradiction: init: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: contradiction: cancelBid: unknown_type: unknown type annotation 'address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: contradiction: finalize: unknown_type: unknown type annotation 'address' on param 'highest_bidder': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/EnglishAuction.sol: contradiction: drawEarlyBirdBonus: unknown_type: unknown type annotation 'address' on param 'first_early_bidder': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'Array<u8>' on param 'err': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: deal: unknown_type: unknown type annotation 'address' on param 'account': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
