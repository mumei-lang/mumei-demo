## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/typescript/ts-02-url-shortener`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=32, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=32`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-02-url-shortener\n  links.ts: 0 violations, 11 gaps\n  server.ts: 0 violations, 13 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=32, model_limitations=0, errors=0\nevidence_tiers: spec_quality=32\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 10件（9グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 10件（9グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `normalizeAlias`", "[spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `createLink`", "[spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `resolveLink`"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `32` — `spec_quality=32`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `normalizeAlias`
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `createLink`
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `resolveLink`
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec precondition assumed, not enforced, by `clicksPerDay`
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec ambiguity (missing_requirement): generateCode.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering generateCode; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec ambiguity (missing_requirement): validateTarget.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering validateTarget; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec ambiguity (missing_requirement): validateAlias.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering validateAlias; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec ambiguity (missing_requirement): isExpired.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering isExpired; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec ambiguity (missing_requirement): isExpired.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering isExpired; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: spec ambiguity (missing_requirement): linkStats.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering linkStats; none was stated.
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: contradiction: validateTarget: unknown_type: unknown type annotation 'Result<String, ValidationError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: contradiction: validateAlias: unknown_type: unknown type annotation 'Result<String, ValidationError>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: contradiction: createLink: unknown_type: unknown type annotation 'Map<String, Link>' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] links.ts: contradiction: resolveLink: unknown_type: unknown type annotation 'Map<String, Link>' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: fetchPreview: unknown_type: unknown type annotation 'Preview' on param 'preview_data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: handleShorten: unknown_type: unknown type annotation 'Preview' on param 'preview_data': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: handleRedirect: unknown_type: unknown type annotation 'RedirectOutcome' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] server.ts: contradiction: handleStats: unknown_type: unknown type annotation 'LinkStatistics' on param 'statistics': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
