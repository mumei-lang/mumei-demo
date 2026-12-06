## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-03-auth-gateway`
- verification_status: `verified`
- finding_counts: `code=4, confirmed=0, spec=12, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/go/go-03-auth-gateway\n  auth.go: 1 violation, 3 gaps\n  handlers.go: 2 violations, 5 gaps\n  main.go: 1 violation, 0 gaps\nSummary: 3 files, 3 files with issues, 2 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=12, model_limitations=0, errors=0\nevidence_tiers: spec_quality=12 verified_defect_evidence=4\nevidence_lanes: verified_defect_evidence=4 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=3, unverifiable=0\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件（5グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件（5グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["auth.go: spec precondition assumed, not enforced, by `tokenMatches`", "auth.go: spec precondition assumed, not enforced, by `sessionUser`", "auth.go: spec precondition assumed, not enforced, by `allowAttempt`"]
- `verification_violations`: ["auth.go: Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel", "handlers.go: Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup", "handlers.go: Go function `loginHandler` generates credential material from a timestamp at line 34"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `4`
  - `6c208c8b449f` Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel
  - `08a24b43b686` Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup
  - `7ef2e1ce71e5` Go function `loginHandler` generates credential material from a timestamp at line 34
  - `74b4999711e5` Go hardcoded credential constant `adminPassword` in package main is stored directly in source
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `12`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - auth.go: Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel
  - handlers.go: Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup
  - handlers.go: Go function `loginHandler` generates credential material from a timestamp at line 34
  - main.go: Go hardcoded credential constant `adminPassword` in package main is stored directly in source
- `cross_validation_gaps`
  - auth.go: spec precondition assumed, not enforced, by `tokenMatches`
  - auth.go: spec precondition assumed, not enforced, by `sessionUser`
  - auth.go: spec precondition assumed, not enforced, by `allowAttempt`
  - handlers.go: spec precondition assumed, not enforced, by `loginHandler`
  - handlers.go: spec precondition assumed, not enforced, by `proxyHandler`
  - handlers.go: spec precondition assumed, not enforced, by `rotateHandler`
  - handlers.go: spec precondition assumed, not enforced, by `healthHandler`
  - handlers.go: spec precondition assumed, not enforced, by `writeJSON`
- `spec_health_issues`
  - auth.go: contradiction: tokenMatches: unknown_type: unknown type annotation 'string' on param 'presented_token': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: sessionUser: unknown_type: unknown type annotation 'string' on param 'token': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: bearerUser: unknown_type: unknown type annotation 'HttpRequest' on param 'request': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: allowAttempt: unknown_type: unknown type annotation 'string' on param 'address': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
