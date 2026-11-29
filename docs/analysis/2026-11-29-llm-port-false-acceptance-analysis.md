# LLM port false acceptance 8件 原因分類 分析report

## 1. 再現確認（current binaryで再測定）

**全26 case-runが現在も再現する**。mumei 0.7.1（post-#1521 fail-closed含むcurrent binary）で、記録された12 distinct cases・26 case-runのLLM buggy port bodyをpinned headerの下に再assembleし再検証した結果:

- 全26 case-runで`status: success`（= false acceptance継続）。#1426-#1440の修正群はこのlaneに影響していない（agent側laneの修正であり、benchmark laneはmumei直接利用のため）
- control検証: 12 case全てでreference buggy.mm=`failed`（正しくrefuted）、fixed.mm=`success` — 測定系は健全で、verifierはreference portのbuggy/fixedを正しく区別できる

## 2. 根本原因の構造

**これはverifierのbugではない**。LLM port bodyはpinned contractを実際に満たす — portがbuggy sourceの忠実な翻訳ではなく**repair**になっているため、検証は正しく成功する。false acceptanceの真の原因は**port fidelityの喪失**であって検証精度ではない。PORT_DIVERGENCE.mdの分類を実bodyで再確認した:

| 原因機制 | case-run数 | 親の分類への対応 | 実例確認 |
|---|---|---|---|
| guard追加（sourceにない入力validationを挿入） | 18/26 | silent repair | GO02-D03: `top < 0`をrejectしclamp — sourceは直接sliceに渡す |
| operation除去（defectを引く操作自体を削除） | 3/26 | silent repair | GO01-D04: `parts[3]`アクセスを分岐に置換 |
| success convention変更（postconditionをwitness上でvacuousに） | 3/26 | body port意味消失 | PY03-D05: 負offsetで`ok: false`を返し`result.ok => …`を空虚化 |
| fallback追加 | 1/26 | silent repair | TS01-D07 |
| self-call置換 | 1/26 | **検証gap**（唯一） | SOL03-D07: constructorが自身を同引数で呼ぶ — mumeiはこれをwitness上でaccept |

**親の分類「spec弱すぎ」「guard未requires化」は主原因ではなかった** — 重要な含意: **contract強化はsilent repairに対して無力**（repairされたbodyはfixed bodyと同じcontractを満たすため、contractを強くしてもrepairを排除できない）。mutation測定が示すcontract弱点（後述）は別問題。

## 3. 修正可能な箇所の特定

| 層 | 修正可能性 | 評価 |
|---|---|---|
| mumei-core verifier | **修正不可・修正すべきでない** | repairされたbodyの検証成功は正しい動作。self-call 1件のみverifier側の論点（non-termination/no-opの識別不能）だが、heuristicなしに解決困難 |
| port generation（LLM） | 制御不能 | promptでrepairを禁じてもLLM behaviorは保証できない — deterministicな防御層にならない |
| **fidelity enforcement（portとsourceの意味論比較）** | **唯一の正直な防御層** | mumei-demoのfidelity acceptance gate（variant-aware lint: silent repair/missing operations/guard folding/self-call/success-flag rewrite検出 + replay + solver output comparison）が**既に全26件をprojectionから除外済み** |
| corpus固有 | 問題なし | reference portのcontrolは健全 |

**現状の重要事実**: committed RESULTS.mdのprojectionでは既にfalse acceptanceはゼロ（gateが12-13 candidate/runをblock）。「8件」はraw verifier acceptanceの数値で、gate通過後のconsumer-facing acceptanceではない。**Wave 1出口条件「8件→2件以下」の解釈が親判断に必要**:
- (a) raw verifier acceptanceを測るなら: silent repairは本質的にirreducibleで、gate検出精度の強化（lint検出をraw acceptance前に適用しbenchmark集計に反映）が実装方向
- (b) post-gate acceptanceを測るなら: 既にゼロで条件達成済み — ただしgateのadversarial robustnessは25-case adversarial corpusで部分的にしか検証されていない

self-call 1件（SOL03-D07）のみ唯一の検証gapで、mumei-core側の論点として分離可能。

## 4. mutation/adversarial corpus現状棚卸し

**両方とも既存**:
- **mutation control**: `scripts/run_mutation_control.py` + proofs/MUTATION.md + mutation.json。71 fixed reference portの341 first-order mutantsを不変contractで検証。**score 45% killed（187 mutants生存）** — これはcontract弱点の定量化で、LLM port false acceptanceとは別の大きなsurface（python 31%が最低、typescript 71%が最高）。contract強化の効果はこちらに出る
- **adversarial corpus**: proofs/adversarial/intent-fidelity-corpus.json（25 cases）。guard_folding/silent repair等のfailure mode別にreference/candidate body pairとexpected_findingsを持ち、fidelity lintの検出精度をpinする構造

## 推奨（親判断材料）

1. 出口条件の解釈確定が先決: raw acceptanceなら(b)の作業は既に不要で、(a)ならlint検出のbenchmark集計反映+検出精度強化が実装方向
2. lint detection強化の定量ベースにはadversarial corpus（25 cases）のFP/FN計測が先 — 検出器調整の効果測定なしに実装すべきでない
3. mutation score 45%はcontract弱点の独立した問題として追跡価値あり（ただしsilent repairには無力なので false acceptance 8件の直接対策ではない）
4. SOL03-D07のself-call受容はmumei-core側issue候補として分離
