## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-02-logscan-cli`
- verification_status: `refuted`
- finding_counts: `code=1, confirmed=0, spec=12, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/go/go-02-logscan-cli\n  main.go: 1 violation, 12 gaps\nSummary: 1 file, 1 file with issues, 1 file with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=12, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=12 spec_refinement_candidate=1\ntriage: refuted=1, verified=0, unverifiable=0\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 5件（4グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 5件（4グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["main.go: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.", "main.go: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.", "main.go: spec ambiguity (missing_requirement): parsePercentiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parsePercentiles; none was stated."]
- `verification_violations`: ["main.go: Go function `formatSummary` can divide by `int64(len(records))` without a non-zero contract (Z3 counterexample: int64(len(records))=0)"]

### 検出事項
- `verification_violations`
  - main.go: Go function `formatSummary` can divide by `int64(len(records))` without a non-zero contract (Z3 counterexample: int64(len(records))=0)
- `cross_validation_gaps`
  - main.go: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - main.go: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
  - main.go: spec ambiguity (missing_requirement): parsePercentiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parsePercentiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): parsePercentiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parsePercentiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): readFiles.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering readFiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): readFiles.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering readFiles; none was stated.
  - main.go: spec ambiguity (missing_requirement): parseFile.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parseFile; none was stated.
  - main.go: spec ambiguity (missing_requirement): parseFile.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parseFile; none was stated.
  - main.go: spec ambiguity (missing_requirement): formatSummary.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering formatSummary; none was stated.
  - main.go: spec ambiguity (missing_requirement): formatSummary.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering formatSummary; none was stated.
