# Live retrieval machinery for external decision events — trust boundary (mumei-demo#563 slice)

## What this is

Read-only retrieval: given a canonical GitHub issue-comment or PR-review
URL, fetch the event through the GitHub API (`gh api` transport) and emit a
pinned `mumei-demo.external-decision-event/v0` record consumable by the
offline ingestion machinery. Retrieval ONLY — the script never judges
decision validity, actor authority, or target selection.

## What live retrieval establishes — and what it does not

A retrieval record establishes exactly this: at retrieval time, the GitHub
API returned these bytes for this endpoint, bound by response digest, body
digest, canonical URL, id, and author login. It does NOT establish:

- external truth or authority — the API response is producer-declared
  evidence about an event; a compromised or mistaken retrieval path yields
  compromised records, and offline ingestion continues to classify the
  chain as retrieval-recorded, never independent verification;
- decision validity — the body may be anything; validation is the offline
  ingestion machinery's job;
- correctness, approval, or adequacy — even a valid human decision remains
  a business/domain decision record.

The GitHub API trust boundary: GitHub hosts the bytes and the identity
claims. The machinery binds them exactly but cannot verify them — that is
why records carry `record_provenance.kind: retrieval-recorded` distinctly
from `test-fixture`, and why operational metadata (`retrieval` section:
endpoint, response digest, retrieved_at) is separated from the
decision-bearing content.

## Determinism and write discipline

Normalization is deterministic; output is byte-stable for identical API
bytes except `retrieval.retrieved_at`. Writes are atomic (temp + rename);
existing files require an explicit `--overwrite` flag. No secret values
ever enter arguments, stdout, or artifacts — authentication lives in the
`gh` CLI's own config.

Inline PR review comments (`#discussion_r<id>`) are deliberately out of
scope in this slice — the canonical targets are issue comments and PR
reviews only, and anything else fails closed rather than being guessed at.

## What ingestion checks about retrieval metadata

Offline ingestion verifies only the *well-formedness* of the retrieval
metadata (exact pinned keys, digest shapes) and the *consistency* between
the canonical html URL coordinates and the pinned API endpoint — the
endpoint must re-derive exactly from owner/repo/kind/id in the URL. It
never verifies the truth of the response digest: whether the pinned
response bytes are what GitHub actually served can only be established by
independent re-retrieval, which is out of scope for the offline boundary.

## Fixture vs retrieval

Fixture records are explicitly synthetic and never pose as real; retrieval
records bind real API bytes but remain producer-declared evidence. Neither
is proof of external truth. No qualifying external decision event exists
yet, so no real lane is touched by anything in this slice.
