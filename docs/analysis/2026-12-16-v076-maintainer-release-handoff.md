# Mumei v0.7.6 maintainer release handoff

Date: 2026-12-16
Status: release-candidate handoff only. This document is not a release decision, not production acceptance, and does not authorize tagging or publication.

## 1. Current verified state

| Item | State |
|---|---|
| Release candidate commit on `main` | `b0a7592e5371d3ecf397bd512c617d14fd86f96d` |
| Candidate tree | `42b71715beb9f2b54d138f97c30071ea0dadce88` |
| Pre-merge tested PR head | `9ca8acf42f109514bd3892a72780dc3fad92727b` |
| Tree equality | The final `main` merge commit and the tested PR head have the same tree |
| Version | `0.7.6` in `Cargo.toml` and versioned workspace members |
| `develop` vs `main` content | `.github/release-signing-keys` is the only intentional difference from `develop` |
| mumei preparation PR | https://github.com/mumei-lang/mumei/pull/1813 — merged |
| Import certificate trust fix | https://github.com/mumei-lang/mumei/pull/1815 — merged as `01f0ca94d0a4d29129c0edb18b05adb448808b9c`; CI 8/8 passed |
| Main sync PR | https://github.com/mumei-lang/mumei/pull/1814 — merged as `b0a7592e5371d3ecf397bd512c617d14fd86f96d`; CI 11/11 passed on the same tree |
| Devin Review findings on main sync | Both original findings triaged as resolved by the `#1815` fix; no separate fresh automated review result is available for the final sync head, so the pre-merge CI result and local review are the validation evidence |
| v0.7.6 decision tooling | https://github.com/mumei-lang/mumei-demo/pull/952 — merged as `cb1d20d4d8961d8da30417eb6b894cb139d34e6a`; https://github.com/mumei-lang/mumei-demo/issues/951 is closed |
| Independent human evaluation | https://github.com/mumei-lang/mumei-demo/issues/938 remains open and is a non-blocking release deferral, not completed work |

The dry-run release workflow has **not** been run yet. The preparing automation could not dispatch it because its GitHub integration lacks workflow-dispatch permission, so a maintainer or another actor with that permission must run it.

## 2. Maintainer step 1 — confirm the candidate and signing key custody

```bash
cd <mumei-checkout>
git fetch origin main
git rev-parse origin/main
# expected: b0a7592e5371d3ecf397bd512c617d14fd86f96d

git show origin/main:Cargo.toml | grep '^version = "0.7.6"$'
git show origin/main:.github/release-signing-keys
```

Confirm out-of-band that the maintainer controls the private SSH signing key corresponding to the public key in `.github/release-signing-keys` on `origin/main`. Do not commit, paste, or log the private key.

## 3. Maintainer step 2 — run the release workflow in dry-run mode

Dry-run builds the full release matrix and runs the packaged-artifact smoke gate, but skips GitHub Release upload. It does **not** exercise the real tag signature or publication gates.

Either use GitHub UI (**Actions → Release → Run workflow → Branch: main → dry_run: true**) or run:

```bash
gh workflow run release.yml \
  --repo mumei-lang/mumei \
  --ref main \
  -f dry_run=true

gh run list \
  --repo mumei-lang/mumei \
  --workflow release.yml \
  --branch main \
  --event workflow_dispatch \
  --limit 5

gh run watch <run-id> --repo mumei-lang/mumei --exit-status
```

Expected matrix artifacts:

- `mumei-x86_64-apple-darwin.tar.gz`
- `mumei-aarch64-apple-darwin.tar.gz`
- `mumei-x86_64-unknown-linux-gnu.tar.gz`
- `mumei-aarch64-unknown-linux-gnu.tar.gz`
- `mumei-x86_64-unknown-linux-musl.tar.gz`
- `mumei-x86_64-pc-windows-msvc.zip`

Do not proceed to the decision/tag step if the dry-run fails.

## 4. Maintainer step 3 — record the v0.7.6 go/no-go decision

Use the v0.7.6 decision tooling from `mumei-demo`; do not reuse a v0.7.5 packet.

```bash
cd <mumei-demo-checkout>
git fetch origin main
git checkout cb1d20d4d8961d8da30417eb6b894cb139d34e6a
umask 077
mkdir -p "$HOME/private/mumei-v076-release-decision"
```

A minimal context template is below. Save it as `context.json` in the private decision directory. Before use, verify each referenced file independently and add or replace evidence pins if the maintainer relies on additional evidence, especially dry-run evidence stored in a pinned repository. Any context change requires regenerating the packet and asking again.

