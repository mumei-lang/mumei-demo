# 契約識別力の実測：Go / Rust の固定スカラーペア

2027-01-02 UTC。Go の既存参照フローを再計測し、そのフローに含まれない
Rust の合成ペア 3 組で、同じ種類の対照を計測した。対象は副作用のない
`i64` 入力・`bool` 出力の判定のみ。実装と検証に先立って意図と許否の例を定めた。
Rust 側は実験用の意図であり、外部の業務要件や第三者の承認ではない。

[lane_d](../../lane_d/README.md) では、公開 OSS の修正前後の出典・版・意図を
マニフェストで固定し、監査による検出と手書き投影による検証を分けている。
今回はその区別を踏襲するが、合成ペアは Lane D の採択条件を満たさないため、
コーパスや集計の分母には加えていない。「held-out」は既存の Go 参照例と
Lane D の外にあるという意味であり、盲検や未観測データでの性能推定ではない。

## 実行環境

- Linux x86-64（Ubuntu 22.04.5、glibc 2.35）。
- `../mumei/target/debug/mumei`（`mumei 0.7.8`、debug ビルド）を使用。
  証明書が記録するビルドコミットは `0ccb63db88db20fdec8f56ebff295fa09b607395`。
  バイナリの SHA-256 は `adab4cde569d01ab3683ff3efcdae869ba394a4d0fc4895a638eba63b5fb9e1e`。
  測定時の隣接 Core チェックアウトの HEAD
  `66fbf785f8d6f0fe8b5c35c94c016b71155e0564` はビルドコミットとは異なる。
- `LD_LIBRARY_PATH=/opt/z3-4.14.1/lib`。同じ設定の `ldd` で
  `libz3.so.4 => /opt/z3-4.14.1/lib/libz3.so.4` を確認した。
  Go の証明書と producer／consumer の証明書メタデータ、Rust の 3 証明書は
  `z3_version: 4.14.1` を記録する。検証 JSON では同じバージョンを `4.14.1.0` と表記する。
- Go 抽出は `../mumei-agent/.venv/bin/python`（mumei-agent 0.1.0、
  チェックアウト `b5c27523a05c8cd758d09012941325346a328dbf`）で実行。
  LLM は未使用。Rust は抽出せず、手書きの投影を直接検証した。

## Go：既存 `mayDebit` の再計測

[既存フロー](2026-12-26-reference-flow.md)をそのまま実行した。
producer は Go から決定論的に契約候補を抽出し、手書き投影に載せる。
生成候補は `ensures: true`。[事前の引落方針](../../scenarios/reference_flow/intent.md)に
従い、契約を「金額が正で、残高以下の場合に限り許可」に置き換えた。
Go・Rust ともに `reviewed` は意図を反映した計測対照の名称であり、人による承認・レビューを示さない。

| 対照 | 観測状態 | 根拠 |
| --- | --- | --- |
| `reviewed` | `proven` | 非自明な事後条件を整数プロファイルで証明。 |
| `buggy_projection` | `refuted` | 本体のみを狭めると、金額 1・残高 1 で反証。 |
| `weak_control` | `vacuous_or_weak` | 終了 0 だが、検証すべき事後条件なし。 |
| `overstrict_control` | `overstrict` | 正しい本体に等号を除外する契約を当てると、金額 1・残高 1 で反証。 |
| `resource_limited` | `unknown` | `--verifier-resource-limit 1` でリソース上限に到達。 |
| `unsupported_profile` | `unsupported` | `semantics: bogus;` は未対応モードの診断。 |

証明書 ID（Core の `certificate_hash`）は
`cb24677ccbd1d238def4c5ec045a6d650930d90d573a31bb368a7f2704b199c4`。
別プロセスの consumer は、ピン留めした manifest と全ファイルを照合し、
新規作業領域で `verify-cert --strict --require-z3-match` を実行した。
元の投影への厳格照合は `matched`、本体を変更した投影への同じ証明書の
照合は `stale`、別途 Z3 で再実行した検証は `proven`。
producer とは独立した再検査だが、同じソルバーを使っており、
第三者による証明や producer の身元確認ではない。

## Rust：held-out スカラーペア

各ペアの `good.rs` と `bad.rs` は、事前意図の判定規則に照らして定めた。
`good.mm` と `bad.mm` は同じレビュー済み契約を共有し、本体の不等号だけが違う。
`overstrict_control` は逆に良い本体を固定し、厳しい不等号を契約に入れた。
各実行は新しい作業領域で実施。レビュー済み対照では
`--enable-vacuity-check` と証明書出力を有効にした。

