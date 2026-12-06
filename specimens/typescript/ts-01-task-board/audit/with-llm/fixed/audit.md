## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/typescript/ts-01-task-board`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=33, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-01-task-board\n  board.ts: 0 violations, 13 gaps\n  server.ts: 0 violations, 18 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=33, model_limitations=0, errors=0\nevidence_tiers: spec_quality=33\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["board.ts: spec precondition assumed, not enforced, by `newTask`", "board.ts: spec precondition assumed, not enforced, by `applyPatch`", "board.ts: spec precondition assumed, not enforced, by `moveTask`"]

### 検出事項
- `cross_validation_gaps`
  - board.ts: spec precondition assumed, not enforced, by `newTask`
  - board.ts: spec precondition assumed, not enforced, by `applyPatch`
  - board.ts: spec precondition assumed, not enforced, by `moveTask`
  - board.ts: spec precondition assumed, not enforced, by `columnOrder`
  - board.ts: spec precondition assumed, not enforced, by `completionPercent`
  - board.ts: spec precondition assumed, not enforced, by `summarizeBoard`
  - board.ts: spec precondition assumed, not enforced, by `searchTasks`
  - board.ts: spec precondition assumed, not enforced, by `paginate`
  - board.ts: spec precondition assumed, not enforced, by `renderResults`
  - board.ts: spec ambiguity (missing_requirement): canMove.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering canMove; none was stated.
- `spec_health_issues`
  - server.ts: contradiction: handleCreate: unknown_type: unknown type annotation 'JsonObject' on param 'body': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - server.ts: contradiction: handleMove: unknown_type: unknown type annotation 'TaskStatus' on param 'destination_status': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
