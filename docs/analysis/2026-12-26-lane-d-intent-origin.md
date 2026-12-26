# Lane D — 修正前ドキュメントを入力にした契約生成（intent origin）

**計測日: 2026-12-26 UTC。** [シグネチャ固定生成](2026-12-26-lane-d-signature-anchored.md)と
同じ設定（`--enable-llm-arm --llm-generate --anchor-signature`）に `--intent-origin` を加えて
1回で計測した。in-profile の4件それぞれについて、元のソースコードではなく、
**バグ修正より前のリビジョンの上流ドキュメント**だけから契約を生成し、手書きの
buggy/fixed projection に移植して検証した。コード由来の生成元も同じ実行で再計測した。
両者は別指標として並べ、合算スコアは作らない。

**ケース数が少なく統計的主張ではない。projection は手書き抽象化であり元コードそのものではない。**

## 目的

前回、buggy ソースから抽出した契約で buggy/fixed を識別できたのは **0/4** だった。
コードだけを入力にすると、どの挙動が意図でどれがバグかを区別する情報がない。
実装と独立した意図（修正前のドキュメント）を入力にすれば識別できるかを測る。

## 入力と隔離

- 意図の入力は [`lane_d/cases/<case>/intent.md`](../../lane_d/manifest.json)。上流ドキュメントの
  該当箇所を手を加えずに引用し、末尾に手書きの「Function to specify」（projection の
  引数と戻り値の意味だけを書いたもの）を付けた。この部分は修正内容を知る者が書いたため、
  リークの可能性がゼロではない。引数と戻り値の符号化以外は書いていない。
- 引用元のリビジョンは各ケースの `buggy_revision`（修正コミットの親）。引用元ファイルの
  SHA-256 は manifest の `intent.sources`、`intent.md` 自体の SHA-256 は結果 JSON の
  `intent_origin.rows[].intent_sha256` に記録した。
- 生成は `extract-spec --text-file intent.md --generate --target-signature <projection の署名>`。
  作業ディレクトリには `intent.md` だけを置き、buggy/fixed のソース、`.mm`、manifest は置かない。
  `--code-file` は渡さない。

## 事前の見込み（計測前に記録）

計測前に引用元を読み、修正後の挙動をドキュメントが指定しているかを次のように見込んだ。

| ケース | 修正前ドキュメントの記述 | 見込み |
| --- | --- | --- |
| `date-fns-days-to-weeks` | 「It uses floor rounding」。修正コミットでこの記述も「trunc」に変わった | バグの挙動を仕様にする |
| `go-div32` | `hi >= y` のとき「the behavior is undefined」 | overflow の報告を要求しない |
| `go-binomial` | 「the binomial coefficient C(n, k)」 | 数学的定義（k < 0 で 0）をとれば識別する |
| `cpython-calendar` | 「指定幅に整形した曜日名」。正式名と略称の選択規則はない | 選択規則を指定しない |

## 設定と事前確認

- OpenRouter（`https://openrouter.ai/api/v1`）、`openai/gpt-6-luna`、温度 `0.0`、
  コマンドごとのタイムアウト `180 s`、仕様キャッシュ無効。1-completion preflight は
  HTTP `200`、`ok: true`、`compatibility_dropped: []`。
