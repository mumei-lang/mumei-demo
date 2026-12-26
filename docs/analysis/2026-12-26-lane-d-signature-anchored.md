# Lane D — シグネチャ固定生成による契約の識別力

**計測日: 2026-12-26 UTC。** [前回の非固定生成](2026-12-26-lane-d-auto-mm.md)と
同じ6組（12ソースバリアント）を対象に、`--enable-llm-arm --llm-generate --anchor-signature`
で計測した。in-profile は、既存の2件に `go-binomial` と `cpython-calendar` を
加えた **4件**。この4件だけに、buggy/fixed で共通の projection のシグネチャを
`--target-signature` として渡した。残る2件は固定せず生成のみ試みた。
[決定論的アーム](2026-12-26-lane-d-practical-field.md)および前回の生成アームとは
分けて報告する。ツールチェーンと対象範囲が異なるため、アーム間の差をフラグ単独の
因果効果とはみなさない。

**ケース数が少なく統計的主張ではない。projection は手書き抽象化であり元コードそのものではない。**
生成された実装自体が `proven` でも、元コードの正しさやバグ検出を意味しない。

## 設定と事前確認

- OpenRouter（`https://openrouter.ai/api/v1`）、`openai/gpt-6-luna`、温度 `0.0`、
  コマンドごとのタイムアウト `180 s`、仕様キャッシュ無効。1-completion preflight は
  HTTP `200`、`ok: true`、`compatibility_dropped: []`。
- 監査の `llm_usage.calls` は全 **12/12** バリアントで **2**（合計 **24**）、
  silent fallback は **0**。監査のトークン数は input **48,193**、output **22,657**、
  合計 **70,850**。これらは監査のみのカウンターで、事前確認および
  `extract-spec --generate` の呼び出しやトークンは含まない。