| ペア / 事前意図 | `reviewed` | `buggy_projection` | `weak_control` | `overstrict_control` | `resource_limited` | `unsupported_profile` |
| --- | --- | --- | --- | --- | --- | --- |
| [margin_collateral](evidence/2027-01-02-field-effectiveness-go-rust/rust_scalar_pairs/fixtures/margin_collateral/intent.md)：担保率 200% を許可 | `proven` | `refuted` | `vacuous_or_weak` | `overstrict` | `unknown` | `unsupported` |
| [fee_within_cap](evidence/2027-01-02-field-effectiveness-go-rust/rust_scalar_pairs/fixtures/fee_within_cap/intent.md)：手数料と上限が等しい場合を許可 | `proven` | `refuted` | `vacuous_or_weak` | `overstrict` | `unknown` | `unsupported` |
| [inclusive_window](evidence/2027-01-02-field-effectiveness-go-rust/rust_scalar_pairs/fixtures/inclusive_window/intent.md)：閉区間の上端を許可 | `proven` | `refuted` | `vacuous_or_weak` | `overstrict` | `unknown` | `unsupported` |

両方の反証対照で、Z3 はそれぞれ `(collateral, exposure) = (2, 1)`、
`(fee, cap) = (0, 0)`、`(value, lo, hi) = (0, 0, 0)` を返した。
いずれも本来許可される境界。弱い契約は全件で終了 0 だったが
`ensures_outcomes` は空だった。リソース制限は全件で `resource_limit`、
未対応対照は全件で未知のセマンティクスモードという診断だった。
未確定や未対応は反証にも証明にも数えていない。

**較正時の観測。** 担保ペアの初稿は投影本体にも `collateral > 0` を入れていた。
正のエクスポージャーとその 2 倍以上の担保を既に求めるため、このガードは
冗長。vacuity 検査は `0` → `1` の変異が生き残ったとして初稿を
`vacuous` と判定した（10 件中 9 件を検出）。最終版では .mm 本体の冗長な比較
のみを両投影から外し、Rust ソースとレビュー済み契約は変えずに再計測した。
初稿の出力と証明書は `calibration/` に残した。この較正は最終 18 対照の
集計に混ぜていない。担保ペアは初回実行前から最終投影まで不変だったわけではない。

**主張の境界。** 固定した 3 組それぞれでレビュー済み投影を証明し、同じ契約で
不良投影を反証した。Go、Rust とも元ソースと `.mm` 投影の意味的対応は
`unchecked`。担保は `exposure <= i64::MAX / 2`、区間は `lo <= hi` の
事前条件を置いた整数プロファイルであり、ネイティブ実行・整数表現との同値や、
事前条件外の振る舞いを検証したものではない。合成した境界変異の結果を、一般の
欠陥検出率、Rust 自動監査の性能、あるいは契約の網羅性へ外挿しない。

## 再実行

リポジトリのルートで、同じビルドと venv を使って実行する。
証明書の時刻や計測時間は再実行で変わり得るため、以下のダイジェストは
再実行結果ではなく、今回保存したバイト列を固定する。

```bash
export LD_LIBRARY_PATH=/opt/z3-4.14.1/lib
core="$PWD/../mumei/target/debug/mumei"
agent_python="$PWD/../mumei-agent/.venv/bin/python"
out="$(mktemp -d)"
python3 scripts/run_reference_flow.py produce --mumei-bin "$core" \
  --agent-python "$agent_python" --output "$out/producer"
(cd "$out/producer" && sha256sum -c SHA256SUMS)
pin="$(sha256sum "$out/producer/SHA256SUMS")"
python3 scripts/run_reference_flow.py consume --mumei-bin "$core" \
  --bundle "$out/producer" --manifest-sha256 "${pin%% *}" --output "$out/consumer.json"
python3 scripts/run_field_effectiveness_rust.py --mumei-bin "$core" --output "$out/rust"
(cd "$out/rust" && sha256sum -c SHA256SUMS)
```

## Raw artifact SHA-256 digest pins

パスは [証跡ディレクトリ](evidence/2027-01-02-field-effectiveness-go-rust/) からの相対パス。
Go の consumer 出力、Rust の較正、入力、CLI 出力と集計、両 manifest を含む。

