## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/rust/rs-03-matrix-tool`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=18, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/rust/rs-03-matrix-tool\n  src/main.rs: 0 violations, 10 gaps\nSummary: 1 file, 0 files with issues, 1 file with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=18, model_limitations=0, errors=0\nevidence_tiers: spec_quality=18\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 18件（9グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 18件（9グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/main.rs: spec precondition assumed, not enforced, by `parse_cells`", "src/main.rs: spec precondition assumed, not enforced, by `load_matrix`", "src/main.rs: spec precondition assumed, not enforced, by `column_total`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `18`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - src/main.rs: spec precondition assumed, not enforced, by `parse_cells`
  - src/main.rs: spec precondition assumed, not enforced, by `load_matrix`
  - src/main.rs: spec precondition assumed, not enforced, by `column_total`
  - src/main.rs: spec precondition assumed, not enforced, by `invert2x2`
  - src/main.rs: spec precondition assumed, not enforced, by `checksum_file`
  - src/main.rs: spec precondition assumed, not enforced, by `write_cache`
  - src/main.rs: spec ambiguity (missing_requirement): sha256.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sha256; none was stated.
  - src/main.rs: spec ambiguity (missing_requirement): sha256.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering sha256; none was stated.
  - src/main.rs: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - src/main.rs: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
- `spec_health_issues`
  - src/main.rs: not-extracted: parse_cells ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - src/main.rs: not-extracted: write_cache ensures: garbled comparison operators '==>'; clause omitted from verification input
  - src/main.rs: contradiction: parse_cells: unknown_type: unknown type annotation 'Result<Matrix>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: load_matrix: unknown_type: unknown type annotation 'Matrix' on param 'matrix': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: column_total: unknown_type: unknown type annotation 'Matrix' on param 'matrix': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: invert2x2: unknown_type: unknown type annotation 'Array<f64>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: checksum_file: unknown_type: unknown type annotation 'Bytes' on param 'bytes': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: write_cache: unknown_type: unknown type annotation 'Bool' on param 'operation_succeeded': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
