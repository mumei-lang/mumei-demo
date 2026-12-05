# Replay sidecar persistence note — iteration2 round-3

`replay_sidecar_manifest.json` is the verbatim sidecar v2 manifest (all pins,
supersession record, binding to bundle `212db584…`).

## Why the bytes are not in git

The sidecar payload is ~354 MB: the executor binary (320 MB debug build) plus
the pinned z3 runtime `libz3.so` (34 MB) plus per-row port bytes. Committing
binary payloads of this size to the repository is inappropriate; the bytes
are therefore referenced externally by sha256 pin:

- sidecar v2 tarball sha256: `8e58988289bbc9c03c3642b4961eb7c5ca25c858bd4882e06920bcc06e1ed33e`
- byte_count: 89794745
- executor binary sha256: `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`
- z3 runtime libz3.so sha256: `a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4`

## Honest limitations (recorded verbatim per orchestrator instruction)

1. **Archival persistence is not guaranteed.** The bytes currently exist as
   session attachments; the persistence guarantee of attachment URLs is
   unverified. There is no other guaranteed long-term archival location at
   the time of writing.
2. **Re-supply is possible but byte-identical reproduction is not.**
   The executor binary can in principle be rebuilt from source commit
   `edc25008959581e34374a82fdf92a053106488ad` (mumei-0.7.3), but byte-identical
   reproduction is NOT guaranteed (build-environment sensitivity). The pinned
   sha256 remains the only identity guarantee for the exact bytes used in
   round-3 measurement and replay.
