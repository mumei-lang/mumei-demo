# Prompt-round-2 antecedent-vacuity evidence hygiene remediation (2026-12-10)

This is a post-hoc evidence-hygiene audit and offline reconstruction. It is
not the original round-2 measurement, does not rewrite the historical
round-2 primary results, secondary table, conclusions, or numbers, and makes
no correctness, semantic-equivalence, defect-absence, production-acceptance,
or business-adequacy claim. Finite mutation survival is contract-sensitivity evidence only.

No LLM was called. The reconstruction used the vendored round-2 artifact
bytes, the repository reference ports/specimen corpus pinned through the
execution commit and corpus digest below, the current deterministic offline
mutation script, and the local Mumei verifier/Z3 installation identified below.

## Independent audit finding

The secondary table in
[2026-12-06-prompt-round2-results.md](2026-12-06-prompt-round2-results.md)
reports antecedent-vacuity survived/killed rows for both arms, but its raw-byte
evidence binding was not established:

- the round-2 results report pins only the ten vendored raw result artifacts
  under `docs/analysis/evidence/multiround-round2/`, by SHA-256 alone;
- those pin rows have no byte lengths;
- no mutation-report bytes are pinned or referenced by that artifact-pin
  section;
- no `antecedent-vacuity-validation-round*-armA.json` artifacts exist in
  `docs/analysis/evidence/` or elsewhere in the audited evidence/report roots;
- the five existing root-level
  `antecedent-vacuity-validation-round*-armB.json` files are not round-2 arm-B
  mutation reports. Each file's `benchmark_digest` exactly matches the
  corresponding `docs/analysis/evidence/multiround-replication/round*-armB.json`
  input and does not match the corresponding
  `docs/analysis/evidence/multiround-round2/round*-armB.json` input;
- those five arm-B files are valid historical artifacts for
  [2026-12-06-antecedent-vacuity-mutation-validation.md](2026-12-06-antecedent-vacuity-mutation-validation.md),
  which explicitly describes validation against replication rounds. They are
  preserved unchanged here;
- their antecedent-vacuity counts also do not match the round-2 secondary
  table. For example, the historical replication artifact counts
  (survived/killed) are round 1: 3/12, round 2: 2/18, round 3: 7/21,
  round 4: 6/15, round 5: 6/10, while the round-2 results table reports
  arm B as 3/13, 2/9, 2/12, 3/10, 4/9;
- a scan of `docs/analysis/evidence/`, `proofs/`, and `reports/`, excluding
  the new reconstruction directory created by this remediation, found no
  pre-existing `mumei-demo.negative-domain-mutation-sensitivity/v0` artifact
  whose `benchmark_digest` bound any round-2 input artifact.

Therefore the historical secondary table is unsubstantiated at raw-byte
evidence level. This remediation neither validates nor invalidates the table;
it establishes a new, independently recheckable reconstruction from the
pinned round-2 inputs.

## Reconstruction method

Inputs were exactly the ten vendored round-2 result artifacts
`docs/analysis/evidence/multiround-round2/round{1..5}-arm{A,B}.json`.
For each input, the current deterministic script
`scripts/measure_negative_domain_mutation.py` was run offline with:

```text
--timeout 30
```

and its default pre-registered `--max-mutants 24`. The script version pinned
in the manifest has SHA-256
`abe686e76780524907275f500ec89aa2199153645d929eb26300e99254774296` and
24,705 bytes. In addition to each vendored outcome artifact, the script
reads the repository reference ports/specimen corpus; the manifest therefore
pins the 71-case corpus digest, per-case case/source hashes, and the mumei-demo
execution commit from which those corpus bytes are recoverable. Output reports
were written under `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/`.
No historical arm-B artifact was overwritten or deleted.

Execution environment:

- mumei-demo execution commit:
  `14ab9237e957c95cabdf7c1fa2f2cb7a1fdb2272` (tracked tree clean at start)
- verifier binary: `/home/ubuntu/repos/mumei/target/debug/mumei`
  - version output: `mumei 0.7.4`
  - source commit: `bb5f58c9e7cdf3ac6b56a66ead2d0060d2d6f3ec` (tracked tree clean)
  - SHA-256: `c76e8d084c3c79c7451c8ceeafc85ebf1b20c866240d7ae59a9f2355790dd679`
  - bytes: 335,029,616
- dynamically linked Z3 library:
  `/opt/z3-4.14.1/z3-4.14.1-x64-glibc-2.35/bin/libz3.so`
  - version: `4.14.1.0`
  - SHA-256: `a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4`
  - bytes: 34,519,280

The original vendored round-2 artifacts record verifier `mumei 0.7.3` at
commit `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3`. The reconstruction used
the current verifier above, so verifier semantics are not byte-identical to
the original measurement environment. This is another reason the output is
strictly a later reconstruction, not a recovery of the original missing
measurement bytes.

