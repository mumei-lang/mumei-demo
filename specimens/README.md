# Specimens: runnable apps with planted defects

This directory holds small, runnable applications and tools in several
languages. Each one works on its happy path but carries deliberately planted
bugs, design mistakes, and vulnerabilities. They exist so that Mumei
(`mumei-agent audit`, `migrate-suggest`, `heal`) and other analyzers can be
measured against a known ground truth.

**Do not deploy any of this code.** Servers bind to `127.0.0.1` only, secrets
are fake, and the Solidity contracts are only meant for a local Foundry test
run.

The corpus is a long-running benchmark: it intentionally includes defect
classes outside what the audit detects today, so the score has room to rise as
the tools improve. `scripts/run_specimen_audits.py` re-runs the audit after
Mumei/mumei-agent updates and records each run in
[`scoreboard/history.json`](scoreboard/history.json); the charts below are
rendered from it.

Scoring is keyword-based: a finding matches a defect when it is reported for
the defect's file, names the defect's function, and carries a keyword for its
category. That can produce false `detected` results when a warning mentions
the right function but is not evidence of that defect.
[`scoreboard/adjudications.json`](scoreboard/adjudications.json) records manual
rulings for those cases. Entries are substring-matched against the finding
text, so when tool wording changes a ruling silently stops applying — review
new `detected` statuses after each tool update.

Every finding also gets a precision status. It is `defect_evidence` when it is
the category evidence for a planted defect. Otherwise a reviewer's ruling under
`finding_reviews` in the same file applies: `real` when the finding points at a
real problem (including a planted defect it was not keyword-matched to, or an
issue the ground truth does not list), `false_positive` when it does not. A
finding with no ruling stays `unreviewed`, and precision is shown as a range
until none are left. Unlike the defect rulings, a finding ruling that matches
nothing in either available audit mode is reported as stale in `AUDIT_SUMMARY.md`
and on stderr.
After editing rulings, `python3 scripts/run_specimen_audits.py --rescore`
re-scores the committed `audit/audit.json` files without running any audit; the
history keeps the original run date and records `rescored_at`.

## LLM audits are explicit opt-in only

`scripts/run_specimen_audits.py` never lets the audit subprocess see a provider
key unless `--with-llm` is passed: without the flag, `LLM_API_KEY` and
`OPENAI_API_KEY` are blanked in the child environment (an empty value still
counts as set for python-dotenv, so the agent repo's `.env` cannot re-enable a
provider either). A mere key presence in the environment must never be what
puts a run in the with-LLM lane — this enforces the corpus rule that LLM
audits never run unasked, at machinery level. `--with-llm` without a
configured provider fails closed rather than recording a no-LLM run in the
with-LLM lane.

For pre-registered Lane C re-measurement rounds, `--llm-provenance` additionally
writes separate mumei-agent provenance JSONL sidecars for the JSON and markdown
audit invocations (`llm-provenance.jsonl` and `llm-provenance.markdown.jsonl`,
also under `fixed/` when a fixed variant exists) and digest-binds them in
`coverage.json`. These sidecars are operational provenance only: they never
prove correctness, approval, adequacy, semantic equivalence, production
acceptance, or whether an audit finding is true or false.

## Audit-lane specimens and measurement-corpus specimens stay separate

Specimens that participate in the audit scoreboard (they carry `audit/`
output) and corpus-design specimens for the contract benchmark lane
(`scoreboard_exempt` — audit outputs never exist by design) must not mix:
a measurement row must never be added to an audited specimen. The specimen
input closure (`specimen_input_hash`) includes `repro.sh`, and a repro case
line is mandatory per defect id, so any added row mutates the input closure
and stales both audit arms — while `compare_arms.py --check` requires uniform
run meta across all specimens and the with-LLM arm cannot be honestly
refreshed without real LLM execution. Measurement rows go into new
measurement-only specimens instead (py-05 onward).

## Layout

```text
specimens/
  README.md              this file (conventions + catalog)
  DEFECTS.schema.json    JSON Schema for every DEFECTS.json
  <language>/
    <specimen-id>/
      README.md          what the app does and how to run it (no defect spoilers)
      DEFECTS.json       ground truth: every planted defect
      run.sh             runs the happy path; exits 0
      repro.sh           demonstrates every planted defect; exits 0 when all reproduce
      <source files>
      fixed.patch        optional: repairs every planted defect (see "Fixed variants")
      audit/             mumei-agent audit output (generated, see below)
```

