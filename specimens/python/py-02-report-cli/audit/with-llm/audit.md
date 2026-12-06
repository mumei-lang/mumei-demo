## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-02-report-cli`
- verification_status: `refuted`
- finding_counts: `code=1, confirmed=0, spec=9, model_limitations=1, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-02-report-cli\n  report.py: 0 violations, 4 gaps\n  timesheet.py: 1 violation, 4 gaps\nSummary: 2 files, 1 file with issues, 2 files with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=9, model_limitations=1, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=9 unsupported_extraction=1\ntriage: refuted=1, verified=0, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 10件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 10件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
5. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["report.py: spec ambiguity (missing_requirement): aggregate.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering aggregate; none was stated.", "report.py: spec ambiguity (missing_requirement): render.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering render; none was stated.", "report.py: spec ambiguity (missing_requirement): render.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering render; none was stated."]
- `verification_violations`: ["timesheet.py: Python function `share_of_total` can divide by `whole` without a non-zero contract (Z3 counterexample: whole=0)"]

### 検出事項
- `verification_violations`
  - timesheet.py: Python function `share_of_total` can divide by `whole` without a non-zero contract (Z3 counterexample: whole=0)
- `cross_validation_gaps`
  - report.py: spec ambiguity (missing_requirement): aggregate.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering aggregate; none was stated.
  - report.py: spec ambiguity (missing_requirement): render.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering render; none was stated.
  - report.py: spec ambiguity (missing_requirement): render.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering render; none was stated.
  - report.py: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - timesheet.py: spec precondition assumed, not enforced, by `parse_duration`
  - timesheet.py: spec precondition assumed, not enforced, by `share_of_total`
  - timesheet.py: spec precondition assumed, not enforced, by `overtime_minutes`
  - timesheet.py: spec precondition assumed, not enforced, by `is_weekend`
- `spec_health_issues`
  - timesheet.py: encoding-gap: overtime_minutes: spec_lowering_failed: failed to lower requires clause 'len(daily_minutes) >= 0 && 0 <= overtime_sum_after_first(daily_minutes, threshold) && overtime_sum_after_first(daily_minutes, threshold) <= i64 :: MAX': Type Error: len() expects an array or string argument; `daily_minutes` is neither (constraints: ["len(daily_minutes) >= 0 && 0 <= overtime_sum_after_first(daily_minutes, threshold) && overtime_sum_after_first(daily_minutes, threshold) <= i64 :: MAX"])
  - timesheet.py: contradiction: is_weekend: unknown_type: unknown type annotation 'Date' on param 'day': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
