# Fresh consumer audit CI via pull request — v0.7.4 readiness preregistration

**Protocol only; no measurement has been run.** Merge this protocol before
touching the sandbox. The target is **at most 600 seconds** from immediately
before the first clone of the empty sandbox to local validation of the
GitHub-hosted artifact. Repository creation and App installation, this
preregistration, and tool/credential preflight are outside the clock.
Everything from clone through validation, including seeding `main`,
creating the pull request, waiting for the runner and downloading evidence,
is inside the clock.

## Fixed inputs and trigger

- Sandbox: [mumei-lang/mumei-fresh-consumer-sandbox-2](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-2);
  public, empty, default branch `main`. Use a same-repository, non-draft pull
  request from `consumer-audit` into `main`.
- The seed commit contains only `CONSUMER.md`: ASCII
  `# Fresh consumer sandbox` followed by one LF.
  Its SHA-256 is `45320f28e2cbc8bd1fd99fc4a659a4811213c9aa1ca1d8640545ed0c0fa1ab49`.
- Copy [the audit-only starter](https://github.com/mumei-lang/mumei-demo/tree/b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194/templates/audit-only-starter)
  from post-#762 main commit `b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194`,
  tree `e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce`. Do not modify it.
  The tiny consumer source is the starter's existing `src/example.py`
  (exact bytes below, LF line endings and one final LF); its SHA-256 is
  `0049214146c09e015865e54237ecc4d15c9e043886cb20d1d9c68659bf744bc9`.

```python
def add(left: int, right: int) -> int:
    return left + right
```

- The initial `main` push does not include a workflow. The branch push
  introduces the unmodified workflow. The **only eligible trigger is
  `pull_request` from opening the PR**. Do not dispatch the workflow manually,
  push additional commits, or re-run jobs. The template retains its original
  trigger declarations. Use the pinned checker from the starter to validate
  the download outside GitHub Actions; no LLM credentials are needed.

## Execution

Run the commands below in order in one Bash shell on Linux, with Git, GitHub
CLI, Python 3, jq and GNU coreutils. Set `DEMO` to the absolute path to
the local demo checkout containing the pinned commit and `OUT` to an
absolute path for a new, private capture directory outside existing Git
worktrees, under the workspace's repos directory.
Use the existing Devin GitHub App access; do not change permissions or
switch credentials. Preflight is read-only against the sandbox: use
`gh api` for metadata and `git ls-remote` for refs, **not** a test clone,
push, or PR. Stop before the clock if it is not empty or the metadata
does not match. Do not log shell traces, API headers, or credentials.

```bash
set -euo pipefail
umask 077
repo=mumei-lang/mumei-fresh-consumer-sandbox-2
url="https://github.com/$repo.git"
pin=b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194
tree=e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce
branch=consumer-audit
artifact=mumei-audit-evidence
mkdir "$OUT"
gh api "repos/$repo" --jq '[.default_branch,.visibility] | @tsv' > "$OUT/preflight.tsv"
test "$(cat "$OUT/preflight.tsv")" = $'main\tpublic'
git ls-remote "$url" > "$OUT/preflight-refs.txt"
test ! -s "$OUT/preflight-refs.txt"
test "$(git -C "$DEMO" rev-parse "$pin:templates/audit-only-starter")" = "$tree"

mark() {
  python3 - "$OUT/timeline.json" "$1" <<'PY'
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

path, event = Path(sys.argv[1]), sys.argv[2]
now = time.monotonic_ns()
timeline = json.loads(path.read_text()) if path.exists() else []
start = timeline[0]["monotonic_ns"] if timeline else now
timeline.append({
    "event": event,
    "utc": datetime.now(timezone.utc).isoformat(),
    "monotonic_ns": now,
    "elapsed_ns": now - start,
})
path.write_text(json.dumps(timeline, indent=2) + "\n")
PY
}

step() {
  local phase=$1 rc
  shift
  mark "$phase-start"
  "$@" > "$OUT/$phase.stdout" 2> "$OUT/$phase.stderr" || {
    rc=$?
    mark "$phase-failed"
    printf '%s\n' "$rc" > "$OUT/$phase.exit"
    exit "$rc"
  }
  mark "$phase-completed"
}

record_local_failure() {
  local rc=$1 line=$2
  mark "local-failed"
  printf 'line=%s exit=%s\n' "$line" "$rc" > "$OUT/local.exit"
  exit "$rc"
}
exec 2>> "$OUT/local.stderr"
trap 'record_local_failure "$?" "$LINENO"' ERR
step clone git clone "$url" "$OUT/consumer"
cd "$OUT/consumer"
git symbolic-ref HEAD refs/heads/main
printf '# Fresh consumer sandbox\n' > CONSUMER.md
git -c core.autocrlf=false add -- CONSUMER.md
commit_consumer() {
  git -c user.name="Mumei consumer timing" \
    -c user.email=mumei-consumer-timing@users.noreply.github.com commit -m "$1"
}
step seed-commit commit_consumer "Initialize consumer repository"
test "$(git ls-tree -r --name-only HEAD)" = CONSUMER.md
test "$(git show HEAD:CONSUMER.md | sha256sum | cut -d ' ' -f 1)" = \
  45320f28e2cbc8bd1fd99fc4a659a4811213c9aa1ca1d8640545ed0c0fa1ab49
step seed-push git push origin HEAD:refs/heads/main
git switch -c "$branch"

copy_starter() {
  git -C "$DEMO" archive "$tree" | tar -xf -
}
step template-copy copy_starter
printf '%s  %s\n' \
  45320f28e2cbc8bd1fd99fc4a659a4811213c9aa1ca1d8640545ed0c0fa1ab49 CONSUMER.md \
  0049214146c09e015865e54237ecc4d15c9e043886cb20d1d9c68659bf744bc9 src/example.py \
  | sha256sum -c -
git -c core.autocrlf=false add -- .github/workflows/mumei-audit.yml .gitignore \
  README.md src/example.py verify_audit_artifact.py
step template-commit commit_consumer "Add pinned Mumei audit starter"
head_sha=$(git rev-parse HEAD)
git ls-tree -r "$tree" > "$OUT/template-tree.txt"
git ls-tree -r "$head_sha" -- .github/workflows/mumei-audit.yml .gitignore \
  README.md src/example.py verify_audit_artifact.py > "$OUT/consumer-template-tree.txt"
cmp "$OUT/template-tree.txt" "$OUT/consumer-template-tree.txt"
step template-push git push origin "HEAD:refs/heads/$branch"
step pr-create gh api --method POST "repos/$repo/pulls" \
  -f base=main -f head="$branch" -F draft=false \
  -f title="Adopt Mumei audit CI" -f body="Install the pinned audit-only starter."
cp "$OUT/pr-create.stdout" "$OUT/pr.json"
jq -e --arg sha "$head_sha" --arg branch "$branch" \
  '.head.sha == $sha and .head.ref == $branch and .base.ref == "main" and .draft == false' \
  "$OUT/pr.json"
```

The PR command uses the GitHub REST equivalent of `gh pr create`, which
is unavailable in the configured shell. It uses the same preflighted
GitHub CLI identity. Use repository-level workflow discovery: the workflow
is introduced by the PR and is not present on the default branch. Poll every two seconds for
up to 120 queries. Require exactly one matching event, workflow path
(ignoring any GitHub-added `@ref` suffix), branch and head commit;
zero matches before the cap are pending, and
multiple matches are an ambiguous observation, not permission to pick
the fastest run. Use the run's first attempt only. Wait up to 1,800 seconds
for that run to finish; neither cap changes the 600-second target.

```bash
find_run() {
  local i matches
  for ((i = 0; i < 120; i++)); do
    gh api --method GET "repos/$repo/actions/runs" \
      -f event=pull_request -f branch="$branch" -f head_sha="$head_sha" \
      -F per_page=100 > "$OUT/run-search.json" || return
    matches=$(jq -c --arg sha "$head_sha" --arg branch "$branch" '
      [.workflow_runs[] | select(.event == "pull_request" and .head_sha == $sha
        and .head_branch == $branch
        and ((.path // "") | split("@")[0]) == ".github/workflows/mumei-audit.yml")]
    ' "$OUT/run-search.json") || return
    case "$(jq length <<< "$matches")" in
      0) sleep 2 ;;
      1) jq -er '.[0] | select(.run_attempt == 1) | .id' <<< "$matches"; return ;;
      *) printf 'Ambiguous workflow runs\n' >&2; return 1 ;;
    esac
  done
  printf 'No matching pull_request run after 120 queries\n' >&2
  return 1
}
step run-discovery find_run
run_id=$(cat "$OUT/run-discovery.stdout")
step run-watch timeout 1800 gh run watch "$run_id" --repo "$repo" --interval 2
step run-metadata gh api "repos/$repo/actions/runs/$run_id"
cp "$OUT/run-metadata.stdout" "$OUT/run.json"
jq -e '.run_attempt == 1 and .status == "completed"' "$OUT/run.json"
step artifact-download gh run download "$run_id" --repo "$repo" \
  --name "$artifact" --dir "$OUT/evidence"

validate_download() {
  python3 "$OUT/consumer/verify_audit_artifact.py" "$OUT/evidence" > "$OUT/checker.json" || return
  jq -e '.status == "validated"' "$OUT/checker.json"
}
step checker validate_download
trap - ERR
```

`clone-start` is time zero. `checker-completed` is the success stop,
recorded immediately after the checker exits successfully and its JSON
status is confirmed as `validated`. Record audit/workflow conclusions
separately; a valid artifact is not a passing audit. Treat
`no_sources_audited`, any other checker status or exit failure as a
terminal unsuccessful observation, not success.

## Captures and publication

After the timed endpoint, save the raw metadata, logs and ZIP of the
**same** run without triggering another run. If the attempt ended early,
collect only read-only evidence already reachable; record missing captures
as `not_reached`. If the shell exited, recover `run_id` from
`run-discovery.stdout` only if discovery completed, and reassign `OUT`,
`repo`, and `artifact` from the fixed setup before reading the run.
Keep `checker.json`, checker stderr/exit if applicable,
`timeline.json`, `pr.json`, and the command captures. These post-stop
commands are not included in adoption time:

```bash
test -s "$OUT/run.json" || gh api "repos/$repo/actions/runs/$run_id" > "$OUT/run.json"
gh api --paginate --slurp "repos/$repo/actions/runs/$run_id/attempts/1/jobs?per_page=100" > "$OUT/jobs.json"
gh run view "$run_id" --repo "$repo" --attempt 1 --log > "$OUT/jobs.log"
gh api "repos/$repo/actions/runs/$run_id/artifacts?per_page=100" > "$OUT/artifacts.json"
artifact_id=$(jq -er --arg name "$artifact" \
  '[.artifacts[] | select(.name == $name and .expired == false)] | select(length == 1) | .[0].id' \
  "$OUT/artifacts.json")
gh api "repos/$repo/actions/artifacts/$artifact_id/zip" > "$OUT/artifact.zip"
```

Report UTC and elapsed time for clone, template copy, commits/pushes,
PR creation, workflow discovery and completion observation, artifact
download, and checker. Use run `created_at` as the queue-time proxy and
`run_started_at` as the recorded run start; use final job `completed_at`
timestamps and the client watch completion marker for job completion
and observed run completion, respectively. Do not treat `updated_at`
as a precise completion timestamp. Compare ZIP members with the downloaded
evidence before identifying the ZIP as the input to the checker.

On any failed phase, stop at the first error, record phase, exit code,
elapsed time, and exact error with credential values removed. If a local
setup/check outside `step` fails after the clock starts, timestamp its
failure immediately against the same timeline; do not continue. In
particular, if either push or PR creation fails for permissions, stop,
report which endpoint or ref was denied, and do not broaden access.
Do not change the procedure or retry a failed command in the same attempt.
A retry is a separate preregistered attempt and needs another empty
repository to count as a fresh measurement.

Keep original captures private. For the results docs PR, inspect every
capture for credentials, signed URLs, private paths, or other non-public
values. Never publish those values. Document any redaction or withheld
capture; do not claim redacted files are unmodified originals. Publish
SHA-256 and byte count for every published capture, including the raw
ZIP if safe, and distinguish capture errors from measured outcomes.
Report whether `validated` was reached in at most 600 seconds; a fast
failure is `not_reached`, not a successful measurement.
