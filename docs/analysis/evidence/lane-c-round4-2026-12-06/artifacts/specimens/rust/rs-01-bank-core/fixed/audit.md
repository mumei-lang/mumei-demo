## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/rust/rs-01-bank-core`
- verification_status: `verified`
- finding_counts: `code=0, confirmed=0, spec=19, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/rust/rs-01-bank-core\n  src/bank.rs: 0 violations, 12 gaps\n  src/main.rs: 0 violations, 4 gaps\n  src/store.rs: 0 violations, 1 gap\nSummary: 3 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=19, model_limitations=0, errors=0\nevidence_tiers: spec_quality=19\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=3, unverifiable=0\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 26件（16グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 26件（16グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`", "src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`", "src/bank.rs: spec precondition assumed, not enforced, by `split_payment`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `19`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - src/bank.rs: spec precondition assumed, not enforced, by `accrue_interest`
  - src/bank.rs: spec precondition assumed, not enforced, by `remaining_daily_allowance`
  - src/bank.rs: spec precondition assumed, not enforced, by `split_payment`
  - src/bank.rs: spec precondition assumed, not enforced, by `find_index`
  - src/bank.rs: spec precondition assumed, not enforced, by `open_account`
  - src/bank.rs: spec precondition assumed, not enforced, by `deposit`
  - src/bank.rs: spec precondition assumed, not enforced, by `request_transfer`
  - src/bank.rs: spec precondition assumed, not enforced, by `close_account`
  - src/bank.rs: spec precondition assumed, not enforced, by `charge_fee`
  - src/bank.rs: spec precondition assumed, not enforced, by `apply_interest`
- `spec_health_issues`
  - src/store.rs: contradiction: load: unknown_type: unknown type annotation 'Result<Ledger, IOError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - src/store.rs: contradiction: save: unknown_type: unknown type annotation '& Ledger' on param 'ledger': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
