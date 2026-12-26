# Lane D — practical-program field measurement (remeasurement)

**再計測: 2026-12-26 UTC。** [決定論的ベースライン](2026-12-26-lane-d-practical-field.md)と[前回の LLM アーム](2026-12-26-lane-d-llm-arm.md)と同じ、date-fns・Go・CPython の修正前後 6 組（12 変種）を調べた。[選定・採点手順](../../lane_d/README.md)と[マニフェスト](../../lane_d/manifest.json)は同じで、4 組のプロファイル外ケースも分母に含む。意図的に選んだ小規模なパイロットであり、母集団への推定や両アームの合算は行わない。

## 1. Real bugs detected by audit

| アーム | 既知バグ検出（前回 → 今回） | 修正版での当該バグの誤警報 | 採点不能（12 監査中） |
| --- | ---: | ---: | ---: |
| 決定論的 | **0/6 → 0/6**（内 0/2、外 0/4） | 0/6 → 0/6 | 0 → 0 |
| LLM | **0/6 → 0/6**（内 0/2、外 0/4） | 0/6 → 0/6 | 0 → 0 |

決定論的監査では、`formatweekday` の両変種で前回と同じく配列添字の境界に関する指摘が出た。修正版の当該指摘 1 件は既知のロケール幅バグとは別で、正誤は未判定。LLM アームでは、修正版の既知バグ以外の検証器裏付け付きコード指摘は前回も今回も 0 件。`verified`、`unverifiable`、`refuted` は監査が返す状態であり、採点対象のバグを検出したことを意味しない。

## 2. Automatically generated specification

| 指標 | 決定論的（前回 → 今回） | LLM（前回 → 今回） |
| --- | ---: | ---: |
| 監査時に仕様を抽出した変種 | 12/12 → 12/12 | 12/12 → 12/12 |
| 監査の対象関数の事前条件 / 事後条件（全件） | 14 / 12 → 14 / 12 | 16 / 32 → 21 / 38 |
| 監査の対象関数の事前条件 / 事後条件（非プレースホルダ） | **6 / 0 → 6 / 0** | **11 / 25 → 17 / 32** |
| 単独 `extract-spec` 失敗 | **12/12 → 0/12** | 0/12 → 0/12 |
| 単独 `extract-spec` の forge アトム / 事前条件 / 事後条件（全件） | 0 / 0 / 0 → 12 / 12 / 12 | 12 / 12 / 12 → 12 / 12 / 12 |
| 単独 `extract-spec` の非プレースホルダ事後条件 | 出力なし → **0/12 句** | **6/12 → 6/12 句** |

