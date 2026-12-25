atom vacuous_requires(x: i64) -> i64
    requires: false;
    ensures: result == x;
    body: x;
