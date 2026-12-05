# py-05-intutils

Planted-defect specimen: integer utility helpers. The defect in `intutils.py` is
intentional corpus material — never fix it. See `DEFECTS.json`.

Designed for false-acceptance measurement: the defect passes any contract that
omits the upper-bound clause (false acceptance baseline), while a strengthened
contract including `(x > hi) => result == hi` separates buggy from fixed. The
requires region is division-free with trivially available integer witnesses.
