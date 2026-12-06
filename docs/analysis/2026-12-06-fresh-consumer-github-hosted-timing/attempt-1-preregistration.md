# v0.7.4 hosted fresh consumer adoption — preregistration

Sandbox: https://github.com/mumei-lang/mumei-fresh-consumer-sandbox (public,
no Git refs; default branch `main`). The repository creation click,
read-only GitHub metadata inspection, no-op push dry run and preparation
of this protocol/harness are outside the timed interval. There is no
local consumer checkout or GitHub run at the start.

Input: the unmodified `templates/audit-only-starter` from mumei-demo
commit `0480b67a65072b56ab60263c6a5c60bf262e4309`, including its tiny
`src/example.py` (`add(left, right)` returns `left + right`).
Take its bytes from the pinned Git tree, not a working copy. Keep its
workflow unchanged, including the immutable composite action pin, blank
LLM keys, the artifact-verification job and disabled code-scanning upload.

1. **Start** immediately before the consumer's first `git clone` of the
   empty sandbox. Use wall-clock UTC timestamps plus monotonic nanosecond
   offsets throughout. Initialize the first commit from the template on
   `main`, stage only the template files, and push that commit to `main`.
   Record clone, template copy, commit and push completion.
2. Wait for GitHub to register the copied workflow, then call
   `gh workflow run mumei-audit.yml --ref main`. Discover exactly one
   `workflow_dispatch` run of that workflow on the pushed commit with
   `gh run list` (2-second polling). Watch it with `gh run view`
   (3-second polling) until terminal status. Record dispatch/run
   discovery, observed completion, and server-side queue/start/end
   timestamps from run/job metadata.
3. With `gh run download`, download `mumei-audit-evidence` from that
   exact run. Run the pinned template's Python checker on the extracted
   directory; the checker uses only the downloaded files. **Stop** on
   successful checker completion with `status=validated`. A failed
   workflow, failed/missing download, or different checker outcome does
   not meet the stop condition. Report elapsed time to the first failure
   if any; a later attempt is separate, never a continuation or silent
   replacement. The target is at most 600 seconds; exceeding it does
   not stop an otherwise progressing run. Bound registration/discovery
   to 120 seconds each and run watching to 1800 seconds.
4. Outside the measured interval, capture the REST run and jobs JSON,
   job logs, original artifact ZIP, checker stdout and the local
   timeline. Confirm the ZIP's audit JSON/SARIF match the files checked.
   Hash each capture using SHA-256. Do not request privileged scopes or
   alter the sandbox/template to bypass a failure in this attempt.

The result measures the time for a prepared consumer from clone through
independent validation, not repository creation, human review, code
scanning, audit correctness, or general repository onboarding latency.
