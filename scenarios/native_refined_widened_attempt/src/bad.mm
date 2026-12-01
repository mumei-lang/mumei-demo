type Temp = f64 where v >= 0;
atom cools(x: Temp) -> i64 requires: true; ensures: result >= 0; body: { 0 };
atom main() -> i64 requires: true; ensures: result == 1; body: { 1 };
