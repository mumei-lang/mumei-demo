## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/typescript/ts-02-url-shortener`
- verification_status: `unverifiable`
- finding_counts: `code=3, confirmed=0, spec=30, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-02-url-shortener\n  links.ts: 2 violations, 10 gaps\n  server.ts: 1 violation, 13 gaps\nSummary: 2 files, 2 files with issues, 2 files with spec diagnostics\nfinding_counts: code=3, confirmed=0, spec=30, model_limitations=0, errors=0\nevidence_tiers: spec_quality=30 verified_defect_evidence=3\ntriage: refuted=0, verified=1, unverifiable=1\nnext_steps:\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件 / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["links.ts: spec precondition assumed, not enforced, by `nowSeconds`", "links.ts: spec precondition assumed, not enforced, by `generateCode`", "links.ts: spec precondition assumed, not enforced, by `validateTarget`"]
- `verification_violations`: ["links.ts: TypeScript function `linkStats` uses `link` (from a type-asserted `Map.get(...)`) without an `undefined`/`null` check — the assertion hides a missing-key `undefined`", "links.ts: TypeScript function `generateCode` generates a lookup capability with direct weak randomness at line 36", "server.ts: TypeScript function `handleAdminDelete` uses hardcoded credential constant `ADMIN_TOKEN` stored directly in source"]

### 検出事項
- `verification_violations`
  - links.ts: TypeScript function `linkStats` uses `link` (from a type-asserted `Map.get(...)`) without an `undefined`/`null` check — the assertion hides a missing-key `undefined`
  - links.ts: TypeScript function `generateCode` generates a lookup capability with direct weak randomness at line 36
  - server.ts: TypeScript function `handleAdminDelete` uses hardcoded credential constant `ADMIN_TOKEN` stored directly in source
- `cross_validation_gaps`
  - links.ts: spec precondition assumed, not enforced, by `nowSeconds`
  - links.ts: spec precondition assumed, not enforced, by `generateCode`
  - links.ts: spec precondition assumed, not enforced, by `validateTarget`
  - links.ts: spec precondition assumed, not enforced, by `validateAlias`
  - links.ts: spec precondition assumed, not enforced, by `normalizeAlias`
  - links.ts: spec precondition assumed, not enforced, by `createLink`
  - links.ts: spec precondition assumed, not enforced, by `isExpired`
  - links.ts: spec precondition assumed, not enforced, by `resolveLink`
  - links.ts: spec precondition assumed, not enforced, by `clicksPerDay`
  - links.ts: spec precondition assumed, not enforced, by `linkStats`
- `spec_health_issues`
  - links.ts: contradiction: createLink: unknown_type: unknown type annotation 'Map<String, Link>' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - links.ts: contradiction: isExpired: unknown_type: unknown type annotation 'Link' on param 'link': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - links.ts: contradiction: resolveLink: unknown_type: unknown type annotation 'Map<String, Link>' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - links.ts: contradiction: linkStats: unknown_type: unknown type annotation 'Map<String, Link>' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - server.ts: contradiction: fetchPreview: unknown_type: unknown type annotation 'PreviewData' on param 'preview_data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - server.ts: contradiction: handleRedirect: unknown_type: unknown type annotation 'RedirectResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - server.ts: contradiction: handleAdminDelete: unknown_type: unknown type annotation 'DeleteResponse' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
