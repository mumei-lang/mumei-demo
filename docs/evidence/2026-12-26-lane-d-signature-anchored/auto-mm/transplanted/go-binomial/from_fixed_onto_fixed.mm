atom binomial_guard(n: i64, k: i64) -> i64
  requires: true;
  ensures: ((k >= 0 && k <= n) => result == 1)
          && ((k < 0 || k > n) => result == 0);
  effects: [];
  body: if k > n || k < 0 { 0 } else { 1 };
