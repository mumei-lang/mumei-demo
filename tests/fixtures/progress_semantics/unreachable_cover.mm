atom unreachable_cover(x: i64) -> i64
    requires: x == 0;
    ensures: result == x;
    cover "positive": x > 0;
    body: x;
