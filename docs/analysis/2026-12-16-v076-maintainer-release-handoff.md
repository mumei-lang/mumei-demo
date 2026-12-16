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
| `develop` vs `main` content | The release-sync PR preserved `.github/release-signing-keys` as the only intentional difference from `develop` before merge |
| mumei preparation PR | https://github.com/mumei-lang/mumei/pull/1813 — merged |
| Import certificate trust fix | https://github.com/mumei-lang/mumei/pull/1815 — merged as `01f0ca94d0a4d29129c0edb18b05adb448808b9c`; CI 8/8 passed |
| Main sync PR | https://github.com/mumei-lang/mumei/pull/1814 — merged as `b0a7592e5371d3ecf397bd512c617d14fd86f96d`; CI 11/11 passed on the same tree |
| Devin Review findings on main sync | Both original findings triaged as resolved by the `#1815` fix |
| v0.7.6 decision tooling | https://github.com/mumei-lang/mumei-demo/pull/952 — merged as `cb1d20d4d8961d8da30417eb6b894cb139d34e6a`; https://github.com/mumei-lang/mumei-demo/issues/951 is closed |
| Independent human evaluation | https://github.com/mumei-lang/mumei-demo/issues/938 remains open and is a non-blocking release deferral, not completed work |

The dry-run release workflow has **not** been run yet. Triggering it from this automation session failed with GitHub `HTTP 403 Resource not accessible by integration`, so a maintainer or another actor with workflow-dispatch permission must run it.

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

Generate the packet and blank sheet:

```bash
cd "$HOME/private/mumei-v076-release-decision"
python3 <mumei-demo-checkout>/scripts/release_decision_sheet.py generate-packet \
  --context context.json \
  --out packet.json
python3 <mumei-demo-checkout>/scripts/release_decision_sheet.py draft \
  --packet packet.json \
  --out blank-sheet.json
cp blank-sheet.json completed-sheet.json
```

If the context above is used with the same values, the generated canonical
packet SHA-256 is
`c8b6cc621c475fe67c22f6bba27d9f2916034781fcb1fdca76694251f00d5ae1` and the blank
sheet SHA-256 is `c5734e091b4437ba621edbe3aaf01452280be7ab05ad15c0e12cf362475b27db`.
Any evidence or prerequisite change must produce a different packet and requires
the maintainer to answer the new packet.

The maintainer fills `completed-sheet.json` personally. For each built-in prerequisite, record `accept` or `defer` with a reason. `accept` means proceeding while the item remains unresolved; it does not mean the item is complete. Then record overall `go` or `defer` with a reason.

Validate the completed sheet:

```bash
python3 <mumei-demo-checkout>/scripts/release_decision_sheet.py validate \
  --packet packet.json \
  --sheet completed-sheet.json
```

Validation is structural/digest validation only. It does not authenticate the maintainer, verify evidence truth, approve release execution, sign anything, or establish production acceptance.

## 5. Maintainer step 4 — only after explicit overall `go`, create and push the signed tag

Use the exact approved candidate commit. Do not tag before the completed sheet records overall `go`.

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
