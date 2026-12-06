## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/go/go-03-auth-gateway`
- verification_status: `unverifiable`
- finding_counts: `code=4, confirmed=0, spec=25, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `3`
- Summary: Audit directory: specimens/go/go-03-auth-gateway\n  auth.go: 1 violation, 3 gaps\n  handlers.go: 2 violations, 6 gaps\n  main.go: 1 violation, 2 gaps\nSummary: 3 files, 3 files with issues, 3 files with spec diagnostics\nfinding_counts: code=4, confirmed=0, spec=25, model_limitations=0, errors=0\nevidence_tiers: spec_quality=25 verified_defect_evidence=4\ntriage: refuted=0, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 4件（4グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 4件（4グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["auth.go: spec precondition assumed, not enforced, by `tokenMatches`", "auth.go: spec precondition assumed, not enforced, by `sessionUser`", "auth.go: spec precondition assumed, not enforced, by `allowAttempt`"]
- `verification_violations`: ["auth.go: Go function `tokenMatches` uses non-constant-time credential comparison that may expose a timing side channel", "handlers.go: Go function `loginHandler` can dereference nil from a missing pointer-valued map lookup", "handlers.go: Go function `loginHandler` generates credential material from a timestamp at line 34"]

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
  - handlers.go: spec precondition assumed, not enforced, by `profileHandler`
  - handlers.go: spec precondition assumed, not enforced, by `proxyHandler`
  - handlers.go: spec precondition assumed, not enforced, by `rotateHandler`
  - handlers.go: spec precondition assumed, not enforced, by `healthHandler`
  - handlers.go: spec precondition assumed, not enforced, by `writeJSON`
  - main.go: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
- `spec_health_issues`
  - auth.go: contradiction: sessionUser: unknown_type: unknown type annotation 'Map<String, String>' on param 'sessions': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: bearerUser: unknown_type: unknown type annotation 'Request' on param 'request': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: allowAttempt: unknown_type: unknown type annotation 'Map<String, i64>' on param 'counts': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: not-extracted: loginHandler ensures: garbled comparison operators '==>', '==>', '==>', '==>', '==>', '==>'; clause omitted from verification input
  - handlers.go: not-extracted: profileHandler ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - handlers.go: not-extracted: proxyHandler ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - handlers.go: not-extracted: rotateHandler ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - handlers.go: not-extracted: writeJSON ensures: garbled comparison operators '==>'; clause omitted from verification input
  - handlers.go: contradiction: loginHandler: unknown_type: unknown type annotation 'Map<String, String>' on param 'sessions_before': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: profileHandler: unknown_type: unknown type annotation 'ProfileOutcome' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
