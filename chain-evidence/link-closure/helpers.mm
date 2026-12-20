atom helper(x: i64) -> i64
    requires: x > 0;
    ensures: result == x + 1;
    body: { x + 1 };
