# ymd2ord public evidence pack — v0.7.4 readiness

This pack presents a bounded migration slice for
`dateutil.tz._tzfile._CalendarOffset._ymd2ord`. It packages existing
evidence verbatim; it does not introduce a new proof, change the frozen
evidence, or record a new human review.

## Evidence index

- **Input and scope.** The [requirements](https://github.com/mumei-lang/mumei-demo/blob/a60a4b7c0ed1b9e2fe5afccb32163e199b43064d/scenarios/real_migration_ymd2ord/requirements.json)
  identify [the upstream dateutil source](https://github.com/dateutil/dateutil/blob/a78cbd81d5d03b5f126eb36edb92bca78972c804/src/dateutil/tz/_tzfile.py)
  and preserve finite host observations and domain decisions. The
  [Mumei contract](https://github.com/mumei-lang/mumei-demo/blob/a60a4b7c0ed1b9e2fe5afccb32163e199b43064d/scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm)
  models years 1970–9999 and valid Gregorian month/day inputs under its
  stated preconditions, not every host input.
- **Formal and finite checks.** The existing
  [pack](https://github.com/mumei-lang/mumei-demo/blob/a60a4b7c0ed1b9e2fe5afccb32163e199b43064d/scenarios/real_migration_ymd2ord/evidence/pack.json)
  indexes the proof certificate, vacuity witnesses, mutation controls,
  traceability, and readiness report. The proof is about the Mumei model;
  the host observations are finite. The re-check compares those retained
  observations with a local reference calculation; it does not re-execute
  the upstream Python implementation.
- **Provenance.** The archive preserves the weak generated skeleton and
  the existing R11 narrow-domain decision record. The skeleton is
  provenance only; the R11 record explains a traceability status
  transition, not general human approval of the model or migration.

The [manifest](manifest.json) names the immutable mumei-demo source commit
`a60a4b7c0ed1b9e2fe5afccb32163e199b43064d` and pins 34 existing files by
SHA-256, byte count, and Git blob SHA. The ZIP contains those files plus
the manifest. No binary, network credential, or regenerated evidence is
required to build the ZIP.

## Reproduce and independently check

From a clone containing this index and the immutable source commit
(fetch the pinned commit if your checkout is shallow), run:

```sh
set -eu
out="$(mktemp -d)"
python3 scripts/package_ymd2ord_public_evidence.py --output "$out/ymd2ord.zip"
(
  cd "$out"
  printf '%s  %s\n' 6401b90ca97fdb37fe92519f1139bd7c19ef0af5e118a0581b73b6c1a3110997 ymd2ord.zip |
    sha256sum --check
)
python3 -m zipfile -e "$out/ymd2ord.zip" "$out/bundle"
(
  cd "$out/bundle"
  MUMEI_BIN=/absolute/path/to/trusted/mumei \
    python3 scripts/verify_ymd2ord_evidence.py --json
) > "$out/recheck.json"
```

Use a consumer-trusted copy of this index to get the expected ZIP digest.
Check it **before** executing scripts from the ZIP. The packager reads Git
objects rather than workspace copies, fails on missing or mismatched pins,
and uses sorted, uncompressed ZIP members with fixed metadata. The
standalone verifier checks the retained artifacts and reruns scoped
checks. Without a Mumei binary, solver-dependent edges remain
`not_established`; the additive Agent specification-quality check also
needs a compatible local Agent checkout. Inspect per-edge statuses,
not just exit code or `ok`. Compare regenerated certificates structurally
and regenerated reports by their edge outcomes; exact new report bytes
can vary with the local verification environment.

## Claim limits

| Claim | Release evidence |
|---|---|
| Whole-domain host semantic equivalence | `not_established`: model verification and finite observations do not prove correspondence to the Python host. |
| Human approval | `not_established`: neither the archived R11 decision nor the traceability/validation checks approve the contract or migration. |
| Production fitness and business/domain adequacy | `not_established`: neither the stated preconditions nor the finite controls establish deployment suitability. |
| Mutation sensitivity to dropping the valid-month precondition | `not_established`: the pinned matrix records `accepted_fidelity_gap`; this mutation still verifies and is not counted as rejected. |

Pre-1970 behavior is outside the modeled year range, the constructor
month invariant is an assumed correspondence, and invalid-date host
behavior is unsupported in this slice.

## Digest pins

| Artifact | SHA-256 | Bytes | Git blob SHA |
|---|---|---:|---|
| `ymd2ord.zip` | `6401b90ca97fdb37fe92519f1139bd7c19ef0af5e118a0581b73b6c1a3110997` | 271171 | `0f3b913a244334798183bd73f3b800762b201093` |
| `recheck.json` | `c8df6f049ac1b0f58f74abef1ad7f759c13eb2b47cee8a35b5054ba642191711` | 7479 | `8f00cf69ad6f6feb42bcf7ff5328cf2dcaa3c030` |

[`recheck.json`](recheck.json) is the raw local observation, not a
universal expected output. See the
[re-check record](../../analysis/2026-12-06-ymd2ord-public-evidence-recheck.md)
for the verifier used and the checks that were not reached.
