## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-04-doc-vault`
- verification_status: `unverifiable`
- finding_counts: `code=2, confirmed=0, spec=21, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=2, llm_hypothesis=0, spec_quality=21, unsupported_extraction=7`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-04-doc-vault\n  app.py: 0 violations, 4 gaps\n  vault.py: 2 violations, 9 gaps\nSummary: 2 files, 1 file with issues, 2 files with spec diagnostics\nfinding_counts: code=2, confirmed=0, spec=21, model_limitations=0, errors=0\nevidence_tiers: spec_quality=21 unsupported_extraction=7 verified_defect_evidence=2\nevidence_lanes: verified_defect_evidence=2 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 44件（24グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm\n  - priority: medium\n    action: validate-spec で仕様の矛盾を修正\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 44件（24グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```
5. **[V1-E-1:通常]** validate-spec で仕様の矛盾を修正
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _respond; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _respond; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated."]
- `verification_violations`: ["[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] vault.py: Python function `token_matches` uses early-exit credential comparison that may expose a timing side channel", "[verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] vault.py: Python function `make_share_token` generates credential material with direct weak randomness at line 25"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `2`
  - `f2f564b3d309` Python function `token_matches` uses early-exit credential comparison that may expose a timing side channel
  - `3bac8dfa9f9a` Python function `make_share_token` generates credential material with direct weak randomness at line 25
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `28` — `spec_quality=21, unsupported_extraction=7`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] vault.py: Python function `token_matches` uses early-exit credential comparison that may expose a timing side channel
  - [verified defect evidence（検証済み欠陥証拠） · `verified_defect_evidence`] vault.py: Python function `make_share_token` generates credential material with direct weak randomness at line 25
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _respond; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _respond; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `token_matches`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `share_expiry`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `remaining_quota`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `can_read`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `DocumentStore.save_upload`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `DocumentStore.decode_body`
- `spec_health_issues`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: token_matches: unknown_type: unknown type annotation 'Bool' on the return type: the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: can_read: unknown_type: unknown type annotation 'Document' on param 'document': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: save_upload: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: decode_body: unknown_type: unknown type annotation 'Mapping' on param 'input': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: fetch_remote: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: create_share: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: usage_for: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: contradiction: purge: unknown_type: unknown type annotation 'DocumentStore' on param 'store': the verifier has no encoding for this type (previously it silently verified as an integer); check the spelling — the string type is `Str` (constraints: [])
