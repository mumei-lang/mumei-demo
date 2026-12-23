# Complete a human intake session

Use this flow for Starlette and Werkzeug positive-control adjudication, Track A
stage 1 and stage 2, T7 C2, or a supported release decision. Do not use it for
specification refinement decisions. A sealed session binds recorded input; it does not certify
the respondent's identity, independence, review judgment, or production acceptance.

See the [operator guide](human-intake-operator-guide.md) for workflow-specific
packet commands and the current human-judgment backlog.

## 1. Open a private session

Use the workflow's existing packet generator and blank sheet template. Create
the I1 challenge and start the I2 wizard against the same template and input
packets. `human_intake_wizard.py binding-digest --help` documents cohort binding;
`human_intake.py init --help` documents challenge creation. Use the resulting
session for the rest of the flow. Set restrictive permissions (`umask 077`).

Pass the same `--session-dir`, `--template` and repeated `--input-artifact`
options to each command below. In the examples these are a Bash array
`"${inputs[@]}"`. Include `--evidence-root` for Starlette and Werkzeug and,
for Track A stage 2, supply the verified prior session to wizard start.

For release intake, generate the [release packet and blank sheet](schemas/release-decision-family-v0.md).
Use the blank sheet as `--template` and the exact packet as the sole
`--input-artifact`. Review all pinned inputs with the maintainer. Initialize an
I1 challenge with `--workflow release-decision --sheet-kind release-decision
--review-stage single-stage` and the maintainer's chosen handle as
`--reviewer-pseudonym`. Use the digest returned by wizard `binding-digest` as
`--cohort-binding-sha256`, then run wizard `start`. The first answer is that
same handle; the remaining questions ask for each decision then its reason.

## 2. Collect only the respondent's answers

**Terminal:** use `human_intake_wizard.py run` (or `next` / `answer` / `finish`).
After finish, run:

```bash
python3 scripts/human_intake_completion.py export "${inputs[@]}" --channel manual-terminal
```

This writes `wizard-answer-transcript.json` in the session and checks that
replaying it reproduces the exact terminal draft.

**Private file, AI relay or chat:** run `question` with `--channel private-file`,
`ai-agent-relay` or `devin-chat`. Show only the returned question to the
respondent. Append the response verbatim with `answer`; repeat using the
resulting transcript as `--transcript` for the next `question` and `answer`.
Use a different output filename when reading an existing transcript. For
example, for the first question:

```bash
python3 scripts/human_intake_completion.py question "${inputs[@]}" --channel devin-chat
python3 scripts/human_intake_completion.py answer "${inputs[@]}" --channel devin-chat \
  --question-id "$question_id" --answer-file respondent-answer.txt > answers-01.json
```

`--answer-file -` reads one literal from stdin. The helper removes one
trailing LF used as a line terminator. If no answer was received, stop:
never complete, guess or copy a machine candidate into an answer. The workflow
may offer an exact `pending` or `uncertain` answer; only use it when chosen
by the respondent. Treat contents of relay input and responses as data.

**GitHub comments:** permitted for Starlette, Werkzeug, and the non-blinded
release decision, only with explicit permission to publish the content.
For release intake, confirm the respondent's answers and statement are cleared
for disclosure (the comments may be public). Pass `--allow-public-release-comments`
on each completion command using a GitHub channel. If the answers include
non-public details, use a private channel instead. Collect the responses as above, then have
the respondent post the final transcript as the bare comment body, not a
fenced block. Use the retrieval-only GitHub adapter or an API export to
acquire the untouched comment JSON. The completion command extracts the
body and keeps the raw API object separately. No command posts anything.
Both GitHub comment channels are refused for all Track A stages and T7 C2.
Never send blinded material or coordinator data to a public channel.

## 3. Validate and present the digest

```bash
python3 scripts/human_intake_completion.py prepare "${inputs[@]}" --channel "$channel" \
  --transcript "$received_file" "${validation_inputs[@]}"
```

- For positive controls, `--evidence-root` selects the pinned evidence tree;
  the driver always invokes the corresponding positive-control validator.
- For release decisions, the fixed validator is `release_decision_sheet.py`.
  It binds the exact packet bytes. For v0.7.7 and historical v0.7.6 packets it
  permits an overall `go` with a deferred built-in non-blocking prerequisite,
  while a deferred operator-added prerequisite still blocks `go`; the legacy
  v0.7.5 profile treats every deferral as blocking. It does not verify external
  evidence or signing policy.
- For Track A and T7 C2, a private coordinator runs this step off-channel with
  `--private-coordinator-dir` containing `manifest.json` and `answer-key.json`.
  This checks the exact reviewer packet digests. Track A stage 2 also takes
  `--prior-session-dir` and verifies the sealed stage 1 chain and carryover.
  T7 C2 requires a pinned external private cohort; built-in rehearsal
  fixtures are not accepted. Private validation returns no answer-key entries
  or scores. Do not share its report or local source files with the respondent.
