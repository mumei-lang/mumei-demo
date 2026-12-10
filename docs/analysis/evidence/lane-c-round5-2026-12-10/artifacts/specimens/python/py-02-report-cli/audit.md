## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-02-report-cli`
- verification_status: `refuted`
- finding_counts: `code=2, confirmed=0, spec=14, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=1, llm_hypothesis=1, spec_quality=14, spec_refinement_candidate=1, unsupported_extraction=4`
- `refuted` の根拠: verified defect evidence `1` 件 / LLM hypothesis `1` 件
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-02-report-cli\n  report.py: 1 violation, 5 gaps\n  timesheet.py: 1 violation, 5 gaps\nSummary: 2 files, 2 files with issues, 2 files with spec diagnostics\nfinding_counts: code=2, confirmed=0, spec=14, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=14 spec_refinement_candidate=1 unsupported_extraction=4 verified_defect_evidence=1\nevidence_lanes: verified_defect_evidence=1 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=0, unverifiable=1\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 11件（7グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 11件（7グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): aggregate.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering aggregate; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): aggregate.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering aggregate; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): render.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering render; none was stated."]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] report.py: Python function `load_entries` swallows a broad exception while parsing input inside a loop, so malformed entries can be silently skipped", "[LLM hypothesis（未検証の仮説） · `llm_hypothesis`] timesheet.py: Python function `share_of_total` can divide by `whole` without an enforced non-zero precondition (Z3 counterexample: whole=0)"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `1`
  - `3dcfba8ad065` Python function `load_entries` swallows a broad exception while parsing input inside a loop, so malformed entries can be silently skipped
- **LLM hypothesis lane（report-only）**: `1`
  - `be248dbc4d00` Python function `share_of_total` can divide by `whole` without an enforced non-zero precondition (Z3 counterexample: whole=0)
- その他のreview-only evidence: `19` — `spec_quality=14, spec_refinement_candidate=1, unsupported_extraction=4`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] report.py: Python function `load_entries` swallows a broad exception while parsing input inside a loop, so malformed entries can be silently skipped
  - [LLM hypothesis（未検証の仮説） · `llm_hypothesis`] timesheet.py: Python function `share_of_total` can divide by `whole` without an enforced non-zero precondition (Z3 counterexample: whole=0)
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): aggregate.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering aggregate; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): aggregate.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering aggregate; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): render.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering render; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): render.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering render; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] report.py: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: spec precondition assumed, not enforced, by `parse_duration`
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: spec precondition assumed, not enforced, by `share_of_total`
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: spec precondition assumed, not enforced, by `overtime_minutes`
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: spec precondition assumed, not enforced, by `is_weekend`
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: spec precondition assumed, not enforced, by `format_minutes`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: contradiction: parse_duration: unknown_type: unknown type annotation 'Result<i64, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: contradiction: share_of_total: unknown_type: unknown type annotation 'Float' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: contradiction: overtime_minutes: unknown_type: unknown type annotation 'Array<Nat>' on param 'daily_minutes': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] timesheet.py: contradiction: is_weekend: unknown_type: unknown type annotation 'Date' on param 'date': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
