## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-02-logscan-cli`
- verification_status: `refuted`
- finding_counts: `code=3, confirmed=0, spec=12, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=2, llm_hypothesis=1, spec_quality=12, spec_refinement_candidate=1, unsupported_extraction=1`
- `refuted` の根拠: verified defect evidence `2` 件 / LLM hypothesis `1` 件
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/go/go-02-logscan-cli\n  main.go: 3 violations, 12 gaps\nSummary: 1 file, 1 file with issues, 1 file with spec diagnostics\nfinding_counts: code=3, confirmed=0, spec=12, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=12 spec_refinement_candidate=1 unsupported_extraction=1 verified_defect_evidence=2\nevidence_lanes: verified_defect_evidence=2 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=0, unverifiable=0\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 3件（2グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 3件（2グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): parsePercentiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parsePercentiles; none was stated."]
- `verification_violations`: ["[LLM hypothesis（未検証の仮説） · `llm_hypothesis`] main.go: Go function `formatSummary` can divide by `int64(len(records))` without an enforced non-zero precondition (Z3 counterexample: int64(len(records))=0)", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go function `parseFile` has an ignored error from parsing or decoding, so malformed input can be silently accepted or zero-valued", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go function `readFiles` defers closing `file` inside a loop, so resources can accumulate until the loop owner returns and the resource can leak"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `2`
  - `0eb4519ca324` Go function `parseFile` has an ignored error from parsing or decoding, so malformed input can be silently accepted or zero-valued
  - `9844e3e1323f` Go function `readFiles` defers closing `file` inside a loop, so resources can accumulate until the loop owner returns and the resource can leak
- **LLM hypothesis lane（report-only）**: `1`
  - `836ec1bc0d57` Go function `formatSummary` can divide by `int64(len(records))` without an enforced non-zero precondition (Z3 counterexample: int64(len(records))=0)
- その他のreview-only evidence: `14` — `spec_quality=12, spec_refinement_candidate=1, unsupported_extraction=1`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [LLM hypothesis（未検証の仮説） · `llm_hypothesis`] main.go: Go function `formatSummary` can divide by `int64(len(records))` without an enforced non-zero precondition (Z3 counterexample: int64(len(records))=0)
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go function `parseFile` has an ignored error from parsing or decoding, so malformed input can be silently accepted or zero-valued
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go function `readFiles` defers closing `file` inside a loop, so resources can accumulate until the loop owner returns and the resource can leak
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): parsePercentiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parsePercentiles; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): parsePercentiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parsePercentiles; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): readFiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering readFiles; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): readFiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering readFiles; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): parseFile.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parseFile; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): parseFile.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parseFile; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): formatSummary.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering formatSummary; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] main.go: spec ambiguity (missing_requirement): formatSummary.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering formatSummary; none was stated.