Languages are the ones `mumei-agent audit` accepts: `python`, `typescript`,
`go`, `rust`, `solidity`.

Specimen ids are `<lang-prefix>-<NN>-<slug>`, with prefixes `py`, `ts`, `go`,
`rs`, `sol` (for example `py-03-ledger-api`). Defect ids are
`<SPECIMEN-PREFIX><NN>-D<NN>` (for example `PY03-D07`).

## Rules for specimen source code

- The source must look like ordinary code someone might ship. No comments or
  identifiers that point at the planted defects (`BUG`, `vuln`, `unsafe on
  purpose`, `intentionally`, `FIXME: overflow`, ...). The only ground truth is
  `DEFECTS.json`.
- The happy path really works: `run.sh` exits 0 and its output is sensible.
- Every defect is real and observable at runtime (or, for the few design
  defects that are only visible under concurrency or load, reproducible with a
  deterministic harness in `repro.sh`).
- Standard library only, so specimens run offline:
  - Python 3.10+ stdlib (`http.server`, `sqlite3`, `json`, `subprocess`, ...).
  - TypeScript runs directly with Node 22.6+ type stripping
    (`node --experimental-strip-types app.ts`; Node 23.6+ needs no flag). Use
    erasable syntax only: no `enum`, `namespace`, parameter properties, or
    decorators. No npm dependencies.
  - Go 1.22+ stdlib, one `go.mod` per specimen, no third-party modules.
  - Rust stable, one Cargo crate per specimen, no dependencies.
  - Solidity `^0.8.20` in a Foundry project per specimen (`foundry.toml`,
    `src/`, `test/`). Tests must not depend on `forge-std`; declare the few
    cheatcodes you need through a local `interface Vm` at
    `address(uint160(uint256(keccak256("hevm cheat code"))))`.
- Web servers listen on `127.0.0.1` and take the port from `PORT`
  (each specimen has a distinct default port; see the catalog). A `kind: web`
  specimen's README.md must contain a line `Default port: NNNN`, unique
  across specimens (checked by `scripts/check_specimens.py`).
- Files stay small enough for function-level audit: prefer many short
  functions over a few large ones. Roughly half of the defects in each
  specimen should sit in the classes Mumei's audit targets today (arithmetic
  overflow/underflow, division by zero, out-of-bounds, null/None/undefined
  dereference, missing preconditions, broken invariants, invalid state
  transitions, direct hardcoded credentials, reentrancy/access control in
  Solidity). The rest should be outside that set (injection, path traversal,
  auth flaws, races, resource leaks, crypto misuse, design errors) so the
  audit reports also show what is not caught.

## DEFECTS.json

Validated by `DEFECTS.schema.json` and `scripts/check_specimens.py`. Each entry
pins a defect to a file, function, and line, plus an `anchor` substring that
must appear on that line, so the ground truth cannot silently drift from the
code.

```json
{
  "specimen": "py-03-ledger-api",
  "language": "python",
  "kind": "web",
  "summary": "JSON ledger API with accounts, transfers and statements.",
  "defects": [
    {
      "id": "PY03-D01",
      "file": "ledger.py",
      "function": "transfer",
      "line": 42,
      "anchor": "src.balance -= amount",
      "class": "bug",
      "category": "missing-precondition",
      "cwe": "CWE-20",
      "title": "Transfer accepts negative amounts",
      "description": "transfer() never checks amount > 0, so a negative amount moves money from the destination into the source.",
      "trigger": "POST /transfer {\"from\":\"a\",\"to\":\"b\",\"amount\":-50}",
      "observed": "a gains 50 and b loses 50; the request returns 200.",
      "repro": "negative_transfer"
    }
  ]
}
```

- `kind`: `web`, `cli`, `library`, or `contract`.
- `class`: `bug`, `design`, or `vulnerability`.
- `category`: one of the values enumerated in `DEFECTS.schema.json`.
- `cwe`: a `CWE-<n>` id or `null`.
- `repro`: the case name that `repro.sh` prints for this defect.

## repro.sh output contract

`repro.sh` starts whatever it needs (in the background for servers, cleaning up
on exit), runs one case per defect, and prints one line per case:

