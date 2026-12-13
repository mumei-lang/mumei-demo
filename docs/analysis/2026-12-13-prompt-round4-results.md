# Prompt round 4 results — 2026-12-13

**The pre-registered target was met across all 10 measured pairs.** Arm B had
9 raw false acceptances across 710 case observations (0.9 per 71-case round). Its mean
`both_right` regression was −3.1 cases (A minus B), so the guard held.
Separately, the paired estimate supports a reduction in raw false acceptance:
mean A−B **1.6 cases per round**, 95% bootstrap interval **[0.9, 2.3]**.

This is a generation-quality comparison on fixed inputs. It does not establish
correctness, adequacy, semantic equivalence, production acceptance, or human
approval. It is a fresh measurement with a different verifier build, not a
byte-identical reproduction of round 3. The rounds are not pooled with those
of earlier measurements.

## Inputs and execution

- [Pre-registration](2026-12-13-prompt-round4-preregistration.md) merged at
  `5279bb3f056963db2a1b323874f0ad251a038824`; the clean harness was
  `27e6cb1acb2defa95d2b1a93bc6461490c55e0cb`.
- All 71 cases; harness case/source SHA-256
  `a6454f5f430e8c0e4902038e9dc4c5c30e2a896e4144a8b1225e8dbec8415737`.
  Arm A used the round-2 prompt `2c7a4b1d1b47d493`; arm B used the round-3
  prompt `ae9f64c97089b8f0`.
- `openai/gpt-6-luna` via OpenRouter. The runner recorded HTTP 200 at preflight
  with no dropped temperature. All 1,420 measured rows record numeric
  `usage.request_temperature: 0`, positive prompt and completion token counts,
  and distinct provider response IDs. Request-header IDs were unobserved
  (`null`), not proven absent at the provider. This is client-side evidence,
  not independent wire capture. All ten pairs completed on pair attempt 1.
- Verifier: `mumei 0.7.4`, binary SHA-256
  `c76e8d084c3c79c7451c8ceeafc85ebf1b20c866240d7ae59a9f2355790dd679`.
  Z3: `4.14.1.0`, library SHA-256
  `a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4`.
- The [execution binding](../evidence/2026-12-13-contract-bench-round4/execution-binding.json)
  records the pre-network start at `2026-12-13T11:42:53Z`. The runner
  manifest records `11:43:12Z` to `12:04:05Z` on the same UTC date.

## Primary results

Raw false acceptance (FA) counts a buggy outcome of `proven`, regardless of
the fixed-side outcome. `both_right` counts buggy `refuted` with fixed
`proven`. The table was recomputed from the pinned per-arm rows.

| Pair | A raw FA | B raw FA | A `both_right` | B `both_right` | A−B `both_right` |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 2 | 0 | 46 | 50 | −4 |
| 2 | 2 | 2 | 48 | 50 | −2 |
| 3 | 4 | 0 | 46 | 53 | −7 |
| 4 | 2 | 0 | 53 | 52 | 1 |
| 5 | 3 | 1 | 46 | 52 | −6 |
| 6 | 3 | 1 | 44 | 52 | −8 |
| 7 | 2 | 1 | 51 | 54 | −3 |
| 8 | 3 | 2 | 50 | 53 | −3 |
| 9 | 2 | 0 | 50 | 53 | −3 |
| 10 | 2 | 2 | 53 | 49 | 4 |
| **Total** | **25** | **9** | **487** | **518** | **−31** |
| Mean per pair | 2.5 | 0.9 | 48.7 | 51.8 | −3.1 |

The two exact integer checks both pass: **9 ≤ 10** B raw FA and **−31 ≤ 20**
summed A−B `both_right` regression. The comparative statistic is separate:
the paired raw FA differences are `[2, 0, 4, 2, 2, 2, 1, 1, 2, 0]`.
Resampling those ten differences with replacement (10,000 resamples, seed 0)
and taking the linearly interpolated 2.5th and 97.5th percentiles gives
`[0.9, 2.3]`. Because both endpoints are positive, it supports a reduction
on this benchmark; it does not establish generalization or provider determinism.

## Secondary observations

The offline mutation reports count survived, killed, and invalid
antecedent-vacuity mutants separately. Invalid mutants are not kills, and
stratified sampling does not give exhaustive case or bucket coverage.
The syntactic counts show cases with a positive guarded-ensures exclusion;
they are not proof of vacuity. Neither observation changes the verdict.

