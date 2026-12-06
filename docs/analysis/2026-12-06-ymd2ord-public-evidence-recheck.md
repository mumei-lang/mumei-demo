# ymd2ord public evidence pack re-check — v0.7.4 readiness

On 2026-12-06 UTC, a fresh extraction of the [public bundle](../evidence-packs/ymd2ord/README.md)
was checked without a producer service or an Agent checkout. The manifest
pins source commit `a60a4b7c0ed1b9e2fe5afccb32163e199b43064d`. From the
extracted root, the command was
`MUMEI_BIN=<absolute path to local verifier> python3 scripts/verify_ymd2ord_evidence.py --json`.
The installed binary reported `mumei 0.7.1`; its byte identity is below.
This does not measure a different verifier build or release binary.

The re-check exited 0: **26 established, 0 failed, 6 not established**.
It reran Mumei contract verification and the pinned mutation matrix,
regenerated the proof certificate and compared atom coverage and verdict,
and recomputed the vacuity witness checks. The matrix's passing overall
result does not close its recorded valid-month-precondition sensitivity
gap.

**Not reached:** the additive Agent specification-quality edge was
`not_established` because no sibling Agent checkout was available in the
extraction environment. The other five `not_established` summary entries
are explicit gaps or limits: whole-domain host equivalence, business/domain
adequacy, years before 1970, assumed constructor-month correspondence, and
unsupported invalid dates. This re-check did not establish human approval,
production fitness, or a rejected valid-month-precondition mutation.

## Digest pins

| Artifact | SHA-256 | Bytes | Git blob SHA |
|---|---|---:|---|
| `ymd2ord.zip` | `6401b90ca97fdb37fe92519f1139bd7c19ef0af5e118a0581b73b6c1a3110997` | 271171 | `0f3b913a244334798183bd73f3b800762b201093` |
| `recheck.json` | `c8df6f049ac1b0f58f74abef1ad7f759c13eb2b47cee8a35b5054ba642191711` | 7479 | `8f00cf69ad6f6feb42bcf7ff5328cf2dcaa3c030` |

The report is retained verbatim as [`recheck.json`](../evidence-packs/ymd2ord/recheck.json).
The local verifier binary was not bundled; its SHA-256 was
`61c61d097d0bd516a661468ce709c1f0c7934477ff3aa3b0bf69ba3d72a46dfc`.
