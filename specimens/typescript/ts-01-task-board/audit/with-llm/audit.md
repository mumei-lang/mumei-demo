## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/typescript/ts-01-task-board`
- verification_status: `unverifiable`
- finding_counts: `code=1, confirmed=0, spec=43, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-01-task-board\n  board.ts: 1 violation, 11 gaps\n  server.ts: 0 violations, 17 gaps\nSummary: 2 files, 1 file with issues, 2 files with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=43, model_limitations=0, errors=0\nevidence_tiers: spec_quality=43 verified_defect_evidence=1\ntriage: refuted=0, verified=1, unverifiable=1\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 7件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 7件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["board.ts: spec precondition assumed, not enforced, by `canMove`", "board.ts: spec precondition assumed, not enforced, by `parsePriority`", "board.ts: spec precondition assumed, not enforced, by `newTask`"]
- `verification_violations`: ["board.ts: TypeScript function `moveTask` uses `task` (from `.find(...)`) without an `undefined`/`null` check — `find` returns `undefined` when no element matches"]

### 検出事項
- `verification_violations`
  - board.ts: TypeScript function `moveTask` uses `task` (from `.find(...)`) without an `undefined`/`null` check — `find` returns `undefined` when no element matches
- `cross_validation_gaps`
  - board.ts: spec precondition assumed, not enforced, by `canMove`
  - board.ts: spec precondition assumed, not enforced, by `parsePriority`
  - board.ts: spec precondition assumed, not enforced, by `newTask`
  - board.ts: spec precondition assumed, not enforced, by `applyPatch`
  - board.ts: spec precondition assumed, not enforced, by `moveTask`
  - board.ts: spec precondition assumed, not enforced, by `columnOrder`
  - board.ts: spec precondition assumed, not enforced, by `completionPercent`
  - board.ts: spec precondition assumed, not enforced, by `summarizeBoard`
  - board.ts: spec precondition assumed, not enforced, by `searchTasks`
  - board.ts: spec precondition assumed, not enforced, by `paginate`
- `spec_health_issues`
  - board.ts: contradiction: isStatus: unknown_type: unknown type annotation 'Bool' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: canMove: unknown_type: unknown type annotation 'Bool' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: parsePriority: unknown_type: unknown type annotation 'Option<Value>' on param 'value': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: newTask: unknown_type: unknown type annotation 'Option<Value>' on param 'priority': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: applyPatch: unknown_type: unknown type annotation 'Task' on param 'task': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: moveTask: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: columnOrder: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: completionPercent: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: summarizeBoard: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - board.ts: contradiction: searchTasks: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
