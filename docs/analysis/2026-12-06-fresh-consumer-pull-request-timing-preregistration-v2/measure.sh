set -euo pipefail
umask 077
repo=mumei-lang/mumei-fresh-consumer-sandbox-3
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
git -C "$DEMO" ls-tree -r "$tree" > "$OUT/template-tree.txt"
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
test -s "$OUT/run.json" || gh api "repos/$repo/actions/runs/$run_id" > "$OUT/run.json"
gh api --paginate --slurp "repos/$repo/actions/runs/$run_id/attempts/1/jobs?per_page=100" > "$OUT/jobs.json"
gh run view "$run_id" --repo "$repo" --attempt 1 --log > "$OUT/jobs.log"
gh api "repos/$repo/actions/runs/$run_id/artifacts?per_page=100" > "$OUT/artifacts.json"
artifact_id=$(jq -er --arg name "$artifact" \
  '[.artifacts[] | select(.name == $name and .expired == false)] | select(length == 1) | .[0].id' \
  "$OUT/artifacts.json")
gh api "repos/$repo/actions/artifacts/$artifact_id/zip" > "$OUT/artifact.zip"
