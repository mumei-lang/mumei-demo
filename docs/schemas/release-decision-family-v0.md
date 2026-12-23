# Release decision packet and sheet

An offline handoff for a maintainer to record **go** or **defer** for a
supported release profile. The current operational profile is **v0.7.7**.
The validator checks structure and byte bindings, not the respondent's
identity, role, judgment, the existence of a commit, or the truth or
completeness of the completion evidence. It never tags, signs, deploys,
approves a specification change, or closes a prerequisite.

## Supported release profiles

`generate-packet` defaults to v0.7.7. Its fixed inventory is the v0.7.7
non-blocking deferral baseline:

1. `track-a-stage-1`
2. `track-a-stage-2`
3. `t7-c2`
4. `live-sigsum`
5. `production-acceptance`

The v0.7.6 and v0.7.5 inventories are legacy validation profiles, not the
inventory for a new v0.7.7 decision. Existing v0.7.6 and v0.7.5 packets and
sheets can still be validated on current `main`: the packet embeds its
release, so `draft` and `validate` select the matching profile automatically
and need no release flag. Use `generate-packet --release v0.7.6` or
`--release v0.7.5` only when reproducing a historical packet byte-for-byte or
testing that legacy profile. Do not reuse a v0.7.6 or v0.7.5 packet for
v0.7.7; a release/profile mismatch fails closed.

## Prepare the packet

After the automated work is ready for review, gather the proposed target
commits and evidence of automated task completion. Work in a private
directory (`umask 077`). Supply a JSON context with exactly these fields:

| Field | Content |
|---|---|
| `target_repos` | Array of exact `repo`, `commit` objects. Use `owner/repo` and a full lowercase, nonzero 40-hex Git commit SHA. Include `mumei-lang/mumei` and every other repository in the proposed release scope. Repository names normalize to lowercase; duplicates are refused. |
| `automated_evidence` | Nonempty array of exact `task_id`, `repo`, `commit`, `path`, `sha256` objects. Use a full commit SHA, normalized repository-relative file path, and lowercase nonzero 64-hex SHA-256 of the raw evidence bytes. Evidence can live in a repository or at a commit other than a release target. An artifact may support multiple tasks only with the same digest. |
| `additional_prerequisites` | Array of exact `id`, `description` objects for other known open human/external prerequisites; use an explicit empty array if there are none. Do not duplicate IDs built into the selected release profile or use the reserved IDs `maintainer` and `overall`. |

Task and prerequisite IDs are lowercase ASCII, start with a letter, and
contain only letters, digits and hyphens (maximum 80 characters). Human
text and prerequisite descriptions are nonblank strings of at most 4000
characters, without NUL. Each input and generated file is limited to 1 MiB.

    python3 scripts/release_decision_sheet.py generate-packet --context context.json --out packet.json
    python3 scripts/release_decision_sheet.py draft --packet packet.json --out blank-sheet.json

Show the maintainer the exact packet and referenced evidence, verify the
references separately, and ask the ordered questions one at a time if
relaying the decision. Use a copy of the blank sheet for the answers.
Generated answer fields are always `null`: neither an operator nor a relay
may infer an answer, substitute a recommendation, or silently omit an item.
The maintainer's recorded name or handle is self-declared, not authenticated.

## Record the answers

For each prerequisite record **accept** (acknowledge and explicitly accept
that it remains unresolved for this decision) or **defer**, with a reason.
This does not satisfy, waive, or change signing or release policy, and does
not replace adjudication, live witnessing, production acceptance, or a
migration decision. Record the overall **go** or **defer** with its own
reason. For v0.7.7 and historical v0.7.6 packets, **defer** on a built-in
non-blocking item does not prevent overall **go**; the reason still must be
recorded. **defer** on an operator-added prerequisite still prevents overall
**go**, as does any **defer** in the legacy v0.7.5 profile. Overall **defer**
is allowed even if every item was accepted.

    python3 scripts/release_decision_sheet.py validate --packet packet.json --sheet completed-sheet.json

Retain the exact packet and completed sheet together. Validation reports the
sheet digest, not the decision as an execution signal. Regenerate the packet
and ask again if the proposed commits, evidence pins, release profile, or
additional prerequisites change. The required inventory for the selected
release is fixed; the tool never silently drops an item or changes it to
“complete.” For one-question-at-a-time collection and a digest-bound
statement, use the
[human intake completion runbook](../human-intake-completion-runbook.md) with
the same packet and blank sheet. The standalone CLI remains available without
intake. Sealing a release decision binds the recorded answers and validation;
it does not change the decision sheet's authority boundary.

## Packet layout

`mumei-demo.release-decision-packet/v0` has exactly `schema`, `release`,
`context`, `prerequisites`, `questions` and `boundary`. `release` is
`v0.7.7` for newly generated packets unless a legacy v0.7.6 or v0.7.5
profile was explicitly selected. Repositories sort by name; evidence by task
ID, repo, commit, then path; additional prerequisites by ID.

Built-in v0.7.7 prerequisite IDs, in order:

1. `track-a-stage-1` — Track A stage 1 blinded human review
2. `track-a-stage-2` — Track A stage 2 human adjudication
3. `t7-c2` — T7 C2 private cohort and human verdicts
4. `live-sigsum` — Live Sigsum witnessing
5. `production-acceptance` — Production acceptance

The historical v0.7.6 profile uses the same built-in inventory and
non-blocking deferral semantics. Each entry has `id`, `description`,
`status`. The built-ins have fixed descriptions and status `open`, except T7
C2, which is `not-measurable`. Additional entries follow the built-ins, with
status `open`. The first question has `id` and `prompt` for `maintainer`;
each subsequent question has `id`, `prompt`, and `choices` in prerequisite
order, followed by `overall`. Packet readers regenerate and check the packet
from its context and embedded release.

The legacy v0.7.5 built-in IDs, retained only for historical validation, are
`maintainer-public-key`, `first-release-signature`, `starlette-adjudication`,
`werkzeug-adjudication`, `track-a-stage-1`, `track-a-stage-2`, `t7-c2`,
`migration-p6`, `migration-l3`, `migration-l5`, `migration-r7`,
`migration-r10`, and `ymd2ord-human-review`, in that order.

## Sheet layout

`mumei-demo.release-decision-sheet/v0` has exactly `schema`, `release`,
`packet_sha256`, `target_repos`, `automated_evidence`, `prerequisites`,
`maintainer`, `overall`, and `boundary`. The packet digest hashes the
exact input bytes. The target and evidence lists must match the packet.
Each prerequisite preserves its ID, description, status and order and adds
only `decision` and `reason`. `overall` has only `decision` and `reason`.
A draft is deliberately not valid as a completed sheet.

Both artifacts use the exact boundary:
`Records a self-declared maintainer decision only; no release execution, signing, or production authority.`
Generated artifacts are owner-only and write-once-or-identical. Canonical
output is UTF-8 JSON with sorted object keys, two-space indentation and a
final LF. Input accepts alternative JSON formatting but rejects duplicate
keys, invalid UTF-8 or Unicode, nonfinite values and overflowing numeric
tokens. The packet digest is never computed from reserialized input.
