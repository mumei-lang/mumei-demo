# Human intake operator guide

Pick a workflow below, open a private session, then use a channel to collect
only the respondent's answers. See [pending questions](pending-human-judgment.md)
for what is ready to ask and what is still blocked. Commands run from the
`mumei-demo` root with Bash; set variables to real pinned inputs and private
scratch paths outside `proofs/`. Use `umask 077`. Each respondent and stage
gets a fresh session. The [gap audit](analysis/2026-12-13-human-intake-gap-audit.md)
explains why intake and approval are kept separate.

## Prepare the workflow's question packet

Initialize the optional argument arrays before selecting a workflow:

```bash
evidence=() prior_init=() prior=() validator=()
```

### Starlette and Werkzeug positive controls

Run once per target. Set `target=starlette` with
`root=proofs/oss_positive_control_starlette_form_limit`, or
`target=werkzeug` with `root=proofs/oss_positive_control_werkzeug_multipart_limit`.

```bash
python3 "scripts/build_${target}_positive_control_adjudication_packet.py" \
  --evidence-root "$root" --output-dir "$packet_dir"
workflow="$target-positive-control"
kind=positive-control-adjudication stage=single-stage
template="$packet_dir/adjudication-template.v0.json"
packets=(--input-artifact "$packet_dir/adjudication-packet.v0.json")
evidence=(--evidence-root "$root")
```

### Track A stage 1 — blinded

The coordinator uses pristine checkouts at the corpus pins and a private
random salt. Reuse the existing reviewer-safe distribution if available and
verified; otherwise generate and package it:

```bash
python3 scripts/track_a_adjudication.py generate-packets \
  --proof-dir proofs/oss_audit_track_a_v075_post1728 \
  --repo-source "hashicorp/go-retryablehttp=$retryablehttp_checkout" \
  --repo-source "urllib3/urllib3=$urllib3_checkout" \
  --repo-source "dtolnay/semver=$semver_checkout" \
  --repo-source "OpenZeppelin/openzeppelin-contracts=$openzeppelin_checkout" \
  --output-dir "$bundle" --salt "$private_salt"
python3 scripts/package_blinded_reviewer_distribution.py package --workflow track-a \
  --input-dir "$bundle" --output-zip "$reviewer_zip" --report-out "$private_report"
workflow=track-a kind=blinded-verdicts stage=blinded
template="$bundle/reviewer/blinded-verdicts-template.json"
packets=()
for file in "$bundle"/reviewer/packets/*.json; do packets+=(--input-artifact "$file"); done
validator=(--private-coordinator-dir "$bundle/coordinator")
```

