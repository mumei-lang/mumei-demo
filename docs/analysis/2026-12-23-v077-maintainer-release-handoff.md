# Mumei v0.7.7 maintainer release handoff

Date: 2026-12-23
Status: release-candidate handoff only. This document is not a release decision, not production acceptance, and does not authorize tagging or publication.

## 1. Current verified state

| Item | State |
|---|---|
| Release candidate commit on `main` | `f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78` |
| Candidate tree | `7fa8002f4840cae72a8bd324839090d28cea21c9` |
| Pre-merge main-sync PR head | `f823ab1ea87e5ce6ccbc826c787403342f31534e` |
| Tree equality | The final `main` merge commit and the pre-merge main-sync PR head have the same tree |
| Version | `0.7.7` in `Cargo.toml` and versioned workspace members |
| `develop` vs `main` content | `.github/release-signing-keys` is the only intentional difference from `develop` |
| v0.7.7 preparation PR | https://github.com/mumei-lang/mumei/pull/2341 — merged as `c1f2987b9d878424434a29b5530da743c4c0d264`; CI 11/11 passed |
| Initial main sync PR | https://github.com/mumei-lang/mumei/pull/2342 — merged as `8270a1f7fce488483a51d388789ab997ca7dc24d`; CI 3/3 passed |
| Certificate integrity fix | https://github.com/mumei-lang/mumei/pull/2493 — merged as `c9f7d0173731360b0386d60892b774370ae5dfc4`; CI 8/8 passed; local full integration validation covered 228 test targets with 0 failures |
| Main sync after certificate fix | https://github.com/mumei-lang/mumei/pull/2504 — merged as `f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78`; CI 2/2 passed on the path-filtered lane; the pre-merge head tree is identical to final `main` |
| v0.7.7 decision tooling | https://github.com/mumei-lang/mumei-demo/pull/978 — merged as `0fc968db4a812a1df6502fc0850d185670a34c4f`; CI 6/6 passed |
| Independent human evaluation | https://github.com/mumei-lang/mumei-demo/issues/938 remains open and is a non-blocking release deferral, not completed work |

The release workflow dry-run was run against the final candidate after the certificate-integrity fix. See section 3 for the exact run and artifact digest pins.

## 2. Maintainer step 1 — confirm the candidate and signing key custody

```bash
cd <mumei-checkout>
git fetch origin main
git rev-parse origin/main
# expected: f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78

git show origin/main:Cargo.toml | grep '^version = "0.7.7"$'
git show origin/main:.github/release-signing-keys
git show origin/main:.github/release-signing-keys | sha256sum
# expected sha256: 9cf2f8fe3ab4d9b28168ddc2de4f77188aeb7f696b68375d6e6e336eb05a0710
```

Expected public-key line:

```text
mumei-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHa/WTa3ZiD52iKx1RRoVEvJS1y8ojo9ITj3Dk/L/HzK
```

Confirm out-of-band that the maintainer controls the private SSH signing key corresponding to the public key in `.github/release-signing-keys` on `origin/main`. Do not commit, paste, or log the private key.

## 3. Maintainer step 2 — inspect the completed dry-run evidence

The dry-run builds the full release matrix and runs the packaged-artifact smoke gate, but skips GitHub Release upload. It does **not** exercise the real tag signature or publication gates.

Completed dry-run evidence:

| Field | Value |
|---|---|
| Run | https://github.com/mumei-lang/mumei/actions/runs/51345844988 |
| Run ID | `51345844988` |
| Head branch | `main` |
| Head SHA | `f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78` |
| Event | `workflow_dispatch` with `dry_run=true` |
| Attempts | Attempt 1 had an environment-side `aarch64-apple-darwin` cancellation before runner pickup; attempt 2 re-ran the cancelled job on the same run/head SHA |
| Conclusion | `success` |
| Completed at | `2026-12-23T14:55:30Z` |

Inspect it independently:

```bash
gh run view 51345844988 \
  --repo mumei-lang/mumei \
  --json status,conclusion,headBranch,headSha,event,attempt,jobs

gh run view 51345844988 \
  --repo mumei-lang/mumei \
  --json jobs \
  --jq '.jobs[] | [.name,.status,.conclusion] | @tsv'
```

Expected matrix artifacts:

