## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/go/go-03-auth-gateway`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=28, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/go/go-03-auth-gateway\n  auth.go: 0 violations, 9 gaps\n  handlers.go: 0 violations, 10 gaps\n  main.go: 0 violations, 0 gaps\nSummary: 3 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=28, model_limitations=0, errors=0\nevidence_tiers: spec_quality=28\ntriage: refuted=0, verified=1, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 8件（7グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 8件（7グループ） / 3ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["auth.go: spec precondition assumed, not enforced, by `hashPassword`", "auth.go: spec precondition assumed, not enforced, by `passwordMatches`", "auth.go: spec precondition assumed, not enforced, by `tokenMatches`"]

### 検出事項
- `cross_validation_gaps`
  - auth.go: spec precondition assumed, not enforced, by `hashPassword`
  - auth.go: spec precondition assumed, not enforced, by `passwordMatches`
  - auth.go: spec precondition assumed, not enforced, by `tokenMatches`
  - auth.go: spec precondition assumed, not enforced, by `sessionUser`
  - auth.go: spec precondition assumed, not enforced, by `allowAttempt`
  - auth.go: spec ambiguity (missing_requirement): seedUsers.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering seedUsers; none was stated.
  - auth.go: spec ambiguity (missing_requirement): seedUsers.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering seedUsers; none was stated.
  - auth.go: spec ambiguity (missing_requirement): newUser.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering newUser; none was stated.
  - auth.go: spec ambiguity (missing_requirement): newUser.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering newUser; none was stated.
  - handlers.go: spec precondition assumed, not enforced, by `loginHandler`
- `spec_health_issues`
  - auth.go: contradiction: randomHex: unknown_type: unknown type annotation 'Bytes' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: hashPassword: unknown_type: unknown type annotation 'Bytes' on param 'password': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: passwordMatches: unknown_type: unknown type annotation 'Bytes' on param 'password': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: tokenMatches: unknown_type: unknown type annotation 'Bool' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: sessionUser: unknown_type: unknown type annotation 'SessionMap' on param 'sessions': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: bearerUser: unknown_type: unknown type annotation 'HttpRequest' on param 'request': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - auth.go: contradiction: allowAttempt: unknown_type: unknown type annotation 'LoginLimitState' on param 'limits': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: loginHandler: unknown_type: unknown type annotation 'string' on param 'username': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - handlers.go: contradiction: profileHandler: unknown_type: unknown type annotation 'string' on param 'target_name': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
