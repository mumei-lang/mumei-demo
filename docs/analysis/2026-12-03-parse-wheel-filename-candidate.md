# `parse_wheel_filename` second-candidate assessment

Date: 2026-12-03
Issue: mumei-demo#484
Candidate: `packaging.utils.parse_wheel_filename` at `pypa/packaging` commit
`19a13d0652ab358ac6be3f069a7fb2f1b304ac73` (tag `26.4`),
`src/packaging/utils.py` sha256 `8773e7b9e7a9edb162dfc197336f7eb5ccd683acf985e6cab8025c01c4adce9c`.

## Verdict

**No-go for a full golden-path implementation slice now. No verified `.mm`
subdomain slice is justified either** — the only honestly representable
fragment is too small to carry migration value on its own, and slicing it
out would manufacture a candidate-count artifact rather than evidence.
Details and the exact capability gaps below.

## What the function actually is

At the pinned revision the implementation is a Unicode string parser:

1. reject non-`.whl` suffix;
2. count `-` occurrences, requiring exactly 4 or 5;
3. `split("-", maxsplit=dashes-2)` — later components may contain dashes;
4. validate the project name against a Unicode regex `^[\w._]+\Z` and
   reject embedded `__`, then *canonicalize* it (lowercase, collapse
   `-_.` runs to `-`) — new string construction;
5. parse the version component per PEP 440, re-raising `InvalidVersion`
   as `InvalidWheelFilename`;
6. for five-part names, match the build component against `(\d+)(.*)` and
   yield `(int(digits), rest)`;
7. parse compressed tag sets into a `frozenset` of structured `Tag`
   objects, optionally enforcing PEP 425 sort order;
8. return a tuple `(NormalizedName, Version, BuildTag, frozenset[Tag])`
   with newtype wrappers and object instances;
9. the exception taxonomy — which `InvalidWheelFilename` cause, and the
   chained re-raise behavior — is part of the public contract.

## Generated extraction evidence (provenance only)

A deterministic no-LLM audit of the pinned file (`mumei-agent`, local
`mumei` binary, `--auto-migrate`) produced exactly the expected weak
artifact, retained byte-for-byte at
`scenarios/migration_candidate_parse_wheel_filename/generated_provenance.mm`:

```
atom parse_wheel_filename(filename: Str, validate_order: bool) -> i64 {
    requires: true;
    ensures: true;
    body: { 0 }
}
```

execution_state `blocked`, evidence blockers:

- `heal completed with errors`
- `generated skeleton has weak true/true contracts`
- `generated skeleton types do not faithfully represent host types:
  unrepresentable return type`

The `i64` return type on that skeleton is the tell: a four-component
tuple of newtype/object/frozenset values has no faithful target type, so
the generator fell back to a scalar placeholder. Verification success on
this artifact would be provenance about the generator, nothing else; it
is retained so the provenance/provenance-only distinction stays visible,
exactly as in the first golden path.

## Requirement decomposition

`scenarios/migration_candidate_parse_wheel_filename/requirements.json`
carries R1-R14 in the established status vocabulary. Every behavioral
requirement is currently `unformalized`, and unlike the first candidate
that is not a temporary state of a weak generator — it is a faithful
picture of the representation gaps:

| gap | requirements blocked |
|---|---|
| Unicode string semantics (host `str` is arbitrary Unicode; `\w` under `re.UNICODE`) | R1, R5 |
| substring construction / split-with-maxsplit | R4 |
| string construction (canonicalization) | R6 |
| regex semantics | R5, R8 (partially) |
| PEP 440 version grammar and `Version` object semantics | R7 |
| unbounded set construction, structured `Tag` objects | R9, R10 |
| structured/newtype/tuple return type fidelity | R8 (return half), R11 |
| exception taxonomy | R2, R12 |

## Why the narrowest honest subdomain is still not justified

The single representable fragment is R8's digit-prefix extraction: over
a bounded ASCII byte-string model (which Mumei v13/v20 gestures at with
inline byte cells, byte indexing and `len`), a loop reading leading digit
bytes and accumulating `acc = acc*10 + digit` is ordinary integer
arithmetic. Everything around it is not representable: producing the
`(int, rest)` pair requires substring construction for `rest`; validating
that the input is a build tag at all requires the regex; and the result
only has meaning inside the tuple the function returns.

A `.mm` slice of digit accumulation alone would be verifiable and
utterly meaningless as migration evidence: it would not parse wheel
filenames, it would not correspond to any host function boundary, and
its finite string test cases could not honestly be called anything but
what they are. Per the issue's own non-goals — no candidate-count
chasing, no speculative implementation — the honest assessment is that
no subdomain currently clears the bar of *honestly representable **and**
carrying migration value*. The correct output of this slice is the
capability gap list, not a token artifact.

## What would have to be true for a go decision

In dependency order:

1. **Bounded ASCII/byte-string parameter support** — `Str` parameters
   with byte indexing and length, admittted into the verification
   profile (today the inline byte-cell model covers `let`-bound
   literals; parameter admission is the open question).
2. **Substring construction or an explicit decision to model positions
   instead** — much of this parser is representable as arithmetic over
   *positions* (split points, digit counts) rather than over strings,
   and a position-based reformulation is the most promising honest
   reformulation; but it is a deliberate refinement of the host
   contract, and must be labeled as such, never as a port.
3. **Structured return type fidelity** — at minimum a record of
   (bounded-name, version-model, build-model, bounded tag-set model),
   each of which is its own representation project (PEP 440 alone is a
   multi-week grammar).
4. **Exception-domain modeling decision** — flattening the taxonomy to a
   result enum is possible as a documented refinement; it is not host
   fidelity.

Items 2-4 are each larger than the entire first golden path. The
assessment therefore recommends keeping `parse_wheel_filename` as the
design-forcing candidate for the string/structured-return roadmap work
rather than migrating it, and looking at the deferred integer-domain
candidates (e.g. `packaging._lookup_environment`'s arithmetic fragments,
or `dateutil` integer slices) if a second *completable* golden path is
the actual need.

## What this slice deliberately did not do

- No `.mm` implementation, no finite string fixture rows. At assessment
  stage, with no reviewed contract, observation rows would only dress up
  the artifact as further along than it is; the requirement matrix is
  the deterministic fixture for this slice.
- No upstream patching, no acceptance-rate framing, no parser-equivalence
  claims of any strength.
- The audit provenance artifacts in `/tmp` were not committed beyond the
  single byte-for-byte generated skeleton; the pipeline outputs are
  reproducible from the recorded invocation.
