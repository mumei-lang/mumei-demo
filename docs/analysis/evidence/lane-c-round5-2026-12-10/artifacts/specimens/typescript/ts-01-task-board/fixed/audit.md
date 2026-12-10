## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/typescript/ts-01-task-board`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=45, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=45`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-01-task-board\n  board.ts: 0 violations, 13 gaps\n  server.ts: 0 violations, 18 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=45, model_limitations=0, errors=0\nevidence_tiers: spec_quality=45\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 5件（4グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 5件（4グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `canMove`", "[spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `parsePriority`", "[spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `newTask`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `45` — `spec_quality=45`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `canMove`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `parsePriority`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `newTask`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `applyPatch`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `moveTask`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `columnOrder`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `completionPercent`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `summarizeBoard`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `searchTasks`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `paginate`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: isStatus: unknown_type: unknown type annotation 'Unknown' on param 'value': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: canMove: unknown_type: unknown type annotation 'Status' on param 'from': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: parsePriority: unknown_type: unknown type annotation 'PriorityInput' on param 'value': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: newTask: unknown_type: unknown type annotation 'TaskInput' on param 'input': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: applyPatch: unknown_type: unknown type annotation 'Task' on param 'task': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: moveTask: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: columnOrder: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: completionPercent: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: summarizeBoard: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: contradiction: searchTasks: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
