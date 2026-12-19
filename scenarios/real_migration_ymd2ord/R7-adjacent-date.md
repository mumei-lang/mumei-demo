# R7: Adjacent dates in the bounded Mumei model

[W7-3](https://github.com/mumei-lang/mumei-demo/issues/937) formalizes R7 in
[`mumei/adjacent_date.mm`](mumei/adjacent_date.mm). The atom takes two ordered
Gregorian date triples, both in the existing model's integer-year domain
`1970..9999`. Its precondition defines adjacency by calendar rules, not by
subtracting ordinal outputs: the next day within a month, the first day after
the last day of a month (including the Gregorian leap-year rule), or January 1
after December 31. The body calls the unchanged `ymd2ord_epoch_day` on the
second date; the postcondition equates that result to the call on the first
date plus one. Mumei discharges this relation for symbolic inputs satisfying
the precondition using the callee's functional postcondition. The test suite
also verifies the callee's own body against that postcondition.

Validated with Mumei develop at
[`2a50eeab7f67a225112b76fd659d2c9ed3118899`](https://github.com/mumei-lang/mumei/commit/2a50eeab7f67a225112b76fd659d2c9ed3118899).
From the repository root, after building the sibling develop CLI:

```bash
MUMEI_BIN="$PWD/../mumei/target/debug/mumei" python3 -m pytest tests/test_ymd2ord_adjacent_date.py tests/test_ymd2ord_r7_formalization_candidate.py -q
```

The test requires a reachable, proved postcondition, rejects both
`ensures: false` and an incorrect two-day delta, and checks concrete
admission/rejection cases separately. Those cases are controls, not the
source of the symbolic proof.

This is additive source-level verification of the Mumei model. It does not
cover Python behavior (including booleans and exceptions), dates outside
the stated domain, native correspondence, or host semantic equivalence.
The historical golden-path traceability row and pre-existing evidence-pack
chain still record the original single-output contract: their R7 row recorded the
[#810 accept decision](https://github.com/mumei-lang/mumei-demo/issues/810#issuecomment-7723032601)
without a clause in that contract. The additive R7 artifacts below do not
rewrite those historical artifacts or that decision. Neither the decision nor
this new model proof establishes human approval, business adequacy, or
production/release acceptance.

[#939](https://github.com/mumei-lang/mumei-demo/issues/939) now additionally
pins the unapplied formalization candidate in
[`r7_formalization_candidate.json`](r7_formalization_candidate.json) and the
generated certificate in [`mumei/adjacent_date.proof.json`](mumei/adjacent_date.proof.json).
The candidate digest-binds the consumed decision packet, the accept application,
the exact requires/ensures linked clauses, both contract sources, and the
certificate bytes. The pinned certificate was generated with Mumei develop
[`2bc2af22578b8445b4141db2a577631df50261dc`](https://github.com/mumei-lang/mumei/commit/2bc2af22578b8445b4141db2a577631df50261dc)
and rechecked with `mumei verify-cert`. The consumed decision packet schema has
no `linked_clauses` member and cannot be mutated without breaking its historical
digest, so the exact future clause links are pinned in the candidate's proposed
traceability row. Live traceability linkage deliberately remains empty because
the canonical requirement-linked validation artifact currently validates only
`ymd2ord.mm`, while `adjacent_epoch_day` lives in the separate importing
`adjacent_date.mm`, and the post-epoch hidden-edit validator has no disclosed
linkage-amendment lane. The separate application PR must apply the links
together with validation-chain support rather than silently editing live
traceability. The candidate also digest-binds the existing R4 `ymd2ord_epoch_day` proof
certificate as imported ordinal-contract evidence, while explicitly denying
that dependency evidence alone proves adjacency. The candidate remains
`candidate_unapplied`: changing the live R7 row state to `formalized` is
reserved for the separate decision-application PR.

## Source SHA-256 pins

- [`mumei/adjacent_date.mm`](mumei/adjacent_date.mm): `b59c1f8e6b8405563f28252595be4d778a085437fa93fe0b7622aa500dadd93b`
- [`mumei/ymd2ord.mm`](mumei/ymd2ord.mm): `3eacff20a763722ec7fc06732f00e25b910b66c344a68582d6197016f004677a`
