atom binomial_guard(n: i64, k: i64) -> i64
    effects: [State];
    requires: n >= 0 && k >= 0;
    ensures: (k <= n => result == 1) && (k > n => result == 0);
    body: { if k <= n { 1 } else { 0 } }