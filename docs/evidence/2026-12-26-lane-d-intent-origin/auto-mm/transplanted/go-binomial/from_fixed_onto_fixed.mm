atom binomial_guard(n: i64, k: i64) -> i64
  requires: true;
  ensures: result >= 0
          && result <= 1
          && ((result == 1) => (0 <= k && k <= n))
          && ((0 <= k && k <= n) => result == 1);
  effects: [];
  body: if k > n || k < 0 { 0 } else { 1 };
