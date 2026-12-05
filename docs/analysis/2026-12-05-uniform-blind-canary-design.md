# Uniform-blind canary mechanism — generation producer-side design

Status: design only — no implementation. Nothing here is evidence of blindness, honesty,
or correctness; a canary mechanism can at best detect specific mechanical leakage paths,
never prove their absence. Motivation: the consumer-side integration analysis
(consumer-pilot#135) identified a uniform-blind verification canary as the strongest
practical direction for raising blindness assurance beyond declaration.

## Problem shape

Uniform blindness today rests on: (a) input allowlisting — outcome-bearing keys are
stripped before prompt construction, unknown keys fail closed; (b) declaration — the
policy document declares the blind boundary; (c) access logs — every input read is
recorded with a declared purpose. What these do NOT cover: a compromised or buggy
producer pipeline that reads forbidden artifacts through a channel the access log does
not capture (direct filesystem reads outside the logged input set), or that smuggles
outcome-derived information into prompts through a side path. The access log is
producer-self-reported; its completeness is producer-declared, never consumer-verified.

## Proposed mechanism

Three phases, integrated at existing machinery seams:

### 1. Inject + commit (before freeze)

Before the freeze plan is generated, the freeze/generation boundary actor injects
**canary tokens** — high-entropy random strings with no semantic content — into
forbidden artifacts: specifically into a copy or extension of the iteration-1 outcome
artifact set and any other outcome-bearing artifacts the pipeline must never read.
Each canary is unique per artifact location. The canary placement map
(artifact → canary token) is committed **hash-only**: a commitment document recording
sha256 of each canary plus its target artifact identity, sealed into the freeze
commitment chain before generation starts. The canary plaintexts themselves are sealed
(operator-held or split-trust) until reveal.

Key property: because canaries are injected *before* generation and committed hash-only,
a producer that later claims blindness cannot have pre-computed which strings to avoid
leaking — and a producer that leaks one cannot deny the channel.

### 2. Scan (during generation, continuous)

Every prompt byte string and every draft byte string the runner writes is scanned for
each committed canary plaintext (the scanning side needs plaintext access — see trust
placement below). A hit means the generator had effective access to the forbidden
artifact's content: mechanical proof of blindness violation. Scanning is over exact
bytes; canaries are long random strings, so false positives are negligible.

### 3. Reveal + verify (after measurement completion)

After measurement completes, the placement map is revealed. The consumer independently:
- recomputes canary hashes against the freeze commitment (placement was fixed before
  generation — no retroactive placement),
- scans the bundle-carried prompt/draft bytes (already digest-pinned in the row
  artifact chain) for each revealed canary,
- verifies the negative: no canary appears in any prompt or draft.

Because prompts and drafts are already byte-preserved in the evidence bundle, the
consumer's scan is a re-execution over committed bytes — not trust in the producer's
scan. The producer-side scan is an operational early-warning; the consumer-side scan is
the evidence.

## What it detects — and what it cannot

Can detect (mechanical, byte-exact):
- verbatim quotation of outcome-artifact content in prompts (direct read-and-copy paths)
- verbatim echo of outcome content in drafts (the LLM reproducing what it was shown)
- injection-path completeness failures where canary placement was honest

Cannot detect — explicit limits, never overclaim:
- **paraphrase leakage**: outcome information restated in different tokens passes every
  byte scan. A canary detects copying, never understanding. This is the fundamental
  limit: blindness violations of the semantic kind are undetectable by byte machinery.
- reads that influence generation without any textual echo (e.g. a corrupted actor
  uses outcome data to select among candidate drafts rather than to write prompt text)
- dishonest canary placement: if the injecting actor colludes with the generator,
  canaries prove nothing. The mechanism's strength depends entirely on the injector
  being a different trust party than the generation producer (role separation again)
- channels through artifacts not carrying canaries: coverage is exactly the injection
  set, no more

## Integration points with existing machinery

- **Freeze machinery**: the canary commitment document must be sealed before or inside
  the freeze handoff → freeze plan chain, since the freeze plan is the earliest object
  the consumer already verifies. Natural carrier: an additional commitment entry
  referenced from the freeze handoff (exact schema placement is an implementation-lane
  decision, not fixed here).
- **Generation runner**: scan hook at the two byte-write points already present
  (prompt write, draft write). No new trust in the runner — the consumer re-scans.
- **Packager**: prompts/drafts already enter the bundle verbatim; no packaging change
  is needed for consumer re-scanning. The canary commitment and reveal documents are
  additional bundle artifacts at generic artifact role.
- **Consumer**: a new verification lane scanning bundle prompt/draft bytes against
  revealed canaries — additive to existing lanes, same strict-resolution discipline.

## Trust placement (the hard part, stated honestly)

The scanner during generation needs canary plaintexts, and the injector must not be the
generation producer. In the current role structure the natural split is: freeze role
(F) injects and commits; generation role (G) never sees plaintexts at all — the
producer-side scan is then impossible for G to perform. Two resolutions:
1. F performs the continuous scan over G's published workspace (F already receives the
   handoff) — cleanest separation, at the cost of scanning being post-hoc rather than
   continuous.
2. A scanning shim with plaintext access sits between them — introduces a new trusted
   party, which the evidence model dislikes.
Resolution 1 is the recommended design: post-hoc scan by F before freeze completion,
consumer re-scan after reveal. Continuous scanning is operationally nicer but buys
nothing evidentially.

## Boundary

This is a design document. Nothing is implemented. Even fully implemented, a passing
canary verification raises assurance against mechanical leakage paths only; it is never
proof of uniform blindness, and reports must never present it as such.
