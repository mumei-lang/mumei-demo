## No-.mm ディレクトリ監査レポート

- ステータス: **要レビュー**
- 言語: `mixed`
- Source: `specimens/python/py-04-doc-vault`
- verification_status: `unverifiable`
- finding_counts: `code=2, confirmed=0, spec=9, model_limitations=0, errors=0`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-04-doc-vault\n  app.py: 0 violations, 6 gaps\n  vault.py: 2 violations, 3 gaps\nSummary: 2 files, 1 file with issues, 2 files with spec diagnostics\nfinding_counts: code=2, confirmed=0, spec=9, model_limitations=0, errors=0\nevidence_tiers: spec_quality=9 unsupported_extraction=6 verified_defect_evidence=2\nevidence_lanes: verified_defect_evidence=2 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 59件（33グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: high\n    action: migrate-suggest で .mm スケルトンを生成\n    command: mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 59件（33グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
4. **[V1-E-1:重要]** migrate-suggest で .mm スケルトンを生成
   ```bash
   mumei-agent migrate-suggest --code-file <file> --language <lang> --output generated/mm
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["app.py: spec ambiguity (missing_requirement): _dispatch.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _dispatch; none was stated.", "app.py: spec ambiguity (missing_requirement): _dispatch.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _dispatch; none was stated.", "app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated."]
- `verification_violations`: ["vault.py: Python function `token_matches` uses early-exit credential comparison that may expose a timing side channel", "vault.py: Python function `make_share_token` generates credential material with direct weak randomness at line 25"]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `2`
  - `f2f564b3d309` Python function `token_matches` uses early-exit credential comparison that may expose a timing side channel
  - `3bac8dfa9f9a` Python function `make_share_token` generates credential material with direct weak randomness at line 25
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `15`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `verification_violations`
  - vault.py: Python function `token_matches` uses early-exit credential comparison that may expose a timing side channel
  - vault.py: Python function `make_share_token` generates credential material with direct weak randomness at line 25
- `cross_validation_gaps`
  - app.py: spec ambiguity (missing_requirement): _dispatch.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _dispatch; none was stated.
  - app.py: spec ambiguity (missing_requirement): _dispatch.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _dispatch; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
  - app.py: spec ambiguity (missing_requirement): go.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering go; none was stated.
  - app.py: spec ambiguity (missing_requirement): go.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering go; none was stated.
  - vault.py: spec precondition assumed, not enforced, by `make_share_token`
  - vault.py: spec ambiguity (missing_requirement): get.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering get; none was stated.
  - vault.py: spec ambiguity (missing_requirement): get.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering get; none was stated.