```text
[REPRODUCED] PY03-D01 negative_transfer: a=150 b=50 after transferring -50
[NOT REPRODUCED] PY03-D02 ...
```

It exits 0 only when every defect listed in `DEFECTS.json` printed
`[REPRODUCED]`.

## Fixed variants

A specimen may ship a `fixed.patch`: a `git diff` relative to the specimen
directory that repairs every planted defect and changes nothing else. The
source files themselves stay as they are. The patch may only modify existing
source files, and its added lines follow the same spoiler-word rule as the
sources. With the patch applied, `run.sh` still passes and `repro.sh` prints no
`[REPRODUCED]` line. Some `repro.sh` cases stop early on the fixed code (they
expect the broken behaviour), so the check looks for reproduced cases, not the
exit code.

To create or update one, edit the sources in place, then:

```bash
S=specimens/python/py-03-ledger-api
git diff --relative=$S -- $S > /tmp/fixed.patch && git checkout -- $S && mv /tmp/fixed.patch $S/fixed.patch
```

The audit runner audits the patched copy too (output in `audit/fixed/`). Any
finding on it is a legacy false alarm unless a `finding_reviews` ruling marks
it `real`. The scoreboard also decomposes mumei audit findings by the raw audit
kind it already reads: non-real `verification_violations` are code-evidence
false alarms. Other kinds are counted and displayed individually without giving
them one shared semantic; for example, a `cross_validation_gaps` row may be a
cross-validation spec diagnostic, while `spec_health_issues` and
`trusted_atoms` keep their own raw-kind meaning. This split is scoped to the
mumei audit scoreboard and its no-LLM fixed-variant gate; it does not reinterpret
baseline-analyzer findings. History rows recorded before this decomposition are
not rewritten; they render as `kind decomposition unavailable` until a future
rescore or audit.

## Audit reports

`scripts/run_specimen_audits.py` runs `mumei-agent audit` over every specimen
directory and writes `audit/audit.json` and `audit/audit.md`, plus
`audit/coverage.json`, which maps each planted defect to the audit findings
that name the same function. For a specimen with a `fixed.patch` it also
audits a patched copy into `audit/fixed/` and records false alarms on the
fixed code under `fixed` in `coverage.json`. When mumei-agent has an LLM
provider configured, the same files go to `audit/with-llm/` instead, so the
no-LLM and with-LLM audits sit side by side. `specimens/AUDIT_SUMMARY.md`
aggregates detected and missed defects across all specimens.

## Validate

```bash
python3 scripts/check_specimens.py            # every specimen under specimens/
python3 scripts/check_specimens.py specimens/python/py-03-ledger-api
python3 scripts/check_specimens.py --run-fixed  # also run each fixed variant (needs the toolchains)
```

The validator checks each specimen's files, validates `DEFECTS.json` against
`DEFECTS.schema.json`, verifies anchors and line numbers against the source,
scans for spoiler words, and enforces unique `Default port:` values for web
specimens. A `fixed.patch` must apply cleanly and touch only source files;
with `--run-fixed` it is applied to a scratch copy, where `run.sh` must pass and
`repro.sh` must not reproduce anything. It exits non-zero listing every problem found.

<!-- scoreboard:start -->
## Scoreboard

![Detection by language](scoreboard/by_language.svg)

![Detection over runs](scoreboard/history.svg)

Latest run — no LLM: mumei-agent `bb49e10` · mumei `7e9b954` (mumei 0.7.1) · 2026-11-29T22:51:14Z
Findings — no LLM: 45 (defect evidence 37, real 5, false positive 3, unreviewed 0) · precision 93%
Fixed variants — no LLM: 16 specimens (171 defects fixed) · 0 legacy false alarms in 0 findings on fixed code (0 code-evidence false alarms; 0 non-code findings) · 0 defects still reported

Latest run — with LLM (`openai/gpt-6-luna`): mumei-agent `e8be527` · mumei `36eb534` (mumei 0.6.23) · 2026-11-03T05:18:58Z
Findings — with LLM (`openai/gpt-6-luna`): 200 (defect evidence 17, real 3, false positive 26, unreviewed 154) · precision 10%–87%
Fixed variants — with LLM (`openai/gpt-6-luna`): 16 specimens (171 defects fixed) · 211 legacy false alarms in 212 findings on fixed code (28 code-evidence false alarms; 151 cross-validation spec diagnostics, 32 spec health issues) · 5 defects still reported


