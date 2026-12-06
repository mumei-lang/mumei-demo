## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/rust/rs-01-bank-core`
- verification_status: `refuted`
- finding_counts: `code=3, confirmed=0, spec=30, model_limitations=1, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/rust/rs-01-bank-core\n  src/bank.rs: 3 violations, 13 gaps\n  src/main.rs: 0 violations, 3 gaps\n  src/store.rs: 0 violations, 1 gap\nSummary: 3 files, 1 file with issues, 3 files with spec diagnostics\nfinding_counts: code=3, confirmed=0, spec=30, model_limitations=1, errors=0\nevidence_tiers: llm_hypothesis=1 spec_quality=30 spec_refinement_candidate=1 unsupported_extraction=1 verified_defect_evidence=2\nevidence_lanes: verified_defect_evidence=2 llm_hypothesis=1 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=1, verified=2, unverifiable=0\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 22件（15グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 22件（15グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`", "src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`", "src/bank.rs: spec precondition assumed, not enforced, by `split_payment`"]
- `verification_violations`: ["src/bank.rs: Rust function `split_payment` can divide by `recipients.len()` without a non-zero contract (Z3 counterexample: recipients.len()=0)", "src/bank.rs: Rust function `charge_fee` can truncate `cents` in cast to `u64` without a range contract (cents outside 0..=18446744073709551615 wraps)", "src/bank.rs: Rust hardcoded credential constant `OPERATOR_TOKEN` is stored directly in source"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `2`
  - `b9f72458428a` Rust function `charge_fee` can truncate `cents` in cast to `u64` without a range contract (cents outside 0..=18446744073709551615 wraps)
  - `7d1a62042f82` Rust hardcoded credential constant `OPERATOR_TOKEN` is stored directly in source
- **LLM hypothesis lane（report-only）**: `1`
  - `f7c293ab25a1` Rust function `split_payment` can divide by `recipients.len()` without a non-zero contract (Z3 counterexample: recipients.len()=0)
- その他のreview-only evidence: `32`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - src/bank.rs: Rust function `split_payment` can divide by `recipients.len()` without a non-zero contract (Z3 counterexample: recipients.len()=0)
  - src/bank.rs: Rust function `charge_fee` can truncate `cents` in cast to `u64` without a range contract (cents outside 0..=18446744073709551615 wraps)
  - src/bank.rs: Rust hardcoded credential constant `OPERATOR_TOKEN` is stored directly in source
- `cross_validation_gaps`
  - src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`
  - src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`
  - src/bank.rs: spec precondition assumed, not enforced, by `split_payment`
  - src/bank.rs: spec precondition assumed, not enforced, by `find_index`
  - src/bank.rs: spec precondition assumed, not enforced, by `account_at`
  - src/bank.rs: spec precondition assumed, not enforced, by `open_account`
  - src/bank.rs: spec precondition assumed, not enforced, by `deposit`
  - src/bank.rs: spec precondition assumed, not enforced, by `request_transfer`
  - src/bank.rs: spec precondition assumed, not enforced, by `close_account`
  - src/bank.rs: spec precondition assumed, not enforced, by `charge_fee`
- `spec_health_issues`
  - src/bank.rs: encoding-gap: split_payment: spec_lowering_failed: failed to lower ensures clause 'result == amount / recipient_count': Type Error: Cannot mix a u64 operand with a declared non-u64 integer operand (constraints: ["result == amount / recipient_count"])
  - src/bank.rs: contradiction: find_index: unknown_type: unknown type annotation 'Vec<Account>' on param 'accounts': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: account_at: unknown_type: unknown type annotation 'Vec<Account>' on param 'accounts': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: open_account: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: deposit: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: request_transfer: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: close_account: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: charge_fee: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: apply_interest: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/bank.rs: contradiction: adjust: unknown_type: unknown type annotation '& mut Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