| Pair | A survived/killed/invalid | B survived/killed/invalid | A syntactic cases | B syntactic cases |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2/6/12 | 2/12/9 | 15 | 17 |
| 2 | 4/13/8 | 3/11/2 | 20 | 21 |
| 3 | 5/15/2 | 3/11/5 | 15 | 16 |
| 4 | 4/9/7 | 2/13/11 | 14 | 16 |
| 5 | 2/13/3 | 2/14/10 | 14 | 18 |
| 6 | 5/11/5 | 3/14/4 | 16 | 17 |
| 7 | 2/10/9 | 4/18/3 | 13 | 16 |
| 8 | 9/12/4 | 3/10/6 | 14 | 16 |
| 9 | 1/16/3 | 2/11/10 | 16 | 15 |
| 10 | 7/15/1 | 4/8/3 | 16 | 16 |

## Raw artifact digest pins

Paths are relative to the [evidence bundle](../evidence/2026-12-13-contract-bench-round4/README.md).
The analyzer's input copies in `analysis/measurement/` are byte-identical
to `measurement/`; their paths are also covered by the bundle's `SHA256SUMS`.

| Artifact | SHA-256 | Bytes |
| --- | --- | ---: |
| `SHA256SUMS` | `d2d37da9fd8eed9c75c65c88b099b49c97364e7c677befd02edec9960bd87f34` | 13107 |
| `analysis/2026-12-13-prompt-round3-results.md` | `a8b323fa52198e4f2714d940831f82e16a69dbbd92aa3b5dce695f6facca7d95` | 11866 |
| `analysis/analysis.json` | `9c7aa68d82bba85fbca09960552afa42cce9b9b067de02a2b63984bbb5228b51` | 33787 |
| `analysis/mutation/round01-armA.json` | `d31baa8b5cd4db34ae5bcb8ced2812248c7cb88dadd6a03eb33d3c15bd6243ee` | 28086 |
| `analysis/mutation/round01-armB.json` | `45a0c10c6f7808819c791a2a5d47bb376ef161148bf602f309c82ee1fe5e8181` | 23850 |
| `analysis/mutation/round02-armA.json` | `d3fde04416800a86c68bf75975ce44b84d97a605455762a035740466ce8373cb` | 32139 |
| `analysis/mutation/round02-armB.json` | `ecd35790b69f43ab3ccf829f99195607a0f1f37f354a3e61d44ad398214f9c01` | 21292 |
| `analysis/mutation/round03-armA.json` | `15bdb656614bc04b2dd74a62144bf3dca4e7007db90210a33ee95ab80dc90d66` | 26897 |
| `analysis/mutation/round03-armB.json` | `bcbc6d8ee43ba73e52b2ee7addf7029f4b16b622d964bdf82e57d09ffdea6e98` | 23610 |
| `analysis/mutation/round04-armA.json` | `59bc2fc8de853a372ee13f3928b6bd29b9300f48f633001a99c0b3df997dee5c` | 27668 |
| `analysis/mutation/round04-armB.json` | `643b2d8bf497559d9b38feedf15a3ce617b7e49bca52a30493583cc1b3064ad3` | 26354 |
| `analysis/mutation/round05-armA.json` | `accf3df5ccb24cc46798db562ac8eaa1244a9bb914862ec54ec530c323945eca` | 24427 |
| `analysis/mutation/round05-armB.json` | `de8ef837cb40a01764de78ea01d20c660a675255b44d3b73ec8a30c4f1cfcbae` | 26167 |
| `analysis/mutation/round06-armA.json` | `d3b51f8cc3c1aec2c3ade49adb89617f233261fbaadf4f637c75fbb21947c1f2` | 29134 |
| `analysis/mutation/round06-armB.json` | `9d2310a8ef117b0ff8be71674c318f583f5608a83303b9d0a74f96b99671ac70` | 26925 |
| `analysis/mutation/round07-armA.json` | `0862499b6f02701690ea4b396df368271157a2dd8f1f069cf5a76e338e79a767` | 27045 |
| `analysis/mutation/round07-armB.json` | `9abc5b585ab1dc04e9ba5081239a8aad2514d3a86fe38ecd1723890cb0072c4a` | 23553 |
| `analysis/mutation/round08-armA.json` | `f63ff7dd88f2e938845848a77656cbde5572660fa2df62e4e1493ab9c97c9c2c` | 28913 |
| `analysis/mutation/round08-armB.json` | `ab0c1a67b4a11e5f5f36a2c6ad103f09c85b306c3279065503a36592479d98ed` | 24898 |
| `analysis/mutation/round09-armA.json` | `c06c693951996eb3891552225c36b163a9469af970dbee87568eb38e344fa6ce` | 25052 |
| `analysis/mutation/round09-armB.json` | `658056766688a418cc331615e7c54d3045efc1af682b8e985a07303405d075a1` | 23225 |
| `analysis/mutation/round10-armA.json` | `25276d57722b84d23e20bc00049ba155be92e3075dba1c8b62a1e1d2e9bc8c17` | 27669 |
| `analysis/mutation/round10-armB.json` | `941b3d88b6cc9cc8e8452e05ca810b2486f4e048f36c17d664b49a66292a75ae` | 20977 |
| `execution-binding.json` | `155a7f754b88b6e9d908db11600e22e1a048e486adff093618e92f45a6b0de3f` | 398 |
| `measurement/manifest.json` | `fb746fe749a33973e0a99d49ba644ff83560790a24efcdc8805b3c8d7ebcb858` | 22068 |
| `measurement/preflight/metadata.json` | `f7e87e90fba510be013e66c18c05d1d85577f9526ebd57a391107bdc35e15608` | 713 |
| `measurement/preflight/response-body.bin` | `4635cf74016c9bd39c9562c86b9f214aeaef5bbcf27a40ac348a3d3dba46d875` | 3760 |
| `measurement/rounds/round01/attempt1/armA/artifact.json` | `255445fa672fdcde0557b3f7fb2e79f1755efa15a27daacd81a5f40a8d797fad` | 189488 |
| `measurement/rounds/round01/attempt1/armA/stdout.bin` | `161bb0a86c903eb41818ccc83fca967fc35b03a5d91f0ee3a5bd74871b26b2f5` | 356 |
| `measurement/rounds/round01/attempt1/armB/artifact.json` | `ce89e12d65fad67b93c5e60e5a983abf189abc90b3b0966fcda44b27ba75cabf` | 193105 |
| `measurement/rounds/round01/attempt1/armB/stdout.bin` | `1d24688e2cce12c0cf16aa5386337634b4b79df32d895cf70708a03f24d485b4` | 356 |
| `measurement/rounds/round02/attempt1/armA/artifact.json` | `608a205451804c307742a2703a4e83e3566c43e41d87be62ca457d73e9748c55` | 190158 |
| `measurement/rounds/round02/attempt1/armA/stdout.bin` | `503fbaba7cbbfd45a0f1dd64503c3f812d0a9db3b2e9aa0a5461c673f0995800` | 357 |
| `measurement/rounds/round02/attempt1/armB/artifact.json` | `497a1d1f56c4593792e426a68d5cced8df67508abbed563a103718aa574ba8ca` | 191292 |
| `measurement/rounds/round02/attempt1/armB/stdout.bin` | `28a35647729ee2a92ac8bb7ec2d61fe7fdfcc0dc8714bf64f32efa17d22eefea` | 356 |
| `measurement/rounds/round03/attempt1/armA/artifact.json` | `fcb820432f13b2d163b61493d1c82c16a2522359d3753fb6d8980c612314c1cb` | 188493 |
| `measurement/rounds/round03/attempt1/armA/stdout.bin` | `c23ea6b4f5cda8f6764d5eab1430de35f5376796a9cd5a4882c50f21ae78f505` | 356 |
| `measurement/rounds/round03/attempt1/armB/artifact.json` | `10c12d9adb328ccae936a5b9b3731a22010154c850927cfc45f7d3d57e1b48e9` | 189068 |
| `measurement/rounds/round03/attempt1/armB/stdout.bin` | `e610c8215df2a073c7922f203d2a731eb7496ce3b5a7fcb02f3269ff27ac3f58` | 356 |
| `measurement/rounds/round04/attempt1/armA/artifact.json` | `1827337a4996ac34c114edaf9832f240109112bc1397b0527ee9c3aad0b59282` | 187237 |
| `measurement/rounds/round04/attempt1/armA/stdout.bin` | `1f6c3c715b0524ff1975b0119b8575dccf810d92860fa04cc3ff0508cff7beb2` | 356 |
| `measurement/rounds/round04/attempt1/armB/artifact.json` | `f1a4ebb73036a557c93ad3149032cc0b0bc59e4810bdd7a2a2e46d7f5a801577` | 190225 |
| `measurement/rounds/round04/attempt1/armB/stdout.bin` | `df752fa352f79c4e48240ef3fc95a44fcb1f8f33d850bfa50d105bdc0fbac458` | 356 |
| `measurement/rounds/round05/attempt1/armA/artifact.json` | `6ce6bb4c6f1a9ec917291ebeecc9c54b897a3b6ac7ecd50614beef1f45048510` | 181094 |
| `measurement/rounds/round05/attempt1/armA/stdout.bin` | `50ddbda50e7ed3fcd3050705c06aa28a659f1947f3d56d6fd6e12461a7e67831` | 356 |
| `measurement/rounds/round05/attempt1/armB/artifact.json` | `40e1097581b0879f32975ae8f7d30b1ccf97ca69a63a19f4fee1afd0a28b60fe` | 192896 |
| `measurement/rounds/round05/attempt1/armB/stdout.bin` | `7c02aab4ca41893e5a6f60e2e4521453a0267841510b56a4dcb0b48065a04d6e` | 356 |
| `measurement/rounds/round06/attempt1/armA/artifact.json` | `453407f0ad19b413fb5821a51305c73cb949257bb91fdd148764dbf98a4c00a0` | 187364 |
| `measurement/rounds/round06/attempt1/armA/stdout.bin` | `098144718a7be6c680f01c7129b8c012ce9c589ea9efdc7ca7c21ccbb19595cc` | 356 |
| `measurement/rounds/round06/attempt1/armB/artifact.json` | `67138bb7268dba3c08a4c0cbf108f581364cf376bd5e7fba61cab15df13acc70` | 189287 |
| `measurement/rounds/round06/attempt1/armB/stdout.bin` | `a34813e0be9f8e1bbc59cbc5eeff8f2b218002868ee2fa64c7a200f72ebee8b5` | 356 |
| `measurement/rounds/round07/attempt1/armA/artifact.json` | `0018f7726c0d55c82a45aad7e479ea59e31bf3ddcdfe101d3cfa9241e566d0f1` | 187140 |
| `measurement/rounds/round07/attempt1/armA/stdout.bin` | `ca1ddd608cc47755ef198d131b2aeb4fd318e9ce4c88aa11cef23cf6b874bade` | 356 |
| `measurement/rounds/round07/attempt1/armB/artifact.json` | `6fb6665d2770396c57ea82a88b6d0aa4ed72b556ba9923ca8713a87c5dda5660` | 189154 |
| `measurement/rounds/round07/attempt1/armB/stdout.bin` | `302eb0377c3adf1137a97f90febbeba3e4185ba92fb9363ebf7587db9182576d` | 356 |
| `measurement/rounds/round08/attempt1/armA/artifact.json` | `270c9d20d0a8454b051dd865b8c24a027e64045d32d9f1a95d080786f9d72dbe` | 188117 |
| `measurement/rounds/round08/attempt1/armA/stdout.bin` | `2e5128e200e06c35339041a8648bcda9f0de5c03a41d2287dff1ad14766564c2` | 356 |
| `measurement/rounds/round08/attempt1/armB/artifact.json` | `a257ea408ba2b14cb86ed25b2cf7a5c9d400f62bb00b6d74628fb54476f094e5` | 187229 |
| `measurement/rounds/round08/attempt1/armB/stdout.bin` | `717d2bdf7fe968a9e2a45864c30a7218c70c81cb1a06751ddff772d3c299d9d3` | 356 |
| `measurement/rounds/round09/attempt1/armA/artifact.json` | `da3e334db079456573c75aee806cdd292a31dbc68cb95d8a4d277bd8fdad86a0` | 190735 |
| `measurement/rounds/round09/attempt1/armA/stdout.bin` | `7016fcc09e81026f49dcaea3e878ad7f1187769938cd30db37f9c75ad1836318` | 356 |
| `measurement/rounds/round09/attempt1/armB/artifact.json` | `714eedb241d136f01e48dec65764e9093b6c65fb2db3c7ed8fc2ba76b6ca7ea0` | 190028 |
| `measurement/rounds/round09/attempt1/armB/stdout.bin` | `67fd846774b84d5e948ca1f805884862d762f6ba421b37b4cc369029f3a87ad3` | 356 |
| `measurement/rounds/round10/attempt1/armA/artifact.json` | `8235e321aaaa12756145331a46b64e906360b30871505d0568cf6ed88679ee9d` | 189060 |
| `measurement/rounds/round10/attempt1/armA/stdout.bin` | `68b9420c4689945a8c1e9f1156d4f774351b4257de303c336b7834d9144de6ca` | 356 |
| `measurement/rounds/round10/attempt1/armB/artifact.json` | `db092794ed159a86db9bd635ed7a9c33cf259407004d5615eeeac01adc1eec6f` | 189626 |
| `measurement/rounds/round10/attempt1/armB/stdout.bin` | `e6fe0e1486df44d4c9bc560ba0fc267a5fd29568699b1636624602085a7a0853` | 356 |
| `run.log` | `19eaf43821a7660ec323a87c8457bf74823beb296c39f5e01aa8a683aa50f061` | 7 |
