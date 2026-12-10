## No-.mm ディレクトリ監査レポート

- ステータス: **合格**
- 言語: `mixed`
- Source: `specimens/python/py-04-doc-vault`
- verification_status: `unverifiable`
- finding_counts: `code=0, confirmed=0, spec=11, model_limitations=0, errors=0`
- evidence_tiers: `verified_defect_evidence=0, llm_hypothesis=0, spec_quality=11, unsupported_extraction=8`
- files_with_spec_diagnostics: `2`
- Summary: Audit directory: specimens/python/py-04-doc-vault\n  app.py: 0 violations, 6 gaps\n  vault.py: 0 violations, 5 gaps\nSummary: 2 files, 0 files with issues, 2 files with spec diagnostics\nfinding_counts: code=0, confirmed=0, spec=11, model_limitations=0, errors=0\nevidence_tiers: spec_quality=11 unsupported_extraction=8\nevidence_lanes: verified_defect_evidence=0 llm_hypothesis=0 boundary=presentational-only-not-a-false-alarm-zero-claim\ntriage: refuted=0, verified=0, unverifiable=2\nnext_steps:\n  - priority: high\n    action: validate-spec-to-code で制約の対応を確認\n    command: mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human\n  - priority: high\n    action: 欠落要件を追記してから再監査（推測で補完しない）\n    command: mumei-agent validate-spec --input <spec> --format human\n  - priority: medium\n    action: underspecified な意図を明文化（推測で補完しない）: 64件（37グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照\n    command: mumei-agent validate-spec --input <spec> --format human

### 次の手順 (V1-E-1)
1. **[V1-E-1:重要]** validate-spec-to-code で制約の対応を確認
   ```bash
   mumei-agent validate-spec-to-code --spec <spec> --code <file> --format human
   ```
2. **[V1-E-1:重要]** 欠落要件を追記してから再監査（推測で補完しない）
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```
3. **[V1-E-1:通常]** underspecified な意図を明文化（推測で補完しない）: 64件（37グループ） / 2ファイル。完全な対象一覧は file_results[].next_steps を参照
   ```bash
   mumei-agent validate-spec --input <spec> --format human
   ```

### 人手レビュー入口
- `next_steps` が human review の最初の入口です。
- `cross_validation_gaps`: ["[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _respond; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _respond; none was stated.", "[spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated."]

### 証拠レーン分離
- **verified defect evidence lane（既定CIゲート）**: `0`
- **LLM hypothesis lane（report-only）**: `0`
- その他のreview-only evidence: `19` — `spec_quality=11, unsupported_extraction=8`
- lane分離は表示のみです。hypothesisを独立verifier-backed evidenceなしにverifiedへ昇格させず、件数表示はfalse alarm 0の測定主張ではありません

### 検出事項
- `cross_validation_gaps`
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering _respond; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): _respond.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering _respond; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering do_GET; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): do_GET.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering do_GET; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): go.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering go; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] app.py: spec ambiguity (missing_requirement): go.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering go; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec precondition assumed, not enforced, by `remaining_quota`
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec ambiguity (missing_requirement): get.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering get; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec ambiguity (missing_requirement): get.ensures — no requirement text mentions this atom and the extracted ensures clause is trivial. Add a requirement covering get; none was stated.
  - [spec quality（仕様品質シグナル） · `spec_quality`] vault.py: spec ambiguity (missing_requirement): purge.requires — no requirement text mentions this atom and the extracted requires clause is trivial. Add a requirement covering purge; none was stated.