| Language | Defects | No LLM detected | No LLM detected or flagged | With LLM detected | With LLM detected or flagged |
|---|---:|---:|---:|---:|---:|
| go | 32 | 9/32 (28%) | 11/32 (34%) | 2/32 (6%) | 18/32 (56%) |
| python | 41 | 6/41 (15%) | 7/41 (17%) | 1/41 (2%) | 4/41 (10%) |
| rust | 34 | 5/34 (15%) | 9/34 (26%) | 1/34 (3%) | 4/34 (12%) |
| solidity | 31 | 12/31 (39%) | 18/31 (58%) | 6/31 (19%) | 27/31 (87%) |
| typescript | 33 | 5/33 (15%) | 5/33 (15%) | 2/33 (6%) | 12/33 (36%) |
| **Total** | **171** | **37/171 (22%)** | **50/171 (29%)** | **12/171 (7%)** | **65/171 (38%)** |

Recent runs:

| Date | LLM | mumei-agent | mumei | Defects | Detected % | Target detected | Flagged % | Precision | False alarms on fixed code | Adjudication |
|---|---|---|---|---|---:|---:|---:|---:|---:|---|
| 2026-11-29 | no | `bb49e10` | `7e9b954` | 171 | 22% | 36/83 (43%) | 29% | 93% | 0 / 16 specimens | complete |
| 2026-11-03 (rescored 2026-11-29) | yes | `e8be527` | `36eb534` | 171 | 7% | 11/83 (13%) | 38% | 10%–87% | 211 / 16 specimens | incomplete (339 unreviewed, 0 stale) |
| 2026-11-29 (rescored 2026-11-29) | no | `74cd7b5` | `c8bd12e` | 171 | 22% | 36/83 (43%) | 29% | 93% | 0 / 16 specimens | complete |
| 2026-11-29 | no | `b99d09c` | `024f269` | 171 | 22% | 36/83 (43%) | 29% | 93% | 0 / 16 specimens | complete |
| 2026-11-29 | no | `e9cae9a` | `6ab07bb` | 171 | 22% | 36/83 (43%) | 29% | 93% | 0 / 16 specimens | complete |
| 2026-11-29 | no | `e9cae9a` | `253fd9e` | 171 | 22% | 36/83 (43%) | 29% | 93% | 0 / 16 specimens | complete |
| 2026-11-29 | no | `f6beade` | `9a1ab6b` | 171 | 22% | 36/83 (43%) | 29% | 93% | 0 / 16 specimens | incomplete (0 unreviewed, 5 stale) |
| 2026-11-29 | no | `bb90196` | `9a1ab6b` | 171 | 22% | 36/83 (43%) | 29% | 92% | 1 / 16 specimens | complete |
| 2026-11-03 (rescored 2026-11-28) | yes | `e8be527` | `36eb534` | 171 | 7% | 11/83 (13%) | 38% | 10%–87% | 211 / 16 specimens | incomplete (339 unreviewed, 0 stale) |
| 2026-11-28 (rescored 2026-11-28) | no | `fb6aeef` | `b777e8e` | 171 | 21% | 35/83 (42%) | 29% | 92% | 1 / 16 specimens | complete |

Target-denominator note: this history mixes target definitions with 71 and 77 and 79 and 83 planted target defects; compare target percentages only within the same denominator. Versioned rows record the sorted `target_categories` and a `target_definition_hash`; rows without them are legacy unversioned entries and are not overwritten when the target definition changes.

Per-specimen details and scoring rules: [AUDIT_SUMMARY.md](AUDIT_SUMMARY.md) (no LLM) and
[AUDIT_SUMMARY_WITH_LLM.md](AUDIT_SUMMARY_WITH_LLM.md) (with LLM).

Re-run:

```bash
python3 scripts/run_specimen_audits.py            # needs a mumei binary; set MUMEI_BIN
                                                # or build ../mumei (cargo build)
python3 scripts/run_specimen_audits.py --render-only   # re-render charts/READMEs only
```

