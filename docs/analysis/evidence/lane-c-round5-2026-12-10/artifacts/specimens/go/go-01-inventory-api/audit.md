## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-01-inventory-api`
- verification_status: `refuted`
- finding_counts: `code=6, confirmed=0, spec=26, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=5, llm_hypothesis=1, spec_quality=26, spec_refinement_candidate=1, unsupported_extraction=1`
- `refuted` の根拠: verified defect evidence `5` 件 / LLM hypothesis `1` 件
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/go/go-01-inventory-api\n  calc.go: 1 violation, 2 gaps\n  handlers.go: 3 violations, 12 gaps\n  main.go: 2 violations, 3 gaps\n  store.go: 0 violations, 5 gaps\nSummary: 4 files, 3 files with issues, 4 files with spec diagnostics\nfinding_counts: code=6, confirmed=0, spec=26, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=26 spec_refinement_candidate=1 unsupported_extraction=1 verified_defect_evidence=5\nevidence_lanes: verified_defect_evidence=5 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件（6グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
2. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
3. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件（6グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] calc.go: spec precondition assumed, not enforced, by `reorderPoint`", "[spec quality（仕様品質シグナル） · `spec_quality`] calc.go: spec precondition assumed, not enforced, by `appendMovement`", "[spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `itemHandler`"]
- `verification_violations`: ["[LLM hypothesis（未検証の仮説） · `llm_hypothesis`] calc.go: Go function `reorderPoint` can divide by `int32(len(locations))` without an enforced non-zero precondition (Z3 counterexample: int32(len(locations))=0)", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `viewItem` can dereference nil through a pointer struct field chain", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `itemHandler` indexes a `strings.Split`/`strings.Fields` result with a positive literal index without a dominating length guard"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `5`
  - `9d18b8ecf66e` Go function `viewItem` can dereference nil through a pointer struct field chain
  - `f2fd25dc88a1` Go function `itemHandler` indexes a `strings.Split`/`strings.Fields` result with a positive literal index without a dominating length guard
  - `b5afa8284ee5` Go function `createItem` has an ignored error from parsing or decoding, so malformed input can be silently accepted or zero-valued
  - `56a65c947461` Go hardcoded credential constant `adminToken` in package main is stored directly in source
  - `126c8598bc44` Go function `auditRequests` opens `file` without a visible Close call, so the file resource can leak
- **LLM hypothesis lane（report-only）**: `1`
  - `6ae44df06eb2` Go function `reorderPoint` can divide by `int32(len(locations))` without an enforced non-zero precondition (Z3 counterexample: int32(len(locations))=0)
- その他のreview-only evidence: `28` — `spec_quality=26, spec_refinement_candidate=1, unsupported_extraction=1`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [LLM hypothesis（未検証の仮説） · `llm_hypothesis`] calc.go: Go function `reorderPoint` can divide by `int32(len(locations))` without an enforced non-zero precondition (Z3 counterexample: int32(len(locations))=0)
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `viewItem` can dereference nil through a pointer struct field chain
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `itemHandler` indexes a `strings.Split`/`strings.Fields` result with a positive literal index without a dominating length guard
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `createItem` has an ignored error from parsing or decoding, so malformed input can be silently accepted or zero-valued
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go hardcoded credential constant `adminToken` in package main is stored directly in source
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go function `auditRequests` opens `file` without a visible Close call, so the file resource can leak
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] calc.go: spec precondition assumed, not enforced, by `reorderPoint`
  - [spec quality（仕様品質シグナル） · `spec_quality`] calc.go: spec precondition assumed, not enforced, by `appendMovement`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `itemHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `createItem`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `reserveHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `releaseHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `restockHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `reportHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `resetHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec ambiguity (missing_requirement): viewItem.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering viewItem; none was stated.
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] calc.go: contradiction: appendMovement: unknown_type: unknown type annotation 'Unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: itemHandler: unknown_type: unknown type annotation 'string' on param 'item_sku': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: resetHandler: unknown_type: unknown type annotation 'string' on param 'provided_token': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: contradiction: auditRequests: unknown_type: unknown type annotation 'string' on param 'method': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
