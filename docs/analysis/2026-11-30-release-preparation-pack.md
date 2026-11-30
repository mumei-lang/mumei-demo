# Next-release preparation pack (post-v0.7.1 develop inventory)

Docs-only preparation for the user's release decision. No release is executed. 76 commits sit on develop since v0.7.1 at measurement time.

## 1. Inventory by category

**Soundness fixes — the strongest urgency arguments:**

- #1567 — fail closed when a body obligation check returns `unknown` (previously passed silently)
- #1570 — guard post-loop exit facts with the path condition (unsound facts at loop exit)
- #1575 — fail closed on Unknown call-precondition checks; **this uncovered a false proof in stdlib**: `factorial_step`'s proof had relied on an `unknown` `safe_mul` precondition. The stdlib body was rewritten (`acc * n`) so the proof is genuine. Any consumer proof certificates for recursive or multiplicative code verified under v0.7.1 may carry verdicts that were never actually established — this is the single strongest argument for releasing soon.
- #1543/#1547 — fail closed on recursive call cycles missing `decreases` measures; non-constructive recursion fails closed, structural ADT descent admitted
- #1548 — verifier policy bump enforcement introduced (POLICY 45→56 across this window)

**Verification capability improvements:**

- #1566 — bounded `sum`/`count` spec builtins via Z3 recursive functions
- #1553/#1577 — strengthened `fold_*` contracts with bounded quantifiers; `fold_min_index`/`fold_max_index` now take array args with exact min/max and first-occurrence guarantees (**stdlib signature change**)
- #1561 — forall/exists in callee bodies no longer treated as array writes
- #1562 — bounded smt tactic retry on Z3 unknown (P1)
- #1565 — nlsat-first params for spec validation + nonlinear spec guide (P2)
- #1559 — inadmissible triggers filtered from requires-side forall patterns
- #1574/#1576 — P3 diagnostics: continue checking obligations after failures; aggregate across phases (ensures run after recorded body failures) — strictly better failure diagnostics

**Execution chain / evidence:**

- #1563 — append-only hash-chained execution log (`mumei.execution-log-entry/v1`) written per verify invocation, with `mumei execution-log verify-chain`. Consumer wiring, continuity gating, and packaged checker distribution are all in place downstream (mumei-demo#391/#396/#404/#406, mumei-agent#1448/#1449, pilot#30/#31) — but the pilot's v0.7.1 pin predates the feature, so end-to-end chain evidence is **blocked on this release**
- #1560 — optional verify manifest digest pins; #1558/#1550/#1525/#1536 — verify composition layered through shared bundle snapshots; #1523 — native-bundle verify
- #1557/#1564 — CLI dispatch on a large-stack worker thread; loud worker-spawn diagnosis with adjustable stack reservation
- #1552/#1568 — std/prelude resolution (and proof hashes) cwd-independent

**machine-TV lane:** #1538-#1542, #1526-#1537 series — memory profile expansion, independent semantics for arithmetic/logic/flag families, array-parameter admission; #1571 — solver budget escalation; #1573 — widened native-bundle source recheck resource limit.

## 2. Breaking changes and consumer impact

**POLICY 45→56** — every verification-semantics change bumped policy, so committed proof certificates and verification records are pinned to the pre-release policy and must be re-certified after upgrade (the mumei-demo realignment pattern: re-verify, refresh pins, confirm verdict diffs case by case).

**Verdict transitions measured consumer-side** (mumei-demo#411):

- PY02-D08, RS03-D03: inconclusive → accepted (improvement, #1571)
- GO02-D01: machine_outside_profile → inconclusive. Correction: this is **not a regression** — the old label was a fast-tier budget-exhaustion artifact (guard feasibility `unknown` collapsed into `OutsideProfile` without the guard ever being proven input-dependent). The new `inconclusive` is the correct classification: escalation determines the guards and the remainder is genuine equivalence hardness. No consumer action needed.
- Specimen audit surfaces: byte-identical detection outcomes; audit wall time unchanged within noise.

**Stdlib API changes:**

- `fold_min_index`/`fold_max_index` — signature changed to take array arguments (#1577); consumer `.mm` using the previous signature fails to compile after upgrade. Migration: mechanical, pass the array.
- `factorial_step` — body changed to `acc * n`; behaviorally equivalent but certificates are invalidated.

## 3. Pilot upgrade procedure draft

1. Update `mumei-version` pin in `.github/workflows/mumei-audit.yml` to the new release tag.
2. Re-run the audit once and confirm: execution chain log appears in the evidence artifact under `execution-chain/` and `execution_log_entries` output is nonzero — this is the first release where the feature exists.
3. Adopt the initial head pin: after the first green run, commit `.mumei/execution-chain-head.json` with the observed head (the workflow prints guidance). Until then pinning verification is informational-only by design.
4. Re-verify any locally committed `.mm` files against stdlib signature changes (`fold_min_index`/`fold_max_index`); expect certificate invalidation across the board from POLICY 56 — re-certify, don't carry over.
5. Fixture smoke expectations are unchanged (audit exit 1 positive control is independent of these changes).

### Rehearsal verification (same-day, clone-only — production pin untouched)

The four steps above were rehearsed on a pilot clone against the current develop binary:

- verify produces the execution log; the bundled checker verifies the chain as consistent; head-pin adoption and extension continuity (pin-in-chain) both behave as designed. **End-to-end path confirmed working.**
- Proof-certificate flow: `--proof-cert` emission plus `verify-cert --strict` pass cleanly.
- **Friction finding 1 — no committed certificates in the pilot**: the POLICY 45→56 invalidation has zero migration cost for the pilot itself; re-certification guidance matters only for consumers who commit `.proof.json` files.
- **Friction finding 2 — version string lag**: the develop binary still self-reports `mumei 0.7.1`, so freshly emitted certificates record `mumei_version: 0.7.1` even though they carry post-window semantics. After release this resolves itself, but rehearsal-era certs are indistinguishable from true v0.7.1 certs by version string alone — consumers should treat the cert's version field as a lower bound, not proof of the producing policy.


## 4. Release timing recommendation

**Recommend releasing as soon as the release mechanics allow** — there is no outstanding regression to wait for: the GO02-D01 transition was a mislabel corrected, not a regression (see above). The soundness fixes (#1567/#1570/#1575) dominate the timing decision — every week on v0.7.1 is a week where consumers may hold proof certificates whose verdicts were never actually established (the factorial_step class). The optional cost optimization for the escalation path (fast-first with a cumulative cap, verdict-neutral, in progress upstream) is nice-to-have but not a release blocker.

## 5. Deferred items status (C12/C14)

No C12/C14 deferred items were tracked in this session's scope — nothing to report beyond the above. (Recorded here because the parent asked.)