The scoreboard tracks two series: audits run without an LLM provider and audits run with
one. To record a with-LLM run, configure an LLM provider for mumei-agent — `LLM_API_KEY`
(or `OPENAI_API_KEY`), plus `LLM_BASE_URL` / `LLM_MODEL` as needed, or a `.env` file in the
agent repo — and re-run the full audit. A with-LLM run writes to `audit/with-llm/` and records
the model, audit time and (on OpenRouter) cost. Each mode keeps its own history entries and the
tables above show the latest run of each side by side.

Precision is (defect evidence + findings reviewed as real) / findings; it is a range while some
findings are unreviewed, and `—` for runs recorded before findings were classified. Review
verdicts live under `finding_reviews` in `scoreboard/adjudications.json`; after editing them, run
`python3 scripts/run_specimen_audits.py --rescore` to re-score the committed audit output.
When the generated adjudication readiness is incomplete, precision and fixed-alarm totals are
runner scores rather than fresh human-confirmed adjudications. Runs recorded before readiness was
stored show `unknown — rescore`; `--render-only` does not infer them, so run `--rescore` after
reviewing findings to replace the latest legacy state with current readiness. Rescoring updates
the currently saved audit output and appends a new history entry; older rows remain historical
and stay `unknown` when they predate readiness recording.

Legacy false alarms on fixed code count findings on specimens with their `fixed.patch` applied
(every planted defect repaired) that no ruling marks as real, shown as false alarms / specimens
covered. The raw-kind decomposition counts only non-real `verification_violations` as code-evidence
false alarms. Other kinds are counted and displayed by raw kind without collapsing them into one
semantic class; they remain in the legacy total when no ruling marks them real.
<!-- scoreboard:end -->

## Intent-fidelity and fixed-alarm regression gates

`proofs/adversarial/intent-fidelity-corpus.json` pins adversarial generated-contract
and body-port shapes for guard folding, silent repair, vacuous specs, weak specs and
body-port meaning loss. `scripts/check_adversarial_port_corpus.py --check` verifies
that the deterministic fidelity lint still recognizes those shapes and that the
committed `proofs/ADVERSARIAL.md` report is current. Generated-contract warnings are
corpus-side static lint only; they are not yet emitted in contract-benchmark output,
port replay JSON, or audit findings.

`specimens/scoreboard/fixed_alarm_budget.json` pins the accepted no-LLM fixed-variant
false-alarm counts. `scripts/check_fixed_alarm_regression.py` recomputes the counts from
the raw finding kinds in committed `audit/coverage.json` artifacts, compares them with
the latest no-LLM history entry when that entry carries the same decomposition, and
fails when false alarms or unreviewed fixed findings move above budget. The legacy
`false_alarms` budget remains the all-kind backcompat count; the gate separately budgets
non-real code-evidence false alarms (`verification_violations`) at zero and each non-code
raw finding kind through `max_non_code_findings_by_kind`. Kinds absent from that map have
a zero budget. This is a mumei audit scoreboard gate only; `run_baselines` output and
baseline-analyzer `kind=baseline` records are outside its scope. Lower the budget only
after a fresh audited reduction; do not raise it to hide a regression. The gate is
offline and does not rerun `mumei-agent audit`.

```bash
python3 scripts/check_adversarial_port_corpus.py --check
python3 scripts/check_fixed_alarm_regression.py
```

<!-- baselines:start -->
## Compared with baseline analyzers

Generated by `scripts/run_baselines.py`. Each analyzer is scored with the audit's
matching rules on the specimens in its languages only; per-language tables and tool
settings are in [BASELINES.md](BASELINES.md). After a new audit run, refresh this block
with `python3 scripts/run_baselines.py --rescore`.

| Analyzer | Detected | Precision | Fixed-code false alarms |
|---|---|---|---|
| Mumei (no LLM) | 37/171 (22%) | 93% | 0 / 16 specimens |
| bandit | 5/41 (12%) | 88% | 3 / 4 specimens |
| clippy | 0/34 (0%) | n/a | 0 / 3 specimens |
| gosec | 6/32 (19%) | 62% | 15 / 3 specimens |
| semgrep | 9/171 (5%) | 81% | 9 / 16 specimens |
| slither | 11/31 (35%) | 40% | 28 / 3 specimens |

Of 171 defects, 30 are detected only by Mumei (no LLM), 17 only by a baseline, 7 by both and 117 by neither.
<!-- baselines:end -->
