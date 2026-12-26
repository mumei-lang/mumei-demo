atom binomial_guard(n: i64, k: i64) -> i64
  requires: (n >= 0 && k >= 0) && (n >= 0 && n <= 1000000 && k >= -1000000 && k <= 1000000 && (k <= 0 || k > n));
  ensures: (k <= n => result == 1) && (k > n => result == 0);
  effects: [];
  body: if k > n || k < 0 { 0 } else { 1 };
