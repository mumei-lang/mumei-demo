## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/rust/rs-03-matrix-tool`
- verification_status: `unverifiable`
- finding_counts: `code=1, confirmed=0, spec=7, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=1, llm_hypothesis=0, spec_quality=7, unsupported_extraction=1`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/rust/rs-03-matrix-tool\n  src/main.rs: 1 violation, 5 gaps\nSummary: 1 file, 1 file with issues, 1 file with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=7, model_limitations=0, errors=0\nevidence_tiers: spec_quality=7 unsupported_extraction=1 verified_defect_evidence=1\nevidence_lanes: verified_defect_evidence=1 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=1\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 21件（11グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
5. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 21件（11グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `column_total`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `invert2x2`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `checksum_file`"]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/main.rs: Rust function `parse_cells` uses `parse::<...>().unwrap()`, so malformed input reaches a panic path instead of a handled error"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `1`
  - `9d557ca6594a` Rust function `parse_cells` uses `parse::<...>().unwrap()`, so malformed input reaches a panic path instead of a handled error
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `8` — `spec_quality=7, unsupported_extraction=1`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/main.rs: Rust function `parse_cells` uses `parse::<...>().unwrap()`, so malformed input reaches a panic path instead of a handled error
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `column_total`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `invert2x2`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `checksum_file`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: column_total: unknown_type: unknown type annotation 'Vec<i64>' on param 'computed_totals': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: invert2x2: unknown_type: unknown type annotation 'Matrix2x2<f64>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
