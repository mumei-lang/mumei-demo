## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/go/go-01-inventory-api`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=27, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `4`
- Summary: Audit directory: specimens/go/go-01-inventory-api\n  calc.go: 0 violations, 1 gap\n  handlers.go: 0 violations, 18 gaps\n  main.go: 0 violations, 4 gaps\n  store.go: 0 violations, 0 gaps\nSummary: 4 files, 0 files with issues, 4 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=27, model_limitations=0, errors=0\nevidence_tiers: spec_quality=27\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=2, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 19件（14グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 19件（14グループ） / 4ファイル。完全な対象一覧は file_results[].next_steps を参照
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

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `27`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - calc.go: spec precondition assumed, not enforced, by `appendMovement`
  - handlers.go: spec precondition assumed, not enforced, by `itemHandler`
  - handlers.go: spec precondition assumed, not enforced, by `createItem`
  - handlers.go: spec precondition assumed, not enforced, by `reserveHandler`
  - handlers.go: spec precondition assumed, not enforced, by `releaseHandler`
  - handlers.go: spec precondition assumed, not enforced, by `resetHandler`
  - handlers.go: spec ambiguity (missing_requirement): viewItem.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering viewItem; none was stated.
  - handlers.go: spec ambiguity (missing_requirement): decodeMovement.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering decodeMovement; none was stated.
  - handlers.go: spec ambiguity (missing_requirement): decodeMovement.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering decodeMovement; none was stated.
  - handlers.go: spec ambiguity (missing_requirement): writeMovement.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering writeMovement; none was stated.
- `spec_health_issues`
  - calc.go: contradiction: reorderPoint: unknown_type: unknown type annotation 'Array<i64>' on param 'locations': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - calc.go: contradiction: appendMovement: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - main.go: contradiction: auditRequests: unknown_type: unknown type annotation 'Unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - store.go: contradiction: NewStore: unknown_type: unknown type annotation 'Store' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
