atom binomial_guard(n: i64, k: i64) -> i64
    requires: true;
    ensures: ((k >= 0 && k <= n) => result == 1)
          && ((k < 0 || k > n) => result == 0);
    body: {
        if k >= 0 && k <= n { 1 } else { 0 }
    }