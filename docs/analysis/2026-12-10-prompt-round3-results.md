# Prompt round 3 results (2026-12-10)

Generated from the vendored measurement bytes by `scripts/report_prompt_round3.py`.
This is a generation-quality measurement under two fixed prompts only; it is not semantic
equivalence, correctness, extraction fidelity, adequacy, approval, productivity, or
outcome-quality evidence.

Analysis status: `complete`.

## Configuration

- mumei-demo commit: `fd0c860b69442a34a518eb785bda5eeae373a8c5`
- corpus sha256: `a6454f5f430e8c0e4902038e9dc4c5c30e2a896e4144a8b1225e8dbec8415737`; cases: 71
- model: `openai/gpt-6-luna`; endpoint host: `openrouter.ai`; temperature: 0
- prompt hashes: arm A `2c7a4b1d1b47d493`, arm B `ae9f64c97089b8f0`
- verifier: `mumei 0.7.4`; binary sha256 `42065c84ab23de407d2814aee1ec0499ef1e836c9f0e3ed45e72a74505143cd6`

## Provenance limitations

- `temperature: 0` is established from the fixed runner request configuration and preflight evidence,
  not from retained raw provider wire bytes for each of the 1420 generation calls. Per-generation
  rows carry `llm_response_id`; provider `x-request-id` headers were absent (`llm_request_id: null`).
- Offline mutation report bytes do not embed verifier/Z3 identity. Their execution-environment binding is
  producer-generated `analysis.json` metadata: verifier binary sha256 `42065c84ab23de407d2814aee1ec0499ef1e836c9f0e3ed45e72a74505143cd6`;
  Z3 `4.14.1.0` at `/opt/z3-4.14.1/z3-4.14.1-x64-glibc-2.35/bin/libz3.so` with sha256 `a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4`.

## Primary results

| metric per round | arm A control | arm B intervention |
| --- | --- | --- |
| raw false acceptance | [3, 3, 3, 3, 3, 2, 3, 1, 1, 4] mean **2.6** | [0, 1, 0, 1, 1, 1, 0, 0, 0, 1] mean **0.5** |
| both_right | [48, 49, 47, 47, 47, 50, 45, 48, 46, 48] mean 47.5 | [54, 52, 52, 55, 53, 53, 52, 50, 53, 51] mean 52.5 |

Round-paired differences (A − B): [3, 2, 3, 2, 2, 1, 3, 1, 1, 3], mean 2.1,
bootstrap percentile interval (10,000 resamples, seed 0): **[1.6, 2.6]**.