```json
{
  "target_repos": [
    {
      "repo": "mumei-lang/mumei",
      "commit": "b0a7592e5371d3ecf397bd512c617d14fd86f96d"
    }
  ],
  "automated_evidence": [
    {
      "task_id": "release-scope-changelog",
      "repo": "mumei-lang/mumei",
      "commit": "b0a7592e5371d3ecf397bd512c617d14fd86f96d",
      "path": "docs/CHANGELOG.md",
      "sha256": "928a3d7ce0349790e1faf8ae347ddd35caa5e4a8ac8d9706eeed85faa463bd2f"
    },
    {
      "task_id": "release-readiness-policy",
      "repo": "mumei-lang/mumei",
      "commit": "b0a7592e5371d3ecf397bd512c617d14fd86f96d",
      "path": "docs/RELEASE_READINESS.md",
      "sha256": "4b94eeb1a28cec863b2b46fe991bddf9f492b056d5452b37ae34d85caaf2b5b4"
    },
    {
      "task_id": "release-verification-policy",
      "repo": "mumei-lang/mumei",
      "commit": "b0a7592e5371d3ecf397bd512c617d14fd86f96d",
      "path": "docs/RELEASE_VERIFICATION.md",
      "sha256": "249d2f153e4b7abbe6398ff89eb7abdd97ca461f4383667fa10d3b40b06c9501"
    },
    {
      "task_id": "decision-tooling-validation",
      "repo": "mumei-lang/mumei-demo",
      "commit": "cb1d20d4d8961d8da30417eb6b894cb139d34e6a",
      "path": "docs/analysis/2026-12-16-v076-release-decision-tooling.md",
      "sha256": "bc199d7a517ef8eed3b202e13c8bbcd26287062417178eef1671896cd4aa7cfe"
    },
    {
      "task_id": "decision-tooling-schema",
      "repo": "mumei-lang/mumei-demo",
      "commit": "cb1d20d4d8961d8da30417eb6b894cb139d34e6a",
      "path": "docs/schemas/release-decision-family-v0.md",
      "sha256": "6091ac199d7d279ff51a15a352210c0b14e168b2a4c643a8785f8eeff1968230"
    }
  ],
  "additional_prerequisites": []
}
```

Recommended default: keep `additional_prerequisites` empty unless the maintainer explicitly considers migration rows, the separate ymd2ord review, or another open item release-relevant. The v0.7.6 built-in inventory already covers Track A stage 1/2, T7 C2, live Sigsum, and production acceptance. If an operator-added prerequisite is deferred, overall `go` is blocked; built-in non-blocking deferrals do not block `go`, but still require a reason.

The evidence entries above pin review inputs; they do not by themselves prove
that the dry-run or PR checks passed. The maintainer must inspect those external
results before recording overall `go`.

Generate the packet and blank sheet:

```bash
repo=<mumei-demo-checkout>
work="$HOME/private/mumei-v076-release-decision"
cd "$work"
python3 "$repo/scripts/release_decision_sheet.py" generate-packet \
  --context context.json \
  --out packet.json
python3 "$repo/scripts/release_decision_sheet.py" draft \
  --packet packet.json \
  --out blank-sheet.json
```

If the context above is used with the same values, the generated canonical
packet SHA-256 is
`c8b6cc621c475fe67c22f6bba27d9f2916034781fcb1fdca76694251f00d5ae1` and the blank
sheet SHA-256 is `c5734e091b4437ba621edbe3aaf01452280be7ab05ad15c0e12cf362475b27db`.
Any evidence or prerequisite change must produce a different packet and requires
the maintainer to answer the new packet.

Collect the maintainer's answers through the release intake flow rather than
hand-editing the blank sheet. For each built-in prerequisite, the maintainer
records `accept` or `defer` with a reason. `accept` means proceeding while the
item remains unresolved; it does not mean the item is complete. The maintainer
then records overall `go` or `defer` with its own reason. A terminal intake
session looks like this:

