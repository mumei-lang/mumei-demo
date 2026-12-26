atom binomial_guard(n: i64, k: i64) -> i64
  requires: n >= 0 && n <= 1000000 && k >= -1000000 && k <= 1000000 && (k <= 0 || k > n);
  ensures: ((k < 0 || k > n) && result == 0) || (k == 0 && result == 1);
  effects: [];
  body: if k > n || k < 0 { 0 } else { 1 };