All ten commands exited 0. Captured stderr was empty for every run, so no stderr artifact files exist; `reconstruction-manifest.json` records the empty
stderr byte string as SHA-256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`, bytes 0,
for each run. The mutation script also writes the same report bytes to stdout
and the output file; the manifest records matching stdout digests/byte lengths.

## Reconstructed antecedent-vacuity rows

Counts below are `survived/killed/invalid` for rows whose operator is exactly
`antecedent-vacuity`. Invalid rows count in neither killed nor survived
denominators. Survival remains an upper bound because a mutant can be
unreachable when the body validation already rejects the antecedent-excluded
input region.

| round | arm A survived/killed/invalid | arm B survived/killed/invalid |
| --- | --- | --- |
| 1 | 3/21/13 | 4/16/3 |
| 2 | 4/17/4 | 2/10/5 |
| 3 | 3/11/4 | 2/12/1 |
| 4 | 5/15/7 | 3/11/10 |
| 5 | 3/15/6 | 5/12/3 |
| total | 18/79/34 | 16/61/22 |

These reconstructed counts are not a correction to the historical table and
must not be read as a new primary result. They are the counts derived from the
new digest-pinned reconstruction reports only.

## Digest pins

Every row is pinned as repository-relative path, SHA-256, and byte length.
Consumers can recompute the digests directly from the committed bytes. The
first ten rows are the original input artifacts; the next ten are the new
mutation reports; the final row is the reconstruction manifest.

| path | sha256 | bytes |
| --- | --- | ---: |
| `docs/analysis/evidence/multiround-round2/round1-armA.json` | `3aa246285314a23e57b103796b013ca67b183aa0cad78bda1523493ec274acb3` | 183913 |
| `docs/analysis/evidence/multiround-round2/round1-armB.json` | `beee643d5ee1e9f6c0680632fff145df5c46596610deeaa8ea6aa76296e1781c` | 182790 |
| `docs/analysis/evidence/multiround-round2/round2-armA.json` | `2d96f729fe00eb1f8ca93c2ca6c4d0e792a1260c3b3cdbb6ec732f1499c4b924` | 176138 |
| `docs/analysis/evidence/multiround-round2/round2-armB.json` | `741e1ef9801b3fb3a51fdae957945f3f8d2ec95d7393649da8df50868ce34a9c` | 177271 |
| `docs/analysis/evidence/multiround-round2/round3-armA.json` | `8659cf67c74e3fe33bcbc852867d087c937f184d8ef428cbb5e3e8e135afc257` | 179224 |
| `docs/analysis/evidence/multiround-round2/round3-armB.json` | `ee1d12d81e02c2d7332edb54cd46395a972f4356ab598359f0d264c1c0decde5` | 177107 |
| `docs/analysis/evidence/multiround-round2/round4-armA.json` | `874e951ff9bc30d53aae8df1bb7eb7872510114e93503bce82f1b51b10d998cf` | 182674 |
| `docs/analysis/evidence/multiround-round2/round4-armB.json` | `905b70f4dc1b1c32214a559de0e92819755a57d74588e755b0368431b4a716cc` | 177893 |
| `docs/analysis/evidence/multiround-round2/round5-armA.json` | `8ca9fb67953f20bea93e0294010ffb6859df95e1ff03dc80f55e2332f93a6aa8` | 181544 |
| `docs/analysis/evidence/multiround-round2/round5-armB.json` | `8e78a84ce7a9077a195d405be4bb599796a4d8b5106edaf558a27099d27aafdf` | 175961 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round1-armA.negative-domain-mutation-reconstruction.json` | `5112f0aad237fcea834406f60b0c8c6981b1e872d4fe1cf1cbb2da6a55c9b0fb` | 32804 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round1-armB.negative-domain-mutation-reconstruction.json` | `0e8f19a8ae5d433a35d10811cb3e707302c1517def8beeab475de290e4c522a9` | 27054 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round2-armA.negative-domain-mutation-reconstruction.json` | `5dc86ddb0ba4b274506570a6a16f213bc1868d1bc4e4d7314fe74001c4072516` | 33527 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round2-armB.negative-domain-mutation-reconstruction.json` | `c34fb7448517baab544df0c4d9e23889ccaf352ba07472838ffbd1ec9f897a3b` | 25613 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round3-armA.negative-domain-mutation-reconstruction.json` | `a3754c2c448c0e3c539f158147b03f87a679e5f673d0f5dd1fe7c1a25bb3352f` | 27445 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round3-armB.negative-domain-mutation-reconstruction.json` | `9e23ccda54414474512b963d3844fa198002b8860437ff58b3f7d62850132173` | 22248 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round4-armA.negative-domain-mutation-reconstruction.json` | `3d068b89688f5e9bbaa804b052cbd31cc4966fa2d2da74f7bcf37a1e5bc8ac7c` | 31497 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round4-armB.negative-domain-mutation-reconstruction.json` | `de07049947a07c3ab1bf5665e75ae48455c6edb0001af20177222f803606bc16` | 26185 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round5-armA.negative-domain-mutation-reconstruction.json` | `a6dd3f9214fd9916ab63ba30954e5a1da525e7abdab9eec10d3d71cf17d8e28c` | 32220 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/round5-armB.negative-domain-mutation-reconstruction.json` | `022e4b2cad596e1005c7c786ee2834b62e94c88261f7dd6b3fdec3e3eece998a` | 26973 |
| `docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/reconstruction-manifest.json` | `6a4feb3568cc0946729ae95c7bd8d560547190e7c8cc5880f3b6b055327ddc7a` | 32009 |
