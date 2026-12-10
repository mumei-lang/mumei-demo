## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/rust/rs-01-bank-core`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=23, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=23`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/rust/rs-01-bank-core\n  src/bank.rs: 0 violations, 12 gaps\n  src/main.rs: 0 violations, 3 gaps\n  src/store.rs: 0 violations, 1 gap\nSummary: 3 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=23, model_limitations=0, errors=0\nevidence_tiers: spec_quality=23\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=2, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 27件（19グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 27件（19グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `split_payment`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `23` — `spec_quality=23`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `split_payment`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `find_index`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `open_account`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `deposit`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `request_transfer`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `close_account`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `charge_fee`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `apply_interest`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: parse_cents: unknown_type: unknown type annotation 'Result<i64, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: parse_limit: unknown_type: unknown type annotation 'Result<u64, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: parse_index: unknown_type: unknown type annotation 'Result<usize, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: print_balance: unknown_type: unknown type annotation 'Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/main.rs: contradiction: write_statement: unknown_type: unknown type annotation 'Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/store.rs: contradiction: load: unknown_type: unknown type annotation '& FileSystem' on param 'filesystem': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/store.rs: contradiction: save: unknown_type: unknown type annotation '& mut FileSystem' on param 'filesystem': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
