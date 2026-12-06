## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/rust/rs-03-matrix-tool`
- verification_status: `verified`
- finding_counts: `code=0, confirmed=0, spec=6, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/rust/rs-03-matrix-tool\n  src/main.rs: 0 violations, 6 gaps\nSummary: 1 file, 0 files with issues, 1 file with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=6, model_limitations=0, errors=0\nevidence_tiers: spec_quality=6\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=1, unverifiable=0\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 18件（10グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 18件（10グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/main.rs: spec precondition assumed, not enforced, by `parse_cells`", "src/main.rs: spec precondition assumed, not enforced, by `load_matrix`", "src/main.rs: spec precondition assumed, not enforced, by `invert2x2`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `6`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - src/main.rs: spec precondition assumed, not enforced, by `parse_cells`
  - src/main.rs: spec precondition assumed, not enforced, by `load_matrix`
  - src/main.rs: spec precondition assumed, not enforced, by `invert2x2`
  - src/main.rs: spec precondition assumed, not enforced, by `checksum_file`
  - src/main.rs: spec precondition assumed, not enforced, by `write_cache`
  - src/main.rs: spec precondition assumed, not enforced, by `append_report`
