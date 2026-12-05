# Evidence persistence options for the real iteration-2 bundle

Date: 2026-12-05. Analysis only — no implementation. Scope: where the real
measurement bundle (currently `/tmp/it2-real-bundle`, 169 files, session-local)
should persist. Consumer-pilot untouched.

## Context

The first real iteration-2 measurement completed 2026-12-05: freeze plan digest
`7c8a3961…`, 26 rows measured, bundle packaged, tarball handed to the consumer
lanes as a session attachment. Both consumer lanes verified. The bundle bytes
currently exist only in the measurement session's `/tmp` and the attachment
store — neither is a durable, addressable, integrity-pinned home.

## Options

### Option A: evidence directory inside mumei-demo (e.g. `proofs/iteration2/`)

Commit the bundle tree into the producer repo under a dedicated evidence path.

- **Pros**: versioned with the machinery that produced it; digest-verifiable
  via git; consumer lanes clone the same repo; transparent review in PRs;
  matches existing `proofs/replacement_recheck/` precedent.
- **Cons**: repo size growth per round (bundle ~169 files; binary-heavy rows
  compound across rounds); evidence bytes in git history are immutable, so a
  later invalidation cannot remove them — only supersede (this is arguably a
  feature); blurs producer/consumer separation if consumers treat committed
  bytes as trusted rather than re-verifying (mitigated by the consumer's
  existing independent re-computation design).
- **Fit**: strong for the first rounds while volume is small.

### Option B: consumer-pilot fixture

Vendor the bundle into the consumer repo as a verification fixture.

- **Pros**: consumer verification becomes self-contained and reproducible in
  consumer CI; matches the existing vendored-fixture pattern.
- **Cons**: inverts the evidence flow — the consumer repo becomes the system of
  record for producer evidence; every new measurement round requires a
  consumer-side vendoring PR even if the consumer logic is unchanged;
  producer-side lineage (which machinery commit produced the bytes) is weaker.
- **Fit**: poor as the primary store; reasonable as a downstream mirror once
  per verified round.

### Option C: artifact storage (release assets / object storage)

Upload the tarball to a durable store, record the URL + sha256 in a small
committed manifest (in mumei-demo) that carries plan digest, binary pin, and
round metadata.

- **Pros**: no repo bloat; scales to many rounds; immutable objects with
  content digests; the committed manifest keeps git as the integrity anchor
  while bytes live in bulk storage.
- **Cons**: new external dependency and access-control surface; availability
  and retention policy become operational concerns; consumer verification now
  depends on fetch integrity (mitigated by sha256 pinning); org infrastructure
  decision required — cannot be done inside this machinery alone.
- **Fit**: strong long-term, blocked on an infrastructure decision.

## Recommendation

Phased: **Option A now** (first rounds, small volume, maximal transparency,
zero new dependencies), with a committed per-round manifest recording plan
digest / binary pin / merge commit / consumer verification status. Migrate to
**Option C** when round volume or file size makes git hosting impractical,
keeping the same manifest format so the transition is mechanical. Option B
remains a downstream mirror at most — never the system of record.

Whichever option: the manifest must record the round's invalidation status.
Invalidated rounds stay in the record (immutability is the point) with a
verbatim invalidation rule reference — never silently deleted.