- [Agent #1782](https://github.com/mumei-lang/mumei-agent/pull/1782): 前回は LLM キー未設定で単独 `extract-spec` の 12 件すべてが失敗した。今回は同じくキーなしで全 12 件が成功し、対象関数ごとに 1 アトムを出力した。
- [Agent #1785](https://github.com/mumei-lang/mumei-agent/pull/1785): 決定論的推論の改善は含まれているが、今回の生 JSON では監査・単独抽出の双方で、対象 12 変種の事後条件は各 1 句、すべてリテラル `true`。監査の非プレースホルダ事前条件は `Binomial` のレシーバー非 null と `formatweekday` の添字境界の計 6 句で、事後条件ではない。
- #1785 の推論は単一の整数スカラー戻り値と限定された構文パターンを対象とする。下表の実入力はその範囲に収まらない。forge JSON の簡略化された `return_type: i64` は元の戻り値の型や推論の成立を示さない。生 JSON は各変種の推論分岐や拒否理由を記録していないため、下表は入力と実際の出力の照合であり、個々の内部経路の特定ではない。

| ケース / 対象関数 | プロファイル | 修正前後のソースにあるパターン | 決定論的の監査 / forge 事後条件（修正前・後とも） |
| --- | --- | --- | --- |
| `date-fns-days-to-weeks` / `daysToWeeks` | 内 | JS `number` の除算後、`Math.floor` または `Math.trunc` を呼ぶ | `true` / `true` |
| `go-div32` / `Div32` | 内 | 商と剰余の `uint32` 2 値返却。修正版はオーバーフロー時に `panic` | `true` / `true` |
| `go-binomial` / `Binomial` | 外 | `*big.Int` を返し、レシーバーを更新する多倍長演算とループを含む | `true` / `true` |
| `go-slices-clone` / `Clone` | 外 | ジェネリックなスライスを返す `append` と、修正版の nil 分岐 | `true` / `true` |
| `cpython-dedent` / `dedent` | 外 | 正規表現で空白や共通インデントを処理し、文字列を返す | `true` / `true` |
| `cpython-calendar` / `formatweekday` | 外 | ロケール別の名前テーブルから取得し、切り詰めと中央揃えを行う文字列処理 | `true` / `true` |

次表の監査状態は **今回の決定論的 / 前回 LLM → 今回 LLM**。残りの列は LLM の値（`→` は前回 → 今回）。決定論的の監査状態は前回と同じで、単独抽出は各行で失敗 → 成功、監査の非プレースホルダ事後条件は各行で 0 → 0。両アームで全行の対象バグ一致件数は 0。

| ケース | 変種 | 監査状態（決定論的 / LLM） | 監査の非プレースホルダ事後条件 | forge の非プレースホルダ事後条件 | 今回の監査トークン |
| --- | --- | --- | ---: | ---: | ---: |
| `date-fns-days-to-weeks` | buggy | verified / verified → verified | 1 → 3 | 1 → 1 | 5,778 |
| `date-fns-days-to-weeks` | fixed | verified / verified → verified | 4 → 3 | 1 → 1 | 5,454 |
| `go-div32` | buggy | verified / unverifiable → unverifiable | 0 → 0 | 0 → 0 | 5,887 |
| `go-div32` | fixed | verified / unverifiable → verified | 0 → 11 | 0 → 0 | 6,812 |
| `go-binomial` | buggy | verified / verified → verified | 5 → 3 | 1 → 1 | 6,361 |
| `go-binomial` | fixed | verified / verified → verified | 8 → 6 | 1 → 1 | 6,898 |
| `go-slices-clone` | buggy | verified / unverifiable → unverifiable | 0 → 0 | 0 → 0 | 5,740 |
| `go-slices-clone` | fixed | verified / verified → unverifiable | 7 → 0 | 0 → 0 | 5,742 |
| `cpython-dedent` | buggy | verified / verified → unverifiable | 0 → 6 | 1 → 1 | 6,473 |
| `cpython-dedent` | fixed | verified / unverifiable → unverifiable | 0 → 0 | 1 → 1 | 6,369 |
| `cpython-calendar` | buggy | refuted / refuted → refuted | 0 → 0 | 0 → 0 | 5,308 |
| `cpython-calendar` | fixed | refuted / refuted → refuted | 0 → 0 | 0 → 0 | 5,977 |

非プレースホルダは空とリテラル `true` を数えない構文上の指標で、仕様の正しさや対象バグの性質を捉えたことを意味しない。LLM で増えた監査の 7 句を特定の PR の効果とは断定できない。Agent とコンパイラの両リビジョンが変わり、同じモデル・温度 0 でもライブ出力は変わり得る。

## 3. Human editing

両アームとも前回から変更なし。プロファイル内の 2 組で共有した手書き契約は事前条件 2 句、事後条件 2 句、不変条件 0 句、自動抽出句の再利用 0 句。`daysToWeeks` の整数範囲とゼロ方向への丸め、および `Div32` の非ゼロ除数とオーバーフロー分岐をモデル化した投影では、バグ版 2/2 を反証、修正版 2/2 を証明した。実コード全体の証明ではない。プロファイル外の 4 組には手書き投影や編集時間の計測はない。

## 4. Verification time

| ステージ | 試行数（各アーム） | 決定論的・前回 (s) | 決定論的・今回 (s) | LLM・前回 (s) | LLM・今回 (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 監査（内部検証・起動を含む） | 12 | 16.684019 | 14.158598 | 225.479455 | 220.247722 |
| 単独 `extract-spec`（失敗・起動を含む） | 12 | 8.604241 | 9.673329 | 215.104830 | 215.576516 |
| 直接 `mumei verify`（自動モジュール） | 0 | 未計測 | 未計測 | 未計測 | 未計測 |
| 直接 `mumei verify`（手書き投影） | 4 | 0.390305 | 0.199622 | 0.334540 | 0.246021 |
| 合計 | 28 | 25.678565 | 24.031549 | 440.918825 | 436.070259 |

自動 `.mm` モジュールは、単独抽出が成功した場合も生成されなかった。時間は生 JSON に記録された各試行のプロセス経過時間の合計であり、事前確認は含まない。単発の測定であり、レイテンシ分布やソルバーの CPU 時間を示すものではない。

| LLM 監査の利用量 | 前回 | 今回 |
| --- | ---: | ---: |
| `llm_usage.calls > 0` の監査 | 12/12 | 12/12 |
| 無言フォールバック | 0 | 0 |
| 監査の呼び出し数 | 24 | 24（各 2） |
| 監査の入力 / 出力 / 合計トークン | 48,251 / 25,299 / 73,550 | 47,985 / 24,814 / **72,799** |

単独 `extract-spec` の利用量や価格は記録されない。上表に代表監査や HTTP preflight の利用量は含まない。

## Reproduce

下表は生 JSON の `toolchain.*_head`。今回は Ubuntu 22.04.5 LTS (x86_64)、Python 3.12.16、LLVM 17.0.6 を使用。Mumei は `develop` で再ビルドしたデバッグバイナリ（`mumei 0.7.7`）、Agent は `develop` を参照する既存の `.venv`。Agent の今回の HEAD は #1785 を取り込んだコミットで、祖先に #1782 の `95ecda86a599bdcb05d1f73b5cf9fbc4e31111fe` を含む。

| リポジトリ | 前回・決定論的 | 前回・LLM | 今回・両アーム |
| --- | --- | --- | --- |
| mumei-demo | `a82c1c68873746e97c7c0cfa9ff08b0dfc78b79f` | `c86c76392aa9f49d89be43c996ad08c6fbcdde62` | `c1e56dfc30df40581c15b038ae62c1d3bd457d1c` |
| mumei-agent | `44cd25fadeedf5c8900f9c1afd9a3a09369d4ec8` | `99180ca5cce22d4d01e1e24bf43b42d85c3f6970` | `c0d0e1970f6b51d2f408e8b672c6b5f877642216` |
| mumei | `4079c2cba78688253fef0f5d63042ade5d223752` | `10a8a3dd007bde4dd12bbe4ae8f5e39cb0bf9fda` | `acec18cbc4c973d76cd4b0a03f28ef46ba329af8` |

`mumei` のルートでビルドした。

```bash
LLVM_SYS_170_PREFIX=/usr/lib/llvm-17 LIBCLANG_PATH=/usr/lib/x86_64-linux-gnu cargo build --locked --bin mumei
```

`mumei-demo` のルートでバージョンを確認し、決定論的アームを実行した。ランナーが子プロセスの `LLM_API_KEY`・`OPENAI_API_KEY` を空にし、dotenv を無効化する。以下は実測時の出力先。再現時は新しい出力先に変更し、保存済みの証拠を上書きしない。

```bash
../mumei/target/debug/mumei --version
python3 scripts/run_lane_d_field_bench.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --mumei-agent-bin ../mumei-agent/.venv/bin/mumei-agent \
  --output docs/evidence/2026-12-26-lane-d-practical-field-remeasure/lane_d_results.json
```

LLM アームでは OpenRouter のキーを `LLM_API_KEY` として実行環境に注入した。代表監査は一時ディレクトリに `lane_d/cases/date-fns-days-to-weeks/fixed.ts` をコピーして、同じランナーの隔離環境と同じ設定で次のコマンドを実行した。標準出力 JSON をメモリで解析し、`llm_usage.calls = 2` と終了コード `0` を確認した。

```bash
LLM_BASE_URL=https://openrouter.ai/api/v1 LLM_MODEL=openai/gpt-6-luna \
  LLM_TEMPERATURE=0 MUMEI_SPEC_CACHE_DIR='' PYTHON_DOTENV_DISABLED=1 \
  OPENAI_API_KEY='' MUMEI_BIN=/home/ubuntu/repos/mumei/target/debug/mumei \
  /home/ubuntu/repos/mumei-agent/.venv/bin/mumei-agent \
    audit --code-file fixed.ts --language typescript --json
```

次に `mumei-demo` のルートで全件を実行した。内蔵の 1 completion preflight は HTTP `200`、互換性調整で省略した引数は 0 件、応答本文は 822 バイトだった。監査・抽出のコマンド単位タイムアウトは 180 秒、仕様キャッシュは無効。

```bash
python3 scripts/run_lane_d_field_bench.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --mumei-agent-bin ../mumei-agent/.venv/bin/mumei-agent \
  --output docs/evidence/2026-12-26-lane-d-practical-field-remeasure/lane_d_llm_results.json \
  --enable-llm-arm \
  --llm-model openai/gpt-6-luna \
  --llm-base-url https://openrouter.ai/api/v1 \
  --llm-temperature 0 \
  --llm-timeout 180 \
  --preflight-dir docs/evidence/2026-12-26-lane-d-practical-field-remeasure/preflight
```

## Raw artifact SHA-256 digest pins

| 生アーティファクト（リポジトリルートからの相対パス） | SHA-256 |
| --- | --- |
| [`docs/evidence/2026-12-26-lane-d-practical-field-remeasure/lane_d_results.json`](../evidence/2026-12-26-lane-d-practical-field-remeasure/lane_d_results.json) | `68ef65037d9d8a3ad44f51519c4cabd494ab937d3ceeaaa82932708389a4fac1` |
| [`docs/evidence/2026-12-26-lane-d-practical-field-remeasure/lane_d_llm_results.json`](../evidence/2026-12-26-lane-d-practical-field-remeasure/lane_d_llm_results.json) | `e49f923ebdccfc3a8780a8e0e5d1c68c39ad2ca73393ea36a34a53547289871f` |
| [`docs/evidence/2026-12-26-lane-d-practical-field-remeasure/llm_audit_preflight.json`](../evidence/2026-12-26-lane-d-practical-field-remeasure/llm_audit_preflight.json) | `96623daa83b6a03a807e1f64d56551b3728c336e80245011898e26b80eee5de8` |
| [`docs/evidence/2026-12-26-lane-d-practical-field-remeasure/preflight/metadata.json`](../evidence/2026-12-26-lane-d-practical-field-remeasure/preflight/metadata.json) | `46edfe85e8dddb4a1a9568587777819eee6a553b09e30ac72a499c3b7ed7e7be` |
| [`docs/evidence/2026-12-26-lane-d-practical-field-remeasure/preflight/response-body.bin`](../evidence/2026-12-26-lane-d-practical-field-remeasure/preflight/response-body.bin) | `1f0603b7605ddf77a1c9ddb337ff5882e668c630ae31ec0c20de79069b6a744a` |
| [`docs/evidence/2026-12-26-lane-d-practical-field/lane_d_results.json`](../evidence/2026-12-26-lane-d-practical-field/lane_d_results.json) | `4a2630395aadef2fc3a244ce53a81fa73495aa16ee7a84eced184aa2322d85a6` |
| [`docs/evidence/2026-12-26-lane-d-llm-arm/lane_d_llm_results.json`](../evidence/2026-12-26-lane-d-llm-arm/lane_d_llm_results.json) | `6c9a96d19da1af6e203d80b72e3828013e43ed338d942310623ac410df422676` |
