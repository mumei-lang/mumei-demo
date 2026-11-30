atom add_two(x: i64) -> i64
    requires: x >= 0 && x <= 100;
    ensures: result == x + 2;
    body: { x + 2 };

atom main() -> i64
    requires: true;
    ensures: result == 42;
    body: { add_two(40) };
