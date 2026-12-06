## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/typescript/ts-03-invoice-cli`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=28, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/typescript/ts-03-invoice-cli\n  invoice.ts: 0 violations, 9 gaps\n  pricing.ts: 0 violations, 10 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=28, model_limitations=0, errors=0\nevidence_tiers: spec_quality=28\ntriage: refuted=0, verified=1, unverifiable=1\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 5件（5グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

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
4. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 5件（5グループ） / 1ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["invoice.ts: spec precondition assumed, not enforced, by `invoiceId`", "invoice.ts: spec precondition assumed, not enforced, by `renderInvoice`", "invoice.ts: spec precondition assumed, not enforced, by `writeInvoice`"]

### 検出事項
- `cross_validation_gaps`
  - invoice.ts: spec precondition assumed, not enforced, by `invoiceId`
  - invoice.ts: spec precondition assumed, not enforced, by `renderInvoice`
  - invoice.ts: spec precondition assumed, not enforced, by `writeInvoice`
  - invoice.ts: spec ambiguity (missing_requirement): parseArgs.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering parseArgs; none was stated.
  - invoice.ts: spec ambiguity (missing_requirement): parseArgs.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering parseArgs; none was stated.
  - invoice.ts: spec ambiguity (missing_requirement): row.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering row; none was stated.
  - invoice.ts: spec ambiguity (missing_requirement): row.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering row; none was stated.
  - invoice.ts: spec ambiguity (missing_requirement): main.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering main; none was stated.
  - invoice.ts: spec ambiguity (missing_requirement): main.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering main; none was stated.
  - pricing.ts: spec precondition assumed, not enforced, by `parseItem`
- `spec_health_issues`
  - invoice.ts: not-extracted: writeInvoice ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - invoice.ts: contradiction: invoiceId: unknown_type: unknown type annotation 'InvoiceItems' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - invoice.ts: contradiction: renderInvoice: unknown_type: unknown type annotation 'Invoice' on param 'invoice': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - invoice.ts: contradiction: writeInvoice: unknown_type: unknown type annotation 'Result<Unit>' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - pricing.ts: contradiction: parseItem: unknown_type: unknown type annotation 'JsonValue' on param 'value': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - pricing.ts: contradiction: parseItems: unknown_type: unknown type annotation 'List<JsonValue>' on param 'entries': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - pricing.ts: contradiction: subtotal: unknown_type: unknown type annotation 'List<LineItem>' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - pricing.ts: contradiction: computeTotals: unknown_type: unknown type annotation 'List<LineItem>' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - pricing.ts: contradiction: pageFooters: unknown_type: unknown type annotation 'List<LineItem>' on param 'items': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