```bash
repo=<mumei-demo-checkout>
work="$HOME/private/mumei-v076-release-decision"
packet="$work/packet.json"
template="$work/blank-sheet.json"
session="$work/intake-session"
respondent="<maintainer-handle>"
packets=(--input-artifact "$packet")
mkdir -m 700 -- "$session"

binding=$(python3 "$repo/scripts/human_intake_wizard.py" binding-digest \
  --template "$template" "${packets[@]}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["cohort_binding_sha256"])')
python3 "$repo/scripts/human_intake.py" init \
  --session-dir "$session" \
  --workflow release-decision \
  --sheet-kind release-decision \
  --review-stage single-stage \
  --reviewer-pseudonym "$respondent" \
  --cohort-binding-sha256 "$binding"

inputs=(--session-dir "$session" --template "$template" "${packets[@]}")
python3 "$repo/scripts/human_intake_wizard.py" start "${inputs[@]}"
python3 "$repo/scripts/human_intake_wizard.py" run "${inputs[@]}"
python3 "$repo/scripts/human_intake_wizard.py" finish "${inputs[@]}"
python3 "$repo/scripts/human_intake_completion.py" export "${inputs[@]}" \
  --channel manual-terminal
python3 "$repo/scripts/human_intake_completion.py" prepare "${inputs[@]}" \
  --channel manual-terminal \
  --transcript "$session/wizard-answer-transcript.json"
```

Present the completed sheet, output digest, challenge nonce, validation outcome
and validation digest to the maintainer. Ask them to return the displayed
statement format with their own role and independence choices; do not supply
those choices or the statement for them. Save the returned statement verbatim,
then seal using the indexes printed by `prepare`:

```bash
python3 "$repo/scripts/human_intake_completion.py" attest "${inputs[@]}" \
  --channel manual-terminal \
  --statement-file "$statement_file" \
  --answer-capture-index "$answer_index" \
  --validation-index "$validation_index"
```

Intake validation is structural/digest validation only. It does not authenticate
the maintainer, verify evidence truth, approve release execution, sign anything,
or establish production acceptance. A sealed release sheet also grants no release
execution or signing authority.

## 5. Maintainer step 4 — only after explicit overall `go`, create and push the signed tag

Use the exact approved candidate commit. Do not tag before the sealed intake records overall `go`.

```bash
cd <mumei-checkout>
git fetch origin main
git rev-parse origin/main
# expected before tagging: b0a7592e5371d3ecf397bd512c617d14fd86f96d

git -c gpg.format=ssh \
  -c user.signingkey=<path-to-private-ed25519-key> \
  tag -s v0.7.6 \
  -m "Mumei v0.7.6" \
  b0a7592e5371d3ecf397bd512c617d14fd86f96d

python3 scripts/check_release_tag.py --repo . --tag v0.7.6
```

Only if local validation passes:

```bash
git push origin v0.7.6
```

The pushed tag starts the real release workflow. Monitor it:

```bash
gh run list \
  --repo mumei-lang/mumei \
  --workflow release.yml \
  --event push \
  --limit 5

gh run watch <run-id> --repo mumei-lang/mumei --exit-status
```

A successful run creates the GitHub Release, `SHA256SUMS.txt`, artifact attestations, the Pages installer refresh, and the Homebrew tap update when its token is valid. A missing or invalid Homebrew token is warned and skipped by the workflow; the GitHub Release artifacts remain the source of truth.

## 6. Maintainer step 5 — verify the published release independently

```bash
cd <mumei-checkout>
git fetch --tags origin
python3 scripts/check_release_tag.py --repo . --tag v0.7.6

mkdir -p "$HOME/private/mumei-v076-artifact-verify"
cd "$HOME/private/mumei-v076-artifact-verify"

gh release download v0.7.6 \
  --repo mumei-lang/mumei \
  --pattern 'SHA256SUMS.txt' \
  --pattern 'mumei-*.tar.gz' \
  --pattern 'mumei-*.zip' \
  --clobber

sha256sum --check --ignore-missing SHA256SUMS.txt
# macOS: shasum -a 256 --check --ignore-missing SHA256SUMS.txt

for artifact in mumei-*.tar.gz mumei-*.zip SHA256SUMS.txt; do
  gh attestation verify "$artifact" \
    --repo mumei-lang/mumei \
    --signer-workflow mumei-lang/mumei/.github/workflows/release.yml \
    --source-ref refs/tags/v0.7.6
done
```

Interpretation boundary:

- `SHA256SUMS.txt` establishes downloaded-byte integrity only.
- Artifact attestation establishes GitHub Actions build provenance only.
- SSH tag verification establishes that the tag was signed by a key allowlisted on `main`.
- None of these establishes semantic correctness, independent proof re-verification, or production acceptance.

## 7. Remaining non-release work after publication

These remain separate from the release mechanics:

1. https://github.com/mumei-lang/mumei-demo/issues/938 — independent human evaluation remains open.
2. https://github.com/mumei-lang/mumei/issues/1768 — close or update the parent roadmap only after the maintainer decides how to record the release outcome and deferred items.
3. Production acceptance remains unestablished even after a successful release publication.
