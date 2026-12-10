## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-01-expense-tracker`
- verification_status: `refuted`
- finding_counts: `code=4, confirmed=0, spec=15, model_limitations=1, errors=0`
- evidence_tiers: `verified_defect_evidence=3, llm_hypothesis=1, spec_quality=15, spec_refinement_candidate=1, unsupported_extraction=6`
- `refuted` の根拠: verified defect evidence `3` 件 / LLM hypothesis `1` 件
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-01-expense-tracker\n  app.py: 1 violation, 8 gaps\n  config.py: 1 violation, 0 gaps\n  ledger.py: 2 violations, 4 gaps\n  store.py: 0 violations, 0 gaps\nSummary: 4 files, 3 files with issues, 2 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=15, model_limitations=1, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=15 spec_refinement_candidate=1 unsupported_extraction=6 verified_defect_evidence=3\nevidence_lanes: verified_defect_evidence=3 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 35件（19グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
2. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
3. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 35件（19グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec precondition assumed, not enforced, by `Handler.create_expense`", "[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec precondition assumed, not enforced, by `Handler.list_expenses`", "[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): log_message.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering log_message; none was stated."]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] app.py: Python function `create_expense` acquires `DB` resource but has a return path before release, so the resource can leak", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] config.py: Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source", "[LLM hypothesis（未検証の仮説） · `llm_hypothesis`] ledger.py: Python function `daily_average` can divide by `days` without an enforced non-zero precondition (Z3 counterexample: days=0)"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `3`
  - `97b01c599c2b` Python function `create_expense` acquires `DB` resource but has a return path before release, so the resource can leak
  - `8b4e351bafc7` Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source
  - `e6af970d1de1` Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard
- **LLM hypothesis lane（report-only）**: `1`
  - `6e14460bd8c8` Python function `daily_average` can divide by `days` without an enforced non-zero precondition (Z3 counterexample: days=0)
- その他のreview-only evidence: `22` — `spec_quality=15, spec_refinement_candidate=1, unsupported_extraction=6`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] app.py: Python function `create_expense` acquires `DB` resource but has a return path before release, so the resource can leak
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] config.py: Python hardcoded credential constant `ADMIN_TOKEN` is stored directly in source
  - [LLM hypothesis（未検証の仮説） · `llm_hypothesis`] ledger.py: Python function `daily_average` can divide by `days` without an enforced non-zero precondition (Z3 counterexample: days=0)
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] ledger.py: Python function `subcategory` indexes a `str.split(...)` result with a positive literal index without a dominating length guard
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec precondition assumed, not enforced, by `Handler.create_expense`
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec precondition assumed, not enforced, by `Handler.list_expenses`
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): log_message.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering log_message; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): log_message.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering log_message; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _respond; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _respond; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] ledger.py: spec precondition assumed, not enforced, by `daily_average`
  - [spec quality（仕様品質シグナル） · `spec_quality`] ledger.py: spec precondition assumed, not enforced, by `average_expense`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: contradiction: create_expense: unknown_type: unknown type annotation 'DatabaseState' on param 'db_before': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: contradiction: list_expenses: unknown_type: unknown type annotation 'Array<ExpenseRow>' on param 'rows': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] ledger.py: contradiction: parse_amount: unknown_type: unknown type annotation 'JsonValue' on param 'value': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [unsupported extraction（抽出未対応） · `unsupported_extraction`] ledger.py: encoding-gap: average_expense: spec_lowering_failed: failed to lower requires clause 'len(amounts) > 0 && i64 :: MIN <= list_sum(amounts) && list_sum(amounts) <= i64 :: MAX && float_division_finite(list_sum(amounts), len(amounts)) && i64 :: MIN <= round_ties_to_even(float_divide(list_sum(amounts), len(amounts))) && round_ties_to_even(float_divide(list_sum(amounts), len(amounts))) <= i64 :: MAX': Type Error: len() expects an array or string argument; `amounts` is neither (constraints: ["len(amounts) > 0 && i64 :: MIN <= list_sum(amounts) && list_sum(amounts) <= i64 :: MAX && float_division_finite(list_sum(amounts), len(amounts)) && i64 :: MIN <= round_ties_to_even(float_divide(list_sum(amounts), len(amounts))) && round_ties_to_even(float_divide(list_sum(amounts), len(amounts))) <= i64 :: MAX"])
