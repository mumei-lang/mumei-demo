# CI pytest lane registration gate

Date: 2026-12-04. This document covers the mumei-demo CI lane registration checker added in `scripts/check_test_lane_registration.py`. It does not change weekly lane observation, sigsum, human-decision machinery, test semantics, or workflow semantics.

## Problem

mumei-demo intentionally uses explicit pytest file lists in GitHub Actions. That makes lane ownership clear, but it also means a newly added `tests/test_*.py` file can be committed without any workflow executing it. Local pytest discovery would still run the file, so maintainers could believe CI covered it when no CI lane did.

## Implemented gate

The checker scans top-level `tests/test_*.py` files and verifies that each file is selected by at least one usable pytest invocation in `.github/workflows/*.yml` or `*.yaml`. The extractor is stdlib-only because this repository intentionally keeps core scripts dependency-light. It uses a narrow structural YAML extraction layer for `jobs.*.steps[*].run` plus strict shell-token extraction for pytest arguments. It does not import a YAML parser and does not claim to implement the complete YAML or shell execution models.

The extractor is conservative:

- only `run` keys inside job steps are execution evidence; composite-action inputs such as `check_command`, nested `with.run` values, environment strings, comments, and examples are not evidence
- each `run` step is analyzed as a separate shell script because GitHub Actions starts a new shell per step
- workflow comments and shell comments are not execution evidence
- `echo python -m pytest ...` and colon-prefixed non-command words are not execution evidence
- `python -m pip install pytest` is not a pytest lane
- heredoc bodies are data, not shell command evidence
- shell control flow, function definitions, and brace-grouped scripts cannot prove unconditional execution and are non-covering
- pytest file arguments are positional arguments, never values consumed by options such as `--junitxml` or `--ignore`
- `-k`, `-m`, `--lf`, deselection, ignore rules, collection-only invocations, unknown pytest options, shell globs, and shell-expanded paths cannot prove file execution
- non-empty `PYTEST_ADDOPTS` in a script is non-covering; workflow env `PYTEST_ADDOPTS` is non-covering unless it is static and parses as non-selective known pytest options; selective or unparseable pytest config `addopts` are hard failures
- exact files, node IDs, `tests`, and `tests/` directory arguments can prove execution
- malformed shell quoting, unsupported YAML scalar forms, multiline plain run scalars, or an unrecognized invocation shape fail closed

The checker does not evaluate shell arithmetic or boolean values, command substitution reachability, working-directory changes, job/step `if` conditions, GitHub event or path filters, composite-action internals, or matrix expansion. An opaque or not clearly executable pytest-looking string must not be used as the only evidence for a test file; register the file in an explicit pytest lane instead. This is deliberate fail-closed behavior, not a claim that every valid pytest spelling is understood.

`tests/test_check_scenario_contracts.py` previously appeared only in the pinned composite action's `check_command` input. That input is opaque to this repository's structural extraction, so the file is now also explicitly registered in the `integration.yml` evidence-contract pytest lane. This adds direct CI execution without removing or weakening the path-filtered contract-vocabulary lane.

At implementation time the gate covers 67 top-level test files across 19 usable pytest invocations, with no uncovered files and no exemptions.

## Exemption mechanism

Exemptions are optional. If one is genuinely needed, it belongs in `tests/lane_registration_exemptions.json` as a JSON list. JSON is used so the checker remains stdlib-only; the file is not required when there are no exemptions.

Each entry must contain exactly these non-empty string fields:

```json
{
  "path": "tests/test_example.py",
  "reason": "why no GitHub Actions lane can execute this file",
  "owner": "accountable owner or team",
  "review_date": "YYYY-MM-DD"
}
```

The path must be one exact existing `tests/test_*.py` file. Missing or whitespace-only metadata, unknown fields, malformed JSON, duplicate paths, nonexistent files, expired review dates, and stale exemptions for files that are already covered are all hard failures. Broad prefix exemptions are intentionally unsupported.

## CI integration

The `evidence-contract` job in `integration.yml` runs:

```bash
python scripts/check_test_lane_registration.py
```

before its explicit pytest lane. The checker's own test file, `tests/test_check_test_lane_registration.py`, is explicitly registered in that pytest lane. Adding a future test file without registering it therefore fails before the incomplete pytest lane can produce misleading green evidence.

## Negative coverage

Tests cover exact files and node IDs, directory invocation, multiple files, line continuation, comments, echoed commands, colon-prefixed shell words, pip-install false positives, option-value separation, selective invocations, unknown options, glob and shell-expansion rejection, `uv run pytest`, literal block extraction, composite-action input rejection, nested `with.run` rejection, non-step scalar rejection, heredoc bodies, multiline/folded run scalar rejection, shell control flow, function bodies, run-step isolation, workflow and inline `PYTEST_ADDOPTS`, pytest config `addopts`, unregistered files, missing workflows, valid exemptions, missing or whitespace-only metadata, expired/stale/missing-file exemptions, malformed exemption JSON, and the current repository inventory.

## Boundary

This is file-level registration evidence. It does not prove that every test function inside a file executes, does not evaluate pytest markers, and does not replace the test suite itself. A lane with selection expressions is treated as non-covering because this checker does not implement marker semantics. That conservatism may require explicit registration even when a human can prove a selector is harmless; prefer explicit file lists over weakening the gate.