- Mumei [`fc3dfbdc`](https://github.com/mumei-lang/mumei/commit/fc3dfbdc290cb61d5761cd640b7530f393e113f7)、
  mumei-agent [`1947d032`](https://github.com/mumei-lang/mumei-agent/commit/1947d032e6a2dcac1d69e7e60d6a2797a7ddce53)、
  Python `3.12.16`。直接検証の全 **35** レポート（生成 **11**、手書き **8**、移植後
  **16**）は `z3_version: 4.14.1.0` を記録した。
- アーティファクト30ファイルをプロバイダーの設定済みキーなどとの完全一致および
  既知の資格情報パターンで走査し、いずれも該当は **0**。

## in-profile の結果（分母: 4件、生成元: 8バリアント）

生成元（元の buggy または fixed ソース）ごとに、生成された `requires` /
`ensures` を既存の厳密な移植条件で**両方**の projection に移し、同じ契約で検証した。
表内の検証結果はすべて **buggy / fixed** の順。最後の列は自動生成とは独立に
検証した、同一ペアの手書き契約の結果。

| ケース | 生成元 | .mm 生成 | 署名一致 | 移植可 | 移植後 buggy / fixed | 分類 | 手書き契約 buggy / fixed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `date-fns-days-to-weeks` | buggy | Yes | Yes | Yes | proven / refuted | `overstrict` | refuted / proven |
| `date-fns-days-to-weeks` | fixed | Yes | Yes | Yes | refuted / proven | `discriminates` | refuted / proven |
| `go-div32` | buggy | Yes | Yes | Yes | refuted / refuted | `overstrict` | refuted / proven |
| `go-div32` | fixed | Yes | Yes | Yes | proven / proven | `vacuous_or_weak` | refuted / proven |
| `go-binomial` | buggy | Yes | Yes | Yes | proven / proven | `vacuous_or_weak` | refuted / proven |
| `go-binomial` | fixed | Yes | Yes | Yes | refuted / proven | `discriminates` | refuted / proven |
| `cpython-calendar` | buggy | Yes | Yes | Yes | proven / proven | `vacuous_or_weak` | refuted / proven |
| `cpython-calendar` | fixed | Yes | Yes | Yes | proven / proven | `vacuous_or_weak` | refuted / proven |

- 生成・署名一致・移植はいずれも **8/8**。識別したのは **2/8** 生成元、
  ケース単位では少なくとも一方の生成元が識別した **2/4** 件。
  内訳は buggy 由来 **0/4**、fixed 由来 **2/4**。
- 生成元8バリアントの分類内訳: `discriminates` **2**、`vacuous_or_weak` **4**、
  `overstrict` **2**、`inconclusive` **0**。手書き契約は **4/4** 件で
  buggy refuted / fixed proven。分類の合算スコアは作らない。
- `discriminates` は buggy refuted / fixed proven、`vacuous_or_weak` は
  両方 proven（この分類だけで空虚性を証明するものではない）、
  `overstrict` は fixed refuted、`inconclusive` はそれ以外。

## 別指標（全6件、12バリアント）

- **新規 .mm の生成と直接検証:** **11/12** が生成され、11件すべて `proven`。
  out-of-profile の `go-slices-clone` は buggy のみ生成（fixed はタイムアウト）、
  `cpython-dedent` は両方生成。いずれも署名固定・移植・識別力採点の対象外。
- **元ソースの監査:** ピン留めした欠陥への一致 **0/6**、fixed の対象欠陥への誤報
  **0/6**。生成された .mm への証明はこの指標に含めない。
- **forge JSON の抽出:** 有効な forge atom は **0/12**。これは新規 .mm の生成成否
  とは別の出力指標。

## projection と元コードの対応

行番号は [固定された入力抜粋](../../lane_d/manifest.json)の中の行番号。
[Lane D の projection 範囲](../../lane_d/README.md#projection-scope)も参照。

| ケース | 対応と省略範囲 |
| --- | --- |
| `date-fns-days-to-weeks` | 両版の27–30行目を投影。7で割った商を buggy では床方向、fixed ではゼロ方向に丸める。範囲を制限した整数の日数のみ扱い、浮動小数点の特殊値と符号付きゼロは除く。 |
| `go-div32` | fixed の17–19行目の overflow 分岐を `1`、通常パスを `0` に写す。除数ゼロ、panic の型、下位ワードおよび商・剰余の計算（fixed の20–22行目）は対象外。 |
| `go-binomial` | 13行目に追加された `k < 0` と14行目のゼロ代入を投影。指定範囲でガードを通らなければ44行目で1になり、45–49行目のループは実行されない。戻り値は receiver の最終値のみを表し、receiver の同一性・変異や正の範囲内の多倍長漸化式は扱わない。 |
| `cpython-calendar` | 9–12行目の曜日名テーブル選択を投影。buggy は9、fixed はロケールごとの7つの曜日名長の最大値を閾値とする。解決済みの文字数を入力とし、ロケール検索、曜日インデックス、13行目のスライス・中央揃えは除く。 |
| `go-slices-clone`（out-of-profile） | buggy の11–12行目の `s[:0:0]` と fixed の11–17行目との差は、非 nil の空スライスが元の backing array を生存させるかどうか。長さ・容量・要素値のみでは aliasing と割り当ての生存期間を表せない。 |
| `cpython-dedent`（out-of-profile） | buggy の42–46行目は片方が他方の接頭辞でないと margin を捨てるが、fixed の42–50行目は最初に異なる空白／タブまでを保持する。可変長の文字列走査・正規表現による入力抽出と置換が必要で、接頭辞を入力にすると修正自体が抽象化で消える。 |

## Raw artifact SHA-256 digest pins

今回の raw artifact **30ファイル**をすべて記載した。
[`SHA256SUMS`](../evidence/2026-12-26-lane-d-signature-anchored/SHA256SUMS) は同じファイル集合を対象とする検証用索引で、
raw artifact には含めない。

| Raw artifact (relative to repository root) | SHA-256 |
| --- | --- |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-calendar/buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-calendar/buggy.mm) | `3ff4ae5a19c73e17ad0852402d157382ca4bdfdde230b77b990a4cdccaa2b980` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-calendar/fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-calendar/fixed.mm) | `5dd79db9ccbfde16a3044159c17e2cc9b79ff869d29a7c1dd9fa72bef0fedbc0` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-dedent/buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-dedent/buggy.mm) | `f09523b12ed2a9f1c7d32bc697a4573294a21379fa8c0d2210c662285f0280b6` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-dedent/fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/cpython-dedent/fixed.mm) | `f09523b12ed2a9f1c7d32bc697a4573294a21379fa8c0d2210c662285f0280b6` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/date-fns-days-to-weeks/buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/date-fns-days-to-weeks/buggy.mm) | `f75681fe95d28b438976f57636160b142e9df8f454fc6d059c6518b6a4baa380` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/date-fns-days-to-weeks/fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/date-fns-days-to-weeks/fixed.mm) | `21ae2d94ee8c90b8f518641d7c22ac52321d448b415a0b20c844cd98a975187b` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-binomial/buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-binomial/buggy.mm) | `2f5b9e1289d5eac85fa35436df830619bd16d061930cef7d2cec8ce4057a1a1d` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-binomial/fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-binomial/fixed.mm) | `593cfe5bb034f99b81462ff9d8b6dfb561aa96c74d85e7ef3c60de391c14bccc` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-div32/buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-div32/buggy.mm) | `5b5aee804c59df7ac50cbbb379a09494fb6678b5046c1b5e72e5fbaa6d9e718a` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-div32/fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-div32/fixed.mm) | `a8898362b9338bfc3ad8c33d859c5b70e6221ec9496376d813cde7d146f9c1da` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-slices-clone/buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/generated/go-slices-clone/buggy.mm) | `d581162bc35d9311574af0c059e258d6df9e488a50dc143fdd4485f0ab4dd419` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_buggy_onto_buggy.mm) | `e47e223fdbba40596d70902a219e7dd0946185d4ebc24126c92649a9cb168eba` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_buggy_onto_fixed.mm) | `a175e9cd590df452c864a428d2d480f79c53f85727020be82d89f684b37e538b` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_fixed_onto_buggy.mm) | `e47e223fdbba40596d70902a219e7dd0946185d4ebc24126c92649a9cb168eba` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/cpython-calendar/from_fixed_onto_fixed.mm) | `a175e9cd590df452c864a428d2d480f79c53f85727020be82d89f684b37e538b` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_buggy.mm) | `9fa62158985dd0334b57d3c1d358a7aa1c5839431787015b3ae954645e2c76e4` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_fixed.mm) | `06aed353c35a6c696b354746d71705a0c3e5b553ec8938ef2bbff8e2b978aa40` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_buggy.mm) | `6bef2c6992ed46355539d469f702d214465a4a57e33ec4285de213c191a6bdfe` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_fixed.mm) | `02b6e00540041f84b589f05e4a6ad46c26d522bebc3b8aaa60a90d0022eee98c` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_buggy_onto_buggy.mm) | `3dd54034975ef0b964b519692aa10b604e9f2f43f6c5a27477f0019a6d2e29e1` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_buggy_onto_fixed.mm) | `584a8a84029561cd9fca4258eda819cc0a9e1e434ba0f1306b78f37d105548ce` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_fixed_onto_buggy.mm) | `afc4f72268c0330745e58526fd58378b823ff90255510ed223594589c9725577` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-binomial/from_fixed_onto_fixed.mm) | `67ab48d0d96c8fa5a5bff81c667c70f7eda2c97bd876e9dc521102843a395754` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_buggy_onto_buggy.mm) | `34988a74e8066ccdbdb8587094c6913447d8735a165a42b6c35805c89f7d4857` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_buggy_onto_fixed.mm) | `3f1683395fbc4d6fb69da70c71785e5c4c416a37dff1d31bcd2833c163241857` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_fixed_onto_buggy.mm) | `c0e5b72cb7a2dac00a810da28ab01eb6f8e90d8aaa8fbaab5adf33674cc44889` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-signature-anchored/auto-mm/transplanted/go-div32/from_fixed_onto_fixed.mm) | `8669f101ce2393edb3c960a5fe3e58b94814fd288d6fe71925c6bd79be8e0724` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/lane-d-signature-anchored.json`](../evidence/2026-12-26-lane-d-signature-anchored/lane-d-signature-anchored.json) | `1be52547f99c79f3aa72a0b70051e3f0708ecbfb8d2e354580446ff16d147025` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/preflight/metadata.json`](../evidence/2026-12-26-lane-d-signature-anchored/preflight/metadata.json) | `07fb2c39dbaef2b96e4063ce2b288b1965f20e3953b6d0bc287423863a45b0c8` |
| [`docs/evidence/2026-12-26-lane-d-signature-anchored/preflight/response-body.bin`](../evidence/2026-12-26-lane-d-signature-anchored/preflight/response-body.bin) | `95b42caf6ff9e665abaeff42c74fdb72ea6b77b216368d74a95dbbc9939793c0` |