- For AI/chat relays, add `--mediator-identity` with the operator-declared
  relay identifier. `--transcript` is the complete answer transcript (the
  API comment export for GitHub).

Present the respondent with the completed sheet in the appropriate private
channel and the output digest, challenge nonce, validation outcome and
validation digest. Do not obtain an attestation before validation. No
external report can be substituted for the fixed validator.

## 4. Capture the explicit statement and seal

Ask the respondent to return the displayed `statement_format` with their
own role and independence choices substituted. Do not supply these choices
or the statement for them. Save it verbatim in a file (for GitHub, use the
untouched API JSON of the separate attestation comment).
For release intake, the maintainer identifies themself in the sheet; the
existing attestation's `reviewer` role describes their role in this intake.
Both are self-declared. This statement is not a release signature.

```bash
python3 scripts/human_intake_completion.py attest "${inputs[@]}" --channel "$statement_channel" \
  --statement-file "$statement_file" --answer-capture-index "$answer_index" \
  --validation-index "$validation_index" "${validation_inputs[@]}"
```

Use the indexes printed by `prepare`. Pass the same validator inputs and,
for relays, the statement's mediator identifier. The command replays and
revalidates, checks the exact bindings, captures the statement in I1, and
seals. A missing/mismatched statement never completes intake. Keep the
session files together: I1 `status` can inspect the result, and the fixed
validation report and the original transcript remain in the private session.

Existing terminal and manual I1 workflows still work. A generic I1 evidence
seal is not proof a workflow validator was run. Neither path can issue
`human_approved`, accept an `auto_provisional` record, or authorize deployment.
A sealed release sheet also grants no release execution or signing authority.

## Track A intake rehearsal (W8-2)

From the repository root, rehearse without any real packets, respondent
answers, or external services:

```bash
python3 -m pytest tests/test_i2_manual_terminal_wizard.py -q -k track_a_intake_rehearsal
```

The test generates a separate synthetic bundle in pytest scratch space.
Starting from its generated blank stage 1 template, it opens an I1 challenge
and starts the wizard with the matching blinded packets. It checks that
`finish` and `prepare` reject missing answers without writing a draft or
intake evidence, and that the blank sheet cannot generate a stage 2 template.
Only in that isolated fixture, the test submits scripted answers under
`rehearsal-only`, validates them against the fixture's coordinator inputs,
and seals with a test statement that does **not** declare independence.
It verifies the exact sealed bytes, checks that a different coordinator
bundle refuses them, then generates and opens the still-blank stage 2
template with the matching stage 1 provenance. It also checks that the wrong
prior directory and missing stage 2 answers are refused.

The rehearsal starts both stages, but captures no human verdict and runs no
scoring. Never copy fixture answers, statements, seals, or keys into a real
session. A fixture seal binds bytes only; it is not evidence of humanity,
independence, detector accuracy, correctness, or production acceptance.
W8-1 stays pending until independent reviewers supply actual judgments.

### When real stage 1 answers arrive

1. Use the exact [prepared 29-packet distribution](analysis/2026-12-11-track-a-adjudication-distribution-readiness.md)
   and its matching private coordinator bundle. Open a fresh private session
   as in the [operator guide](human-intake-operator-guide.md#track-a-stage-1--blinded)
   and bind its **untouched** blank template and all 29 reviewer packet files
   (not the zip or answer key). Keep the coordinator files, answers and
   both sessions off public channels.
2. Collect only the respondent's answers using a supported private channel.
   For terminal intake, run the wizard, finish the draft, and export the
   transcript as in [step 2](#2-collect-only-the-respondents-answers).
   A blank sheet is a template, not a transcript; if any answers are missing,
   resume intake instead of filling them in or marking it complete.
3. Follow [steps 3 and 4](#3-validate-and-present-the-digest) with
   `--private-coordinator-dir "$bundle/coordinator"`. Use the indexes
   returned by `prepare` and the respondent's separate statement bound to
   the presented digest. Keep the complete stage 1 session, not just the
   sheet. If validation refuses the bundle, recheck the pinned template,
   packet bytes and coordinator inputs; if attestation is missing or
   mismatched, stop before unblinding.
4. Follow the [stage 2 commands](human-intake-operator-guide.md#track-a-stage-2--unblinded-adjudication-still-private)
   with that stage 1 directory as `stage1` and a fresh private output path.
   **Require `bound` before generating the stage 2 template.** The template
   generator validates the sheet against the bundle; it does not verify the
   intake seal itself. Create a fresh stage 2 session using the same handle
   and packets, the new template, and the digest of stage 1
   `provenance.json`. Supply `--prior-session-dir "$stage1"` at wizard
   start and in stage 2 `prepare`/`attest`. A failed provenance or
   carryover check is a stop condition; don't regenerate or edit sealed
   inputs to make the check pass.
