# Canonical layout spec — `mumei-demo.scored-sheet-evaluation-plan/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Scope

A scored-sheet evaluation plan freezes the complete input inventory and the
provenance admission policy for one scoring evaluation. The checker
`scripts/validate_scored_sheet_evaluation_plan.py` independently checks that
inventory. Iteration-2 replacement-measurement plans govern machine candidate
execution, not scored human-review sheets; neither their schemas nor their
historical bytes are changed.

Pin the final plan's raw SHA-256 independently before scoring. The plan can
be assembled once the exact scoring inputs and, in strict mode, their intake
artifacts are available. This is an admission check, not proof of pre-review
registration or proof that a particular scoring process used these inputs.
The check takes no score report; a report's own `provenance_binding` field
cannot select, waive, or attest to the admission requirement. A downstream
caller must use this plan for the actual inputs to its scoring evaluation.

## 2. Closed layout

The top-level object requires exactly `schema`, `workflow`, and `sheets`,
and permits one optional key, `provenance_binding_required`. The schema
string is exactly the identifier in this document's title. The policy value,
when present, must be a JSON boolean; omission acts as `false` without
normalizing or rewriting the plan bytes.

| workflow | I1 sheet kind | I1 review stage |
|---|---|---|
| `track-a` | `finding-adjudications` | `unblinded-adjudication` |
| `t7c2` | `reviewer-verdicts` | `single-stage` |
| `starlette-positive-control` | `positive-control-adjudication` | `single-stage` |
| `werkzeug-positive-control` | `positive-control-adjudication` | `single-stage` |

`sheets` is an array in the plan's declared order. Each entry has exactly:

| key | value |
|---|---|
| `sheet` | confined POSIX path to the scored sheet, relative to the plan's directory |
| `session_dir` | confined POSIX path to its sealed I1 session directory, relative to the plan's directory |
| `sheet_sha256` | lowercase 64-hex SHA-256 of the raw sheet |
| `sheet_byte_count` | positive JSON integer, not a boolean |
| `provenance_sha256` | lowercase 64-hex SHA-256 of the terminal I1 `provenance.json` bytes |

Duplicate paths within either path field and duplicate digests within either
digest field are rejected. Strict mode requires at least one sheet; each
positive-control workflow admits at most one sheet. Track A upstream blinded
sheets are already carryover-pinned by the adjudication sheet and are not
admitted as scored sheets by this plan. Plan JSON must be strict UTF-8 JSON:
duplicate keys, non-finite constants, and overflowing float literals are
rejected. Unknown keys are rejected at both object levels.

## 3. Check and outcome

```sh
python3 scripts/validate_scored_sheet_evaluation_plan.py PLAN --plan-sha256 EXPECTED_SHA256
```

The checker verifies the supplied raw plan digest against an independent pin
before interpreting the plan. It reads each strict-mode sheet once, checks
its hash and byte count, and independently recomputes the scored-sheet
provenance verdict over those same bytes using its session. The verdict must
be bound, match the plan workflow and the table above, and bind the exact
plan-pinned terminal provenance artifact. Plan and sheet reads refuse
non-regular files and symlink path components; session paths refuse symlink
components and the verifier checks the session artifacts.

The read-only CLI prints JSON with `outcome`, `plan_sha256`,
`provenance_binding_required`, `sheets`, `problems`, and `boundary`.

- `verified`, exit 0: strict policy enabled and every declared sheet
  verified. The output array contains each sheet SHA-256, terminal
  provenance SHA-256, and recomputed canonical `verdict_sha256` in plan order.
- `not_established`, exit 0: plan valid, strict policy disabled. No sheet or
  session is accessed, and the output array is empty.
- `not_established`, exit 1: invalid plan, mismatched plan pin, or any
  missing, unsafe, or unbound required sheet/session. No partial verified
  inventory is emitted. `problems` is nonempty. The observed plan digest is
  null if unavailable, and the policy value is null if the plan was not valid.

The boundary is the verifier's exact boundary: channel attribution and
process evidence only. The check does not validate sheet judgments, score
them, claim independence, change `human_approved`, or promote
`auto_provisional` to approval or production acceptance.

## Score execution

The `score` subcommands of `scripts/t7c2_blinded_packets.py` and
`scripts/track_a_adjudication.py`, and the
`scripts/build_starlette_positive_control_closeout_report.py` and
`scripts/build_werkzeug_positive_control_closeout_report.py` commands accept
`--evaluation-plan PLAN --plan-sha256 HEX --output REPORT` alongside their
usual score inputs. This mode requires
`provenance_binding_required: true` and cannot be combined with
`--sheet-provenance`. Supply the plan's sheet paths relative to the current
working directory or as absolute paths, in exactly the plan's order; the plan
itself locates them relative to its own directory. Aliases through symlinks
are not accepted. In Track A the inventory is finding-adjudication sheets,
not the upstream blinded sheets; the latter still have to pass the existing
carryover checks.

The scorer consumes the exact verified input bytes, reruns its ordinary
validation, and writes only after successful scoring. In this mode reports
are write-once (identical regeneration is permitted). The JSON score object
adds `execution_binding`; the two Markdown closeouts render the same object
in a JSON block under “Evaluation-plan execution binding”. Its keys are
`plan_sha256`, `sheet_order` (the ordered plan-relative paths), `sheets`
(a map from each such path to `sheet_sha256`, `provenance_sha256`,
`verdict_sha256`, and `intake_session_id`), and `boundary`.
Reports without this mode are unchanged.

For independent verification, run the same scorer with the same scoring
arguments and evidence and add `--verify-report-sha256 HEX`, supplying the
report digest obtained independently of the candidate report. Use the same
path spellings where a closeout renders input paths as text. The verifier
rechecks the pinned plan and sealed sessions, regenerates the complete
report in memory, and requires both the independent report digest and exact
byte equality. It writes nothing. A verified replay exits zero with
`outcome: verified`; a rejected binding, digest, or replay is
`not_established` and exits nonzero. The report never supplies replay inputs
and adding either binding field after the fact is insufficient.
Verification establishes reproducibility against the checked bytes, not
when or by whom a historical process ran. A party requiring historical
execution evidence must obtain the original report digest from a trusted
run observation rather than hashing the candidate and treating that as
an independent pin.
