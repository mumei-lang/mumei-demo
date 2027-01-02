# Window policy — closed interval

A configured window includes its first and last admissible value. A window
with equal endpoints admits exactly that value. A reversed window is invalid
configuration and is outside the measured input domain.

Policy examples (value, lo, hi → admit): (7, 3, 7 → true),
(3, 3, 7 → true), (2, 3, 7 → false), (8, 3, 7 → false),
(7, 7, 7 → true).

Provenance: synthetic policy and acceptance examples fixed before the pair and
verifier execution. They are the normative input, not a description inferred
from either snippet or from the solver. There is no external policy owner.
