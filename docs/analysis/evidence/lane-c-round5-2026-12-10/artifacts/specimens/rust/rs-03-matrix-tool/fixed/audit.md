## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/rust/rs-03-matrix-tool`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=12, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=12`
- files_with_spec_diagnostics: `1`
- Summary: Audit directory: specimens/rust/rs-03-matrix-tool\n  src/main.rs: 0 violations, 9 gaps\nSummary: 1 file, 0 files with issues, 1 file with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=12, model_limitations=0, errors=0\nevidence_tiers: spec_quality=12\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 22件（11グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 22件（11グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `parse_cells`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `load_matrix`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `checksum_file`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `12` — `spec_quality=12`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `parse_cells`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `load_matrix`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec precondition assumed, not enforced, by `checksum_file`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): invert2x2.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering invert2x2; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): invert2x2.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering invert2x2; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): sha256.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering sha256; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): sha256.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering sha256; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: parse_cells: unknown_type: unknown type annotation 'MatrixParseResult' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: load_matrix: unknown_type: unknown type annotation 'MatrixI32' on param 'matrix': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: checksum_file: unknown_type: unknown type annotation 'ByteArray' on param 'bytes': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
