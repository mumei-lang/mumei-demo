## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/typescript/ts-02-url-shortener`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=41, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-02-url-shortener\n  links.ts: 0 violations, 17 gaps\n  server.ts: 0 violations, 16 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=41, model_limitations=0, errors=0\nevidence_tiers: spec_quality=41\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 6件（5グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 6件（5グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["links.ts: spec precondition assumed, not enforced, by `createLink`", "links.ts: spec precondition assumed, not enforced, by `resolveLink`", "links.ts: spec precondition assumed, not enforced, by `clicksPerDay`"]

### 検出事項
- `cross_validation_gaps`
  - links.ts: spec precondition assumed, not enforced, by `createLink`
  - links.ts: spec precondition assumed, not enforced, by `resolveLink`
  - links.ts: spec precondition assumed, not enforced, by `clicksPerDay`
  - links.ts: spec ambiguity (missing_requirement): nowSeconds.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering nowSeconds; none was stated.
  - links.ts: spec ambiguity (missing_requirement): nowSeconds.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering nowSeconds; none was stated.
  - links.ts: spec ambiguity (missing_requirement): generateCode.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering generateCode; none was stated.
  - links.ts: spec ambiguity (missing_requirement): generateCode.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering generateCode; none was stated.
  - links.ts: spec ambiguity (missing_requirement): validateTarget.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering validateTarget; none was stated.
  - links.ts: spec ambiguity (missing_requirement): validateTarget.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering validateTarget; none was stated.
  - links.ts: spec ambiguity (missing_requirement): validateAlias.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering validateAlias; none was stated.
- `spec_health_issues`
  - links.ts: not-extracted: createLink ensures: garbled comparison operators '==>'; clause omitted from verification input
  - links.ts: not-extracted: resolveLink ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - links.ts: contradiction: createLink: unknown_type: unknown type annotation 'Map<String, LinkRecord>' on param 'links': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - links.ts: contradiction: resolveLink: unknown_type: unknown type annotation 'Map<String, LinkRecord>' on param 'links': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - server.ts: not-extracted: fetchPreview ensures: garbled comparison operators '==>', '==>', '==>', '==>'; clause omitted from verification input
  - server.ts: not-extracted: handleAdminDelete ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - server.ts: contradiction: fetchPreview: unknown_type: unknown type annotation 'List<IpAddress>' on param 'resolved_addresses': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - server.ts: contradiction: handleAdminDelete: unknown_type: unknown type annotation 'LinkMap' on param 'links': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
