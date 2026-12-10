## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/rust/rs-01-bank-core`
- verification_status: `refuted`
- finding_counts: `code=4, confirmed=0, spec=36, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=3, llm_hypothesis=1, spec_quality=36, spec_refinement_candidate=1`
- `refuted` の根拠: verified defect evidence `3` 件 / LLM hypothesis `1` 件
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/rust/rs-01-bank-core\n  src/bank.rs: 3 violations, 15 gaps\n  src/main.rs: 1 violation, 5 gaps\n  src/store.rs: 0 violations, 1 gap\nSummary: 3 files, 2 files with issues, 3 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=36, model_limitations=0, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=36 spec_refinement_candidate=1 verified_defect_evidence=3\nevidence_lanes: verified_defect_evidence=3 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=1, unverifiable=1\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 16件（12グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
2. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
3. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 16件（12グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`", "[spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `split_payment`"]
- `verification_violations`: ["[LLM hypothesis（未検証の仮説） · `llm_hypothesis`] src/bank.rs: Rust function `split_payment` can divide by `recipients.len()` without an enforced non-zero precondition (Z3 counterexample: recipients.len()=0)", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/bank.rs: Rust function `charge_fee` can truncate `cents` in cast to `u64` without a range contract (cents outside 0..=18446744073709551615 wraps)", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/bank.rs: Rust hardcoded credential constant `OPERATOR_TOKEN` is stored directly in source"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `3`
  - `b9f72458428a` Rust function `charge_fee` can truncate `cents` in cast to `u64` without a range contract (cents outside 0..=18446744073709551615 wraps)
  - `7d1a62042f82` Rust hardcoded credential constant `OPERATOR_TOKEN` is stored directly in source
  - `46e60dc68e8c` Rust function `parse_cents` uses `parse::<...>().unwrap()`, so malformed input reaches a panic path instead of a handled error
- **LLM hypothesis lane（report-only）**: `1`
  - `f7c293ab25a1` Rust function `split_payment` can divide by `recipients.len()` without an enforced non-zero precondition (Z3 counterexample: recipients.len()=0)
- その他のreview-only evidence: `37` — `spec_quality=36, spec_refinement_candidate=1`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [LLM hypothesis（未検証の仮説） · `llm_hypothesis`] src/bank.rs: Rust function `split_payment` can divide by `recipients.len()` without an enforced non-zero precondition (Z3 counterexample: recipients.len()=0)
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/bank.rs: Rust function `charge_fee` can truncate `cents` in cast to `u64` without a range contract (cents outside 0..=18446744073709551615 wraps)
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/bank.rs: Rust hardcoded credential constant `OPERATOR_TOKEN` is stored directly in source
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] src/main.rs: Rust function `parse_cents` uses `parse::<...>().unwrap()`, so malformed input reaches a panic path instead of a handled error
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `split_payment`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `find_index`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `get_mut`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `account_at`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `open_account`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `deposit`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `request_transfer`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: spec precondition assumed, not enforced, by `close_account`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: find_index: unknown_type: unknown type annotation 'Array<Account>' on param 'accounts': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: get_mut: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: account_at: unknown_type: unknown type annotation 'Array<Account>' on param 'accounts': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: open_account: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: deposit: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: request_transfer: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: close_account: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: charge_fee: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: apply_interest: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] src/bank.rs: contradiction: adjust: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
