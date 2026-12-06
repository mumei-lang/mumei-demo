## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-01-expense-tracker`
- verification_status: `refuted`
- finding_counts: `code=3, confirmed=0, spec=28, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/python/py-01-expense-tracker\n  app.py: 0 violations, 10 gaps\n  config.py: 1 violation, 0 gaps\n  ledger.py: 2 violations, 4 gaps\n  store.py: 0 violations, 2 gaps\nSummary: 4 files, 2 files with issues, 3 files with spec diagnostics\nfinding_counts: code=3, confirmed=0, spec=28, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=28 spec_refinement_candidate=1 unsupported_extraction=4 verified_defect_evidence=2\nevidence_lanes: verified_defect_evidence=2 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=0, unverifiable=3\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 25件（15グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 25件（15グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["app.py: spec precondition assumed, not enforced, by `Handler.create_expense`", "app.py: spec precondition assumed, not enforced, by `Handler.list_expenses`", "app.py: spec precondition assumed, not enforced, by `Handler.set_budget`"]
- `verification_violations`: ["config.py: Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source", "ledger.py: Python function `daily_average` can divide by `days` without a non-zero contract (Z3 counterexample: days=0)", "ledger.py: Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `2`
  - `8b4e351bafc7` Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source
  - `e6af970d1de1` Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard
- **LLM hypothesis lane（report-only）**: `1`
  - `6e14460bd8c8` Python function `daily_average` can divide by `days` without a non-zero contract (Z3 counterexample: days=0)
- その他のreview-only evidence: `33`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - config.py: Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source
  - ledger.py: Python function `daily_average` can divide by `days` without a non-zero contract (Z3 counterexample: days=0)
  - ledger.py: Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard
- `cross_validation_gaps`
  - app.py: spec precondition assumed, not enforced, by `Handler.create_expense`
  - app.py: spec precondition assumed, not enforced, by `Handler.list_expenses`
  - app.py: spec precondition assumed, not enforced, by `Handler.set_budget`
  - app.py: spec precondition assumed, not enforced, by `Handler.create_report`
  - app.py: spec precondition assumed, not enforced, by `Handler.admin_stats`
  - app.py: spec precondition assumed, not enforced, by `Handler.health`
  - app.py: spec ambiguity (missing_requirement): row_to_dict.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering row_to_dict; none was stated.
  - app.py: spec ambiguity (missing_requirement): row_to_dict.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering row_to_dict; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
- `spec_health_issues`
  - app.py: not-extracted: create_expense ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - app.py: not-extracted: admin_stats ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - app.py: contradiction: create_expense: unknown_type: unknown type annotation 'string' on param 'category': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - app.py: contradiction: list_expenses: unknown_type: unknown type annotation 'string' on param 'user': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - app.py: contradiction: set_budget: unknown_type: unknown type annotation 'string' on param 'user': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - app.py: contradiction: create_report: unknown_type: unknown type annotation 'string' on param 'user': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - app.py: contradiction: admin_stats: unknown_type: unknown type annotation 'string' on param 'provided_token': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - app.py: contradiction: health: unknown_type: unknown type annotation 'HttpResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - ledger.py: contradiction: average_expense: unknown_type: unknown type annotation 'Array<i64>' on param 'amounts': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - store.py: contradiction: acquire: unknown_type: unknown type annotation 'Database' on param 'db': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
