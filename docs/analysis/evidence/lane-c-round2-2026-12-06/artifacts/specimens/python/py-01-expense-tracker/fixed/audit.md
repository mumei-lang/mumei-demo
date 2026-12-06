## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/python/py-01-expense-tracker`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=19, model_limitations=1, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/python/py-01-expense-tracker\n  app.py: 0 violations, 10 gaps\n  config.py: 0 violations, 0 gaps\n  ledger.py: 0 violations, 3 gaps\n  store.py: 0 violations, 2 gaps\nSummary: 4 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=19, model_limitations=1, errors=0\nevidence_tiers: spec_quality=19 unsupported_extraction=11\ntriage: refuted=0, verified=0, unverifiable=4\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 35件（21グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 35件（21グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["app.py: spec precondition assumed, not enforced, by `Handler.create_expense`", "app.py: spec precondition assumed, not enforced, by `Handler.list_expenses`", "app.py: spec ambiguity (missing_requirement): row_to_dict.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering row_to_dict; none was stated."]

### 検出事項
- `cross_validation_gaps`
  - app.py: spec precondition assumed, not enforced, by `Handler.create_expense`
  - app.py: spec precondition assumed, not enforced, by `Handler.list_expenses`
  - app.py: spec ambiguity (missing_requirement): row_to_dict.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering row_to_dict; none was stated.
  - app.py: spec ambiguity (missing_requirement): row_to_dict.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering row_to_dict; none was stated.
  - app.py: spec ambiguity (missing_requirement): _dispatch.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _dispatch; none was stated.
  - app.py: spec ambiguity (missing_requirement): _dispatch.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _dispatch; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
  - app.py: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - app.py: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
- `spec_health_issues`
  - app.py: contradiction: create_expense: unknown_type: unknown type annotation 'Service' on param 'service': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - app.py: contradiction: list_expenses: unknown_type: unknown type annotation 'Service' on param 'service': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - store.py: contradiction: acquire: unknown_type: unknown type annotation 'string' on param 'database_path': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - store.py: contradiction: release: unknown_type: unknown type annotation 'unit' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - store.py: encoding-gap: open_count: spec_not_boolean: ensures clause 'registry_read_was_locked' must lower to boolean (constraints: ["registry_read_was_locked"])
