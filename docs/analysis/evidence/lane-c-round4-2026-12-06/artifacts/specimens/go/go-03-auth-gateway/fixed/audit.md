## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/go/go-03-auth-gateway`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=17, model_limitations=2, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/go/go-03-auth-gateway\n  auth.go: 0 violations, 7 gaps\n  handlers.go: 0 violations, 8 gaps\n  main.go: 0 violations, 2 gaps\nSummary: 3 files, 0 files with issues, 3 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=17, model_limitations=2, errors=0\nevidence_tiers: spec_quality=17 unsupported_extraction=2\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 5件（5グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 5件（5グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["auth.go: spec precondition assumed, not enforced, by `seedUsers`", "auth.go: spec precondition assumed, not enforced, by `newUser`", "auth.go: spec precondition assumed, not enforced, by `hashPassword`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `19`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - auth.go: spec precondition assumed, not enforced, by `seedUsers`
  - auth.go: spec precondition assumed, not enforced, by `newUser`
  - auth.go: spec precondition assumed, not enforced, by `hashPassword`
  - auth.go: spec precondition assumed, not enforced, by `passwordMatches`
  - auth.go: spec precondition assumed, not enforced, by `tokenMatches`
  - auth.go: spec precondition assumed, not enforced, by `sessionUser`
  - auth.go: spec precondition assumed, not enforced, by `allowAttempt`
  - handlers.go: spec precondition assumed, not enforced, by `loginHandler`
  - handlers.go: spec precondition assumed, not enforced, by `profileHandler`
  - handlers.go: spec precondition assumed, not enforced, by `proxyHandler`
- `spec_health_issues`
  - handlers.go: encoding-gap: profileHandler: spec_lowering_failed: failed to lower ensures clause 'is_authenticated == 1 && user_parameter_present == 0 => selected_username == caller_username': Verification Error: Expected int (constraints: ["is_authenticated == 1 && user_parameter_present == 0 => selected_username == caller_username"])
  - handlers.go: encoding-gap: healthHandler: spec_lowering_failed: failed to lower ensures clause 'json_status == "ok"': Verification Error: Expected int (constraints: ["json_status == \"ok\""])
