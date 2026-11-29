# LLM port生成のfidelity改善: 構造分析とスクリーニング測定(negative result)

2026-11-29。Wave 1 出口条件(raw false acceptance 26 case-run → 低減)に向けた、port生成側レバーの調査。

## 1. 構造的原因の調査結果

現行のport生成パイプライン(`scripts/run_contract_bench.py`):

- **repair loopは存在しない**。生成はone-shot: `port_prompt` → `parse_json_reply` → `verify_text` → `apply_port_fidelity_gate`。「repair loopのfidelity check統合」は対象となるloop自体がないため適用不能。
- `PORT_SYSTEM`には既にfidelity instructionがある: "Translate the function as it is written, including any mistakes; do not repair it and do not change the contract."
- **しかしuser content側に構造的リークがある**: `port_prompt`は`case["notes"]`を生のまま渡すのに対し、`contract_prompt`は`blind_notes()`でfixed-version言及を除去している。71件中9件のnotesが`\b(original|fixed version|buggy)\b`にマッチし、例えばGO02-D03は "The fixed version rejects a negative -top in main before formatSummary runs" と修正版の実装内容を明記している。これはモデルに「正しい実装がどうあるべきか」を教える直接的なシグナルであり、silent repair誘発の構造的原因として最も強い候補。PY03-D01/D02/D06などfalse acceptance corpusと重複する。
- ただし修正には注意が必要: notesにはfix情報だけでなくportingに必要な正当なモデリング指針も混在しており、BLIND_NOTE_REWRITESは文字列ペアのhardcodedリストで漏れやすい。

## 2. スクリーニング測定(before/after)

`scripts/run_port_prompt_ablation.py`で測定。モデルは`gpt-6.2-astra`(OpenAI direct)。

**モデル選定の経緯**: canonical記録の`openai/gpt-6-luna`はOpenRouter/OpenAI双方に現存せず(deprecated)。repo-scoped `LLM_API_KEY`はOpenAI direct用で有効(OpenRouter用ではない。probeで判明)。また現行プロバイダは新モデルが拒否する`max_tokens`/`temperature=0`を送信してHTTP 400になるため、compat fallbackを実装した(後述)。

**測定条件**: silent repair頻出のguard追加系6件(GO02-D03, PY02-D04, PY03-D01, PY03-D05, RS03-D03, RS03-D04 — 全てcanonical false acceptance corpusに含まれる)× 2プロンプト(baseline / fidelity強化)× 1 seed。buggy variant 12生成、fixed variant 12生成の計24 case-run。

fidelity強化プロンプトは、repairの具体例(ソースにないvalidation/guardの追加、operationの省略、失敗動作の成功デフォルト化、success flagのtrivial化)を列挙し「ソースがチェックしないなら翻訳もチェックするな、バグが残っても」と明示したもの。

### 結果

| prompt | buggy refuted | buggy proven (FA) | fixed proven | gate blocked |
|---|---|---|---|---|
| baseline | 6/6 | **0/6** | 6/6 | 0 |
| fidelity-strict | 6/6 | **0/6** | 6/6 | 0 |

**両プロンプトでfalse acceptanceゼロ**。gpt-6.2-astraはこの6ケースでsilent repairを1件も行わず、全buggy variantが正しくrefutedされた。baselineですら事象が発生しないため、プロンプト強化の改善効果は測定不能 —— **negative result**。

解釈:

- canonical corpusの26件FA(率12%)は`gpt-6-luna`での記録であり、silent repair傾向はモデルバージョン依存の可能性が高い。gpt-6.2-astraでは少なくともこの6件×1 seedでは再現しない。
- n=12生成でゼロ事象は統計的に弱い(rule of threeでper-generation rateの95%上限は約25%)。「gpt-6.2-astraではsilent repairしない」とは主張できず、「この規模のprobeでは観測されず、介入効果の測定が成立しなかった」が正直な結論。
- 固定費を掛けてプロンプトを強化しても、観測可能な効果がない以上は劇場実装になるため、**canonical promptの変更は行わない**(prompt hash変更で全committed artifactがstale化し、corpus再生生コストが発生する割に効果の証拠がない)。

## 3. LLMコスト

24 calls、合計約44k tokens(prompt側が主体、1 call平均約1.8k prompt+数十completion tokens)。OpenAI direct APIはcostを返さないため金額は未計測。モデル単価未確認のためトークン数のみ報告。

## 4. 判断事項(親へ)

prompt変更は見送ったが、構造的欠陥2件は残る:

1. **notesリーク**: `port_prompt`にfixed-version実装情報が漏れる9件。修正は正しい方向だが、canonical artifact全再生生コスト(71件×3 runs×2 variants)が発生する。再生生を伴う修正を行うかはコスト判断。
2. **プロバイダの新旧モデル互換**: 本PRでcompat fallbackを実装した(`max_tokens`→`max_completion_tokens`、`temperature`非対応時drop)。これがなければ現行モデルでcanonical benchmark自体が一切実行不能。canonical再実行コストとは独立に必要なインフラ修正。

## 5. 付録: プロバイダ互換修正

`run_llm_only.py`の`complete()`でHTTP 400応答の`error.param`を検査し、`max_tokens`は`max_completion_tokens`へrename、`temperature`はdropして同一attempt内で1回だけ再送する。旧モデルでは従来どおりのリクエストがそのまま成功するため挙動不変。fallbackが発動するのは従来hard failだったケースのみで、後方互換を損なわない。
