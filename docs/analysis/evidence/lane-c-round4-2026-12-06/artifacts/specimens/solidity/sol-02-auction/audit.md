## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/solidity/sol-02-auction`
- verification_status: `refuted`
- finding_counts: `code=7, confirmed=0, spec=40, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/solidity/sol-02-auction\n  src/EnglishAuction.sol: 7 violations, 10 gaps\n  test/TestBase.sol: 0 violations, 0 gaps\n  test/Vm.sol: 0 violations, 16 gaps\nSummary: 3 files, 1 file with issues, 3 files with spec diagnostics\nfinding_counts: code=7, confirmed=0, spec=40, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=40 spec_refinement_candidate=1 verified_defect_evidence=6\nevidence_lanes: verified_defect_evidence=6 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 11件（8グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
5. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 11件（8グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/EnglishAuction.sol: spec precondition assumed, not enforced, by `init`", "src/EnglishAuction.sol: spec precondition assumed, not enforced, by `minNextBid`", "src/EnglishAuction.sol: spec precondition assumed, not enforced, by `cancelBid`"]
- `verification_violations`: ["src/EnglishAuction.sol: Solidity function `init` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant", "src/EnglishAuction.sol: Solidity function `init` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless", "src/EnglishAuction.sol: Solidity function `bid` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `6`
  - `7b94cc982a13` Solidity function `init` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
  - `3a4427bc8c33` Solidity function `init` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - `81e97ee90b62` Solidity function `bid` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - `ed574210c6b6` Solidity function `withdraw` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - `5c0665c9c3a8` Solidity function `drawEarlyBirdBonus` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - … 1 more
- **LLM hypothesis lane（report-only）**: `1`
  - `b10668a90b84` Z3 Counter-example: reentrancy_trace=['externalCall: (bool refunded, ) = highestBidder.call{value: highestBid}("");', 'stateWrite: highestBidder'], guard=absent
- その他のreview-only evidence: `41`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - src/EnglishAuction.sol: Solidity function `init` performs arithmetic inside an `unchecked` block that relies on an unchecked arithmetic bounds invariant
  - src/EnglishAuction.sol: Solidity function `init` is an externally callable state-mutating function with no access-control guard (no `onlyOwner`-style modifier or `require(msg.sender == ...)`); confirm this is intentionally permissionless
  - src/EnglishAuction.sol: Solidity function `bid` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - src/EnglishAuction.sol: Solidity function `withdraw` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - src/EnglishAuction.sol: Solidity function `drawEarlyBirdBonus` may be vulnerable to reentrancy: verified guard-state-machine trace shows an external call reachable in the Unlocked state before a later state write (Checks-Effects-Interactions violation; move state updates before external calls or add a reentrancy guard)
  - src/EnglishAuction.sol: Solidity function `drawEarlyBirdBonus` derives random winner selection from predictable block entropy at line 137
  - src/EnglishAuction.sol: Z3 Counter-example: reentrancy_trace=['externalCall: (bool refunded, ) = highestBidder.call{value: highestBid}("");', 'stateWrite: highestBidder'], guard=absent
- `cross_validation_gaps`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `init`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `minNextBid`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `cancelBid`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `withdraw`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `hasEnded`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `finalize`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `fundBonus`
  - src/EnglishAuction.sol: spec precondition assumed, not enforced, by `drawEarlyBirdBonus`
  - src/EnglishAuction.sol: spec ambiguity (missing_requirement): earlyBirdCount.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering earlyBirdCount; none was stated.
  - src/EnglishAuction.sol: spec ambiguity (missing_requirement): earlyBirdCount.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering earlyBirdCount; none was stated.
- `spec_health_issues`
  - src/EnglishAuction.sol: contradiction: init: unknown_type: unknown type annotation 'Address' on param 'seller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/EnglishAuction.sol: contradiction: cancelBid: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/EnglishAuction.sol: contradiction: withdraw: unknown_type: unknown type annotation 'Address' on param 'caller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/EnglishAuction.sol: contradiction: finalize: unknown_type: unknown type annotation 'Address' on param 'seller': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/EnglishAuction.sol: contradiction: drawEarlyBirdBonus: unknown_type: unknown type annotation 'Array<Address>' on param 'early_bidders': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/TestBase.sol: not-extracted: panicCode ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - test/TestBase.sol: contradiction: panicCode: unknown_type: unknown type annotation 'Array<i64>' on param 'data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: prank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - test/Vm.sol: contradiction: startPrank: unknown_type: unknown type annotation 'address' on param 'sender': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
