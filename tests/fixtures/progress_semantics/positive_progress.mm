atom positive_progress(x: i64) -> i64
    requires: x >= 0;
    ensures: result == x + 1;
    cover "positive": x > 0;
    body: x + 1;
