## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-01-expense-tracker`
- verification_status: `refuted`
- finding_counts: `code=3, confirmed=0, spec=2, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/python/py-01-expense-tracker\n  app.py: 0 violations, 0 gaps\n  config.py: 1 violation, 0 gaps\n  ledger.py: 2 violations, 2 gaps\n  store.py: 0 violations, 0 gaps\nSummary: 4 files, 2 files with issues, 1 file with spec diagnostics\nfinding_counts: code=3, confirmed=0, spec=2, model_limitations=0, errors=0\ntriage: refuted=1, verified=1, unverifiable=2\nnext_steps:\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 47件 / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 47件 / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
2. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
3. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["ledger.py: spec precondition assumed, not enforced, by `daily_average`", "ledger.py: spec precondition assumed, not enforced, by `average_expense`"]
- `verification_violations`: ["config.py: Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source", "ledger.py: Python function `daily_average` can divide by `days` without a non-zero contract (Z3 counterexample: days=0)", "ledger.py: Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard"]

### 検出事項
- `verification_violations`
  - config.py: Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source
  - ledger.py: Python function `daily_average` can divide by `days` without a non-zero contract (Z3 counterexample: days=0)
  - ledger.py: Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard
- `cross_validation_gaps`
  - ledger.py: spec precondition assumed, not enforced, by `daily_average`
  - ledger.py: spec precondition assumed, not enforced, by `average_expense`
