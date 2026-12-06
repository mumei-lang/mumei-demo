## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/rust/rs-01-bank-core`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=36, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/rust/rs-01-bank-core\n  src/bank.rs: 0 violations, 12 gaps\n  src/main.rs: 0 violations, 9 gaps\n  src/store.rs: 0 violations, 1 gap\nSummary: 3 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=36, model_limitations=0, errors=0\nevidence_tiers: spec_quality=36\ntriage: refuted=0, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 22件（15グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 22件（15グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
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
- `cross_validation_gaps`: ["src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`", "src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`", "src/bank.rs: spec precondition assumed, not enforced, by `split_payment`"]

### 検出事項
- `cross_validation_gaps`
  - src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`
  - src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`
  - src/bank.rs: spec precondition assumed, not enforced, by `split_payment`
  - src/bank.rs: spec precondition assumed, not enforced, by `open_account`
  - src/bank.rs: spec precondition assumed, not enforced, by `deposit`
  - src/bank.rs: spec precondition assumed, not enforced, by `request_transfer`
  - src/bank.rs: spec precondition assumed, not enforced, by `close_account`
  - src/bank.rs: spec precondition assumed, not enforced, by `charge_fee`
  - src/bank.rs: spec precondition assumed, not enforced, by `apply_interest`
  - src/bank.rs: spec precondition assumed, not enforced, by `adjust`
- `spec_health_issues`
  - src/main.rs: not-extracted: parse_cents ensures: garbled comparison operators '==>'; clause omitted from verification input
  - src/main.rs: not-extracted: parse_limit ensures: garbled comparison operators '==>'; clause omitted from verification input
  - src/main.rs: not-extracted: parse_index ensures: garbled comparison operators '==>'; clause omitted from verification input
  - src/main.rs: not-extracted: balance_of ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - src/main.rs: not-extracted: write_statement ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - src/main.rs: contradiction: parse_cents: unknown_type: unknown type annotation 'Result<i64, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: parse_limit: unknown_type: unknown type annotation 'Result<u64, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: parse_index: unknown_type: unknown type annotation 'Result<usize, ParseError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: balance_of: unknown_type: unknown type annotation 'Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/main.rs: contradiction: write_statement: unknown_type: unknown type annotation 'Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
