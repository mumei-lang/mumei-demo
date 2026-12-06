## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/go/go-01-inventory-api`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=34, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/go/go-01-inventory-api\n  calc.go: 0 violations, 1 gap\n  handlers.go: 0 violations, 11 gaps\n  main.go: 0 violations, 4 gaps\n  store.go: 0 violations, 1 gap\nSummary: 4 files, 0 files with issues, 4 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=34, model_limitations=0, errors=0\nevidence_tiers: spec_quality=34\ntriage: refuted=0, verified=3, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 23件（18グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 23件（18グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["calc.go: spec precondition assumed, not enforced, by `appendMovement`", "handlers.go: spec precondition assumed, not enforced, by `itemHandler`", "handlers.go: spec precondition assumed, not enforced, by `createItem`"]

### 検出事項
- `cross_validation_gaps`
  - calc.go: spec precondition assumed, not enforced, by `appendMovement`
  - handlers.go: spec precondition assumed, not enforced, by `itemHandler`
  - handlers.go: spec precondition assumed, not enforced, by `createItem`
  - handlers.go: spec precondition assumed, not enforced, by `viewItem`
  - handlers.go: spec precondition assumed, not enforced, by `writeMovement`
  - handlers.go: spec precondition assumed, not enforced, by `reserveHandler`
  - handlers.go: spec precondition assumed, not enforced, by `releaseHandler`
  - handlers.go: spec precondition assumed, not enforced, by `restockHandler`
  - handlers.go: spec precondition assumed, not enforced, by `reportHandler`
  - handlers.go: spec precondition assumed, not enforced, by `searchHandler`
- `spec_health_issues`
  - calc.go: contradiction: reorderPoint: unknown_type: unknown type annotation 'Array<i64>' on param 'locations': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - calc.go: contradiction: appendMovement: unknown_type: unknown type annotation 'Unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: itemHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: createItem: unknown_type: unknown type annotation 'Array<Location>' on param 'input_locations': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: viewItem: unknown_type: unknown type annotation 'Array<Location>' on param 'locations': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: decodeMovement: unknown_type: unknown type annotation 'MovementDecodeResult' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: writeMovement: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: reserveHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: releaseHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: restockHandler: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
