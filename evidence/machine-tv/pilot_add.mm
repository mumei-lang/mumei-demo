atom pilot_add(x: i64, y: i64) -> i64
    requires: x >= 0 and y >= 0;
    ensures: result == x + y;
    body: x + y