- `mumei-x86_64-apple-darwin.tar.gz`
- `mumei-aarch64-apple-darwin.tar.gz`
- `mumei-x86_64-unknown-linux-gnu.tar.gz`
- `mumei-aarch64-unknown-linux-gnu.tar.gz`
- `mumei-x86_64-unknown-linux-musl.tar.gz`
- `mumei-x86_64-pc-windows-msvc.zip`

### Dry-run artifact digest pins

The following SHA-256 values pin the packaged files contained in the workflow artifacts produced by dry-run run `51345844988` and downloaded after completion. They are evidence for what that dry-run built and smoke-tested. They are **not** expected to be the final GitHub Release asset digests: the real tag-triggered workflow rebuilds and uploads release assets.

| Workflow artifact | Artifact ID | Packaged file SHA-256 |
|---|---:|---|
| `mumei-x86_64-apple-darwin` | `17672832517` | `c0e0417f8a6c3bff69e3a6d26118221b2742689a4e554f86bad4a2026b7e85c3` |
| `mumei-aarch64-apple-darwin` | `17674961469` | `9a2b494d88aae4d889e5fed4c301737c8e0f88825ab81eb952ab5f092b7d8fe5` |
| `mumei-x86_64-unknown-linux-gnu` | `17667528183` | `9e1e371ffc7351acf3706cd5f8c0c1d049e9bfc2bed9b4f5843799ae721153ee` |
| `mumei-aarch64-unknown-linux-gnu` | `17669080234` | `936a83092a5e0bf5226f1e281f8a84e1153fdcea3af07186ea3954d620962dd1` |
| `mumei-x86_64-unknown-linux-musl` | `17669742632` | `d4cd6c5096cc1cf7dffb35ad1491637d475ac095c5fe3599e5710a7f0ef71f85` |
| `mumei-x86_64-pc-windows-msvc` | `17668842078` | `a81f36ab365a464d17e3de827ad30d8e3c96c1cd1daa87335a8e7065fc92288d` |

Recompute the packaged-file digests independently if desired:

```bash
artifacts=$(mktemp -d)
gh run download 51345844988 \
  --repo mumei-lang/mumei \
  --dir "$artifacts"
sha256sum "$artifacts"/*/* | sort -k2

gh api repos/mumei-lang/mumei/actions/runs/51345844988/artifacts \
  --jq '.artifacts[] | [.id,.name,.size_in_bytes] | @tsv'
```

Do not proceed to the decision/tag step unless the run head SHA is exactly the candidate commit, every build job succeeds, and `artifact-smoke` succeeds. The `release`, `redeploy-pages`, and Homebrew publication jobs are expected to be skipped in dry-run mode.

## 4. Maintainer step 3 — record the v0.7.7 go/no-go decision

Use the v0.7.7 decision tooling from `mumei-demo`; do not reuse a v0.7.6 or v0.7.5 packet.

```bash
cd <mumei-demo-checkout>
git fetch origin main
git checkout 0fc968db4a812a1df6502fc0850d185670a34c4f
umask 077
mkdir -p "$HOME/private/mumei-v077-release-decision"
```

A minimal context template is below. Save it as `context.json` in the private decision directory. Before use, verify each referenced file independently and add or replace evidence pins if the maintainer relies on additional evidence. Any context change requires regenerating the packet and asking again.

