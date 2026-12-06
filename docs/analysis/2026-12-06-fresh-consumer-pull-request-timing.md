# Fresh consumer audit CI via pull request — v0.7.4 readiness result

**Result: `not_reached`.** The first clone of the empty [sandbox-2](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-2)
started the clock. The attempt stopped after **2.901 seconds** on a local
Git error, before pushing the template branch or opening the pull request.
The target was artifact validation within **600 seconds**. This elapsed
failure is not a time-to-adoption result.

## Protocol and timing

The Bash blocks were executed in order from the merged
[#772 preregistration](https://github.com/mumei-lang/mumei-demo/blob/45548a097e3f8a6cfe2e1cb7da7314dc9e0bb3e6/docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration.md),
without edits or retries. The template was copied from demo commit
`b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194`, starter tree
`e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce`. Repository creation, App
installation, and read-only preflight were outside the clock. Preflight
recorded `main`, `public`, and no advertised refs.

| Timeline event | UTC on 2026-12-06 | Seconds from clone start |
|---|---|---:|
| `clone-start` | 11:10:49.161921 | 0.000 |
| `clone-completed` | 11:10:49.650691 | 0.489 |
| `seed-commit-completed` | 11:10:49.907968 | 0.746 |
| `seed-push-completed` | 11:10:51.405745 | 2.244 |
| `template-copy-completed` | 11:10:51.669650 | 2.508 |
| `template-commit-completed` | 11:10:51.939669 | 2.778 |
| `local-failed` | 11:10:52.063174 | 2.901 |

The seed push to `main` succeeded at
[`cd63a80564a76f3f349265f45b31ea55eb77bf61`](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-2/commit/cd63a80564a76f3f349265f45b31ea55eb77bf61).
The template commit `719051cc669aed2fad8416bca5a7524579087c71` was created locally only.
Template push, PR creation, workflow queue/start/completion, artifact
download, and checker execution were **not reached**. No PR JSON, run
JSON, job logs, ZIP, or checker output was generated. No dispatch or
rerun was attempted.

## Failure and follow-up

The failure trap recorded `line=87 exit=128`. At that line in the
concatenated preregistration blocks, `git ls-tree -r "$tree"` was
executed from the consumer clone and emitted:

```text
fatal: not a tree object
```

Read-only checks after the stop found the pinned tree object in demo
but not in the consumer clone's object database. Copying an archive
reproduced the files, not the source Git tree object. Comparing the
consumer commit's template entries to the demo tree by blob ID and mode
showed all entries matched. The failure was a local lookup in the wrong
repository, not a template mismatch or a permission denial. The seed push
worked; permissions for template push and PR creation were not exercised.

For a new attempt, preregister a revised template comparison that reads
the pinned reference tree with `git -C "$DEMO" ls-tree -r "$tree"` and
reads the consumer commit in the consumer clone. Use another empty
sandbox: sandbox-2 now contains the seed. No correction was applied to
this attempt and no timing was resumed.

## Digest pins

The [capture directory](2026-12-06-fresh-consumer-pull-request-timing/)
contains all 17 files captured during this attempt. Empty outputs are
retained; `template-tree.txt` is empty because its redirection opened
before the failing lookup. `driver.log` is the outer shell's captured
stdout and stderr, not an Actions job log.

The published `clone.stderr` replaces the local capture path with
`<capture>`; `seed-push.stderr` replaces the Git proxy prefix with
`<git-proxy>`. Other bytes are unchanged. The respective private
original SHA-256 values are `20eb86a6ef5932ec7bc34e4eba16171cd4f3a369692320937e03e29cfc42332a` and
`7de004cde5e18aead600f24e10525aa90a299489c57dbdf92b69dd43fe5c64b7`. The table pins the published bytes.

| Capture | SHA-256 | Bytes |
|---|---|---:|
| `clone.stderr` | `3d1a2a2168bdbf9a13ad604e10563502d38d1bf7b4ed50fb5f0e58c78f541cbb` | 93 |
| `clone.stdout` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `driver.log` | `0f144c9a7a1020c37fd44e98b9bb0630e8ca966b5ff6fb4f2aac96b70cc4228f` | 35 |
| `local.exit` | `d0c4e49605fdc9cf88541ec7d869cac5e3a7e00699779e92dd7bc150087d3e70` | 17 |
| `local.stderr` | `921b4b728bdf19bcf8e03adaf625d6c0bc3bc4bf9a80ddb0d7792a67c52068ad` | 67 |
| `preflight-refs.txt` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `preflight.tsv` | `771139e1e6e4465bc0d73e719a8e01eab508ebf2d1936d1a7e893452dc4b89d6` | 12 |
| `seed-commit.stderr` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `seed-commit.stdout` | `c30e1e11dbce352646fe64f1e597f4cfa781ad39bae4c0f5be38949b1d2089fb` | 124 |
| `seed-push.stderr` | `6648309032672c09821596c106b505397479d2af5ecefb8d61a8cfc95dd5327e` | 106 |
| `seed-push.stdout` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `template-commit.stderr` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `template-commit.stdout` | `44125cf5a67ce2eade9c6d06f312584bc0f5cda5d1843f3aa3ff122b6c50ed30` | 287 |
| `template-copy.stderr` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `template-copy.stdout` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `template-tree.txt` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 |
| `timeline.json` | `cd27341a1bfa04b891a7608c65cd687f2ea2374688f1966650d29a0de2a77075` | 1695 |