Distribute only the reviewer-safe material. Keep the coordinator manifest,
answer key, salt and producer inputs away from the stage 1 reviewer.
Before collecting real answers, use the
[Track A intake rehearsal](human-intake-completion-runbook.md#track-a-intake-rehearsal-w8-2).

### Track A stage 2 — unblinded adjudication, still private

Use the same respondent handle, the same packet set, and the verified sealed
stage 1 session (`$stage1`). Do not substitute an unsealed draft.

```bash
python3 scripts/verify_scored_sheet_provenance.py verify --sheet-file "$stage1/sealed-sheet.json" \
  --session-dir "$stage1" &&
python3 scripts/track_a_adjudication.py generate-adjudication-template \
  --coordinator-dir "$bundle/coordinator" --blinded-verdicts "$stage1/sealed-sheet.json" \
  --output "$stage2_template"
```

Continue only if verification returned `bound` and template generation
succeeded. Keep the unblinded template private.

```bash
workflow=track-a kind=finding-adjudications stage=unblinded-adjudication
template="$stage2_template"
packets=()
for file in "$bundle"/reviewer/packets/*.json; do packets+=(--input-artifact "$file"); done
prior_sha=$(sha256sum "$stage1/provenance.json" | cut -d ' ' -f1)
prior_init=(--prior-stage-provenance-sha256 "$prior_sha")
prior=(--prior-session-dir "$stage1")
validator=(--private-coordinator-dir "$bundle/coordinator" "${prior[@]}")
```

### T7 C2 — blinded

Start only after a separate human author supplies the
[private seed](analysis/2026-12-09-human-decision-backlog-and-t7c2-reviewer-kit.md#21-author-a-private-cohort-seed).
Use a clean, pinned sibling `mumei-agent` checkout with Z3 support. Use a
fresh bundle and a separate private coordinator directory:

```bash
mkdir -m 700 -- "$coordinator"
python3 scripts/t7c2_blinded_packets.py generate-from-seed \
  --seed-file "$private_seed" --out-dir "$bundle" \
  --answer-key-out "$coordinator/answer-key.json" \
  --cohort-out "$coordinator/built-cohort.json" --salt "$private_salt"
cp -- "$bundle/packets_manifest.json" "$coordinator/manifest.json"
python3 scripts/package_blinded_reviewer_distribution.py package --workflow t7c2 \
  --input-dir "$bundle" --answer-key "$coordinator/answer-key.json" \
  --output-zip "$reviewer_zip" --report-out "$private_report"
workflow=t7c2 kind=reviewer-verdicts stage=single-stage
template="$bundle/verdict_sheet_template.json"
packets=()
for file in "$bundle"/packets/*.json; do packets+=(--input-artifact "$file"); done
validator=(--private-coordinator-dir "$coordinator")
```

Never substitute a rehearsal cohort. Share only reviewer-safe materials;
the seed, built cohort, manifest used for validation, key and salt stay private.

### v0.7.7 release decision

Supply the exact target commits and evidence references via the
[release context](schemas/release-decision-family-v0.md). Packet generation
defaults to the v0.7.7 profile; do not reuse a v0.7.6 or v0.7.5 packet.
Existing v0.7.6 and v0.7.5 packets remain validatable because the embedded
release selects the matching legacy profile automatically. Packet and blank
sheet generation are standalone:

```bash
python3 scripts/release_decision_sheet.py generate-packet --context "$release_context" --out "$release_packet"
python3 scripts/release_decision_sheet.py draft --packet "$release_packet" --out "$release_template"
```

For v0.7.7 and historical v0.7.6 packets, `defer` on a built-in non-blocking
prerequisite (Track A stage 1/2, T7 C2, live Sigsum, or production
acceptance) does not prevent an overall `go`; the reason is still required.
A deferred operator-added prerequisite remains blocking. Release completion
is available on `main` ([PR #919](https://github.com/mumei-lang/mumei-demo/pull/919)).

On an older checkout that does not offer `release-decision` in `human_intake.py init --help`,
have the maintainer fill the standalone draft (save it as `$answered_sheet`),
then run `python3 scripts/release_decision_sheet.py validate --packet "$release_packet" --sheet "$answered_sheet"`.
That is validation, not an intake attestation. On `main`, use:

```bash
workflow=release-decision kind=release-decision stage=single-stage
template="$release_template"
packets=(--input-artifact "$release_packet")
```

## Open the session and collect answers

Set `session` to a fresh path and `respondent` to the respondent's chosen
handle. Stop if any command fails or a digest is unavailable.

```bash
mkdir -m 700 -- "$session"
binding=$(python3 scripts/human_intake_wizard.py binding-digest --template "$template" "${packets[@]}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["cohort_binding_sha256"])')
python3 scripts/human_intake.py init --session-dir "$session" --workflow "$workflow" \
  --sheet-kind "$kind" --review-stage "$stage" --reviewer-pseudonym "$respondent" \
  --cohort-binding-sha256 "$binding" "${prior_init[@]}"
inputs=(--session-dir "$session" --template "$template" "${packets[@]}" "${evidence[@]}")
python3 scripts/human_intake_wizard.py start "${inputs[@]}" "${prior[@]}"
```

- **Terminal:** Run `python3 scripts/human_intake_wizard.py run "${inputs[@]}" "${prior[@]}"`,
  then `python3 scripts/human_intake_wizard.py finish "${inputs[@]}" "${prior[@]}"`
  and `python3 scripts/human_intake_completion.py export "${inputs[@]}" --channel manual-terminal`.
  Use `$session/wizard-answer-transcript.json` for prepare.
- **AI agent / Devin chat / private file:** Follow the runbook's
  [question and answer commands](human-intake-completion-runbook.md#2-collect-only-the-respondents-answers)
  with `--channel ai-agent-relay`, `devin-chat`, or `private-file`. Ask only the
  current question and retain the exact response. Pass `--mediator-identity`
  for agent/chat when preparing or attesting. A relay is not the respondent.
- **GitHub issue / PR comment:** Use `--channel github-issue-comment` or
  `github-pr-comment` only for disclosure-cleared positive-control or release
  content. The respondent posts the final bare JSON transcript and later the
  exact statement in a separate comment. Save each unmodified comment object
  using `gh api "repos/$owner/$repo/issues/comments/$comment_id" > "$comment_file"`
  (issue-style comments, including a PR conversation), or
  `gh api "repos/$owner/$repo/pulls/comments/$comment_id" > "$comment_file"`
  (PR review comment). For release add `--allow-public-release-comments` to
  each completion command using a GitHub channel. **Never use public comments
  for Track A (either stage) or T7 C2.** Use a relay for these workflows only
  if authorized for the material and able to keep it private.

Run the runbook's [prepare and attest commands](human-intake-completion-runbook.md#3-validate-and-present-the-digest)
with the workflow's `"${validator[@]}"` options and any channel-specific
confirmation or mediator flags. The coordinator runs private validation
off-channel. Show the completed sheet, digest, nonce, and exact validation
result before requesting the statement. Record the respondent's own role and
independence declarations; the seal binds the captured bytes, not identity,
independence, correctness, human approval or production acceptance. A release
attestation is not a release signature or permission to execute a release.

## Migration decisions use a separate GitHub command

Run `python3 scripts/generate_decision_packets.py` to generate packets, or
`python3 scripts/generate_decision_packets.py --check` to check the committed
ones. Read the packet at `scenarios/$lane/decision_packets/$row.json`. Use
[the structured command format and policy](analysis/2026-12-04-human-decision-ingestion.md#the-safe-comment-format-for-a-real-decision).
Use v0 for `accept`, `reject`, or `defer`; `narrow_domain` requires
[v1 with an explicit restriction](analysis/2026-12-09-human-decision-backlog-and-t7c2-reviewer-kit.md#blank-structured-decision-template-for-human-posting),
and `reformulate` requires [v2 with revised clauses](analysis/2026-12-04-reformulate-application-machinery.md).
The authorized respondent posts the exact JSON
on the row's linked issue, with no fences or surrounding text. Terminal, AI
or chat can help the respondent read the packet and prepare the command,
but a chat answer or intake seal is not the required GitHub event.

```bash
python3 scripts/retrieve_decision_event.py --url "$event_url" --output "$event_file"
python3 scripts/ingest_human_decision.py --event "$event_file" \
  --packet "scenarios/$lane/decision_packets/$row.json" \
  --lane "$lane" --row "$row" --open-rows "$open_rows"
```

Set `open_rows` to the current comma-separated open row IDs for that lane;
do not copy a historical list. The ingestion command checks the pinned event
and policy; it does not apply a decision.
