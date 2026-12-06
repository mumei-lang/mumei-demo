## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-01-inventory-api`
- verification_status: `refuted`
- finding_counts: `code=4, confirmed=0, spec=28, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/go/go-01-inventory-api\n  calc.go: 1 violation, 2 gaps\n  handlers.go: 2 violations, 11 gaps\n  main.go: 1 violation, 3 gaps\n  store.go: 0 violations, 0 gaps\nSummary: 4 files, 3 files with issues, 4 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=28, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=28 spec_refinement_candidate=1 verified_defect_evidence=3\nevidence_lanes: verified_defect_evidence=3 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 21件（18グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 21件（18グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["calc.go: spec precondition assumed, not enforced, by `reorderPoint`", "calc.go: spec precondition assumed, not enforced, by `appendMovement`", "handlers.go: spec precondition assumed, not enforced, by `itemHandler`"]
- `verification_violations`: ["calc.go: Go function `reorderPoint` can divide by `int32(len(locations))` without a non-zero contract (Z3 counterexample: int32(len(locations))=0)", "handlers.go: Go function `viewItem` can dereference nil through a pointer struct field chain", "handlers.go: Go function `itemHandler` indexes a `strings.Split`/`strings.Fields` result with a positive literal index without a dominating length guard"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `3`
  - `9d18b8ecf66e` Go function `viewItem` can dereference nil through a pointer struct field chain
  - `f2fd25dc88a1` Go function `itemHandler` indexes a `strings.Split`/`strings.Fields` result with a positive literal index without a dominating length guard
  - `56a65c947461` Go hardcoded credential constant `adminToken` in package main is stored directly in source
- **LLM hypothesis lane（report-only）**: `1`
  - `6ae44df06eb2` Go function `reorderPoint` can divide by `int32(len(locations))` without a non-zero contract (Z3 counterexample: int32(len(locations))=0)
- その他のreview-only evidence: `29`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - calc.go: Go function `reorderPoint` can divide by `int32(len(locations))` without a non-zero contract (Z3 counterexample: int32(len(locations))=0)
  - handlers.go: Go function `viewItem` can dereference nil through a pointer struct field chain
  - handlers.go: Go function `itemHandler` indexes a `strings.Split`/`strings.Fields` result with a positive literal index without a dominating length guard
  - main.go: Go hardcoded credential constant `adminToken` in package main is stored directly in source
- `cross_validation_gaps`
  - calc.go: spec precondition assumed, not enforced, by `reorderPoint`
  - calc.go: spec precondition assumed, not enforced, by `appendMovement`
  - handlers.go: spec precondition assumed, not enforced, by `itemHandler`
  - handlers.go: spec precondition assumed, not enforced, by `createItem`
  - handlers.go: spec precondition assumed, not enforced, by `reserveHandler`
  - handlers.go: spec precondition assumed, not enforced, by `releaseHandler`
  - handlers.go: spec precondition assumed, not enforced, by `reportHandler`
  - handlers.go: spec ambiguity (missing_requirement): restockHandler.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering restockHandler; none was stated.
  - handlers.go: spec ambiguity (missing_requirement): restockHandler.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering restockHandler; none was stated.
  - handlers.go: spec ambiguity (missing_requirement): searchHandler.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering searchHandler; none was stated.
- `spec_health_issues`
  - calc.go: contradiction: reorderPoint: unknown_type: unknown type annotation 'Array<i64>' on param 'locations': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - calc.go: contradiction: appendMovement: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: not-extracted: itemHandler ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - handlers.go: not-extracted: reserveHandler ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - handlers.go: not-extracted: resetHandler ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - handlers.go: contradiction: itemHandler: unknown_type: unknown type annotation 'Inventory' on param 'inventory': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: createItem: unknown_type: unknown type annotation 'Inventory' on param 'inventory': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: reserveHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: releaseHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: reportHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