| Path | SHA-256 |
| --- | --- |
| `go_reference_flow/consumer.json` | `757b6265b8ebbdbdb7fd5c22ac2c3c1afea5ce1890f072aeaabe8233cf3becdd` |
| `go_reference_flow/producer/SHA256SUMS` | `aefc6d04ab52f09828b5004847f04bad9e808e742dc590f6932fd823e6bc7924` |
| `go_reference_flow/producer/certificate.json` | `70c6ea32a315016bef9d999f146a26effa6ce40375f9eb398e1f2e2281c3f8b3` |
| `go_reference_flow/producer/debit.go` | `b1f9c7e9793a809848f5e4111930eb7d49c45219fd4a65054f6ae6465ea9f74f` |
| `go_reference_flow/producer/generated.mm` | `9d58be18db08567c56f6776fb26bbd593c60fb4e83ad4b7882989e78cee56cee` |
| `go_reference_flow/producer/intent.md` | `edc31e013bb65af97aaedec70697bb70633c6cfea6956536820d708d3c28648f` |
| `go_reference_flow/producer/producer.json` | `b172970b5786f9bb82bbcdb8e5147f17e3af4ea309b9733830bc4a6e050ebc39` |
| `go_reference_flow/producer/review.diff` | `13c162a30f303025791da551bffd59bef8a6679196ff7ec50ccd9c31247934f2` |
| `go_reference_flow/producer/reviewed.mm` | `4761a02b0eaa8bd90271e8bde4e761b8c124b59f2324bd3a7f572689f85efdeb` |
| `go_reference_flow/producer/spec.json` | `33e17ebc6a3f84622ab66e716214bc7ef7a537713fb650bc01fc2ccaf99e99a5` |
| `rust_scalar_pairs/calibration/margin-collateral-redundant-guard-certificate.json` | `a583d537ef7da3570ffd9830bdc415a9af0ba82557f6ab369eff71ab63a75ca8` |
| `rust_scalar_pairs/calibration/margin-collateral-redundant-guard.json` | `e08c37c1546ea321f16e2d5fc324283c198398571fa6c1e2c37231bf4912a870` |
| `rust_scalar_pairs/fixtures/fee_within_cap/bad.mm` | `1aaff39f170698902686ab8cc70250bd07c03959059be55628397538032a7a05` |
| `rust_scalar_pairs/fixtures/fee_within_cap/bad.rs` | `da30c9d05119abbf098b78a62078b373d707ec0c722ec3b7fef9e881137f9784` |
| `rust_scalar_pairs/fixtures/fee_within_cap/good.mm` | `5484edbee16418ffa593adc9f7f18891c3e6914114c9fc94c1b18bebbe9cb5cd` |
| `rust_scalar_pairs/fixtures/fee_within_cap/good.rs` | `12aba977516fc3eed52b562f4472cbba8ee7460273b8ef7159a2419fa43eca0d` |
| `rust_scalar_pairs/fixtures/fee_within_cap/intent.md` | `924bbc52835d63df9bd9e79ee87f4b3d9848ad6e6a7eee5d9ab6dda3a65a7eea` |
| `rust_scalar_pairs/fixtures/inclusive_window/bad.mm` | `c0cab123848438814c268ad835a97daadb71cb356933d660bf466aad0dd64103` |
| `rust_scalar_pairs/fixtures/inclusive_window/bad.rs` | `862f527bc8e4c3fd0c7b2ae36115b8337e944057f5aa6ce6f83c78b869cfc6bb` |
| `rust_scalar_pairs/fixtures/inclusive_window/good.mm` | `e01deaabc2fb31c18086a0bca681aacd6ed53ebc919dc492fc0a148a5ffb0ae4` |
| `rust_scalar_pairs/fixtures/inclusive_window/good.rs` | `e467743166c347ad29132b31b4b99f739f19327ca7ee5280a47cfa33a28a8327` |
| `rust_scalar_pairs/fixtures/inclusive_window/intent.md` | `c73969ddf9fafc29b6d8ada986490751f6303a3dd319a2e898836a6723448c7a` |
| `rust_scalar_pairs/fixtures/margin_collateral/bad.mm` | `23384ec73c5b9d128e9b9b1892c465633304b0f6b7a50f1f02b0978b95372ad1` |
| `rust_scalar_pairs/fixtures/margin_collateral/bad.rs` | `fe553858a4076b97f250d337812c948f9889a8affa5a4acb5a74096aa1b8571f` |
| `rust_scalar_pairs/fixtures/margin_collateral/good.mm` | `b0d027df3702a7590e5d75e3361c5a57318c1a4638d6c93172a33932f60a1388` |
| `rust_scalar_pairs/fixtures/margin_collateral/good.rs` | `4b3b94aa3845a0058faa8e2f3ea370c0d3bd31f02f92cd9741a712b8521427c0` |
| `rust_scalar_pairs/fixtures/margin_collateral/intent.md` | `7fe164a8f6cef89ce4e37fb79c6a71d9d14678446b5af1f78ed468749675d623` |
| `rust_scalar_pairs/measurement/SHA256SUMS` | `d98417eec4535b6e8971f0f96aca732d133f8def6e0d90b2f09fd2b82ad1aae0` |
| `rust_scalar_pairs/measurement/fee_within_cap/buggy_projection.json` | `44f8c751f29bf1abc9b1d4e78388e534bbec5facb7ee2315293408ee025236fc` |
| `rust_scalar_pairs/measurement/fee_within_cap/certificate.json` | `485ee1f7469e0b0ee0f1be462f2c5766e99a7a8db23e32d78d7b0f0f6e8bba1b` |
| `rust_scalar_pairs/measurement/fee_within_cap/overstrict_control.json` | `afc08641ec8971f358aa6ec22ffa3be49627d6c5e57811cd2af5a1f8f7142b43` |
| `rust_scalar_pairs/measurement/fee_within_cap/resource_limited.json` | `cd6810658758625c084410f6dae14e22e4c54f4d691c4d3a71593a603415a714` |
| `rust_scalar_pairs/measurement/fee_within_cap/reviewed.json` | `4d7e297330b168a8c6fff35a41a4fb36b565c7b226eb3d717a17fa18de2bc839` |
| `rust_scalar_pairs/measurement/fee_within_cap/unsupported_profile.json` | `c7b8b7e4bf7d6266584ac3260df13a9aac19a207be42e841a946c76ce5ca931f` |
| `rust_scalar_pairs/measurement/fee_within_cap/weak_control.json` | `4f36143d2cf6ef25478a370d259de5c0cc4da31ebee37dee10ba1f5d2bbb86d7` |
| `rust_scalar_pairs/measurement/inclusive_window/buggy_projection.json` | `6568a68adb1d6066852c6051725fd6052d01a09860f0552548d6106228d286f9` |
| `rust_scalar_pairs/measurement/inclusive_window/certificate.json` | `896b925257b5e319c707784c34a10d582cf747f4c31a7041a6f19fcf43314708` |
| `rust_scalar_pairs/measurement/inclusive_window/overstrict_control.json` | `cad47cb744553e488b0f3a26c5dc8e87bc03f78ac00f8c718e85815d4997e4f5` |
| `rust_scalar_pairs/measurement/inclusive_window/resource_limited.json` | `314aa7d360b41f13b688f2ba2933566091a18d323e132baeaa6ccfddbe9001fe` |
| `rust_scalar_pairs/measurement/inclusive_window/reviewed.json` | `7c0fa9f49a9f8b60c00d618f2c012659cba8f6ba5e521a7e8baeec902500e286` |
| `rust_scalar_pairs/measurement/inclusive_window/unsupported_profile.json` | `8a088f0fb12e4d405d0b57f3fa14b5b445e03bfce37b156d279b1bbb1b39eb14` |
| `rust_scalar_pairs/measurement/inclusive_window/weak_control.json` | `06248781709777c9a1e3a19b6510df4963b53ec053709212df8db8aff37683eb` |
| `rust_scalar_pairs/measurement/margin_collateral/buggy_projection.json` | `006510379ceebb38eac3311d5be139181e37062e57b9aa50dcb38311779edc4e` |
| `rust_scalar_pairs/measurement/margin_collateral/certificate.json` | `f17ec6346927805900affc5492ad781557b2f8100d74569e3ef5d20bef6318cc` |
| `rust_scalar_pairs/measurement/margin_collateral/overstrict_control.json` | `78912bcd6ae90f5029a48fe9a170a60a3024bba4094004d664bb954162cdc01b` |
| `rust_scalar_pairs/measurement/margin_collateral/resource_limited.json` | `b699fc9e97ce42ef849391c5e3968fc0da0ed834dd546126ebb4f80447f22004` |
| `rust_scalar_pairs/measurement/margin_collateral/reviewed.json` | `66c14494698af69bccd7708676635bec902c1d5567b27270d1935c182377d8d9` |
| `rust_scalar_pairs/measurement/margin_collateral/unsupported_profile.json` | `7851d783432b8f74767bd074d296ea55df3c3033f1c1fb0bea6d866a75a63d89` |
| `rust_scalar_pairs/measurement/margin_collateral/weak_control.json` | `d07e95c6575dc649e3fce122e52c1b2f09265a90e4c6ee05a44db796b4202341` |
| `rust_scalar_pairs/measurement/rust_pairs_results.json` | `9fc995001de9dfe36a0fd1ad7877d3bb490704e6423d460eeda1e88c8b57a0a9` |
