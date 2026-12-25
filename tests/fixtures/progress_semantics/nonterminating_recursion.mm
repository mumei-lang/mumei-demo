atom nonterminating_recursion(x: i64) -> i64
    requires: x >= 0;
    ensures: result == x;
    decreases: x;
    body: nonterminating_recursion(x);
