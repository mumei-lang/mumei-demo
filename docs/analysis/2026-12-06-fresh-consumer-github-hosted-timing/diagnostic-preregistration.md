# Separate hosted-delivery diagnostic after attempt 1

Attempt 1 stopped at workflow registration before dispatch. It is the
only empty-sandbox measurement. The sandbox now contains the unchanged
pinned starter at commit `9264b31ac67b97ddcd7466f5fa0c73b2029aa3ef`;
the workflow was confirmed registered and no run has occurred. Do not
change the sandbox files or Git refs to reconstruct an empty repo.

For hosted-path coverage only, time a second consumer checkout of this
already-seeded sandbox: start before a new `git clone`; verify HEAD and
its template tree, dispatch the existing workflow by `gh workflow run`,
discover its run ID, poll `gh run view`, and use `gh run download` for
the named artifact. Stop only when the pinned checker validates the
download. If any step fails, record its phase and elapsed time and stop.
Record UTC and monotonic offsets. The original run/job JSON, logs,
artifact ZIP and checker output are captured where available. This
diagnostic omits template copy, first commit/push and registration and
cannot establish the 10-minute fresh-repo target even if it succeeds.