- Mumei [`7fa275d6`](https://github.com/mumei-lang/mumei/commit/7fa275d6ccf3c95e19040b06448feb802d3139ac)、
  mumei-agent [`a6e3a838`](https://github.com/mumei-lang/mumei-agent/commit/a6e3a838b369135ec6de75ae05b92d6b08cae5a1)、
  Python `3.12.16`。
- 監査の `llm_usage.calls` は全 **12/12** バリアントで計 **24**、silent fallback は **0**。
  監査のトークン数は合計 **71,454**（監査のみのカウンター。`extract-spec --generate` は含まない）。
- 生成時間: コード由来 12 バリアントで **281.96 s**、intent 由来 4 件で **55.26 s**。
- アーティファクト44ファイルを設定済みキーとの完全一致および既知の資格情報パターンで
  走査し、該当は **0**。

## intent 由来の結果（分母: 4件）

表内の検証結果はすべて **buggy / fixed** の順。

| ケース | .mm 生成 | 署名一致 | 移植可 | 移植後 buggy / fixed | 分類 | 見込みとの比較 |
| --- | --- | --- | --- | --- | --- | --- |
| `date-fns-days-to-weeks` | Yes | Yes | Yes | proven / refuted | `overstrict`（逆転） | 一致。`ensures: 7 * result <= days && days < 7 * result + 7` は床方向の丸めで、ドキュメントどおりバグの挙動を指定した |
| `go-div32` | Yes | Yes | Yes | refuted / refuted | `overstrict` | 不一致。「hi must be < y」から `hi >= y => result == 1` を導いた。ただし `requires` が `y >= 0` で除数ゼロを含み、fixed（`y == 0` で 0）が `y == 0` でのみ反証される |
| `go-binomial` | Yes | Yes | Yes | refuted / proven | `discriminates` | 一致。`(k < 0 \|\| k > n) => result == 0` を導いた |
| `cpython-calendar` | Yes | Yes | Yes | proven / refuted | `overstrict`（逆転） | 不一致。`width >= 9 => result == 1` と、buggy 版の定数 9 をそのまま閾値にした。9 は `intent.md` に現れない |

- 生成・署名一致・移植は **4/4**。識別は **1/4**（`go-binomial`）。
- 分類内訳: `discriminates` **1**、`overstrict` **3**、`vacuous_or_weak` **0**、`inconclusive` **0**。
- 「逆転」は `overstrict` のうち buggy proven / fixed refuted の組で、契約がバグの挙動を
  指定したことを表す。既存の分類は変えず、表の補足として付けた。**2/4** が該当する。
- `go-div32` の反証が `y == 0` だけで起きることは、移植後のモジュールの契約と本体から
  導いた推論で、反例の記録ではない。
- `cpython-calendar` の 9 は入力にない値で、モデルが CPython の実装を事前に知っていた
  可能性がある（推測であり確認していない）。

## 同じ実行でのコード由来の結果（分母: 4件、生成元: 8バリアント）

| ケース | 生成元 | 移植後 buggy / fixed | 分類 |
| --- | --- | --- | --- |
| `date-fns-days-to-weeks` | buggy | proven / refuted | `overstrict`（逆転） |
| `date-fns-days-to-weeks` | fixed | refuted / proven | `discriminates` |
| `go-div32` | buggy | proven / proven | `vacuous_or_weak` |
| `go-div32` | fixed | proven / proven | `vacuous_or_weak` |
| `go-binomial` | buggy | proven / proven | `vacuous_or_weak` |
| `go-binomial` | fixed | refuted / proven | `discriminates` |
| `cpython-calendar` | buggy | proven / proven | `vacuous_or_weak` |
| `cpython-calendar` | fixed | proven / proven | `vacuous_or_weak` |

- 生成・署名一致・移植は **8/8**。識別は **2/8**（buggy 由来 **0/4**、fixed 由来 **2/4**）。
- 分類内訳: `discriminates` **2**、`vacuous_or_weak` **5**、`overstrict` **1**、`inconclusive` **0**。
  前回は `vacuous_or_weak` 4・`overstrict` 2 で、`go-div32` の buggy 由来が変わった（温度 0 でも再現しない）。
- 手書き契約は **4/4** で buggy refuted / fixed proven。

## 比較（合算しない）

| 指標 | buggy ソース由来 | 修正前ドキュメント由来 | fixed ソース由来（参考） |
| --- | --- | --- | --- |
| 識別 | 0/4 | 1/4 | 2/4 |
| バグの挙動を指定（逆転） | 1/4 | 2/4 | 0/4 |
| 弱い（両方 proven） | 3/4 | 0/4 | 2/4 |

- fixed ソース由来は修正後の情報を使うため、バグ検出の手段ではなく上限の参考値。
- 修正前ドキュメント由来は、弱い契約を出さなかった（0/4）。一方で、ドキュメントがバグの
  挙動を書いている、または何も書いていない場合は、バグの挙動を指定した（2/4）。

## 解釈

- 4件中3件は、修正前のドキュメントが修正後の挙動を指定していなかった。`date-fns` は
  バグの挙動をドキュメントに書き、`go-div32` は未定義とし、`cpython-calendar` は選択規則を
  書いていなかった。これらは実装ミスというより、修正と同時に仕様が変わった、または
  明確になった例だった。
- 意図を入力にしても、事前に意図が書かれていなければ識別できない。この限界はコードを
  入力にするかどうかとは別で、自動抽出だけでは越えられない。
- 意図が書かれていた `go-binomial`（数学的な定義）では、ドキュメント由来の契約が識別した。
  buggy ソース由来の契約は同じケースで両方 proven だった。

## 別指標（全6件、12バリアント）

- **新規 .mm の生成と直接検証:** コード由来 **12/12** が生成され、すべて `proven`。
  LLM が新しく書いた実装が自身の仕様を満たすという意味で、元コードの正しさは示さない。
- **元ソースの監査:** ピン留めした欠陥への一致 **0/6**、fixed の対象欠陥への誤報 **0/6**。

## Raw artifact SHA-256 digest pins

今回の raw artifact **43ファイル**をすべて記載した。
[`SHA256SUMS`](../evidence/2026-12-26-lane-d-intent-origin/SHA256SUMS) は同じファイル集合を対象とする検証用索引で、
raw artifact には含めない。

| Raw artifact (relative to repository root) | SHA-256 |
| --- | --- |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-calendar/buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-calendar/buggy.mm) | `f469dcce5dcb3380fd6d2ddba4680f9540e1424ff87a4965552ef8b4c0901d18` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-calendar/fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-calendar/fixed.mm) | `3ff4ae5a19c73e17ad0852402d157382ca4bdfdde230b77b990a4cdccaa2b980` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-calendar/intent.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-calendar/intent.mm) | `a809b79b3c94b859a69dc885152c5e50a4b72cbb081979c7689b5c61973fc2af` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-dedent/buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-dedent/buggy.mm) | `f09523b12ed2a9f1c7d32bc697a4573294a21379fa8c0d2210c662285f0280b6` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-dedent/fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/cpython-dedent/fixed.mm) | `f09523b12ed2a9f1c7d32bc697a4573294a21379fa8c0d2210c662285f0280b6` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/date-fns-days-to-weeks/buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/date-fns-days-to-weeks/buggy.mm) | `eb08feab677d027636cc8b011c681813dc571c1acb97f36d8361d72429c3b73e` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/date-fns-days-to-weeks/fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/date-fns-days-to-weeks/fixed.mm) | `ab891c4ec9aa42f3f1e6420ad2717974fddc4f2e81937ed13f924a474a8373e3` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/date-fns-days-to-weeks/intent.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/date-fns-days-to-weeks/intent.mm) | `f85016e341d771cb183ae8c828d0d09942907d8707dbf238f4cfe084a08dbf0a` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-binomial/buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-binomial/buggy.mm) | `908b9bb2522d167b556737bd0d452f57b7113a26ffa463e433a4307e8ca0ce02` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-binomial/fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-binomial/fixed.mm) | `833b1462f1ed231ebcb1e9e04f74323e871abb37567c75e4b90f9f9fd6c849a6` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-binomial/intent.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-binomial/intent.mm) | `09636aa1692d6ed19fb942af5c3a62fc604b2e081c27e281a9edafdc0aa90d2d` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-div32/buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-div32/buggy.mm) | `a8898362b9338bfc3ad8c33d859c5b70e6221ec9496376d813cde7d146f9c1da` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-div32/fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-div32/fixed.mm) | `e4b9b1345039ff96aa010cb3b50bd90bab9038ed7fe7d194c79c39896c174d00` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-div32/intent.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-div32/intent.mm) | `d42d410069eaacba30d3eaaaee36dec8f9cf22807ccade412981d75a98a2b7a7` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-slices-clone/buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-slices-clone/buggy.mm) | `d581162bc35d9311574af0c059e258d6df9e488a50dc143fdd4485f0ab4dd419` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-slices-clone/fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/generated/go-slices-clone/fixed.mm) | `d581162bc35d9311574af0c059e258d6df9e488a50dc143fdd4485f0ab4dd419` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_buggy_onto_buggy.mm) | `e47e223fdbba40596d70902a219e7dd0946185d4ebc24126c92649a9cb168eba` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_buggy_onto_fixed.mm) | `a175e9cd590df452c864a428d2d480f79c53f85727020be82d89f684b37e538b` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_fixed_onto_buggy.mm) | `e47e223fdbba40596d70902a219e7dd0946185d4ebc24126c92649a9cb168eba` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_fixed_onto_fixed.mm) | `a175e9cd590df452c864a428d2d480f79c53f85727020be82d89f684b37e538b` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_intent_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_intent_onto_buggy.mm) | `897534a103385f186ab5d55070561187fb9a2fe8d872a2ba3962c6edaf78cfbc` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_intent_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/cpython-calendar/from_intent_onto_fixed.mm) | `5795088788b48d5431436c80cd140c63693366ac2043603ff12dbc7aff8f44c9` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_buggy.mm) | `d3d329761d7c14e50131fc54302ee44d2fb1b8b351a2215f48b2fb2f77440caf` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_buggy_onto_fixed.mm) | `f618ce26d938354807794eaac448f3e2343622e28a4e7460ca9e6b681bfac0d5` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_buggy.mm) | `71cac4a43f69c3d0189e132dc5f2e01138adaf93545060a69e7c4693cd84d5d9` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_fixed_onto_fixed.mm) | `d61cb2fb072a084e9fce01798dbfdb0c14eba18821321ce60e5d9ed428ab85f8` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_intent_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_intent_onto_buggy.mm) | `e6bee4f0498a951fe3c498cc99efd4ace76bfcbc3f1068b62bee329b46666f29` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_intent_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/date-fns-days-to-weeks/from_intent_onto_fixed.mm) | `8b94011fd35f313da92bed381dd4a47e7b58ed5e087487b253a44169db2857e6` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_buggy_onto_buggy.mm) | `4fd109faac5047e6bf25e6599058493a2657fa14953bbbc03f5798348e747565` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_buggy_onto_fixed.mm) | `d4f08ffae2463fa176eb22b05c614a01883b99c4fcdaf40926a963619c9fb262` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_fixed_onto_buggy.mm) | `d3dc59892ec7ffb9b96cf545e9431d11d775bc93807a16548dcb0eb7250e9ea7` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_fixed_onto_fixed.mm) | `feff0fcd55f1a38f085b620c223cb8cdd128e4bb85344617591399236be4f99f` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_intent_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_intent_onto_buggy.mm) | `1ce25cbf78b45f4ad7d8a7e0fad4fc257f5901631cc6037991a33d5d28d7f1a2` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_intent_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-binomial/from_intent_onto_fixed.mm) | `4d6666e52bd0d4b5c77018f763d18b4c83386f9938395e4a18327733499a8236` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_buggy_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_buggy_onto_buggy.mm) | `c0e5b72cb7a2dac00a810da28ab01eb6f8e90d8aaa8fbaab5adf33674cc44889` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_buggy_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_buggy_onto_fixed.mm) | `8669f101ce2393edb3c960a5fe3e58b94814fd288d6fe71925c6bd79be8e0724` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_fixed_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_fixed_onto_buggy.mm) | `c0e5b72cb7a2dac00a810da28ab01eb6f8e90d8aaa8fbaab5adf33674cc44889` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_fixed_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_fixed_onto_fixed.mm) | `8669f101ce2393edb3c960a5fe3e58b94814fd288d6fe71925c6bd79be8e0724` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_intent_onto_buggy.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_intent_onto_buggy.mm) | `ae27aa4280d1f8a1876cc025b9a86cf00989cae18c37a333a0c8f34e2cabc708` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_intent_onto_fixed.mm`](../evidence/2026-12-26-lane-d-intent-origin/auto-mm/transplanted/go-div32/from_intent_onto_fixed.mm) | `f7e8aee3ac35180242af134e93a03f571358ee2ceec858e5b883d74e58f59068` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/lane-d-intent-origin.json`](../evidence/2026-12-26-lane-d-intent-origin/lane-d-intent-origin.json) | `0e84d1bbe25eff66882262ee07cd11e8e21b3f9a4c3ec187b51567ad6c28d6c9` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/preflight/metadata.json`](../evidence/2026-12-26-lane-d-intent-origin/preflight/metadata.json) | `25279a1aaab8381309417c1803c150fab5b2b666e085652c9f1b0ec9993e354b` |
| [`docs/evidence/2026-12-26-lane-d-intent-origin/preflight/response-body.bin`](../evidence/2026-12-26-lane-d-intent-origin/preflight/response-body.bin) | `7b899fe5b3814dc003fd774f70beaf934825f96569d0e49211f6deea5cfd60c9` |
