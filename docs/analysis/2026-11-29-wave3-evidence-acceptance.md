# Wave 3 evidence acceptance製品化: 現状棚卸しとgap分析

2026-11-29。issue#1514 Wave 3「source/LLVM/object/runtime/adapter evidenceを一つの明示的受理判定にfold」「配布物を1コマンドで再検証できる形」の実現可能性調査。**重要な発見: 前提となっている現状認識(「署名・certificate・acceptance descriptorは既に強い一方、producer identity、key rotation、clock authenticity、historical executionは保証外」)は部分的に古い——producer identity・key revocation・freshnessは既にoptional inputとして実装済み**。

## 1. 現状棚卸し

### mumei-core(`mumei` repo)

**署名基盤(`producer_signature.rs`)**: ed25519 detached envelope(`mumei.producer-signature/v1`)。subject digestのSHA-256に署名、record本体はbyte-identicalのまま。検証時の`checks_not_performed`は以下のoptional inputで除去可能:

| check | 除去するinput | 状態 |
|---|---|---|
| key_binding | expected_producer_key | 実装済み |
| key_authenticity | key_registry(`mumei.producer-key-registry/v1`) | 実装済み |
| envelope_freshness | max_age_seconds | 実装済み |
| key_revocation | revocation_list(v1/v2) | 実装済み |
| registry_authenticity | registry_signature | 実装済み |
| revocation_list_authenticity | revocation_signature | 実装済み |
| revocation_list_rollback | 現行listとのlist_version比較(v2) | 実装済み |
| producer_time_authenticity | produced_at署名検証 | 実装済み |
| **clock_authenticity** | **(なし——いかなるinputでも除去不能)** | **構造的gap** |

**evidence acceptance(`evidence_acceptance.rs`)**: `mumei.evidence-requirement/v1`宣言とEvidence v1 recordの正規化照合でaccepted/rejected/inconclusive verdictをemit。ただし設計上「no tool executes, no fresh query runs」——正規化のみで再実行はしない。

**proof certificate(`proof_cert.rs`)+ `mumei verify-cert`**: certificate対source再照合。`--allow-lean-verified`でmumei-lean証明を受理可能。

**native bundle(`native_bundle.rs` 10k行)**: 配布物のlayer別再検証コマンド群が存在——`accept-artifact`/`accept-object`/`accept-evidence`/`recheck-evidence`/`recheck-object-acceptance`/`recheck-llvm`/`recheck-source`/`build`/`observe-toolchain`。object acceptanceはLLVM→objectのtranslation correspondenceまでカバー(`mumei.native-evidence-acceptance/v1`)。

### mumei-agent

evidence consumer family 15 module(`evidence_check*.py`/`evidence_accept*.py`/`native_evidence_*.py`等)。attempt lifecycle(C11)はimmutable manifest(manifest fingerprint・attempt number・declared timeout)まで。`evidence_check_attempt_acceptance.py`はCore診断のconsumer。

### mumei-lean

`.lean-cert.json` + stale-translator gate(translator version/hash不一致の証明書を拒否)でproducer側の鮮度は担保。

## 2. gap分析

| 項目 | 現状 | 欠落 |
|---|---|---|
| producer identity | key registry+署名で確立可能 | なし(optional inputを組み合わせれば達成可能) |
| key rotation | revocation v2でrollback防止付き失効リスト | rotation workflow自体(鍵のoverlap validity・ chaining・registry更新手順)は未定義。失効はあるが「rotateして移行する」運用規約がない |
| clock authenticity | **構造的に未解決** | host時計の真正性はいかなるinputでも確立不能。trusted timestamping(RFC 3161等)の外部依存が必要か、または「確立不能」を明示してacceptance verdictに残す設計判断。現行は後者で正直だが、Wave 3が目指すE2Eでは残存する根本限界 |
| historical execution | attempt manifestはimmutableだが検証可能な履歴chainなし | transparency log的なappend-only履歴がない。`candidate_match`は「Core has no attempt-sequence snapshot」で再検証不能と明記 |
| attempt binding | manifest fingerprint+attempt numberまで | runtime enforcementなし、cross-attempt arbitrationなし。snapshot再照合が構造的に不能 |
| **1コマンド再検証** | **layer別コマンドは全て存在するが統合entrypointがない** | consumerがaccept-evidence/accept-object/recheck-llvm/recheck-source/signature verifyを正しい順序で手動chainする必要がある。これがWave 3の中核的gap |

## 3. E2E化の実装パス

Wave 3の目標の大部分は**新規検証機構ではなく既存機構のorchestration**で達成可能:

1. **manifest駆動の統合再検証コマンド**(mumei repo): 配布物に同梱されるverification manifestを読み、accept-evidence→signature verify(registry/revocation/freshness inputs)→recheck-llvm→recheck-source→object acceptanceを一コマンドで順次実行し、集約verdictをemit。**コスト: medium**(native_bundle.rs内の既存関数のcompose中心、新規検証ロジックほぼ不要)
2. **verification manifest schema**(mumei repo): 配布物が「自分をどう再検証するか」を宣言する bounded schema。key registry/revocation list/freshness windowのpinを含む。**コスト: small**(既存schemaのcomposition)
3. **key rotation運用規約**(docs+軽量実装): registry versioningとoverlap validityの規約。**コスト: small-medium**
4. **clock authenticity**: 外部trusted timestampingを入れるか、限界を明示的にacceptance verdictの構造に残すかの設計判断が先決。後者なら**small**、前者は外部依存で**large**。
5. **historical execution/transparency**: append-only evidence chain。新規 substrateが必要で**large**。Wave 3スコープの切り分け判断が必要。

## 4. 最初の実装slice提案

**推奨: 1+2を一体化した「verification manifest + 統合再検証コマンド」**(mumei repo)。理由:

- 「配布物を1コマンドで再検証できる形」というWave 3の目標文そのものに最直接
- 既存のaccept/recheckコマンド群は全て実装済みで、composeするだけ——新規検証ロジックのリスクがほぼない
- signature verification inputs(registry/revocation/freshness)をmanifestでpinする形にすれば、現状optionalで散在しているinputのE2E配線も同時に完成する
- clock authenticity/historical executionという本質的に hard な問題を含まない——それらは別sliceとして切り分け可能

## 5. 正直な留保

- clock authenticityは「どれだけ実装してもhost時計への依存は残る」問題であり、E2E化の達成度はどこまでを「完成」と呼ぶかの定義依存。trusted timestamping導入は外部依存を招くため、現行の「確立不能を明示」設計を維持しつつ、verdict上で可視化する道が保守原則に合致する。
- 棚卸しはコードリーディングベースで、各コマンドのE2E実動作検証は行っていない(read-only分析のスコープ)。
