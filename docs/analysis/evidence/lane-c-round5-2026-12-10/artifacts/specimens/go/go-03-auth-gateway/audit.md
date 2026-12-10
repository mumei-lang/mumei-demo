## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-03-auth-gateway`
- verification_status: `unverifiable`
- finding_counts: `code=4, confirmed=0, spec=19, model_limitations=2, errors=0`
- evidence_tiers: `verified_defect_evidence=4, llm_hypothesis=0, spec_quality=19, unsupported_extraction=3`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/go/go-03-auth-gateway\n  auth.go: 1 violation, 3 gaps\n  handlers.go: 2 violations, 7 gaps\n  main.go: 1 violation, 2 gaps\nSummary: 3 files, 3 files with issues, 3 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=19, model_limitations=2, errors=0\nevidence_tiers: spec_quality=19 unsupported_extraction=3 verified_defect_evidence=4\nevidence_lanes: verified_defect_evidence=4 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=3\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 3件（3グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 3件（3グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] auth.go: spec precondition assumed, not enforced, by `tokenMatches`", "[spec quality（仕様品質シグナル） · `spec_quality`] auth.go: spec precondition assumed, not enforced, by `sessionUser`", "[spec quality（仕様品質シグナル） · `spec_quality`] auth.go: spec precondition assumed, not enforced, by `allowAttempt`"]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] auth.go: Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `loginHandler` generates credential material from a timestamp at line 34"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `4`
  - `6c208c8b449f` Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel
  - `08a24b43b686` Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup
  - `7ef2e1ce71e5` Go function `loginHandler` generates credential material from a timestamp at line 34
  - `74b4999711e5` Go hardcoded credential constant `adminPassword` in package main is stored directly in source
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `22` — `spec_quality=19, unsupported_extraction=3`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] auth.go: Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] handlers.go: Go function `loginHandler` generates credential material from a timestamp at line 34
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] main.go: Go hardcoded credential constant `adminPassword` in package main is stored directly in source
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] auth.go: spec precondition assumed, not enforced, by `tokenMatches`
  - [spec quality（仕様品質シグナル） · `spec_quality`] auth.go: spec precondition assumed, not enforced, by `sessionUser`
  - [spec quality（仕様品質シグナル） · `spec_quality`] auth.go: spec precondition assumed, not enforced, by `allowAttempt`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `loginHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `profileHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `proxyHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `rotateHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec precondition assumed, not enforced, by `healthHandler`
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec ambiguity (missing_requirement): writeJSON.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering writeJSON; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: spec ambiguity (missing_requirement): writeJSON.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering writeJSON; none was stated.
- `spec_health_issues`
  - [unsupported extraction（抽出未対応） · `unsupported_extraction`] auth.go: encoding-gap: tokenMatches: spec_lowering_failed: failed to lower requires clause 'presented != null && stored != null': Verification Error: Expected int (constraints: ["presented != null && stored != null"])
  - [spec quality（仕様品質シグナル） · `spec_quality`] auth.go: contradiction: sessionUser: unknown_type: unknown type annotation 'Map<String, String>' on param 'sessions': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] auth.go: contradiction: bearerUser: unknown_type: unknown type annotation 'Map<String, String>' on param 'sessions': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [unsupported extraction（抽出未対応） · `unsupported_extraction`] auth.go: encoding-gap: allowAttempt: spec_lowering_failed: failed to lower requires clause 'address != null && limits_map_initialized == true && limits_mutex_initialized == true && stored_count >= 0 && now_seconds >= 60 &&(host_port_parse_succeeded => parsed_host != null) && stored_count < i64 :: MAX': Verification Error: Expected int (constraints: ["address != null && limits_map_initialized == true && limits_mutex_initialized == true && stored_count >= 0 && now_seconds >= 60 &&(host_port_parse_succeeded => parsed_host != null) && stored_count < i64 :: MAX"])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: loginHandler: unknown_type: unknown type annotation 'string' on param 'username': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: profileHandler: unknown_type: unknown type annotation 'string' on param 'authenticated_username': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: proxyHandler: unknown_type: unknown type annotation 'string' on param 'authenticated_username': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: rotateHandler: unknown_type: unknown type annotation 'string' on param 'authenticated_username': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] handlers.go: contradiction: healthHandler: unknown_type: unknown type annotation 'string' on param 'signing_key': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