```json
{
  "target_repos": [
    {
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78"
    }
  ],
  "automated_evidence": [
    {
      "task_id": "release-scope-changelog",
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78",
      "path": "docs/CHANGELOG.md",
      "sha256": "f813e6d02b991531ce32f7b0e727d4ac28c393ee7aae203c59e57ceec39034b3"
    },
    {
      "task_id": "release-readiness-policy",
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78",
      "path": "docs/RELEASE_READINESS.md",
      "sha256": "fda5d6caaf9eb03adc9bb9feafa785cfcc275092dbd8d0396a8c9b4eb8fe8821"
    },
    {
      "task_id": "release-verification-policy",
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78",
      "path": "docs/RELEASE_VERIFICATION.md",
      "sha256": "249d2f153e4b7abbe6398ff89eb7abdd97ca461f4383667fa10d3b40b06c9501"
    },
    {
      "task_id": "certificate-integrity-policy",
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78",
      "path": "docs/PROOF_CERTIFICATE.md",
      "sha256": "47f8a2c6936ea88e5615375cfd0a71ae6ba659b2e311b38e36922f54a243e2f0"
    },
    {
      "task_id": "release-workflow-definition",
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78",
      "path": ".github/workflows/release.yml",
      "sha256": "6135bbc75819a18381d4dfaf2e66565be1db346881ca4b92293fcf61885f7758"
    },
    {
      "task_id": "release-signing-key-registration",
      "repo": "mumei-lang/mumei",
      "commit": "f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78",
      "path": ".github/release-signing-keys",
      "sha256": "9cf2f8fe3ab4d9b28168ddc2de4f77188aeb7f696b68375d6e6e336eb05a0710"
    },
    {
      "task_id": "decision-tooling-validation",
      "repo": "mumei-lang/mumei-demo",
      "commit": "0fc968db4a812a1df6502fc0850d185670a34c4f",
      "path": "docs/analysis/2026-12-23-v077-release-decision-tooling.md",
      "sha256": "73703b8a1c53b166ca74b6fd0bba0cd70eba8df7a8400f4c8856f9997f4506f2"
    },
    {
      "task_id": "decision-tooling-schema",
      "repo": "mumei-lang/mumei-demo",
      "commit": "0fc968db4a812a1df6502fc0850d185670a34c4f",
      "path": "docs/schemas/release-decision-family-v0.md",
      "sha256": "4dbd918949a545171ddfff582b3ef9ea15d092d71c576a10cb603d82aaccdbdd"
    },
    {
      "task_id": "decision-tooling-implementation",
      "repo": "mumei-lang/mumei-demo",
      "commit": "0fc968db4a812a1df6502fc0850d185670a34c4f",
      "path": "scripts/release_decision_sheet.py",
      "sha256": "01f3f1b8bfdfb5d65edbffe8e0ad1bb7c829954e498796fee4c7240ee952c9a5"
    }
  ],
  "additional_prerequisites": []
}
```

Recommended default: keep `additional_prerequisites` empty unless the maintainer explicitly considers migration rows, the separate ymd2ord review, or another open item release-relevant. The v0.7.7 built-in inventory already covers Track A stage 1/2, T7 C2, live Sigsum, and production acceptance. If an operator-added prerequisite is deferred, overall `go` is blocked; built-in non-blocking deferrals do not block `go`, but still require a reason.

The evidence entries above pin review inputs; they do not by themselves prove
that the dry-run or PR checks passed. The maintainer must inspect those external
results before recording overall `go`.

Generate the packet and blank sheet:

```bash
repo=<mumei-demo-checkout>
work="$HOME/private/mumei-v077-release-decision"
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
`033ba82fbbcce8bc2f91726e4d0f273d0269e087376960e49b6d61c7492143d1` and the blank
sheet SHA-256 is `edbf2970871accd97adf0d1ec16b6d9112d98dd4a9ae2523930dec001c621e92`.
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
work="$HOME/private/mumei-v077-release-decision"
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
# expected before tagging: f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78

git -c gpg.format=ssh \
  -c user.signingkey=<path-to-private-ed25519-key> \
  tag -s v0.7.7 \
  -m "Mumei v0.7.7" \
  f953ec8bea8bbefdf0a4d1f36384ad9a73b45e78

git -c gpg.ssh.allowedSignersFile=.github/release-signing-keys tag -v v0.7.7
python3 scripts/check_release_tag.py --repo . --tag v0.7.7
```

Only if local validation passes:

```bash
git push origin v0.7.7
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
git -c gpg.ssh.allowedSignersFile=.github/release-signing-keys tag -v v0.7.7
python3 scripts/check_release_tag.py --repo . --tag v0.7.7

mkdir -p "$HOME/private/mumei-v077-artifact-verify"
cd "$HOME/private/mumei-v077-artifact-verify"

gh release download v0.7.7 \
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
    --source-ref refs/tags/v0.7.7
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
2. https://github.com/mumei-lang/mumei-demo/issues/468 — live Sigsum acquisition remains deferred.
3. Track A stage 1/2, T7 C2, live Sigsum, and production acceptance remain governed by the explicit decisions recorded in the sealed release sheet.
4. Production acceptance remains unestablished even after a successful release publication.
