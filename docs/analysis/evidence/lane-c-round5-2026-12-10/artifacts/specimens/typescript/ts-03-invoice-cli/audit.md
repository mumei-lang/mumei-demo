## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/typescript/ts-03-invoice-cli`
- verification_status: `unverifiable`
- finding_counts: `code=1, confirmed=0, spec=25, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=1, llm_hypothesis=0, spec_quality=25, unsupported_extraction=2`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-03-invoice-cli\n  invoice.ts: 0 violations, 9 gaps\n  pricing.ts: 1 violation, 9 gaps\nSummary: 2 files, 1 file with issues, 2 files with spec diagnostics\nfinding_counts: code=1, confirmed=0, spec=25, model_limitations=0, errors=0\nevidence_tiers: spec_quality=25 unsupported_extraction=2 verified_defect_evidence=1\nevidence_lanes: verified_defect_evidence=1 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=1, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 5件（5グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 5件（5グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
5. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec precondition assumed, not enforced, by `invoiceId`", "[spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec precondition assumed, not enforced, by `renderInvoice`", "[spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec precondition assumed, not enforced, by `writeInvoice`"]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] pricing.ts: TypeScript function `parseItems` swallows an exception while parsing input inside a loop, so malformed entries can be silently skipped"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `1`
  - `34828ae929f5` TypeScript function `parseItems` swallows an exception while parsing input inside a loop, so malformed entries can be silently skipped
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `27` — `spec_quality=25, unsupported_extraction=2`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] pricing.ts: TypeScript function `parseItems` swallows an exception while parsing input inside a loop, so malformed entries can be silently skipped
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec precondition assumed, not enforced, by `invoiceId`
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec precondition assumed, not enforced, by `renderInvoice`
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec precondition assumed, not enforced, by `writeInvoice`
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec ambiguity (missing_requirement): parseArgs.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parseArgs; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec ambiguity (missing_requirement): parseArgs.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parseArgs; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec ambiguity (missing_requirement): row.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering row; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec ambiguity (missing_requirement): row.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering row; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] pricing.ts: spec precondition assumed, not enforced, by `parseItem`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: contradiction: renderInvoice: unknown_type: unknown type annotation 'Invoice' on param 'invoice': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] invoice.ts: contradiction: writeInvoice: unknown_type: unknown type annotation 'Bool' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] pricing.ts: contradiction: parseItem: unknown_type: unknown type annotation 'LineItem' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] pricing.ts: contradiction: parseItems: unknown_type: unknown type annotation 'Array<RawLineItem>' on param 'entries': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] pricing.ts: contradiction: subtotal: unknown_type: unknown type annotation 'Array<LineItem>' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] pricing.ts: contradiction: computeTotals: unknown_type: unknown type annotation 'Array<LineItem>' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] pricing.ts: contradiction: pageFooters: unknown_type: unknown type annotation 'Array<LineItem>' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
