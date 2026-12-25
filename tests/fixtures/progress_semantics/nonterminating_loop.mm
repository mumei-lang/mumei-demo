atom nonterminating_loop(x: i64) -> i64
    requires: true;
    ensures: result == x;
    body: {
        while true invariant: x == x {
        }
        x
    };
