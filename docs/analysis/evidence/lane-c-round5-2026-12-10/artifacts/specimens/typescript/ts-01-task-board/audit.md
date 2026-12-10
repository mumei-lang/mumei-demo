## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/typescript/ts-01-task-board`
- verification_status: `unverifiable`
- finding_counts: `code=1, confirmed=0, spec=28, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=1, llm_hypothesis=0, spec_quality=28, unsupported_extraction=1`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-01-task-board\n  board.ts: 1 violation, 8 gaps\n  server.ts: 0 violations, 17 gaps\nSummary: 2 files, 1 file with issues, 2 files with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=28, model_limitations=0, errors=0\nevidence_tiers: spec_quality=28 unsupported_extraction=1 verified_defect_evidence=1\nevidence_lanes: verified_defect_evidence=1 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=1, unverifiable=1\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 10件（9グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
2. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 10件（9グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `canMove`", "[spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `moveTask`", "[spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `columnOrder`"]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] board.ts: TypeScript function `moveTask` uses `task` (from `.find(...)`) without an `undefined`/`null` check — `find` returns `undefined` when no element matches"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `1`
  - `36a1ecd8e454` TypeScript function `moveTask` uses `task` (from `.find(...)`) without an `undefined`/`null` check — `find` returns `undefined` when no element matches
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `29` — `spec_quality=28, unsupported_extraction=1`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] board.ts: TypeScript function `moveTask` uses `task` (from `.find(...)`) without an `undefined`/`null` check — `find` returns `undefined` when no element matches
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `canMove`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `moveTask`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `columnOrder`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `completionPercent`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `summarizeBoard`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `searchTasks`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `paginate`
  - [spec quality（仕様品質シグナル） · `spec_quality`] board.ts: spec precondition assumed, not enforced, by `renderResults`
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: spec precondition assumed, not enforced, by `handleCreate`
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: spec precondition assumed, not enforced, by `handleMove`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: handleCreate: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: handleMove: unknown_type: unknown type annotation 'Array<Task>' on param 'tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: handleSearch: unknown_type: unknown type annotation 'Array<Task>' on param 'page_tasks': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
