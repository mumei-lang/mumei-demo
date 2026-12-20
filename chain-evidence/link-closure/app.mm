import "helpers" as h;

atom main() -> i64
    requires: true;
    ensures: result == 6;
    body: { h::helper(5) };
