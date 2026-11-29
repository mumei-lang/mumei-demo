# historical execution transparency: スコーピング分析

2026-11-30。issue#1514 の残存大項目「historical execution transparency」について、要件の原義確認・現状の証跡能力の棚卸し・段階分解を行う read-only 分析。実装変更なし。

## 1. 要件の原義

一次ソースは issue#1514 本文と mumei repo の設計docs:

- issue#1514 Wave 3 前提: 「producer identity、key rotation、clock authenticity、**historical execution** はまだ保証外」（2026-11-29 再棚卸しで producer identity / key revocation / freshness は optional input として実装済みと判明。historical execution は未解決のまま残った）
- `docs/KEY_ROTATION.md` が最も鋭い定義: 「`produced_at` is **declared, not witnessed**」。失効後の検証で pre-revocation 署名を区別できないのは、**署名が本当にいつ行われたかを検証者が確立できない**ため
- `docs/DESIGN_OBJECT_ACCEPTANCE.md`: 「producer authenticity / historical execution は引き続き not_performed」——受理記述子の正直な限界として明示的に除外されている

**原義の整理**: historical execution transparency とは「過去の検証実行が実際に行われたことを consumer が事後検証できる仕組み」であり、具体的には:

1. どのバイナリ（verifier commit/build）が
2. どの input（contract/source digest）に対して
3. どの verdict をいつ出したか

の記録が、**後から改竄・捏造できない形**で残り、consumer が独立に照合できること。現行の `recorded_at` / `produced_at` は producer の宣言であって witness（目撃）ではない、というのが根本問題。

## 2. 現状の証跡能力の棚卸し

### 既に含まれる識別情報

| surface | 含まれるもの | 位置づけ |
|---|---|---|
| proof certificate | content_hash（path非依存、#1446で修正済み）、certificate_hash、attempt_summary（試行数・action class）、verifier識別 | 「何が検証されたか」の内容同一性は強い。**いつ・誰が**は宣言ベース |
| native bundle / acceptance descriptor | build_id、llvm_sha256、object_sha256 バインド、checks_performed/not_performed 列挙 | byte-level の再検証は可能。実行の時系列は記録されない |
| producer signature (ed25519) | subject digest への署名、key binding、revocation/freshness input | 「誰が」を optional input で確立可能に。**しかし署名時刻は witness されない**（KEY_ROTATION.md の限界そのもの） |
| audit artifact / mutation.json | recorded_at、verifier commit、per-mutant kill_mechanism、stable fingerprint | consumer 側の再照合は可能だが、全て producer 宣言ベース |
| attempt manifest | immutable、manifest fingerprint + attempt number | **「検証可能な履歴 chain なし」**（wave3 棚卸し）——attempt-sequence snapshot がなく cross-attempt arbitration は構造的に不能 |

### 欠けているもの（gap）

1. **append-only の実行履歴チェーン**: 各検証実行が前回実行の digest を含む hash chain（または Merkle transparency log 的構造）として記録される仕組みがない。単発の証跡は改竄検出できても、「間の実行を抜き取る」「履歴を巻き戻す」が検出できない
2. **witnessed timestamp**: 実行時刻を producer 以外の第三者が目撃する機構がない。trusted timestamping（RFC 3161）や transparency log への登録という外部依存が必要
3. **attempt-sequence snapshot**: 同一 input に対する複数回の検証試行の系列を後から再照合する手段がない（現行 `candidate_match` は「Core has no attempt-sequence snapshot」と明記）
4. **cross-artifact chain binding**: certificate → bundle → acceptance descriptor → audit artifact の間の参照は digest ベースで点的には強いが、「この一連の実行がこの順序で行われた」という鎖全体の時系列整合を検証する仕組みがない

### clock authenticity との境界

clock authenticity（host 時計の真正性）は wave3 棚卸しで「構造的に確立不能、外部 trusted timestamping 依存」と結論済み。historical execution transparency はその**上に乗る**問題ではなく**並行する**問題: 時刻が偽れても、「ある実行が別の実行より前に行われた」という**順序**は hash chain で確立できる（時刻の絶対値ではなく順序の担保）。この切り分けがスコープを small に保つ鍵。

## 3. 実装規模の見積もりと段階分解

全体は wave3 棚卸し通り **large**（新規 substrate が必要）。ただし以下の段階分解で、最初の slice は small-medium に切り出せる。

### Phase A: ローカル append-only 実行ログ（small-medium）

- mumei core の verify/build 実行ごとに `{prev_chain_digest, input_digest, verdict_digest, verifier_build, declared_at}` をローカルの append-only JSONL に記録し、先頭からの hash chain で `chain_digest` を証跡に埋め込む
- consumer は chain の再計算で「抜き取り・巻き戻し・挿入」を検出できる（producer が chain 全体を作り直す大掛かりな偽装は残るが、単発改竄は防げる）
- 外部依存なし、時刻問題を含まない（順序のみ）、既存の digest 機構の compose 中心
- **これが最初の slice 推奨**。検証ロジック新規開発ではなく substrate（ログ永続化・chain 検証コマンド）のみ

### Phase B: chain digest の証跡バインディング（small）

- proof certificate / acceptance descriptor に `execution_chain_digest` を optional フィールドとして埋め込み、証跡と履歴を相互参照可能に
- schema 拡張のみだが、certificate schema は consumer 契約なので version 扱いの設計判断が必要

### Phase C: witnessed timestamp / 外部 transparency（large、要設計判断）

- RFC 3161 timestamping か transparency log への定期 anchor で「この chain digest はこの時点以前に存在した」を第三者証明
- 外部サービス依存・信頼モデルの選択が本質的に hard。**Phase A/B の価値を実測してから判断すべき**——多くの consumer にとって順序担保（Phase A）で十分な可能性

### Phase D: attempt-sequence snapshot（medium、独立）

- cross-attempt arbitration のための試行系列記録。Phase A のログがそのまま基盤になるが、arbitration 意味論は別設計

## 4. 正直な留保

- Phase A の chain は producer が全履歴を再生成する「全量偽装」には耐えない——これは witness なしの構造的限界で、Phase C でしか解消しない。**docs で正直に記述する必要がある**
- 証跡 volume が増えると consumer 側の照合コストも増える。 compression（既存 diagnostics compression の経験）が再利用できる可能性
- mutation.json における verifier metadata（#386）の経験が示す通り、証跡フィールドは consumer が実際に使う形でないと dead metadata になる。Phase A でも「どの consumer シナリオがこの chain を照合するか」を先に1本具体化すべき（候補: mumei-demo の evidence pack 再検証 lane）

## 5. 結論

- 原義: 「検証実行の順序・存在を consumer が事後照合できる仕組み」。時刻の絶対値ではなく順序の担保が core であり、clock authenticity とは切り分け可能
- 最初の slice: **Phase A ローカル append-only 実行ログ**（small-medium、外部依存なし）+ 1本の consumer シナリオ実証
- 実装主体は mumei core（upstream）。本docsは consumer 側の要件定義として位置づけ、upstream 起票は親判断
