## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/python/py-04-doc-vault`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=20, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-04-doc-vault\n  app.py: 0 violations, 2 gaps\n  vault.py: 0 violations, 10 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=20, model_limitations=0, errors=0\nevidence_tiers: spec_quality=20 unsupported_extraction=10\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 58件（33グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 58件（33グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.", "app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.", "vault.py: spec precondition assumed, not enforced, by `share_expiry`"]

### 検出事項
- `cross_validation_gaps`
  - app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
  - vault.py: spec precondition assumed, not enforced, by `share_expiry`
  - vault.py: spec precondition assumed, not enforced, by `remaining_quota`
  - vault.py: spec precondition assumed, not enforced, by `can_read`
  - vault.py: spec precondition assumed, not enforced, by `DocumentStore.save_upload`
  - vault.py: spec precondition assumed, not enforced, by `DocumentStore.decode_body`
  - vault.py: spec precondition assumed, not enforced, by `DocumentStore.create_share`
  - vault.py: spec ambiguity (missing_requirement): get.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering get; none was stated.
  - vault.py: spec ambiguity (missing_requirement): get.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering get; none was stated.
- `spec_health_issues`
  - vault.py: not-extracted: can_read ensures: garbled comparison operators '==>', '==>', '==>', '==>', '==>', '==>'; clause omitted from verification input
  - vault.py: not-extracted: save_upload ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - vault.py: not-extracted: decode_body ensures: garbled comparison operators '==>', '==>'; clause omitted from verification input
  - vault.py: not-extracted: create_share ensures: garbled comparison operators '==>', '==>', '==>'; clause omitted from verification input
  - vault.py: contradiction: can_read: unknown_type: unknown type annotation 'Option<Document>' on param 'document': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - vault.py: contradiction: save_upload: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - vault.py: contradiction: decode_body: unknown_type: unknown type annotation 'Mapping' on param 'body': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - vault.py: contradiction: create_share: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