Guardrail mean regression (A − B both_right): **-5**;
exit target arm B mean raw-false-acceptance count ≤ 1 (the pre-registration's ≤ 1.0/71 cases): **yes**.

Paired measured rounds: 10/10. Pre-registered reading: `exit_target_met_reduction_supported` — the exit target is met and the paired interval supports additional reduction over control.

## Secondary mechanistic report

Antecedent-vacuity mutation outcomes are report-only mechanistic evidence. Invalid/timeout
mutants are not kills and do not rescue or downgrade the primary result.
Mutation-report status: `performed`.
Mutation case selection is stratified and incomplete where a report's `cohort_coverage` marks a bucket
as sampled; the table is not exhaustive case or bucket coverage.

| round | arm A survived/killed/invalid | arm B survived/killed/invalid |
| --- | --- | --- |
| 1 | 3/12/2 | 2/10/10 |
| 2 | 4/16/4 | 3/9/5 |
| 3 | 2/11/9 | 2/13/7 |
| 4 | 3/18/4 | 3/10/4 |
| 5 | 2/13/3 | 4/15/1 |
| 6 | 3/17/3 | 3/13/1 |
| 7 | 2/13/3 | 2/11/5 |
| 8 | 3/13/3 | 1/9/10 |
| 9 | 1/19/3 | 2/13/10 |
| 10 | 5/17/1 | 2/8/7 |

## Secondary syntactic report

Counts are cases per round carrying at least one `guarded_ensures_exclusion` row with
`consequence_is_positive_ok == true`; this is syntactic incidence, never proof of vacuity.

| round | arm A cases | arm B cases |
| --- | --- | --- |
| 1 | 16 | 17 |
| 2 | 19 | 17 |
| 3 | 14 | 16 |
| 4 | 13 | 16 |
| 5 | 15 | 16 |
| 6 | 19 | 18 |
| 7 | 16 | 16 |
| 8 | 18 | 20 |
| 9 | 18 | 18 |
| 10 | 16 | 14 |

## Digest pins

| artifact | sha256 | bytes |
| --- | --- | --- |
| `measurement/manifest.json` | `04815026df835072d80416a417a78b3d1b896f0fb287f29bb059de9c4d3e9bf3` | 22065 |
| `measurement/preflight/metadata.json` | `df81315e1b6f72c520b36f99ae1b9996a048bf8212845aa8263c1a7054540705` | 712 |
| `measurement/preflight/response-body.bin` | `9eb510557914ebbfc852b6ddc35ec9f53d077b0f684063d01b1ffb3aaf6d6429` | 822 |
| `measurement/rounds/round01/attempt1/armA/artifact.json` | `8e994fb257650bfbb7100ee7dee2e369e012aec7f4e65c8490ab473d5f52c1f8` | 185087 |
| `measurement/rounds/round01/attempt1/armA/stdout.bin` | `2a3334cca446de8177f5714000a61a5da43b4c52d441a8013bf6f03348624dfd` | 356 |
| `measurement/rounds/round01/attempt1/armB/artifact.json` | `b53e09b2aed2b2586b575c1693d825dd392bb28e9b78754e7d8a8a4a418bd274` | 188758 |
| `measurement/rounds/round01/attempt1/armB/stdout.bin` | `6255f1eb1a8766eb51d2021cf66cc1f41a01da418dc408e5b13f4b5519a9b52e` | 356 |
| `measurement/rounds/round02/attempt1/armA/artifact.json` | `1e2ad4beef03f083898f7679e8452225f0ccfce082e7af621d208ca6b05221e4` | 187473 |
| `measurement/rounds/round02/attempt1/armA/stdout.bin` | `c2881e80d89488523d8d118215f8c991c986f6c68fcc750b878da5d55033f83e` | 356 |
| `measurement/rounds/round02/attempt1/armB/artifact.json` | `894e0a825f8431a90fed51fb9a6ff856a2e2553eebefa5e0e1abdd9e7f94a074` | 190397 |
| `measurement/rounds/round02/attempt1/armB/stdout.bin` | `bdb446f29e189d29b5f573b810e2f40c372b8a609a6b7c2e2814ec3f80a9ab90` | 356 |
| `measurement/rounds/round03/attempt1/armA/artifact.json` | `c577f97b8df41a101276c2ff8d06bcb3a43017ccaf6f876d112e5c61d64d5c4a` | 185492 |
| `measurement/rounds/round03/attempt1/armA/stdout.bin` | `782c2e10fa57af7aa3c51792edeae4c63ab815beb2f437e5970c5c6ec5a272a6` | 356 |
| `measurement/rounds/round03/attempt1/armB/artifact.json` | `e9b988d8f3e2bc5df7429df222f6dc1303e3d4f74cfd8491ea02e5fe6a144045` | 189894 |
| `measurement/rounds/round03/attempt1/armB/stdout.bin` | `0d4380b7843ac99ffee36fa2cbd3e284af37aef8c72c5f27fca13e72951a999e` | 356 |
| `measurement/rounds/round04/attempt1/armA/artifact.json` | `7a3b4c7f9d8334b19cfd6924f54b0f4bd6118bef7ae967cc962a57338f22a296` | 185045 |
| `measurement/rounds/round04/attempt1/armA/stdout.bin` | `596809d381471b7166e9a1fa5cdfd88ce9b482a8174d638b4f9ae826dbb3040a` | 356 |
| `measurement/rounds/round04/attempt1/armB/artifact.json` | `7d77aee0e5acdac66dc5bdc1473d0c39c92181e7e1d642a1bb5c9a9f7533dcbc` | 187100 |
| `measurement/rounds/round04/attempt1/armB/stdout.bin` | `9c2213d41a052ebe24dc0afcbc3164bd81265bcf8b08c3fcd738fa73d25177f7` | 356 |
| `measurement/rounds/round05/attempt1/armA/artifact.json` | `c131c9eeeb9d2e9abaec4f58bd174f695d2ab18bef08c0de51881d1314d281c2` | 184276 |
| `measurement/rounds/round05/attempt1/armA/stdout.bin` | `929fb11caaa73bad3185fe3e22c130b06635537a4f0862b6deec7b27a5c14ba2` | 356 |
| `measurement/rounds/round05/attempt1/armB/artifact.json` | `d44203874d1c72bfc028d5b9e8e3426a4bc6bfb95121675322f29f25cc7398f7` | 186865 |
| `measurement/rounds/round05/attempt1/armB/stdout.bin` | `d274cb9f9cb99b17300d2fbdc526ee652e0538592d373455f90e89d4ec8e0dcc` | 356 |
| `measurement/rounds/round06/attempt1/armA/artifact.json` | `c24c3314c21007d89b8eb47178ee00e15a01bb7f2bcd88663a06453f6b2528b0` | 189363 |
| `measurement/rounds/round06/attempt1/armA/stdout.bin` | `a932669f7d2e7fbdbe06321492ba8f266d465ad0d44471dbb9fa8340f1bfa2b7` | 356 |
| `measurement/rounds/round06/attempt1/armB/artifact.json` | `d21699389933fb2f48dd9cff2b2605798a83f9e481568b8c9db75abb1e817afc` | 190067 |
| `measurement/rounds/round06/attempt1/armB/stdout.bin` | `48efde2e7985e80e941cf9baa4de3ee5aa3880f7a198ee07811716c32c81a3c1` | 356 |
| `measurement/rounds/round07/attempt1/armA/artifact.json` | `202d77c973d6326f6beb157c6059885238fba8de052093d93be49c043e494277` | 186671 |
| `measurement/rounds/round07/attempt1/armA/stdout.bin` | `1bdf3df0e49e2557ddcbc4b224f6d443c89fc1b2f95bd00271a8fe99cf51612b` | 356 |
| `measurement/rounds/round07/attempt1/armB/artifact.json` | `760d3d1d04eab54c560c7acbdc32d49fa3162cfc1b36c218d186eebcd9d44396` | 186942 |
| `measurement/rounds/round07/attempt1/armB/stdout.bin` | `fcb0134252f853cdcc61097e4a277980a881125cae9afcf3e410b7546fd69da5` | 356 |
| `measurement/rounds/round08/attempt1/armA/artifact.json` | `dfb48e7da50c1aebe9f1c34f508a7109e2f398ec4970fbef3f900ea7b335df4f` | 188071 |
| `measurement/rounds/round08/attempt1/armA/stdout.bin` | `646e403af4c67e59e3402f06b195d5986b8aeba81fac81da412679074214b55f` | 356 |
| `measurement/rounds/round08/attempt1/armB/artifact.json` | `97a08b18b38b061fe878fb92e8dd1b1d1dcbce4bdee83d2d7986f15775644c4b` | 192157 |
| `measurement/rounds/round08/attempt1/armB/stdout.bin` | `227feac535b564762e230152bcc2b07b0d60a4ccfda46557ac7b799bbd4c249e` | 357 |
| `measurement/rounds/round09/attempt1/armA/artifact.json` | `260290ce7adba706c4f187f0fe021771b2e439168bd1cb4aeeb218fb9492df92` | 185383 |
| `measurement/rounds/round09/attempt1/armA/stdout.bin` | `7167cc11fc869fccefe6102eb29bc72676846fd60b85b756d72290861dc89fa3` | 356 |
| `measurement/rounds/round09/attempt1/armB/artifact.json` | `0b3449e09632d3c0ba77dbb8e794de7b34359a458d12b8ba6490f00277c45225` | 188052 |
| `measurement/rounds/round09/attempt1/armB/stdout.bin` | `797ca13a36e7c22ae52a68c07bb9db426a1bd1a0ea4ea34d9eb3026a842ea5f4` | 356 |
| `measurement/rounds/round10/attempt1/armA/artifact.json` | `023105f1d62ef31e981f3814eb0781f101a16f3f4acbfe00bab60e00c13669f7` | 187138 |
| `measurement/rounds/round10/attempt1/armA/stdout.bin` | `aa69639bb5736e20a3253af0ce2411eeb17881c2bf8f5da581121e8c0a42b3df` | 356 |
| `measurement/rounds/round10/attempt1/armB/artifact.json` | `5ba73719605a2b55eb8b5a0cf3cc80df5bbdf668c3c46296c846625ced4e2b35` | 187539 |
| `measurement/rounds/round10/attempt1/armB/stdout.bin` | `0428ca46d301f1f7c94f84ba8f7397c38d59a1a878f9442b26684b54e4ae47ce` | 356 |
| `mutation/round01-armA.json` | `e89060df241e7e56edd447f72a399eef5e257d981f566e6ef89da5d94aef293f` | 22687 |
| `mutation/round01-armB.json` | `aacbda16f3db7a8c34081c484f14d963087b7a8cd2ededee3aa5a3882dd15d7c` | 23366 |
| `mutation/round02-armA.json` | `0880be1c8a08e2695bcec6c9917aead9583c519508415b7ff4038a081ea4e289` | 29271 |
| `mutation/round02-armB.json` | `6141b523afe2b951ee454fc5e920724036e6509af4ac6e17a2242f251a6a0e0b` | 24429 |
| `mutation/round03-armA.json` | `7283653aea2acafaf7e47203ed0cd0c22867c99ece039eb3d0fcfdc17cd86ed2` | 29717 |
| `mutation/round03-armB.json` | `6e9f41368274d15f8280714b3b40d86e5facd8d08383a942401acfcdf47f7b7f` | 25816 |
| `mutation/round04-armA.json` | `85114068603d4451c343207a359c0b87b8e246f147f884270db27f8dcc7c02cb` | 29782 |
| `mutation/round04-armB.json` | `b27add1f6811382ce39a7d9752650115e09db201d7e28525bfcb528a440e31f0` | 21400 |
| `mutation/round05-armA.json` | `ea30c5cc06127396d3544a2d86ed836fe6c283f847247eb5aef2936543780322` | 22775 |
| `mutation/round05-armB.json` | `ca876a821c2b5bc2570d3f606b636f7813738486f87f1272bee0a2e6d7a51b27` | 23372 |
| `mutation/round06-armA.json` | `6ba54d12ac2ed09d7f2dce9524867836b77f35e49cba90c442257b16fa1b3083` | 27227 |
| `mutation/round06-armB.json` | `d2069e4cea3b9791fef365a97f91621de7fbe499c00077a0ee9237c5e40b2c5d` | 21099 |
| `mutation/round07-armA.json` | `f900aa068654b42c247340f7b605ede5e48eb961183a478ddb82b2a8688a38d7` | 24956 |
| `mutation/round07-armB.json` | `2356c5ffa65c309a61e92e99c04ab95b4017ee8a9ef372f6c2205404f724defd` | 22411 |
| `mutation/round08-armA.json` | `11b37f1c237454f217f7e6ce61710c46c978c0088843e8426fb721cc34ff5d33` | 25981 |
| `mutation/round08-armB.json` | `1c8e1aec20bc45e229a3f536f4fd3bf5e56d33c919b5f4ebb84ebe3192e7c898` | 24891 |
| `mutation/round09-armA.json` | `c679a30efed0345649cf87d5a989c57a4efc48a27f5e786e50ae4df3c371c447` | 25749 |
| `mutation/round09-armB.json` | `9aec976bdfb9045347674492ac363076465fd4be563c74bb87bdcfb9254ceab6` | 24028 |
| `mutation/round10-armA.json` | `b4372094492acbeeb14e627f02719bd04f1cfadd216e482291a269d50330c9c8` | 26531 |
| `mutation/round10-armB.json` | `6ae42bfb3bd30b8c683e763bddf5c1bcbb0f08cb72f285ac406a51db891641d2` | 22935 |

Measurement-input bytes are copied under `docs/analysis/evidence/prompt-round3/measurement/`;
mutation paths are relative to `docs/analysis/evidence/prompt-round3/`. The artifact paths in the digest table are relative to that evidence directory. Verified byte-level facts are the
digest-pinned artifacts. Statistics are recomputed from those bytes. Interpretation is
limited to the fixed reading rules above.
