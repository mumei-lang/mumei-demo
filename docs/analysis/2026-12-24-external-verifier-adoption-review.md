# 外部検証器の採用審査と default route の判断材料（cvc5 CPC + Ethos）

## 結論（推奨）

- cvc5 CPC + Ethos は **feasibility pilot** であり、**自動採用されていない**。
- 推奨は「現時点では採用しない。pilot のまま維持する」。default route は変えない。
- Core の proof certificate、Claim Book、Seal Grade、Trust Inventory、reuse、routing は
  この文書でも pilot でも変わらない。
- これは判断材料であり、採用決定ではない。判断は
  [External proof-backend adoption gate](https://github.com/mumei-lang/mumei/blob/develop/docs/VERIFICATION_NATIVE.md#external-proof-backend-adoption-gate)
  に従う。

## 完了している内容

| 段階 | 内容 | PR |
|---|---|---|
| 設計 | [semantic-correspondence validation integration](https://github.com/mumei-lang/mumei/blob/develop/docs/analysis/2026-12-24-semantic-correspondence-validation-integration.md) | mumei#2510 |
| Slice 1 | Core の canonical correspondence exporter | mumei#2511 |
| Slice 2 | 独立 validator `semantic-correspondence-recheck` | mumei-agent#1770 |
| Slice 3 | two-stage cvc5 CPC pilot | mumei-agent#1771 |
| Slice 4（agent） | composite consumer gate `external-evidence-composite-gate` | mumei-agent#1772 |
| Slice 4（demo） | 有効な chain 1 件と負例 31 件（当初 15 件 + Gate #6 拡張 16 件）の matrix | mumei-demo#980 + Gate #6 拡張 |
| Core authority 設計 | [external proof acceptance authority](https://github.com/mumei-lang/mumei/blob/develop/docs/analysis/2026-12-24-core-external-proof-acceptance-authority.md)（実装なし） | mumei#2520 |

pilot の前提となる feasibility lane は mumei-agent#1769。

Core authority 設計の実装 slice のうち、完了しているのは slice 1（前提検査を揃える）
の範囲だけである。slice 2（Core の非昇格候補）、slice 3（採用審査後の fresh 経路の
個別 opt-in）、slice 4（reuse、grade、既定 routing の別決定）は未着手。

## Demo の負例 matrix

```bash
make demo-external-verifier-controls
```

定義は [`matrix.json`](../../demos/external_verifier_composite/matrix.json)。

| 要求された負例 | case |
|---|---|
| 正例 | `valid-chain` |
| source の変更 | `mutated-source` |
| 弱めた solver input | `weakened-solver-input`, `weakened-input-used-consistently` |
| proof artifact の改ざん | `tampered-proof-artifact` |
| 部分的・競合する出力 | `incomplete-artifact-capture`, `truncated-proof-artifact`, `empty-proof-artifact`, `conflicting-evidence-result`, `conflicting-acceptance-record`, `conflicting-acceptance-evidence` |
| digest / witness の不一致 | `proof-witness-digest-mismatch`, `report-witness-digest-mismatch`, `report-witness-missing`, `forged-validation-report` |
| correspondence status の格下げ・`unsupported` | `downgraded-correspondence-status`, `requirement-also-allows-assumed`, `unsupported-correspondence-status`, `unsupported-source-construct`, `requirement-allows-unsupported` |
| member の欠落・追加 | `self-report-without-validation-report`, `missing-proof-artifact`, `extra-package-member` |
| obligation / subject 不一致 | `core-rejects-other-subject`, `requirement-obligation-mismatch`, `evidence-obligation-mismatch` |
| 古い・未ピン留めの validator / tool / adapter / checker / signature | `unpinned-validator`, `stale-tool-version`, `stale-adapter-version`, `stale-checker-pin`, `stale-signature-pin` |
| 署名・鮮度の除外宣言欠落 | `missing-producer-authenticity-exclusion` |
| Core 層の署名不正・鍵失効（pilot `evidence.json` に対する直接検査） | `tests/test_external_verifier_composite.py`（改ざん署名・鍵不一致・失効鍵・期限切れ/古い revocation list） |
| 非昇格の境界 | `valid-chain` の report が `proof_grade` などを未検査と示すことを test で確認 |

CI の範囲には限りがある。CI は記録済みの cvc5 1.5.0 proof を再生し、checker には
記録済み proof の bytes だけを受け付ける stand-in を使う。**CI は proof を検査せず、
cvc5 も Ethos も実行しない。** validator、gate、Core の Evidence 受理は実物を使う。
実 Ethos を指定して全 32 case（当初 16 case + mumei-demo#981 の追加 16 case）を
再実行し、32/32 case が matrix と一致した。結果は
[`recorded-ethos-controls.json`](../../demos/external_verifier_composite/recorded-ethos-controls.json)
に記録した。runner 内の solver は `recorded-replay`。別途、実 cvc5 1.5.0 で
`solver-input.smt2` を実行し、その出力が `recorded/cvc5-1.5.0-proof.cpc` と
バイト単位で一致することを確認した（SHA-256:
`0b1558521746d357d4eea44c6da59c9f5f6823dd6e83d561060a239ba3d1666a`）。
checker の上限はメモリ 256 MiB、タイムアウト 30,000 ms。

mumei-demo#981 の追加 16 case のうち、次の 11 case では Ethos が proof を受理し
（`artifact_rechecked: true`）、composite gate は別の検査で拒否した。

- `conflicting-evidence-result`, `conflicting-acceptance-record`, `conflicting-acceptance-evidence`
- `requirement-obligation-mismatch`, `evidence-obligation-mismatch`
- `unsupported-correspondence-status`, `unsupported-source-construct`, `requirement-allows-unsupported`
- `stale-tool-version`, `stale-adapter-version`, `missing-producer-authenticity-exclusion`

残り 5 case は Ethos の起動前に fail-closed で拒否されており
（`artifact_rechecked: false`）、Ethos の実行結果ではない。

| case | `artifact_recheck_failure_reasons` |
|---|---|
| `incomplete-artifact-capture` | `incomplete_artifact` |
| `truncated-proof-artifact` | `proof_envelope_invalid` |
| `empty-proof-artifact` | `empty_artifact`, `proof_envelope_invalid` |
| `stale-checker-pin` | `checker_pin_mismatch` |
| `stale-signature-pin` | `signature_pin_mismatch` |

runner は渡された checker を識別できないため、記録上の `checker` は `caller-supplied`
であり、実体は `checker_sha256` と下の build 情報で示す。consumer の validator と
adapter の pin は producer の package ではなく mumei-agent checkout から取る。

```bash
python3 scripts/run_external_verifier_controls.py \
  --ethos-bin <ethos> --cpc-signature-root <cvc5>/proofs/eo/cpc
```

## Adoption gate の充足状況

| # | 条件 | 状況 |
|---|---|---|
| 1 | use case、profile、logic fragment、未対応範囲の明示 | profile は明示（`mumei.pure-i64-comparison-bitvector/v1`、QF_BV）。具体的な use case と需要は未定 |
| 2 | 対応関係の検証 | この profile だけ独立再符号化で検証。validator は証明されておらず、host の TCB に残る |
| 3 | 機械検査できる artifact と固定 checker | pilot では固定した Ethos で offline 再検査。CPC calculus と実装の健全性は未確立 |
| 4 | identity、version、reuse / freshness の明示 | checker と signature は digest で固定。producer 署名、key registry、失効、有効期限は扱わない |
| 5 | Core authority、certificate、Claim Book、grade との統合 | 未実装（mumei#2520 は設計のみ） |
| 6 | 負例 | demo の matrix（全 32 case）は自己申告のみ、subject / obligation pin 不一致、未検証・`unsupported` の対応と未対応構文、artifact 欠落・部分的/競合する出力、古い/未ピン留め validator・tool・adapter・checker・signature、および `no_producer_authenticity_or_freshness` 除外宣言欠落の拒否を確認。実 Ethos を指定した再実行で 32/32 case が matrix と一致（追加 16 case のうち 11 件で Ethos を実行し、5 件は起動前に拒否）。署名不正・鍵失効・失効リスト期限切れは pilot の `evidence.json` に対する Core `mumei evidence accept` 直接検査で確認済み。未対応: `external-evidence-composite-gate` 自体への producer 署名・鍵失効オプションの配線（Gate #4 と連動） |
| 7 | 保守、license、CI 再現性、互換性、運用費の審査 | 未実施。CI は実 cvc5 / Ethos を実行しない |
| 8 | default routing の別途 opt-in 判断 | 未実施 |

## 残っている課題

- `mumei evidence export-smt-correspondence` は、本体に対応しない括弧がある入力
  （例: `body: (;`）で停止しないことがある。Core 側の修正が必要。
- validator には明示的な時間・メモリ上限がなく、入力サイズ、token 数、深さの上限だけがある。
- composite gate には Core と checker の timeout 以外の全体時間制限がない。
- 対象は単一の比較式 profile だけで、他の構文や検証器には何も言えない。
- artifact recheck は checker の隔離に非特権 user namespace を必要とする。使えない
  host（AppArmor 制限が有効な ubuntu-24.04 など）では `checker_resource_failure` で
  fail-closed になる。CI はこの step の間だけ制限を外す。

## 推奨する判断基準

採用審査（Core の非昇格候補より先の段階）を始めるのは、次がすべて揃ったときとする。

1. Z3 / Lean では満たせない具体的な use case と consumer がある。
2. 上の Core exporter の停止が修正されている。
3. 実 cvc5 と固定 Ethos を使う再現可能な CI lane がある。
4. license、配布条件、保守担当、version 更新と失効の手順が審査されている。
5. profile 内の生成入力で、validator と exporter の不一致（false acceptance）が 0 件で、
   その測定が raw artifact の digest pin とともに記録されている。
6. Core slice 2（非昇格候補）を入れても、verdict、certificate、trust 判定、cache、grade が
   変わらないことを test で示せる。

次の場合は pilot の終了を検討する: 需要がないまま、validator と exporter の追随コストが
続く。default route は、採用後も別の opt-in 判断とする。

## Raw artifact digest pins (sha256)

| artifact | sha256 |
|---|---|
| `demos/external_verifier_composite/recorded-ethos-controls.json` | `f5f48d6a760eb5794b18b5b45b7618cbb0ba88db5df7397ac0a515b88fc61031` |
| `demos/external_verifier_composite/matrix.json` | `72f6a4c9bd92e48228a1f29879909f7e3836967daefd611ec0f0aaa3b9611abf` |
| `demos/external_verifier_composite/recorded/correspondence-manifest.json` | `85893f0fa1588754e78b2ff843fc81634333abad8f9d40b7a4ca202bee73cdf8` |
| `demos/external_verifier_composite/recorded/cvc5-1.5.0-proof.cpc` | `0b1558521746d357d4eea44c6da59c9f5f6823dd6e83d561060a239ba3d1666a` |
| `demos/external_verifier_composite/recorded/semantic-contract.json` | `e41eb836f13ad61c360212531b1e6cfb0ca027ba459036f5d6a23554b8d7cbf5` |
| `demos/external_verifier_composite/recorded/solver-input.smt2` | `3a30bf8c382acd9b449ceaf47f8a6dc594400c175d2dc0d3bea529c7a4278506` |
| `demos/external_verifier_composite/recorded/source.mm` | `4b8c471ce8b63ca7454a26b8e5aed42a2effe0b71569bf8517422b60c61c6903` |

記録時の tool（repo には含めない）:

- cvc5 1.5.0 binary: `f8ddc08a292b0d21ff0ec68371c742c14abe09df3a118ba913ec7e47459b602c`
- CPC signature manifest（cvc5 1.5.0 の `proofs/eo/cpc`、55 files）:
  `83fbac5fd47cd4ec6726e54d76457ece0327d42614a3294cdb3dae9b476faaf0`
- Ethos の local Release build: `e41b9a6751137df5f424906fb9568ab9b9581c7c0045d80d47acda7fd27c0e83`。
  source は cvc5 1.5.0 の `contrib/get-ethos-checker` が指定する commit
  `74756fb0c4a8be42e0867c4fb718c012172d5507`、source archive SHA-256:
  `9ff5152284bee1a9900e1de1c896d1ea77ce191e2e2b525aa84fc3e8d665f1bd`
  （binary と commit の対応は digest では証明されない）
- Core binary: `ef253cd03765876bbe566edcca2d377e4c71bb87680730f754ba8220f4aaf63f`
  （mumei checkout: `4079c2cb`、local debug binary）
- mumei-agent: `c19c0527`
