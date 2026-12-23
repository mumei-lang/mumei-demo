# v0.7.7 release decision tooling analysis

Date: 2026-12-23
Status: implementation evidence note, not a release approval

## Decision

`release_decision_sheet.py` now defaults new packets to v0.7.7. Existing
v0.7.6 and v0.7.5 packets remain validatable because the packet embeds its
release. Validation selects the profile from the packet; there is no separate
validation-time release override.

This preserves historical v0.7.6 and v0.7.5 bytes instead of migrating or
rewriting them. Neither historical packet may be reused for v0.7.7: the fixed
question inventory and profile mismatch fail closed.

## v0.7.7 inventory

The built-in inventory is limited to the release-readiness non-blocking
deferrals, unchanged from v0.7.6:

| ID | Meaning |
|---|---|
| `track-a-stage-1` | Track A stage 1 blinded human review |
| `track-a-stage-2` | Track A stage 2 human adjudication |
| `t7-c2` | T7 C2 private cohort and human verdicts |
| `live-sigsum` | Live Sigsum witnessing |
| `production-acceptance` | Production acceptance |

For v0.7.7 and historical v0.7.6 packets, `defer` on those built-ins does not
by itself prevent overall `go`; the maintainer still records the reason. A
`defer` on any operator-added prerequisite remains blocking. The legacy
v0.7.5 profile keeps the older rule that any deferral blocks `go`.

Other open items are intentionally not hard-coded. Migration rows, the separate
ymd2ord review, or any newly discovered prerequisite must be supplied in exact
context through `additional_prerequisites` when the maintainer considers them
release-relevant.

## Canonical digest pins

These digests pin canonical packet bytes generated from the test fixture
context. They are regression pins for byte compatibility/profile separation,
not release evidence and not approval of any target commit.

| Profile | Canonical packet SHA-256 |
|---|---|
| v0.7.7 | `be7fb2b4bffb6a42541a17239e37e0abca1bb7c674975084f02fe43c0fc277ec` |
| v0.7.6 historical | `cf86ac769b5b0d472302b090544f255d15354a1af6618893524e65234066278a` |
| v0.7.5 legacy | `d7391805198a38d3094f084a24d42753ee812320630e744656dbe4994c506d91` |

The v0.7.6 digest remains the digest introduced for that profile, and the
v0.7.5 digest remains byte-compatible with the pre-profile implementation for
the same fixture context.

## Boundary

The tooling still performs structural, schema, canonical-byte, digest and
choice-consistency validation only. It does not generate answers, authenticate
the maintainer, verify target commits or external evidence, approve release or
production acceptance, create tags, sign artifacts, or publish releases.
