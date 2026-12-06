## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-02-logscan-cli`
- verification_status: `refuted`
- finding_counts: `code=1, confirmed=0, spec=10, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/go/go-02-logscan-cli\n  main.go: 1 violation, 9 gaps\nSummary: 1 file, 1 file with issues, 1 file with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=10, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=10 spec_refinement_candidate=1\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=0, unverifiable=0\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件（4グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
5. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件（4グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["main.go: spec precondition assumed, not enforced, by `formatSummary`", "main.go: spec ambiguity (missing_requirement): parsePercentiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parsePercentiles; none was stated.", "main.go: spec ambiguity (missing_requirement): parsePercentiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parsePercentiles; none was stated."]
- `verification_violations`: ["main.go: Go function `formatSummary` can divide by `int64(len(records))` without a non-zero contract (Z3 counterexample: int64(len(records))=0)"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `1`
  - `836ec1bc0d57` Go function `formatSummary` can divide by `int64(len(records))` without a non-zero contract (Z3 counterexample: int64(len(records))=0)
- その他のreview-only evidence: `11`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - main.go: Go function `formatSummary` can divide by `int64(len(records))` without a non-zero contract (Z3 counterexample: int64(len(records))=0)
- `cross_validation_gaps`
  - main.go: spec precondition assumed, not enforced, by `formatSummary`
  - main.go: spec ambiguity (missing_requirement): parsePercentiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parsePercentiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): parsePercentiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parsePercentiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): readFiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering readFiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): readFiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering readFiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): parseFile.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parseFile; none was stated.
  - main.go: spec ambiguity (missing_requirement): parseFile.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parseFile; none was stated.
  - main.go: spec ambiguity (missing_requirement): percentileAt.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering percentileAt; none was stated.
  - main.go: spec ambiguity (missing_requirement): percentileAt.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering percentileAt; none was stated.
- `spec_health_issues`
  - main.go: contradiction: formatSummary: unknown_type: unknown type annotation 'string' on param 'summary': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
